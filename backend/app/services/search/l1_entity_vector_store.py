"""
L1 实体/事件向量存储

将 L1 提取的结构化数据（events、entities、relations）独立向量化，
支持精确的实体、事件、关系语义检索。

与整章向量索引（faiss_local_search.py）互补：
- 整章索引：召回相关章节（粗粒度）
- L1 实体索引：召回具体事件/人物/关系（细粒度）

设计:
- 每条 L1 记录生成一个短文本向量
- Event:  "第{N}章: {summary}"
- Entity: "{name} [{type}]: {description}"
- Relation: "{source} --[{type}]--> {target}"
- 查询时可指定 search_type='entity'|'event'|'relation'|'all'
"""

import os
import asyncio
import sqlite3
import numpy as np
import pickle
from typing import Dict, List, Any, Optional
from pathlib import Path
from dataclasses import dataclass

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False

from app.core.logging_config import get_logger
from app.services.search.search_common import (
    SearchError,
    SearchErrorCode,
    normalize_query,
    truncate_text_to_tokens,
)

logger = get_logger(__name__)

# 索引 schema 守护：app_id 防止误用他人数据库，version 变化时整体重建
_L1_APP_ID = "ainovel_l1_entity_index"
_L1_SCHEMA_VERSION = 2

# 允许的搜索类型（closed union，杜绝任意字符串过滤）
_SEARCH_TYPES = frozenset({"event", "entity", "relation", "all"})


@dataclass
class L1EntityEntry:
    """L1 实体条目"""
    id: int
    entry_type: str          # 'event' | 'entity' | 'relation'
    text: str                # 向量化文本
    chapter_id: str
    chapter_order: int
    metadata: Dict[str, Any]  # 原始数据


class L1EntityVectorStore:
    """L1 实体/事件向量存储
    
    职责：
    - 从 L1 JSON 文件提取 events/entities/relations
    - 对每条记录生成 embedding 存入独立 Faiss 索引
    - 支持按类型过滤搜索
    """
    
    def __init__(self, project_path: Path):
        if not FAISS_AVAILABLE:
            raise ImportError("Faiss not available. Install with: pip install faiss-cpu")
        
        self.project_path = project_path
        
        # 存储路径：与整章索引同目录，独立文件
        from app.core.settings import USER_DATA_DIR
        data_dir = Path(USER_DATA_DIR) / "index" / "faiss"
        data_dir.mkdir(parents=True, exist_ok=True)
        
        self.db_path = data_dir / "l1_entities.db"
        self.index_path = data_dir / "l1_entities.index"
        
        # Faiss
        self.dimension = None
        self.index: Optional[faiss.Index] = None
        self.id_to_entry: Dict[int, L1EntityEntry] = {}
        self.next_id = 0
        
        # Entry 去重 key: (chapter_id, entry_type, text_hash)
        self._dedup_keys: set = set()
        
        self.embedding_service = None
    
    # ═══════════════════════════════════════════════
    # 初始化
    # ═══════════════════════════════════════════════
    
    async def initialize(self):
        """初始化向量存储"""
        try:
            from app.services.search.embedding_service import get_embedding_service
            self.embedding_service = await get_embedding_service()

            # 测试向量失败（含嵌入服务未启用）时回退默认维度，允许索引可读
            try:
                test_vector = await self.embedding_service.get_embedding("test")
                if test_vector:
                    self.dimension = len(test_vector)
            except Exception:
                self.dimension = 1536
            
            await self._init_database()
            await self._load_or_create_index()
            await self._load_entries()
            
            logger.info(f"✅ L1实体向量存储初始化完成: {len(self._dedup_keys)} 条记录")
            
        except Exception as e:
            logger.error(f"❌ L1实体向量存储初始化失败: {e}")
            raise
    
    def _init_db_sync(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS index_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )

            def get_meta(key: str) -> Optional[str]:
                row = conn.execute("SELECT value FROM index_meta WHERE key = ?", (key,)).fetchone()
                return row[0] if row else None

            app_id = get_meta("app_id")
            if app_id is not None and app_id != _L1_APP_ID:
                raise SearchError(
                    SearchErrorCode.INDEX_CORRUPT,
                    f"L1 实体数据库被其他应用占用 (app_id={app_id})",
                )

            version = get_meta("schema_version")
            if version is not None and version != str(_L1_SCHEMA_VERSION):
                logger.warning(
                    f"L1 实体索引 schema 版本不匹配（期望 {_L1_SCHEMA_VERSION}，实际 {version}），整体重建"
                )
                conn.execute("DROP TABLE IF EXISTS l1_entries")
                conn.execute("DELETE FROM index_meta WHERE key = 'schema_version'")

            conn.execute(
                "INSERT OR REPLACE INTO index_meta (key, value) VALUES ('app_id', ?)",
                (_L1_APP_ID,),
            )
            conn.execute(
                "INSERT OR REPLACE INTO index_meta (key, value) VALUES ('schema_version', ?)",
                (str(_L1_SCHEMA_VERSION),),
            )
            conn.execute("""
                CREATE TABLE IF NOT EXISTS l1_entries (
                    id INTEGER PRIMARY KEY,
                    entry_type TEXT NOT NULL,
                    text TEXT NOT NULL,
                    text_hash TEXT NOT NULL,
                    chapter_id TEXT NOT NULL,
                    chapter_order INTEGER NOT NULL,
                    metadata_json TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(chapter_id, entry_type, text_hash)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_l1_type ON l1_entries(entry_type)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_l1_chapter ON l1_entries(chapter_id)")
            conn.commit()
    
    async def _init_database(self):
        await asyncio.get_running_loop().run_in_executor(None, self._init_db_sync)
    
    async def _load_or_create_index(self):
        if self.index_path.exists():
            self.index = faiss.read_index(str(self.index_path))
            logger.info(f"加载 L1 实体索引: {self.index.ntotal} 个向量")
            if self.index.d != self.dimension:
                logger.warning(f"L1 实体索引维度不匹配 ({self.index.d} vs {self.dimension})，重建")
                self.index = faiss.IndexHNSWFlat(self.dimension, 32)
                self.index.hnsw.efConstruction = 200
                self.index.hnsw.efSearch = 50
                self._dedup_keys.clear()
        else:
            self.index = faiss.IndexHNSWFlat(self.dimension, 32)
            self.index.hnsw.efConstruction = 200
            self.index.hnsw.efSearch = 50
    
    async def _load_entries(self):
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute("SELECT * FROM l1_entries ORDER BY id")
                
                for row in cursor:
                    eid = row['id']
                    entry = L1EntityEntry(
                        id=eid,
                        entry_type=row['entry_type'],
                        text=row['text'],
                        chapter_id=row['chapter_id'],
                        chapter_order=row['chapter_order'] or 0,
                        metadata=(
                            pickle.loads(row['metadata_json']) 
                            if row['metadata_json'] else {}
                        ),
                    )
                    self.id_to_entry[eid] = entry
                    self._dedup_keys.add((
                        row['chapter_id'],
                        row['entry_type'],
                        row['text_hash'],
                    ))
                    if eid >= self.next_id:
                        self.next_id = eid + 1
            
            logger.info(f"加载 {len(self.id_to_entry)} 条 L1 实体")
        except Exception as e:
            logger.error(f"加载 L1 实体失败: {e}")
    
    # ═══════════════════════════════════════════════
    # 提取 & 索引
    # ═══════════════════════════════════════════════
    
    async def index_from_l1_files(self) -> int:
        """从所有 L1 JSON 文件中提取结构化数据并向量化
        
        Returns:
            新增索引的条目数
        """
        from app.services.summary.l1_index_store import L1IndexStore
        
        store = L1IndexStore(self.project_path)
        l1_list = store.get_all_l1()
        
        if not l1_list:
            logger.warning("无 L1 数据可索引")
            return 0
        
        added = 0
        for l1_data in l1_list:
            added += await self.index_single_l1(l1_data)
        
        if added > 0:
            await self._save_all()
        
        logger.info(f"L1 实体索引完成: 新增 {added} 条")
        return added
    
    async def index_single_l1(self, l1_data: Dict) -> int:
        """索引单章 L1 数据（增量更新用）
        
        Returns:
            新增条目数
        """
        added = await self._index_one_l1(l1_data)
        if added > 0:
            await self._save_all()
        return added
    
    async def _index_one_l1(self, l1_data: Dict) -> int:
        """索引单章 L1 数据
        
        Returns:
            新增条目数
        """
        metadata = l1_data.get("metadata", {})
        chapter_id = metadata.get("chapter_id", l1_data.get("chapter_id", ""))
        chapter_order = metadata.get("chapter_num", l1_data.get("chapter_order", 0))
        chapter_num_str = f"第{chapter_order}章" if chapter_order else ""
        
        added = 0
        
        # 1. Events
        events = l1_data.get("events", [])
        for evt in events:
            summary = evt.get("summary", "") if isinstance(evt, dict) else ""
            if not summary:
                continue
            text = f"{chapter_num_str}: {summary}"
            if await self._add_entry("event", text, chapter_id, chapter_order, evt):
                added += 1
        
        # 2. Entities
        entities = l1_data.get("entities", [])
        for ent in entities:
            if isinstance(ent, dict):
                name = ent.get("name", "")
                ent_type = ent.get("type", "人物")
                desc = ent.get("description", "")
                if not name:
                    continue
                text = f"{name}"
                if ent_type:
                    text += f" [{ent_type}]"
                if desc:
                    text += f": {desc}"
                if await self._add_entry("entity", text, chapter_id, chapter_order, ent):
                    added += 1
        
        # 3. Relations
        relations = l1_data.get("relations", [])
        for rel in relations:
            if isinstance(rel, dict):
                src = rel.get("source", "")
                tgt = rel.get("target", "")
                rtype = rel.get("type", "")
                if not src or not tgt:
                    continue
                text = f"{src} --[{rtype}]--> {tgt}"
                if await self._add_entry("relation", text, chapter_id, chapter_order, rel):
                    added += 1
        
        return added
    
    async def _add_entry(
        self,
        entry_type: str,
        text: str,
        chapter_id: str,
        chapter_order: int,
        raw_meta: Dict,
    ) -> bool:
        """添加一条实体到向量索引
        
        Returns:
            True 如果成功新增，False 如果已存在或失败
        """
        import hashlib
        text_hash = hashlib.md5(text.encode()).hexdigest()
        
        # 去重
        dedup_key = (chapter_id, entry_type, text_hash)
        if dedup_key in self._dedup_keys:
            return False
        
        try:
            vector = await self._get_embedding(text)
        except SearchError as e:
            logger.warning(f"获取 L1 实体嵌入失败，跳过条目: {e}")
            return False
        if not vector:
            return False
        
        eid = self.next_id
        self.next_id += 1
        
        vector_np = np.array([vector], dtype=np.float32)
        if vector_np.shape[1] != self.dimension:
            logger.error(f"向量维度不匹配: {vector_np.shape[1]} vs {self.dimension}")
            return False
        
        self.index.add(vector_np)
        
        entry = L1EntityEntry(
            id=eid,
            entry_type=entry_type,
            text=text,
            chapter_id=chapter_id,
            chapter_order=chapter_order,
            metadata=raw_meta,
        )
        self.id_to_entry[eid] = entry
        self._dedup_keys.add(dedup_key)
        
        self._save_entry_sync(eid, entry, text_hash)
        return True
    
    def _save_entry_sync(self, eid: int, entry: L1EntityEntry, text_hash: str):
        try:
            meta_blob = pickle.dumps(entry.metadata)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO l1_entries
                    (id, entry_type, text, text_hash, chapter_id, chapter_order, metadata_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    eid, entry.entry_type, entry.text, text_hash,
                    entry.chapter_id, entry.chapter_order, meta_blob,
                ))
                conn.commit()
        except Exception as e:
            logger.error(f"保存 L1 实体到 DB 失败: {e}")
    
    # ═══════════════════════════════════════════════
    # 搜索
    # ═══════════════════════════════════════════════
    
    async def search(
        self,
        query: str,
        search_type: str = "all",   # 'event' | 'entity' | 'relation' | 'all'
        limit: int = 10,
        score_threshold: float = 0.3,
    ) -> List[Dict[str, Any]]:
        """搜索 L1 实体/事件

        Args:
            query: 自然语言查询（规范化：trim / 折叠空白 / 拒绝 NUL）
            search_type: 搜索类型过滤（closed union）
            limit: 最大返回数
            score_threshold: 相似度阈值

        Returns:
            [{"entry_type": "event", "text": "...", "score": 0.85, ...}, ...]

        Raises:
            SearchError: QUERY_EMPTY / QUERY_INVALID / EMBEDDING_*（环境失败，由调用方降级）
        """
        normalized = normalize_query(query)
        if search_type not in _SEARCH_TYPES:
            raise SearchError(
                SearchErrorCode.QUERY_INVALID,
                f"非法搜索类型: {search_type}（允许: {sorted(_SEARCH_TYPES)}）",
            )

        if not self.index or self.index.ntotal == 0:
            return []

        query_vector = await self._get_embedding(normalized)
        if not query_vector:
            return []
        
        query_np = np.array([query_vector], dtype=np.float32)
        search_k = min(limit * 3, self.index.ntotal)
        distances, indices = self.index.search(query_np, search_k)
        
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx == -1:
                continue
            
            similarity = 1.0 / (1.0 + float(dist))
            if similarity < score_threshold:
                continue
            
            entry = self.id_to_entry.get(int(idx))
            if not entry:
                continue
            
            # 类型过滤
            if search_type != "all" and entry.entry_type != search_type:
                continue
            
            results.append({
                "entry_type": entry.entry_type,
                "text": entry.text,
                "chapter_id": entry.chapter_id,
                "chapter_order": entry.chapter_order,
                "score": round(similarity, 4),
                "metadata": entry.metadata,
            })
            
            if len(results) >= limit:
                break
        
        results.sort(key=lambda x: x['score'], reverse=True)
        logger.info(f"L1实体搜索: '{normalized}' type={search_type} → {len(results)} 结果")
        return results
    
    # ═══════════════════════════════════════════════
    # Helpers
    # ═══════════════════════════════════════════════
    
    async def _get_embedding(self, text: str) -> Optional[List[float]]:
        """获取文本嵌入。环境失败抛 SearchError（不伪装成"无向量"）。"""
        if not self.embedding_service:
            raise SearchError(SearchErrorCode.EMBEDDING_DISABLED, "嵌入服务未初始化")
        try:
            # 按 token 截断（而非字符数），避免超限或切碎语义
            return await self.embedding_service.get_embedding(
                truncate_text_to_tokens(text)
            )
        except SearchError:
            raise
        except Exception as e:
            logger.error(f"获取 L1 实体嵌入失败: {e}")
            raise SearchError(
                SearchErrorCode.EMBEDDING_API_FAILED,
                f"获取 L1 实体嵌入失败: {e}",
            ) from e

    async def _save_all(self):
        """保存索引（原子写：临时文件 + os.replace）"""
        if self.index and self.index.ntotal > 0:
            tmp_path = f"{self.index_path}.tmp"
            faiss.write_index(self.index, tmp_path)
            os.replace(tmp_path, str(self.index_path))
        logger.debug(f"L1 实体索引已保存: {self.index.ntotal if self.index else 0} 个向量")
    
    def stats(self) -> Dict:
        """获取统计信息"""
        counts = {"event": 0, "entity": 0, "relation": 0}
        for entry in self.id_to_entry.values():
            counts[entry.entry_type] = counts.get(entry.entry_type, 0) + 1
        return {
            "total": len(self.id_to_entry),
            "by_type": counts,
            "index_size": self.index.ntotal if self.index else 0,
        }


# ═══════════════════════════════════════════════
# 全局实例
# ═══════════════════════════════════════════════

_l1_entity_store: Optional[L1EntityVectorStore] = None


async def get_l1_entity_store(project_path: Path) -> Optional[L1EntityVectorStore]:
    """获取 L1 实体向量存储实例"""
    global _l1_entity_store
    if _l1_entity_store is None:
        try:
            _l1_entity_store = L1EntityVectorStore(project_path)
            await _l1_entity_store.initialize()
        except Exception as e:
            logger.error(f"L1 实体向量存储初始化失败: {e}")
            _l1_entity_store = None
    return _l1_entity_store

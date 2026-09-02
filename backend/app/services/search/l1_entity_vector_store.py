"""
L1 实体/事件向量存储

将 L1 提取的结构化数据（events、entities、relations）独立向量化，
支持精确的实体、事件、关系语义检索。

按粒度分，检索有两层：
- search_chapters：正文关键词精确匹配（粗粒度，召回"哪一章提到过"）
- 本库：L1 结构化记录向量（细粒度，召回具体事件/人物/关系）

设计:
- 每条 L1 记录生成一个短文本向量
- Event:  "{summary}"
- Entity: "{name} [{type}]: {description}"
- Relation: "{source} --[{type}]--> {target}"

  注意向量文本里**不出现章节序号**。序号是显示层的派生值（插一章就全体漂移），
  把它烘进 embedding 会让"改名/插章"这类无关操作污染向量；需要定位章节时用
  随记录一起存的 chapter_id / chapter_no 字段即可。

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
from app.services.chapter.chapter_identity import parse_id
from app.services.search.search_common import (
    SearchError,
    SearchErrorCode,
    normalize_query,
    resolve_work_scope,
    truncate_text_to_tokens,
)

logger = get_logger(__name__)

# 索引 schema 守护：app_id 防止误用他人数据库，version 变化时整体重建
_L1_APP_ID = "ainovel_l1_entity_index"
# v3：章节引用从 chapter_order（显示序号，插一章就全体漂移）改为 chapter_no（不可变身份）。
_L1_SCHEMA_VERSION = 3

# 允许的搜索类型（closed union，杜绝任意字符串过滤）
_SEARCH_TYPES = frozenset({"event", "entity", "relation", "all"})


@dataclass
class L1EntityEntry:
    """L1 实体条目"""
    id: int
    entry_type: str          # 'event' | 'entity' | 'relation'
    text: str                # 向量化文本
    chapter_id: str          # 规范标识 chapter_00035
    chapter_no: int          # 不可变章节编号（不是显示顺序）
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

        # 存储目录用 paths.py 的常量，不在这里重拼 USER_DATA_DIR：重拼一次就会出现
        # "常量指向 A、实际写到 B"的双线（BM25 当年就是这么废掉的）。
        # 必须按作品分文件：chapter_id 只在单部作品内唯一（每部的编号都从 1 开始），
        # 共用一份库会让两本书的 chapter_00001 互相覆盖。
        from app.core.paths import FAISS_INDEX_DIR
        self.work_scope = resolve_work_scope(project_path)
        data_dir = Path(FAISS_INDEX_DIR)
        data_dir.mkdir(parents=True, exist_ok=True)

        self.db_path = data_dir / f"l1_entities_{self.work_scope}.db"
        self.index_path = data_dir / f"l1_entities_{self.work_scope}.index"
        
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
                # 必须连 faiss 文件一起删：只丢表的话，_load_or_create_index 会把旧的
                # 向量索引读回来，于是 index.ntotal 远大于 id_to_entry 的条数，
                # 搜出来的 vector id 在映射里不存在——整份索引静默变成半坏状态。
                self.index_path.unlink(missing_ok=True)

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
                    chapter_no INTEGER NOT NULL,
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
                        chapter_no=row['chapter_no'] or 0,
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
        chapter_no = parse_id(chapter_id) if chapter_id else None
        if chapter_no is None:
            # L1 里的章节引用必须是规范标识。历史上这里退回过 order/文件名，
            # 于是同一章在库里可能以三种键存在，检索结果无法回溯到章节。
            logger.warning(f"L1 记录缺少规范 chapter_id，跳过向量化: {chapter_id!r}")
            return 0

        added = 0
        
        # 1. Events
        events = l1_data.get("events", [])
        for evt in events:
            summary = evt.get("summary", "") if isinstance(evt, dict) else ""
            if not summary:
                continue
            text = summary
            if await self._add_entry("event", text, chapter_id, chapter_no, evt):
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
                if await self._add_entry("entity", text, chapter_id, chapter_no, ent):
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
                if await self._add_entry("relation", text, chapter_id, chapter_no, rel):
                    added += 1
        
        return added
    
    async def _add_entry(
        self,
        entry_type: str,
        text: str,
        chapter_id: str,
        chapter_no: int,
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
            chapter_no=chapter_no,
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
                    (id, entry_type, text, text_hash, chapter_id, chapter_no, metadata_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    eid, entry.entry_type, entry.text, text_hash,
                    entry.chapter_id, entry.chapter_no, meta_blob,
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
                "chapter_no": entry.chapter_no,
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
# 实例缓存（按作品分片）
# ═══════════════════════════════════════════════

# 以前是单个全局变量：一旦初始化就永不更换，用户切到第二部作品时，
# 拿到的仍是第一部作品的索引（读写路径都指向旧 project_path）。
_l1_entity_stores: Dict[str, L1EntityVectorStore] = {}


async def get_l1_entity_store(project_path: Path) -> Optional[L1EntityVectorStore]:
    """获取当前作品的 L1 实体向量存储实例（失败返回 None，由调用方降级）"""
    scope = resolve_work_scope(project_path)
    store = _l1_entity_stores.get(scope)
    if store is None:
        try:
            store = L1EntityVectorStore(project_path)
            await store.initialize()
        except Exception as e:
            logger.error(f"L1 实体向量存储初始化失败: {e}")
            return None
        _l1_entity_stores[scope] = store
    return store


def clear_l1_entity_store_cache(scope: Optional[str] = None) -> None:
    """清掉实例缓存（测试与作品重建用）。scope 为 None 时全清。"""
    if scope is None:
        _l1_entity_stores.clear()
    else:
        _l1_entity_stores.pop(scope, None)

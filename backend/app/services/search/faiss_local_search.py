"""
Faiss 本地向量搜索服务 — Cursor 风格 HNSW 语义索引

设计（对齐 deepseek-harness 派生索引实践）：
- 单一事实源：SQLite 表 vector_entries 是索引数据的权威，Faiss 索引文件与元数据均可由 DB 重建
- schema 守护：index_meta 表记录 app_id + schema_version，占用/版本不匹配时拒绝或整体重建，绝不加载陈旧数据
- chapter 粒度增量对账：每章在 DB 中唯一（UNIQUE(chapter_id)），内容哈希未变则跳过，变化则替换
- 原子写：faiss 索引写临时文件 + os.replace，崩溃不损坏
- 查询即数据：查询规范化（trim / 折叠空白 / 拒绝 NUL），环境失败抛 SearchError 而非伪装成空结果
"""

import asyncio
import hashlib
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False

from app.core.logging_config import get_logger
from app.core.settings import USER_DATA_DIR
from app.services.search.search_common import SearchError, SearchErrorCode, normalize_query

logger = get_logger(__name__)

# 索引 schema 守护：app_id 防止误用他人数据库，version 变化时整体重建
_FAISS_APP_ID = "ainovel_vector_index"
_FAISS_SCHEMA_VERSION = 2

# 每积累 N 个向量变更后自动落盘
_SAVE_EVERY_N_VECTORS = 10


class VectorIndexEngine:
    """Faiss 向量索引引擎"""

    def __init__(self):
        if not FAISS_AVAILABLE:
            raise SearchError(
                SearchErrorCode.INDEX_DISABLED,
                "Faiss 不可用，请安装 faiss-cpu",
            )

        # 存储路径
        data_dir = Path(USER_DATA_DIR) / "index" / "faiss"
        data_dir.mkdir(parents=True, exist_ok=True)

        self.db_path = data_dir / "vector_index.db"
        self.index_path = data_dir / "vector_index.index"

        # 嵌入服务（懒注入）
        self.embedding_service = None

        # 维度与 Faiss 索引
        self.dimension = 1536
        self.index: Optional[faiss.Index] = None

        # 元数据（以 DB 为权威，内存为读缓存）
        # vector_id -> meta_dict
        self.id_to_metadata: Dict[int, Dict[str, Any]] = {}
        # content_hash -> vector_id
        self.content_hash_to_id: Dict[str, int] = {}
        # chapter_id -> vector_id（chapter 粒度增量对账）
        self.chapter_to_vector_id: Dict[str, int] = {}
        self.next_id = 0

        # 脏标记：faiss 索引文件落后于内存（DB 已是最新）
        self._dirty = False

    # ═══════════════════════════════════════════════
    # 初始化
    # ═══════════════════════════════════════════════

    async def initialize(self):
        """初始化向量索引引擎"""
        from app.services.search.embedding_service import get_embedding_service
        self.embedding_service = await get_embedding_service()
        self.dimension = await self._resolve_dimension()

        await self._init_database()
        await self._load_or_create_index()
        await self._load_metadata()

        logger.info(f"Faiss 向量索引初始化完成: {self.index.ntotal} 个向量, 维度 {self.dimension}")

    async def _resolve_dimension(self) -> int:
        """确定向量维度：优先读服务声明维度，回退测试向量"""
        svc = self.embedding_service
        if svc is None:
            return 1536
        declared = getattr(svc, "dimension", None)
        if isinstance(declared, int) and declared > 0:
            return declared
        try:
            test_vector = await svc.get_embedding("test")
            if test_vector:
                return len(test_vector)
        except Exception:
            pass
        return 1536

    def _init_db_sync(self):
        """初始化 DB（schema 守护：app_id 校验 + 版本不匹配时整体重建）"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS index_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )

            def get_meta(key: str) -> Optional[str]:
                row = conn.execute("SELECT value FROM index_meta WHERE key = ?", (key,)).fetchone()
                return row[0] if row else None

            app_id = get_meta("app_id")
            if app_id is not None and app_id != _FAISS_APP_ID:
                raise SearchError(
                    SearchErrorCode.INDEX_CORRUPT,
                    f"向量数据库被其他应用占用 (app_id={app_id})",
                )

            version = get_meta("schema_version")
            if version is not None and version != str(_FAISS_SCHEMA_VERSION):
                logger.warning(
                    f"向量索引 schema 版本不匹配（期望 {_FAISS_SCHEMA_VERSION}，实际 {version}），整体重建"
                )
                conn.execute("DROP TABLE IF EXISTS vector_entries")
                conn.execute("DELETE FROM index_meta WHERE key = 'schema_version'")

            conn.execute(
                "INSERT OR REPLACE INTO index_meta (key, value) VALUES ('app_id', ?)",
                (_FAISS_APP_ID,),
            )
            conn.execute(
                "INSERT OR REPLACE INTO index_meta (key, value) VALUES ('schema_version', ?)",
                (str(_FAISS_SCHEMA_VERSION),),
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vector_entries (
                    vector_id INTEGER PRIMARY KEY,
                    chapter_id TEXT NOT NULL UNIQUE,
                    work_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    content TEXT,
                    content_hash TEXT,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_content_hash ON vector_entries(content_hash)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_work ON vector_entries(user_id, work_id)")
            conn.commit()

    async def _init_database(self):
        await asyncio.get_running_loop().run_in_executor(None, self._init_db_sync)

    async def _load_or_create_index(self):
        """加载或创建 Faiss 索引（维度不匹配视为陈旧数据，重建）"""
        if self.index_path.exists():
            try:
                self.index = faiss.read_index(str(self.index_path))
                logger.info(f"加载现有 Faiss 索引: {self.index.ntotal} 个向量")
                if self.index.d != self.dimension:
                    logger.warning(
                        f"索引维度不匹配 (索引 {self.index.d} vs 当前 {self.dimension})，重建"
                    )
                    self.index = None
            except Exception as e:
                logger.warning(f"加载 Faiss 索引失败，重建: {e}")
                self.index = None
        else:
            logger.info("无现有 Faiss 索引，创建新索引")

        if self.index is None:
            self._create_new_index()

    def _create_new_index(self):
        """创建 HNSW 索引（Cursor 风格）"""
        self.index = faiss.IndexHNSWFlat(self.dimension, 32)
        self.index.hnsw.efConstruction = 200
        self.index.hnsw.efSearch = 50
        logger.info(f"创建新的 HNSW Faiss 索引 (维度: {self.dimension})")

    def _sync_metadata_sync(self):
        """从 DB（权威）同步元数据到内存"""
        id_to_metadata = {}
        content_hash_to_id = {}
        chapter_to_vector_id = {}
        next_id = 0

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT vector_id, chapter_id, work_id, user_id, content, content_hash, metadata, created_at "
                "FROM vector_entries"
            )
            for row in cursor:
                vector_id = row["vector_id"]
                content_hash = row["content_hash"]
                meta = json.loads(row["metadata"]) if row["metadata"] else {}

                id_to_metadata[vector_id] = {
                    "chapter_id": row["chapter_id"],
                    "work_id": row["work_id"],
                    "user_id": row["user_id"],
                    "content": row["content"],
                    "content_hash": content_hash,
                    "created_at": row["created_at"],
                    "title": meta.get("title", ""),
                    "word_count": meta.get("word_count", 0),
                }
                content_hash_to_id[content_hash] = vector_id
                chapter_to_vector_id[row["chapter_id"]] = vector_id
                if vector_id >= next_id:
                    next_id = vector_id + 1

        return id_to_metadata, content_hash_to_id, chapter_to_vector_id, next_id

    async def _load_metadata(self):
        """加载元数据（以 DB 为权威，Faiss 索引为向量载体）"""
        try:
            (
                self.id_to_metadata,
                self.content_hash_to_id,
                self.chapter_to_vector_id,
                next_id,
            ) = await asyncio.get_running_loop().run_in_executor(None, self._sync_metadata_sync)
            if next_id > self.next_id:
                self.next_id = next_id
        except Exception as e:
            logger.error(f"加载元数据失败: {e}")
            raise

        # 索引与 DB 一致性检查（不一致时从 DB 重建，自愈）
        await self._check_index_consistency()

    async def _check_index_consistency(self):
        """检查索引与 DB 的一致性：不一致（如残留逻辑删除向量）时从 DB 重建"""
        try:
            db_count = await asyncio.get_running_loop().run_in_executor(None, self._get_stats_sync)
            index_count = self.index.ntotal if self.index else 0

            if db_count != index_count:
                logger.warning(
                    f"索引不一致，从 DB 重建: DB={db_count}, 索引={index_count}"
                )
                await self._rebuild_index_from_db()
            else:
                logger.info(f"索引一致性检查通过: {db_count} 条")
        except Exception as e:
            logger.error(f"一致性检查失败: {e}")

    # ═══════════════════════════════════════════════
    # 写路径（增量对账）
    # ═══════════════════════════════════════════════

    async def add_or_update_content(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """添加或更新章节向量（chapter 粒度增量对账）

        - 内容哈希未变 → 跳过（幂等）
        - 内容变化 → DB 行替换（UNIQUE(chapter_id)），旧向量逻辑删除
        """
        try:
            if not content.strip():
                return False

            title = metadata.get("title", "") if metadata else ""

            # 组合标题和内容用于索引（标题重复3次提高权重）
            indexable_text = f"{title} {title} {title}\n\n{content}" if title else content
            content_hash = hashlib.sha256(indexable_text.encode()).hexdigest()

            # chapter 粒度对账：未变化则跳过
            existing_vid = self.chapter_to_vector_id.get(chapter_id)
            if existing_vid is not None:
                old_meta = self.id_to_metadata.get(existing_vid)
                if old_meta and old_meta.get("content_hash") == content_hash:
                    logger.debug(f"内容未变化，跳过: {chapter_id}")
                    return True
                # 内容变化：逻辑删除旧向量（Faiss 不支持物理删除，搜索按元数据过滤）
                self.id_to_metadata.pop(existing_vid, None)
                self.content_hash_to_id.pop(old_meta.get("content_hash"), None)
                self.chapter_to_vector_id.pop(chapter_id, None)
                logger.debug(f"章节内容更新，替换旧向量: {chapter_id}")

            # 生成向量
            vector = await self._get_embedding(indexable_text)
            if vector is None:
                return False

            # 维度校验
            vector_np = np.array([vector], dtype=np.float32)
            if vector_np.shape[1] != self.index.d:
                raise SearchError(
                    SearchErrorCode.EMBEDDING_DIMENSION_MISMATCH,
                    f"向量维度不匹配: 索引 {self.index.d}, 实际 {vector_np.shape[1]}",
                )

            vector_id = self.next_id
            self.next_id += 1
            self.index.add(vector_np)

            meta_dict = {
                "chapter_id": chapter_id,
                "work_id": work_id,
                "user_id": user_id,
                "content": content,
                "content_hash": content_hash,
                "title": title,
                "word_count": metadata.get("word_count", 0) if metadata else 0,
                "created_at": datetime.now().isoformat(),
            }
            self.id_to_metadata[vector_id] = meta_dict
            self.content_hash_to_id[content_hash] = vector_id
            self.chapter_to_vector_id[chapter_id] = vector_id

            # DB 为权威：INSERT OR REPLACE（UNIQUE(chapter_id)）覆盖旧行
            await self._save_to_database(
                vector_id, chapter_id, work_id, user_id, content, content_hash, metadata
            )

            # faiss 索引文件脏标记 + 定期落盘
            self._dirty = True
            if self.index.ntotal % _SAVE_EVERY_N_VECTORS == 0:
                await self._save_index()

            logger.info(f"向量添加成功: {chapter_id}, 索引大小: {self.index.ntotal}")
            return True

        except SearchError as e:
            logger.error(f"添加内容失败 {chapter_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"添加内容失败 {chapter_id}: {e}", exc_info=True)
            return False

    async def remove_content(self, chapter_id: str) -> bool:
        """删除章节索引（DB 删除为权威，Faiss 向量逻辑删除，重建时不再恢复）"""
        try:
            removed_ids, removed_hashes = await asyncio.get_running_loop().run_in_executor(
                None, self._remove_content_sync, chapter_id
            )

            for vector_id in removed_ids:
                self.id_to_metadata.pop(vector_id, None)
            for content_hash in removed_hashes:
                self.content_hash_to_id.pop(content_hash, None)
            self.chapter_to_vector_id.pop(chapter_id, None)

            self._dirty = True
            await self._save_index()
            logger.info(f"内容已删除: {chapter_id}")
            return True
        except Exception as e:
            logger.error(f"删除内容失败 {chapter_id}: {e}")
            return False

    async def delete_content(self, chapter_id: str) -> bool:
        """删除章节索引（别名）"""
        return await self.remove_content(chapter_id)

    def _remove_content_sync(self, chapter_id):
        removed_ids = []
        removed_hashes = []
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT vector_id, content_hash FROM vector_entries WHERE chapter_id = ?",
                (chapter_id,),
            )
            for vector_id, content_hash in cursor.fetchall():
                removed_ids.append(vector_id)
                removed_hashes.append(content_hash)
            conn.execute("DELETE FROM vector_entries WHERE chapter_id = ?", (chapter_id,))
            conn.commit()
        return removed_ids, removed_hashes

    # ═══════════════════════════════════════════════
    # 读路径
    # ═══════════════════════════════════════════════

    async def search_similar(
        self,
        query: str,
        work_id: Optional[str] = None,
        user_id: Optional[int] = None,
        limit: int = 10,
        score_threshold: float = 0.7,
    ) -> List[Dict[str, Any]]:
        """搜索相似内容

        Args:
            query: 查询文本（规范化：trim / 折叠空白 / 拒绝 NUL）
            work_id: 作品过滤
            user_id: 用户过滤
            limit: 最大返回数
            score_threshold: 相似度阈值

        Returns:
            搜索结果列表

        Raises:
            SearchError: QUERY_EMPTY / QUERY_INVALID / EMBEDDING_*（环境失败，由调用方降级）
        """
        normalized = normalize_query(query)

        if not self.index or self.index.ntotal == 0:
            return []

        # 生成查询向量（环境失败抛 SearchError，不伪装成空结果）
        query_vector = await self._get_embedding(normalized)
        if query_vector is None:
            return []

        query_np = np.array([query_vector], dtype=np.float32)

        # 搜索更多结果，然后过滤
        search_limit = min(limit * 3, self.index.ntotal)
        distances, indices = self.index.search(query_np, search_limit)

        results = []
        for distance, idx in zip(distances[0], indices[0]):
            if idx == -1:
                continue

            similarity = 1.0 / (1.0 + distance)
            if similarity < score_threshold:
                continue

            metadata = self.id_to_metadata.get(int(idx))
            if not metadata:
                continue

            if work_id and metadata["work_id"] != work_id:
                continue
            if user_id and metadata["user_id"] != user_id:
                continue

            results.append({
                "chapter_id": metadata["chapter_id"],
                "work_id": metadata["work_id"],
                "user_id": metadata["user_id"],
                "content": metadata["content"],
                "similarity": similarity,
                "distance": float(distance),
                "metadata": {
                    "title": metadata.get("title", ""),
                    "word_count": metadata.get("word_count", 0),
                },
            })

            if len(results) >= limit:
                break

        results.sort(key=lambda x: x["similarity"], reverse=True)
        logger.info(f"向量搜索完成: 查询='{normalized}', 结果={len(results)}")
        return results

    async def _get_embedding(self, text: str) -> Optional[List[float]]:
        """获取文本嵌入。环境失败抛 SearchError，由调用方区分处理。"""
        if not self.embedding_service:
            raise SearchError(
                SearchErrorCode.EMBEDDING_DISABLED,
                "嵌入服务未初始化",
            )
        try:
            return await self.embedding_service.get_embedding(text)
        except SearchError:
            raise
        except Exception as e:
            logger.error(f"获取嵌入向量失败: {e}")
            raise SearchError(
                SearchErrorCode.EMBEDDING_API_FAILED,
                f"获取嵌入向量失败: {e}",
            ) from e

    # ═══════════════════════════════════════════════
    # 持久化（原子写）
    # ═══════════════════════════════════════════════

    def _save_index_sync(self, index):
        """同步保存 Faiss 索引（原子写：临时文件 + os.replace）"""
        tmp_path = f"{self.index_path}.tmp"
        faiss.write_index(index, tmp_path)
        os.replace(tmp_path, str(self.index_path))

    async def _save_index(self):
        """保存 Faiss 索引（DB 已是最新，索引文件用原子写）"""
        try:
            if self.index is None:
                return
            await asyncio.get_running_loop().run_in_executor(None, self._save_index_sync, self.index)
            self._dirty = False
            logger.debug(f"Faiss 索引已保存: {self.index.ntotal} 个向量")
        except Exception as e:
            logger.error(f"保存 Faiss 索引失败: {e}")

    # ═══════════════════════════════════════════════
    # DB 持久化
    # ═══════════════════════════════════════════════

    def _save_db_sync(
        self, vector_id, chapter_id, work_id, user_id, content, content_hash, metadata
    ):
        metadata_json = None
        if metadata:
            try:
                metadata_json = json.dumps(metadata)
            except (TypeError, ValueError) as e:
                logger.error(f"metadata 序列化失败: {e}")
                metadata_json = None

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO vector_entries
                (vector_id, chapter_id, work_id, user_id, content, content_hash, metadata, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vector_id, chapter_id, work_id, user_id, content, content_hash,
                    metadata_json, datetime.now().isoformat(),
                ),
            )
            conn.commit()

    async def _save_to_database(
        self, vector_id, chapter_id, work_id, user_id, content, content_hash, metadata
    ):
        await asyncio.get_running_loop().run_in_executor(
            None, self._save_db_sync, vector_id, chapter_id, work_id, user_id,
            content, content_hash, metadata,
        )

    # ═══════════════════════════════════════════════
    # 重建（幂等，DB 为唯一事实源）
    # ═══════════════════════════════════════════════

    def _fetch_rebuild_data_sync(self, work_id=None, user_id=None):
        rows = []
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            query = "SELECT * FROM vector_entries"
            params = []
            if work_id or user_id:
                conditions = []
                if work_id:
                    conditions.append("work_id = ?")
                    params.append(work_id)
                if user_id:
                    conditions.append("user_id = ?")
                    params.append(user_id)
                query += " WHERE " + " AND ".join(conditions)
            for row in conn.execute(query, params):
                rows.append(dict(row))
        return rows

    async def rebuild_index(self, work_id: Optional[str] = None, user_id: Optional[int] = None):
        """从 DB 重建索引（幂等；embedding 服务不可用时抛 SearchError）"""
        try:
            logger.info("开始重建 Faiss 索引...")
            rows = await asyncio.get_running_loop().run_in_executor(
                None, self._fetch_rebuild_data_sync, work_id, user_id
            )

            new_index = faiss.IndexHNSWFlat(self.dimension, 32)
            new_index.hnsw.efConstruction = 200
            new_index.hnsw.efSearch = 50

            new_id_to_metadata = {}
            new_content_hash_to_id = {}
            new_chapter_to_vector_id = {}
            next_id = 0

            # 批量生成向量（一次 API 调用，避免逐条请求）
            texts = []
            valid_rows = []
            for row in rows:
                content = row["content"]
                if not content or not content.strip():
                    continue
                meta = json.loads(row["metadata"]) if row["metadata"] else {}
                title = meta.get("title", "")
                indexable_text = (
                    f"{title} {title} {title}\n\n{content}" if title else content
                )
                texts.append(indexable_text)
                valid_rows.append((row, indexable_text))

            if texts:
                vectors = await self._embed_batch(texts)
            else:
                vectors = []

            # 按行对齐向量（防批量接口返回数量不一致导致的错位丢数据）
            vector_list = []
            for row_idx, (row, _) in enumerate(valid_rows):
                vector = vectors[row_idx] if row_idx < len(vectors) else None
                if vector is None:
                    continue
                vector_id = next_id
                next_id += 1
                meta = json.loads(row["metadata"]) if row["metadata"] else {}

                new_id_to_metadata[vector_id] = {
                    "chapter_id": row["chapter_id"],
                    "work_id": row["work_id"],
                    "user_id": row["user_id"],
                    "content": row["content"],
                    "content_hash": row["content_hash"],
                    "title": meta.get("title", ""),
                    "word_count": meta.get("word_count", 0),
                    "created_at": row["created_at"],
                }
                new_content_hash_to_id[row["content_hash"]] = vector_id
                new_chapter_to_vector_id[row["chapter_id"]] = vector_id
                vector_list.append(vector)

            if vector_list:
                vectors_np = np.array(vector_list, dtype=np.float32)
                new_index.add(vectors_np)
                logger.info(f"重建索引: 添加 {len(vector_list)} 个向量")

            # 有数据但全部生成向量失败：拒绝静默清空，保留旧索引
            if valid_rows and not vector_list:
                raise SearchError(
                    SearchErrorCode.INDEX_REBUILD_FAILED,
                    f"重建索引失败: {len(valid_rows)} 条数据全部生成向量失败（嵌入服务不可用）",
                )

            self.index = new_index
            self.id_to_metadata = new_id_to_metadata
            self.content_hash_to_id = new_content_hash_to_id
            self.chapter_to_vector_id = new_chapter_to_vector_id
            self.next_id = next_id

            await self._save_index()
            logger.info(f"索引重建完成: {self.index.ntotal} 个向量")
        except Exception as e:
            logger.error(f"重建索引失败: {e}")
            raise SearchError(SearchErrorCode.INDEX_REBUILD_FAILED, f"重建索引失败: {e}") from e

    async def _rebuild_index_from_db(self):
        """内部自愈：从 DB 重建（与公开 rebuild_index 等价，无过滤）"""
        try:
            await self.rebuild_index()
        except Exception as e:
            logger.error(f"从 DB 重建索引失败: {e}")

    async def _embed_batch(self, texts: List[str]) -> List[Optional[List[float]]]:
        """批量生成向量，优先 batch API，单条失败不影响其余"""
        svc = self.embedding_service
        if svc is None:
            raise SearchError(SearchErrorCode.EMBEDDING_DISABLED, "嵌入服务未初始化")
        try:
            if hasattr(svc, "get_embeddings_batch"):
                result = await svc.get_embeddings_batch(texts)
                if result:
                    return list(result)
        except SearchError:
            # 批量接口环境失败时，退回逐条（保留单条失败容忍）
            pass
        except Exception as e:
            logger.warning(f"批量嵌入失败，退回逐条: {e}")

        vectors = []
        for text in texts:
            try:
                vectors.append(await svc.get_embedding(text))
            except Exception:
                vectors.append(None)
        return vectors

    # ═══════════════════════════════════════════════
    # 统计 / 查询
    # ═══════════════════════════════════════════════

    def _get_stats_sync(self):
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT COUNT(*) as total FROM vector_entries").fetchone()
            return row[0]

    async def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        try:
            db_count = await asyncio.get_running_loop().run_in_executor(None, self._get_stats_sync)
            return {
                "faiss_index_size": self.index.ntotal if self.index else 0,
                "database_entries": db_count,
                "metadata_entries": len(self.id_to_metadata),
                "dimension": self.dimension,
                "index_type": type(self.index).__name__ if self.index else None,
                "schema_version": _FAISS_SCHEMA_VERSION,
            }
        except Exception as e:
            logger.error(f"获取统计信息失败: {e}")
            return {}

    def _get_content_ids_sync(self):
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT DISTINCT chapter_id FROM vector_entries").fetchall()
            return [row[0] for row in rows]

    async def get_all_content_ids(self) -> List[str]:
        """获取所有已索引章节 ID（索引清理服务用）"""
        try:
            return await asyncio.get_running_loop().run_in_executor(None, self._get_content_ids_sync)
        except Exception as e:
            logger.error(f"获取章节 ID 列表失败: {e}")
            return []

    async def close(self):
        """关闭服务（落盘脏索引）"""
        try:
            if self._dirty:
                await self._save_index()
            logger.info("Faiss 向量索引服务已关闭")
        except Exception as e:
            logger.error(f"关闭服务失败: {e}")


# ═══════════════════════════════════════════════
# 全局单例
# ═══════════════════════════════════════════════

_vector_index: Optional[VectorIndexEngine] = None


async def get_vector_index() -> Optional[VectorIndexEngine]:
    """获取 Faiss 搜索服务单例"""
    global _vector_index

    if not FAISS_AVAILABLE:
        logger.warning("Faiss 不可用，请安装: pip install faiss-cpu")
        return None

    if _vector_index is None:
        try:
            _vector_index = VectorIndexEngine()
            await _vector_index.initialize()
        except Exception as e:
            logger.error(f"Faiss 搜索服务初始化失败: {e}")
            _vector_index = None

    return _vector_index

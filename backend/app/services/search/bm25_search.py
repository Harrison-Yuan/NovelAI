"""
BM25 关键词搜索服务
实现 Cursor 风格的关键词搜索

设计（对齐 deepseek-harness 派生索引实践）：
- 索引版本守护：pickle 携带 app_id + version，格式不匹配时丢弃重建，绝不加载陈旧数据
- 惰性重建：写路径只更新文档列表并置脏标记，读/保存前才重建 BM25，批量导入不再 O(n) 每次重建
- 原子写：临时文件 + os.replace，避免崩溃损坏索引
- 查询即数据：查询输入规范化（trim / 折叠空白 / 拒绝 NUL），空查询抛 SearchError
"""

import os
import pickle
from pathlib import Path
from typing import List, Dict, Any, Optional
from rank_bm25 import BM25Okapi
from dataclasses import dataclass

import jieba

from app.core.logging_config import get_logger
from app.services.search.search_common import SearchError, SearchErrorCode, normalize_query

logger = get_logger(__name__)

# 索引格式守护：app_id 防止误加载他人索引，version 变化时整体丢弃重建
_BM25_APP_ID = "ainovel_bm25"
_BM25_INDEX_VERSION = 2

# 每积累 N 个文档变更后自动落盘（临时文件 + 原子替换）
_SAVE_EVERY_N_DOCS = 20


@dataclass
class BM25Document:
    """BM25 文档"""
    doc_id: str
    chapter_id: str
    work_id: str
    user_id: int
    title: str
    content: str
    tokens: List[str]
    metadata: Dict[str, Any]


class BM25SearchService:
    """BM25 关键词搜索服务"""

    def __init__(self, data_dir: str = "./data/bm25"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # BM25 索引
        self.bm25: Optional[BM25Okapi] = None
        self.documents: List[BM25Document] = []
        self.doc_id_to_index: Dict[str, int] = {}

        # 脏标记：写路径仅改文档列表，重建推迟到读/保存前
        self._dirty = False
        # 自上次落盘后的文档变更数
        self._pending_changes = 0

        # 索引文件
        self.index_path = self.data_dir / "bm25.pkl"

        # 初始化 jieba
        jieba.setLogLevel(jieba.logging.INFO)

    # ─────────────────────────────────────────────
    # 生命周期
    # ─────────────────────────────────────────────

    async def initialize(self):
        """初始化 BM25 搜索服务（加载现有索引或新建）"""
        try:
            await self._load_index()
            logger.info(f"BM25 搜索初始化完成，文档数: {len(self.documents)}")
        except Exception as e:
            logger.error(f"BM25 搜索初始化失败: {e}")
            raise

    async def _load_index(self):
        """加载索引。app_id/version 不匹配视为陈旧数据，整体丢弃等待重新喂入。"""
        self.bm25 = None
        self.documents = []
        self.doc_id_to_index = {}

        if not self.index_path.exists():
            logger.info("创建新的 BM25 索引")
            return

        try:
            with open(self.index_path, 'rb') as f:
                data = pickle.load(f)

            if not isinstance(data, dict) or data.get("app_id") != _BM25_APP_ID:
                logger.warning("BM25 索引 app_id 不匹配或格式陈旧，丢弃重建")
                return
            if data.get("version") != _BM25_INDEX_VERSION:
                logger.warning(f"BM25 索引版本不匹配（期望 {_BM25_INDEX_VERSION}），丢弃重建")
                return

            self.documents = data.get("documents", [])
            self.bm25 = data.get("bm25")
            self.doc_id_to_index = {
                doc.doc_id: i for i, doc in enumerate(self.documents)
            }
            self._dirty = self.bm25 is None
            logger.info(f"加载现有 BM25 索引: {len(self.documents)} 个文档")
        except Exception as e:
            logger.warning(f"加载 BM25 索引失败，丢弃重建: {e}")
            self.bm25 = None
            self.documents = []
            self.doc_id_to_index = {}

    async def _save_index(self):
        """保存索引（原子写：临时文件 + os.replace）。保存前确保 BM25 已构建。"""
        try:
            self._ensure_index_built()
            payload = {
                "app_id": _BM25_APP_ID,
                "version": _BM25_INDEX_VERSION,
                "documents": self.documents,
                "bm25": self.bm25,
            }
            tmp_path = self.index_path.with_suffix(self.index_path.suffix + ".tmp")
            with open(tmp_path, 'wb') as f:
                pickle.dump(payload, f)
            os.replace(tmp_path, self.index_path)
            self._pending_changes = 0
            logger.debug(f"BM25 索引已保存: {len(self.documents)} 个文档")
        except Exception as e:
            logger.error(f"保存 BM25 索引失败: {e}")

    def _ensure_index_built(self):
        """惰性重建：仅当文档列表变更或索引缺失时重建 BM25"""
        if self._dirty or self.bm25 is None:
            corpus = [doc.tokens for doc in self.documents]
            self.bm25 = BM25Okapi(corpus) if corpus else None
            self._dirty = False

    # ─────────────────────────────────────────────
    # 分词
    # ─────────────────────────────────────────────

    def _tokenize(self, text: str) -> List[str]:
        """分词"""
        tokens = jieba.lcut(text.lower())
        # 过滤停用词和标点
        return [t for t in tokens if len(t) > 1 and t.strip()]

    # ─────────────────────────────────────────────
    # 写路径
    # ─────────────────────────────────────────────

    async def add_or_update_document(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """添加或更新文档（仅更新内存列表并置脏标记，重建推迟到读/保存前）"""
        try:
            if not content.strip():
                return False

            # 生成文档 ID
            doc_id = f"{work_id}_{chapter_id}"

            # 组合文本（标题权重更高：重复3次）
            combined_text = f"{title} {title} {title}\n{content}" if title else content

            # 分词
            tokens = self._tokenize(combined_text)

            if not tokens:
                logger.warning(f"文档分词为空: {chapter_id}")
                return False

            doc = BM25Document(
                doc_id=doc_id,
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                title=title,
                content=content,
                tokens=tokens,
                metadata=metadata or {}
            )

            # 检查是否已存在
            if doc_id in self.doc_id_to_index:
                idx = self.doc_id_to_index[doc_id]
                self.documents[idx] = doc
                logger.debug(f"更新 BM25 文档: {chapter_id}")
            else:
                self.documents.append(doc)
                self.doc_id_to_index[doc_id] = len(self.documents) - 1
                logger.debug(f"添加 BM25 文档: {chapter_id}")

            self._dirty = True
            self._pending_changes += 1

            # 定期落盘（批量写入期间不阻塞重建）
            if self._pending_changes >= _SAVE_EVERY_N_DOCS:
                await self._save_index()

            return True

        except Exception as e:
            logger.error(f"添加 BM25 文档失败 {chapter_id}: {e}")
            return False

    async def delete_document(self, chapter_id: str, work_id: str) -> bool:
        """删除文档"""
        try:
            doc_id = f"{work_id}_{chapter_id}"

            if doc_id not in self.doc_id_to_index:
                return True

            idx = self.doc_id_to_index[doc_id]
            del self.documents[idx]

            # 重建索引映射
            self.doc_id_to_index = {
                doc.doc_id: i for i, doc in enumerate(self.documents)
            }

            self._dirty = True
            self._pending_changes += 1
            await self._save_index()

            logger.info(f"删除 BM25 文档: {chapter_id}")
            return True

        except Exception as e:
            logger.error(f"删除 BM25 文档失败 {chapter_id}: {e}")
            return False

    # ─────────────────────────────────────────────
    # 读路径
    # ─────────────────────────────────────────────

    async def search(
        self,
        query: str,
        work_id: Optional[str] = None,
        user_id: Optional[int] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """BM25 关键词搜索

        Args:
            query: 查询文本（规范化：trim / 折叠空白 / 拒绝 NUL）
            work_id: 作品过滤
            user_id: 用户过滤
            limit: 最大返回数

        Returns:
            搜索结果列表

        Raises:
            SearchError: QUERY_EMPTY / QUERY_INVALID
        """
        try:
            normalized = normalize_query(query)
        except SearchError:
            raise

        self._ensure_index_built()

        if not self.bm25 or not self.documents:
            return []

        # 分词查询
        query_tokens = self._tokenize(normalized)

        if not query_tokens:
            return []

        # BM25 搜索
        scores = self.bm25.get_scores(query_tokens)

        # 获取 top-k 结果
        results = []
        for idx, score in enumerate(scores):
            if score <= 0:
                continue

            doc = self.documents[idx]

            # 应用过滤条件
            if work_id and doc.work_id != work_id:
                continue
            if user_id and doc.user_id != user_id:
                continue

            results.append({
                'chapter_id': doc.chapter_id,
                'work_id': doc.work_id,
                'user_id': doc.user_id,
                'title': doc.title,
                'content': doc.content,
                'score': float(score),
                'metadata': doc.metadata,
                'source': 'bm25'
            })

        # 按分数排序
        results.sort(key=lambda x: x['score'], reverse=True)

        # 限制结果数量
        results = results[:limit]

        logger.info(f"BM25 搜索完成: 查询='{normalized}', 结果={len(results)}")
        return results

    # ─────────────────────────────────────────────
    # 重建
    # ─────────────────────────────────────────────

    async def rebuild_index(self):
        """重建索引（幂等，从内存文档列表重建并落盘）"""
        try:
            self._dirty = True
            self._ensure_index_built()
            await self._save_index()
            logger.info(f"BM25 索引重建完成: {len(self.documents)} 个文档")
        except Exception as e:
            logger.error(f"重建 BM25 索引失败: {e}")
            raise SearchError(SearchErrorCode.INDEX_REBUILD_FAILED, f"重建 BM25 索引失败: {e}") from e

    async def flush(self):
        """显式落盘（应用关闭时调用）"""
        if self._dirty or self._pending_changes > 0:
            await self._save_index()


# 全局单例
_bm25_search_service: Optional[BM25SearchService] = None


async def get_bm25_search_service() -> BM25SearchService:
    """获取 BM25 搜索服务单例"""
    global _bm25_search_service
    if _bm25_search_service is None:
        _bm25_search_service = BM25SearchService()
        await _bm25_search_service.initialize()
    return _bm25_search_service

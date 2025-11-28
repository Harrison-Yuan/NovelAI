"""
BM25 关键词搜索服务
实现 Cursor 风格的关键词搜索
"""

import jieba
import pickle
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from rank_bm25 import BM25Okapi
from dataclasses import dataclass
from datetime import datetime

from app.core.logging_config import get_logger

logger = get_logger(__name__)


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
        
        # 索引文件
        self.index_path = self.data_dir / "bm25.pkl"
        self.docs_path = self.data_dir / "documents.pkl"
        
        # 初始化 jieba
        jieba.setLogLevel(jieba.logging.INFO)
    
    async def initialize(self):
        """初始化 BM25 搜索服务"""
        try:
            # 加载现有索引
            await self._load_index()
            
            logger.info(f"✅ BM25 搜索初始化完成，文档数: {len(self.documents)}")
            
        except Exception as e:
            logger.error(f"❌ BM25 搜索初始化失败: {e}")
            raise
    
    async def _load_index(self):
        """加载索引"""
        try:
            if self.index_path.exists() and self.docs_path.exists():
                # 加载 BM25 索引
                with open(self.index_path, 'rb') as f:
                    self.bm25 = pickle.load(f)
                
                # 加载文档
                with open(self.docs_path, 'rb') as f:
                    self.documents = pickle.load(f)
                
                # 重建索引映射
                self.doc_id_to_index = {
                    doc.doc_id: i for i, doc in enumerate(self.documents)
                }
                
                logger.info(f"加载现有 BM25 索引: {len(self.documents)} 个文档")
            else:
                # 创建新索引
                self.bm25 = None
                self.documents = []
                self.doc_id_to_index = {}
                logger.info("创建新的 BM25 索引")
                
        except Exception as e:
            logger.error(f"加载 BM25 索引失败: {e}")
            self.bm25 = None
            self.documents = []
            self.doc_id_to_index = {}
    
    async def _save_index(self):
        """保存索引"""
        try:
            # 保存 BM25 索引
            with open(self.index_path, 'wb') as f:
                pickle.dump(self.bm25, f)
            
            # 保存文档
            with open(self.docs_path, 'wb') as f:
                pickle.dump(self.documents, f)
            
            logger.debug(f"BM25 索引已保存: {len(self.documents)} 个文档")
            
        except Exception as e:
            logger.error(f"保存 BM25 索引失败: {e}")
    
    def _tokenize(self, text: str) -> List[str]:
        """分词"""
        # 使用 jieba 分词
        tokens = jieba.lcut(text.lower())
        # 过滤停用词和标点
        tokens = [t for t in tokens if len(t) > 1 and t.strip()]
        return tokens
    
    async def add_or_update_document(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """添加或更新文档"""
        try:
            if not content.strip():
                return False
            
            # 生成文档 ID
            doc_id = f"{work_id}_{chapter_id}"
            
            # 组合文本（标题权重更高）
            # Cursor 策略：标题重复3次
            combined_text = f"{title} {title} {title}\n{content}" if title else content
            
            # 分词
            tokens = self._tokenize(combined_text)
            
            if not tokens:
                logger.warning(f"文档分词为空: {chapter_id}")
                return False
            
            # 创建文档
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
                # 更新现有文档
                idx = self.doc_id_to_index[doc_id]
                self.documents[idx] = doc
                logger.debug(f"更新 BM25 文档: {chapter_id}")
            else:
                # 添加新文档
                self.documents.append(doc)
                self.doc_id_to_index[doc_id] = len(self.documents) - 1
                logger.debug(f"添加 BM25 文档: {chapter_id}")
            
            # 重建 BM25 索引
            corpus = [doc.tokens for doc in self.documents]
            self.bm25 = BM25Okapi(corpus)
            
            # 定期保存
            if len(self.documents) % 10 == 0:
                await self._save_index()
            
            return True
            
        except Exception as e:
            logger.error(f"添加 BM25 文档失败 {chapter_id}: {e}")
            return False
    
    async def search(
        self,
        query: str,
        work_id: Optional[str] = None,
        user_id: Optional[int] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """BM25 关键词搜索"""
        try:
            if not self.bm25 or not self.documents:
                return []
            
            # 分词查询
            query_tokens = self._tokenize(query)
            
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
            
            logger.info(f"BM25 搜索完成: 查询='{query}', 结果={len(results)}")
            return results
            
        except Exception as e:
            logger.error(f"BM25 搜索失败: {e}")
            return []
    
    async def delete_document(self, chapter_id: str, work_id: str) -> bool:
        """删除文档"""
        try:
            doc_id = f"{work_id}_{chapter_id}"
            
            if doc_id not in self.doc_id_to_index:
                return True
            
            # 删除文档
            idx = self.doc_id_to_index[doc_id]
            del self.documents[idx]
            
            # 重建索引映射
            self.doc_id_to_index = {
                doc.doc_id: i for i, doc in enumerate(self.documents)
            }
            
            # 重建 BM25 索引
            if self.documents:
                corpus = [doc.tokens for doc in self.documents]
                self.bm25 = BM25Okapi(corpus)
            else:
                self.bm25 = None
            
            # 保存索引
            await self._save_index()
            
            logger.info(f"删除 BM25 文档: {chapter_id}")
            return True
            
        except Exception as e:
            logger.error(f"删除 BM25 文档失败 {chapter_id}: {e}")
            return False
    
    async def rebuild_index(self):
        """重建索引"""
        try:
            if not self.documents:
                logger.info("没有文档需要重建")
                return
            
            # 重建 BM25 索引
            corpus = [doc.tokens for doc in self.documents]
            self.bm25 = BM25Okapi(corpus)
            
            # 保存索引
            await self._save_index()
            
            logger.info(f"✅ BM25 索引重建完成: {len(self.documents)} 个文档")
            
        except Exception as e:
            logger.error(f"重建 BM25 索引失败: {e}")


# 全局单例
_bm25_search_service: Optional[BM25SearchService] = None


async def get_bm25_search_service() -> BM25SearchService:
    """获取 BM25 搜索服务单例"""
    global _bm25_search_service
    if _bm25_search_service is None:
        _bm25_search_service = BM25SearchService()
        await _bm25_search_service.initialize()
    return _bm25_search_service

"""章节索引器"""

import hashlib
from typing import Optional, Dict, Any
from datetime import datetime
from app.core.logging_config import get_logger
from .elasticsearch_service import ElasticsearchService
from .qdrant_service import QdrantService
from .deepseek_service import DeepSeekService
from .openai_embedding_service import get_openai_embedding_service

logger = get_logger(__name__)


class ChapterIndexer:
    """章节索引器 - 增量索引 + 智能缓存"""
    
    def __init__(self):
        self.es = ElasticsearchService()
        self.qdrant = QdrantService()
        self.deepseek = DeepSeekService()  # 用于生成摘要
        self.embedding_service = get_openai_embedding_service()  # 用于生成向量
        self.cache: Dict[str, Dict[str, Any]] = {}  # 内存缓存
        
    async def initialize(self):
        """初始化服务"""
        await self.es.initialize()
        await self.qdrant.initialize()
        logger.info("章节索引器初始化完成")
    
    def get_content_hash(self, content: str) -> str:
        """计算内容 hash"""
        return hashlib.md5(content.encode()).hexdigest()
    
    async def should_reindex(self, chapter_id: str, content: str) -> bool:
        """判断是否需要重新索引"""
        content_hash = self.get_content_hash(content)
        cached = self.cache.get(chapter_id)
        
        if cached and cached["hash"] == content_hash:
            logger.info(f"章节 {chapter_id} 内容未变化，跳过索引")
            return False
        
        return True
    
    async def index_chapter(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        word_count: int = 0,
        force: bool = False
    ) -> Dict[str, Any]:
        """索引章节（增量）"""
        try:
            # 1. 检查是否需要重新索引
            if not force and not await self.should_reindex(chapter_id, content):
                return {
                    "status": "skipped",
                    "reason": "no_change",
                    "chapter_id": chapter_id
                }
            
            # 2. 生成摘要（带错误处理）
            summary = ""
            try:
                logger.info(f"生成章节摘要: {chapter_id}")
                summary = await self.deepseek.generate_summary(content)
            except Exception as e:
                logger.warning(f"生成摘要失败: {e}，使用内容前200字作为摘要")
                summary = content[:200] if content else "无内容"
            
            # 3. 生成向量（使用 OpenAI Embedding）
            embedding = None
            try:
                logger.info(f"生成章节向量: {chapter_id}")
                # 使用标题 + 摘要生成向量（更准确）
                embedding_text = f"{title}\n{summary}"
                embedding = await self.embedding_service.get_embedding(embedding_text)
                
                # 如果返回 None（服务不可用），记录并跳过
                if embedding is None:
                    logger.info(f"Embedding 服务不可用，跳过向量索引: {chapter_id}")
            except Exception as e:
                logger.warning(f"生成向量失败: {e}，跳过向量索引")
            
            # 4. Elasticsearch 全文索引（带错误处理和重试）
            es_success = False
            try:
                logger.info(f"Elasticsearch 索引: {chapter_id}")
                es_success = await self.es.index_chapter(
                    chapter_id=chapter_id,
                    work_id=work_id,
                    user_id=user_id,
                    title=title,
                    content=content,
                    summary=summary,
                    word_count=word_count
                )
            except Exception as e:
                logger.error(f"Elasticsearch 索引失败: {e}")
                # 不抛出异常，继续执行其他索引
            
            # 5. Qdrant 向量索引（带错误处理）
            qdrant_success = False
            if embedding:
                try:
                    logger.info(f"Qdrant 索引: {chapter_id}")
                    qdrant_success = await self.qdrant.index_chapter(
                        chapter_id=chapter_id,
                        work_id=work_id,
                        user_id=user_id,
                        title=title,
                        embedding=embedding,
                        summary=summary,
                        word_count=word_count
                    )
                except Exception as e:
                    logger.error(f"Qdrant 索引失败: {e}")
                    # 不抛出异常
            else:
                logger.warning(f"跳过 Qdrant 索引（无向量）: {chapter_id}")
            
            # 6. 更新缓存
            content_hash = self.get_content_hash(content)
            self.cache[chapter_id] = {
                "hash": content_hash,
                "indexed_at": datetime.now(),
                "summary": summary
            }
            
            return {
                "status": "indexed",
                "chapter_id": chapter_id,
                "summary": summary,
                "es_success": es_success,
                "qdrant_success": qdrant_success
            }
            
        except Exception as e:
            logger.error(f"索引章节失败 {chapter_id}: {e}")
            return {
                "status": "error",
                "chapter_id": chapter_id,
                "error": str(e)
            }
    
    async def delete_chapter(self, chapter_id: str) -> bool:
        """删除章节索引"""
        try:
            # 删除 ES 索引
            await self.es.delete_chapter(chapter_id)
            
            # 删除 Qdrant 向量
            await self.qdrant.delete_chapter(chapter_id)
            
            # 清除缓存
            if chapter_id in self.cache:
                del self.cache[chapter_id]
            
            logger.info(f"删除章节索引: {chapter_id}")
            return True
            
        except Exception as e:
            logger.error(f"删除章节索引失败 {chapter_id}: {e}")
            return False
    
    async def close(self):
        """关闭连接"""
        await self.es.close()


# 全局索引器实例
_indexer: Optional[ChapterIndexer] = None


async def get_chapter_indexer() -> ChapterIndexer:
    """获取章节索引器单例"""
    global _indexer
    if _indexer is None:
        _indexer = ChapterIndexer()
        await _indexer.initialize()
    return _indexer

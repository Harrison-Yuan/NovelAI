"""Elasticsearch 服务"""

from typing import List, Dict, Any, Optional
from elasticsearch import Elasticsearch, AsyncElasticsearch
from elasticsearch.helpers import async_bulk
from app.core.settings import ELASTICSEARCH_URL, ELASTICSEARCH_INDEX_PREFIX
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ElasticsearchService:
    """Elasticsearch 服务类"""
    
    def __init__(self):
        self.client = AsyncElasticsearch(
            [ELASTICSEARCH_URL],
            request_timeout=60,  # 增加到 60 秒
            max_retries=2,  # 减少重试次数，避免长时间等待
            retry_on_timeout=True,
            # 添加连接池配置
            maxsize=25,
            # 添加 keep-alive
            http_compress=True
        )
        self.index_prefix = ELASTICSEARCH_INDEX_PREFIX
        self.chapters_index = f"{self.index_prefix}_chapters"
        
    async def initialize(self):
        """初始化索引"""
        try:
            # 检查索引是否存在
            exists = await self.client.indices.exists(index=self.chapters_index)
            
            if not exists:
                # 创建章节索引
                await self.client.indices.create(
                    index=self.chapters_index,
                    body={
                        "settings": {
                            "number_of_shards": 1,
                            "number_of_replicas": 0,
                            "analysis": {
                                "analyzer": {
                                    "chinese_analyzer": {
                                        "type": "standard"
                                    }
                                }
                            }
                        },
                        "mappings": {
                            "properties": {
                                "chapter_id": {"type": "keyword"},
                                "work_id": {"type": "keyword"},
                                "user_id": {"type": "keyword"},
                                "title": {
                                    "type": "text",
                                    "analyzer": "chinese_analyzer",
                                    "fields": {
                                        "keyword": {"type": "keyword"}
                                    }
                                },
                                "content": {
                                    "type": "text",
                                    "analyzer": "chinese_analyzer"
                                },
                                "summary": {
                                    "type": "text",
                                    "analyzer": "chinese_analyzer"
                                },
                                "word_count": {"type": "integer"},
                                "created_at": {"type": "date"},
                                "updated_at": {"type": "date"}
                            }
                        }
                    }
                )
                logger.info(f"创建索引: {self.chapters_index}")
            
        except Exception as e:
            logger.error(f"初始化 Elasticsearch 失败: {e}")
            raise
    
    async def index_chapter(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        summary: Optional[str] = None,
        word_count: int = 0
    ) -> bool:
        """索引单个章节"""
        try:
            doc = {
                "chapter_id": chapter_id,
                "work_id": work_id,
                "user_id": str(user_id),
                "title": title,
                "content": content,
                "summary": summary or "",
                "word_count": word_count,
                "updated_at": "now"
            }
            
            await self.client.index(
                index=self.chapters_index,
                id=chapter_id,
                body=doc
            )
            
            logger.info(f"索引章节: {chapter_id}")
            return True
            
        except Exception as e:
            logger.error(f"索引章节失败 {chapter_id}: {e}")
            return False
    
    async def search_chapters(
        self,
        query: str,
        work_id: Optional[str] = None,
        user_id: Optional[int] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """搜索章节"""
        try:
            # 构建查询
            must_clauses = [
                {
                    "multi_match": {
                        "query": query,
                        "fields": ["title^2", "content", "summary"],
                        "type": "best_fields"
                    }
                }
            ]
            
            # 添加过滤条件
            if work_id:
                must_clauses.append({"term": {"work_id": work_id}})
            if user_id:
                must_clauses.append({"term": {"user_id": str(user_id)}})
            
            search_body = {
                "query": {
                    "bool": {
                        "must": must_clauses
                    }
                },
                "size": limit,
                "highlight": {
                    "fields": {
                        "content": {
                            "fragment_size": 150,
                            "number_of_fragments": 3
                        }
                    }
                }
            }
            
            response = await self.client.search(
                index=self.chapters_index,
                body=search_body
            )
            
            results = []
            for hit in response["hits"]["hits"]:
                result = {
                    "chapter_id": hit["_source"]["chapter_id"],
                    "title": hit["_source"]["title"],
                    "summary": hit["_source"].get("summary", ""),
                    "word_count": hit["_source"]["word_count"],
                    "score": hit["_score"],
                    "highlights": hit.get("highlight", {}).get("content", [])
                }
                results.append(result)
            
            return results
            
        except Exception as e:
            logger.error(f"搜索章节失败: {e}")
            return []
    
    async def delete_chapter(self, chapter_id: str) -> bool:
        """删除章节索引"""
        try:
            await self.client.delete(
                index=self.chapters_index,
                id=chapter_id
            )
            logger.info(f"删除章节索引: {chapter_id}")
            return True
        except Exception as e:
            logger.error(f"删除章节索引失败 {chapter_id}: {e}")
            return False
    
    async def close(self):
        """关闭连接"""
        await self.client.close()

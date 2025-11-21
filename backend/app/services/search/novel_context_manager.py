"""小说上下文管理器 - 类似 Cursor 的代码索引"""

from typing import List, Dict, Any, Optional
from app.core.logging_config import get_logger
from .elasticsearch_service import ElasticsearchService
from .qdrant_service import QdrantService
from .deepseek_service import DeepSeekService
from .openai_embedding_service import get_openai_embedding_service

logger = get_logger(__name__)


class NovelContextManager:
    """小说上下文管理器 - 智能检索相关章节"""
    
    def __init__(self):
        self.es = ElasticsearchService()
        self.qdrant = QdrantService()
        self.deepseek = DeepSeekService()
        self.embedding_service = get_openai_embedding_service()
        
    async def initialize(self):
        """初始化服务"""
        await self.es.initialize()
        await self.qdrant.initialize()
        logger.info("上下文管理器初始化完成")
    
    async def get_relevant_context(
        self,
        query: str,
        work_id: str,
        user_id: int,
        max_chapters: int = 5,
        include_content: bool = False
    ) -> str:
        """获取相关上下文（类似 Cursor 的上下文窗口管理）"""
        try:
            # 1. 生成查询向量（可选）
            query_vector = None
            try:
                query_vector = await self.embedding_service.get_embedding(query)
                if query_vector is None:
                    logger.info("Embedding 服务不可用，跳过语义搜索")
            except Exception as e:
                logger.warning(f"生成查询向量失败: {e}，跳过语义搜索")
            
            # 2. 并行搜索
            semantic_results = []
            keyword_results = []
            
            # 2.1 语义搜索（Qdrant）- 仅在有向量时执行
            if query_vector:
                try:
                    semantic_results = await self.qdrant.search_similar_chapters(
                        query_vector=query_vector,
                        work_id=work_id,
                        user_id=user_id,
                        limit=max_chapters
                    )
                except Exception as e:
                    logger.warning(f"语义搜索失败: {e}")
                    semantic_results = []
            
            # 2.2 关键词搜索（Elasticsearch）
            try:
                keyword_results = await self.es.search_chapters(
                    query=query,
                    work_id=work_id,
                    user_id=user_id,
                    limit=max_chapters
                )
            except Exception as e:
                logger.warning(f"关键词搜索失败: {e}")
                keyword_results = []
            
            # 3. 合并结果（去重）
            merged_results = self._merge_results(semantic_results, keyword_results)
            
            # 4. 构建上下文
            context = await self._build_context(
                merged_results[:max_chapters],
                include_content=include_content
            )
            
            return context
            
        except Exception as e:
            logger.error(f"获取相关上下文失败: {e}")
            return ""
    
    def _merge_results(
        self,
        semantic_results: List[Dict[str, Any]],
        keyword_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """合并搜索结果（去重 + 排序）"""
        # 使用字典去重
        merged = {}
        
        # 添加语义搜索结果（权重 0.6）
        for result in semantic_results:
            chapter_id = result["chapter_id"]
            merged[chapter_id] = {
                **result,
                "combined_score": result["score"] * 0.6
            }
        
        # 添加关键词搜索结果（权重 0.4）
        for result in keyword_results:
            chapter_id = result["chapter_id"]
            if chapter_id in merged:
                # 已存在，合并分数
                merged[chapter_id]["combined_score"] += result["score"] * 0.4
            else:
                # 新结果
                merged[chapter_id] = {
                    **result,
                    "combined_score": result["score"] * 0.4
                }
        
        # 按合并分数排序
        sorted_results = sorted(
            merged.values(),
            key=lambda x: x["combined_score"],
            reverse=True
        )
        
        return sorted_results
    
    async def _build_context(
        self,
        results: List[Dict[str, Any]],
        include_content: bool = False
    ) -> str:
        """构建上下文字符串"""
        if not results:
            return "未找到相关章节。"
        
        context_parts = []
        
        # 添加相关章节摘要
        context_parts.append("## 相关章节")
        for i, result in enumerate(results, 1):
            chapter_info = f"{i}. **{result['title']}** (相关度: {result['combined_score']:.2f})"
            if result.get("summary"):
                chapter_info += f"\n   {result['summary']}"
            context_parts.append(chapter_info)
        
        # 如果需要详细内容（只取最相关的 1-2 章）
        if include_content and results:
            top_result = results[0]
            if top_result["combined_score"] > 0.7:  # 高相关度
                context_parts.append("\n## 详细内容")
                context_parts.append(f"### {top_result['title']}")
                # 注意：这里需要从数据库获取完整内容
                # 暂时使用摘要
                context_parts.append(top_result.get("summary", ""))
        
        return "\n\n".join(context_parts)
    
    async def analyze_query(self, query: str) -> Dict[str, Any]:
        """分析查询意图"""
        try:
            messages = [
                {
                    "role": "system",
                    "content": "你是一个查询意图分析助手。分析用户的查询意图。"
                },
                {
                    "role": "user",
                    "content": f"""分析以下查询：
"{query}"

返回 JSON 格式：
{{
  "type": "semantic" 或 "keyword",
  "keywords": ["关键词1", "关键词2"],
  "intent": "查询意图描述"
}}

只返回 JSON，不要其他说明。"""
                }
            ]
            
            result = await self.deepseek.chat(messages, temperature=0.1)
            
            import json
            try:
                analysis = json.loads(result)
                return analysis
            except json.JSONDecodeError:
                return {
                    "type": "semantic",
                    "keywords": [],
                    "intent": query
                }
                
        except Exception as e:
            logger.error(f"分析查询失败: {e}")
            return {
                "type": "semantic",
                "keywords": [],
                "intent": query
            }


# 全局上下文管理器实例
_context_manager: Optional[NovelContextManager] = None


async def get_context_manager() -> NovelContextManager:
    """获取上下文管理器单例"""
    global _context_manager
    if _context_manager is None:
        _context_manager = NovelContextManager()
        await _context_manager.initialize()
    return _context_manager

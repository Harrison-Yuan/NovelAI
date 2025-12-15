"""
语义搜索工具

⚠️ 已禁用: 此工具依赖Cognee，Cognee已被移除
使用LangGraph原生记忆管理和知识图谱查询替代
"""

from typing import Dict, List, Any, Optional
from app.core.logging_config import get_logger
# Cognee已移除
# from app.services.cognee_client import search_memory

logger = get_logger(__name__)


async def semantic_search_novel(
    query: str,
    work_id: str,
    scope: Optional[Dict[str, Any]] = None,
    limit: int = 10,
    **kwargs
) -> Dict[str, Any]:
    """
    语义搜索小说内容
    
    参考Cursor的codebase_search设计理念:
    - 通过含义而非精确文本查找
    - 支持探索性查询
    - 从广泛到聚焦的搜索策略
    
    Args:
        query: 搜索查询,应该是完整的问题,如"哪些章节描述了主角的成长?"
        work_id: 作品ID
        scope: 搜索范围,可选
            - volume_ids: 卷ID列表
            - chapter_ids: 章节ID列表
        limit: 返回结果数量,默认10
        **kwargs: 其他参数(db, user等)
        
    Returns:
        {
            "success": bool,
            "data": {
                "total": int,
                "results": [
                    {
                        "chapter_id": str,
                        "chapter_title": str,
                        "content": str,
                        "score": float,
                        "context": {
                            "before": str,
                            "after": str
                        }
                    }
                ],
                "suggestions": [str]  # 搜索建议
            },
            "error": str (如果失败)
        }
    """
    try:
        logger.info(f"🔍 语义搜索: query='{query}', work_id={work_id}, scope={scope}")
        
        # 1. 构建搜索上下文
        search_context = f"work:{work_id}"
        
        if scope:
            if scope.get("volume_ids"):
                volume_ids = scope["volume_ids"]
                search_context += f" volumes:{','.join(volume_ids)}"
                logger.debug(f"限定搜索范围到卷: {volume_ids}")
            
            if scope.get("chapter_ids"):
                chapter_ids = scope["chapter_ids"]
                search_context += f" chapters:{','.join(chapter_ids)}"
                logger.debug(f"限定搜索范围到章节: {chapter_ids}")
        
        # 2. 调用Cognee搜索
        full_query = f"{search_context} {query}"
        logger.debug(f"完整查询: {full_query}")
        
        cognee_results = await search_memory(full_query, limit=limit)
        
        # 3. 格式化结果
        formatted_results = []
        for result in cognee_results:
            metadata = result.get("metadata", {})
            formatted_results.append({
                "chapter_id": metadata.get("chapter_id"),
                "chapter_title": metadata.get("chapter_title"),
                "content": result.get("text", ""),
                "score": result.get("score", 0.0),
                "context": {
                    "before": metadata.get("context_before", ""),
                    "after": metadata.get("context_after", "")
                }
            })
        
        # 4. 生成搜索建议
        suggestions = _generate_search_suggestions(query, formatted_results, scope)
        
        logger.info(f"✅ 语义搜索完成: 找到 {len(formatted_results)} 个结果")
        
        return {
            "success": True,
            "data": {
                "total": len(formatted_results),
                "results": formatted_results,
                "suggestions": suggestions
            }
        }
        
    except Exception as e:
        logger.error(f"❌ 语义搜索失败: {e}")
        return {
            "success": False,
            "error": f"语义搜索失败: {str(e)}"
        }


def _generate_search_suggestions(
    query: str,
    results: List[Dict[str, Any]],
    scope: Optional[Dict[str, Any]]
) -> List[str]:
    """
    生成搜索建议
    
    参考Cursor的搜索策略:
    1. 如果结果太少,建议扩大范围
    2. 如果结果太多,建议细化查询
    3. 建议使用不同措辞
    """
    suggestions = []
    
    # 结果太少
    if len(results) < 3:
        if scope:
            suggestions.append("尝试扩大搜索范围(移除scope限制)")
        suggestions.append(f"尝试使用不同措辞重新搜索")
    
    # 结果太多
    elif len(results) > 20:
        suggestions.append("结果较多,建议细化查询或限定搜索范围")
        if not scope or not scope.get("volume_ids"):
            suggestions.append("尝试限定到特定的卷")
    
    # 根据查询内容提供建议
    if "成长" in query:
        suggestions.append("也可以尝试搜索: '性格转变' 或 '能力提升'")
    elif "战斗" in query:
        suggestions.append("也可以尝试搜索: '冲突场景' 或 '对抗情节'")
    
    return suggestions[:3]  # 最多返回3条建议

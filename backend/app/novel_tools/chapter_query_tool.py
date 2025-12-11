"""
章节内容查询工具

为 Agent 提供章节内容和矛盾信息的语义查询功能
"""

from typing import Optional
from app.core.logging_config import get_logger
from app.services.knowledge_graph.faiss_chapter_store import get_chapter_store
from app.services.search.embedding_service import get_embedding_service
from app.tools.decorators import tool  # ✅ 导入 tool 装饰器
from app.novel_tools.tool_registry import get_tool_metadata  # ✅ 导入元数据

logger = get_logger(__name__)


# ✅ 从 registry 获取元数据
_metadata_chapter_content = get_tool_metadata("query_chapter_content")

@tool(
    name=_metadata_chapter_content.name,
    description=_metadata_chapter_content.description
)
async def query_chapter_content(
    query: str,
    work_id: str,
    top_k: int = 3,
    **kwargs  # 接受 tool_executor 注入的额外参数（db, user, user_id 等）
) -> str:
    """
    查询章节内容
    
    使用语义搜索找到与查询最相关的章节摘要
    
    Args:
        query: 查询问题，如"罗峰在哪些章节中遇到了挑战？"
        work_id: 作品ID
        top_k: 返回结果数量
        **kwargs: 额外参数（自动注入的 db, user 等）
    
    Returns:
        相关章节的摘要信息（格式化的字符串）
    
    Example:
        >>> result = await query_chapter_content("主角的成长", "work123")
        >>> print(result)
        找到 2 个相关章节：
        
        第1章（相似度：0.85）
        - 主要事件：罗峰进入武馆、遇到教练
        - 关键人物：罗峰、教练
        - 矛盾：罗峰内心的挣扎
        ...
    """
    try:
        # 1. 生成查询向量
        embedding_service = await get_embedding_service()
        query_embedding = await embedding_service.get_embedding(query, content_type="query")
        
        if not query_embedding:
            return "❌ 查询向量生成失败"
        
        # 2. 搜索相关章节
        chapter_store = await get_chapter_store()
        results = await chapter_store.search_chapters(
            query_embedding=query_embedding,
            work_id=work_id,
            top_k=top_k
        )
        
        if not results:
            return "未找到相关章节"
        
        # 3. 格式化返回结果
        return _format_chapter_results(results)
        
    except Exception as e:
        logger.error(f"查询章节内容失败: {e}", exc_info=True)
        return f"❌ 查询失败: {str(e)}"


# ✅ 从 registry 获取元数据
_metadata_conflicts = get_tool_metadata("query_conflicts")

@tool(
    name=_metadata_conflicts.name,
    description=_metadata_conflicts.description
)
async def query_conflicts(
    query: str,
    work_id: str,
    top_k: int = 5,
    **kwargs  # 接受 tool_executor 注入的额外参数
) -> str:
    """
    查询矛盾信息
    
    使用语义搜索找到与查询最相关的矛盾
    
    Args:
        query: 查询问题，如"主角的内心矛盾"
        work_id: 作品ID
        top_k: 返回数量，默认5个
        **kwargs: 额外参数（自动注入的 db, user 等）
    
    Returns:
        相关矛盾信息（格式化的字符串）
    
    Example:
        >>> result = await query_conflicts("实力对抗", "work123", conflict_type="人物冲突")
        >>> print(result)
        找到 3 个相关矛盾：
        
        1. 人物冲突（相似度：0.92）
           描述：罗峰与对手的实力对抗
           涉及：罗峰、对手
           状态：激化
           章节：第5章
        ...
    """
    try:
        # 1. 生成查询向量
        embedding_service = await get_embedding_service()
        query_embedding = await embedding_service.get_embedding(query, content_type="query")
        
        if not query_embedding:
            return "❌ 查询向量生成失败"
        
        # 2. 搜索相关矛盾
        chapter_store = await get_chapter_store()
        results = await chapter_store.search_conflicts(
            query_embedding=query_embedding,
            work_id=work_id,
            conflict_type=conflict_type,
            top_k=top_k
        )
        
        if not results:
            return "未找到相关矛盾"
        
        # 3. 格式化返回结果
        return _format_conflict_results(results)
        
    except Exception as e:
        logger.error(f"查询矛盾失败: {e}", exc_info=True)
        return f"❌ 查询失败: {str(e)}"


def _format_chapter_results(results: list) -> str:
    """格式化章节查询结果"""
    lines = [f"找到 {len(results)} 个相关章节：\n"]
    
    for i, result in enumerate(results, 1):
        summary = result.get("summary", {})
        similarity = result.get("similarity", 0)
        chapter_order = result.get("chapter_order", "?")
        chapter_title = result.get("chapter_title", "")  # ✅ 获取标题
        
        # ✅ 显示章节序号和标题
        if chapter_title:
            lines.append(f"第{chapter_order}章：{chapter_title}（相似度：{similarity:.2f}）")
        else:
            lines.append(f"第{chapter_order}章（相似度：{similarity:.2f}）")
        
        # 主要事件
        main_events = summary.get("main_events", [])
        if main_events:
            events_text = "、".join(main_events[:3])  # 最多显示3个
            lines.append(f"  - 主要事件：{events_text}")
        
        # 关键人物
        key_characters = summary.get("key_characters", [])
        if key_characters:
            characters_text = "、".join(key_characters[:5])  # 最多显示5个
            lines.append(f"  - 关键人物：{characters_text}")
        
        # 矛盾
        conflicts = summary.get("conflicts", [])
        if conflicts:
            conflicts_text = "；".join(conflicts[:2])  # 最多显示2个
            lines.append(f"  - 矛盾：{conflicts_text}")
        
        # 统计
        stats = summary.get("stats", {})
        if stats:
            lines.append(
                f"  - 统计：{stats.get('total_events', 0)}个事件，"
                f"{stats.get('total_characters', 0)}个人物，"
                f"{stats.get('total_conflicts', 0)}个矛盾"
            )
        
        lines.append("")  # 空行分隔
    
    return "\n".join(lines)


def _format_conflict_results(results: list) -> str:
    """格式化矛盾查询结果"""
    lines = [f"找到 {len(results)} 个相关矛盾：\n"]
    
    for i, result in enumerate(results, 1):
        similarity = result.get("similarity", 0)
        conflict_type = result.get("conflict_type", "未知")
        description = result.get("description", "")
        parties = result.get("parties", [])
        status = result.get("status", "")
        chapter_id = result.get("chapter_id", "")
        
        lines.append(f"{i}. {conflict_type}（相似度：{similarity:.2f}）")
        
        if description:
            lines.append(f"   描述：{description[:100]}")  # 限制长度
        
        if parties:
            parties_text = "、".join(parties)
            lines.append(f"   涉及：{parties_text}")
        
        if status:
            lines.append(f"   状态：{status}")
        
        if chapter_id:
            lines.append(f"   章节：{chapter_id}")
        
        lines.append("")  # 空行分隔
    
    return "\n".join(lines)


# ==================== 工具注册 ====================

# 工具定义（用于 LangChain/LangGraph）
CHAPTER_QUERY_TOOL = {
    "name": "query_chapter_content",
    "description": "查询章节内容。使用语义搜索找到与问题最相关的章节摘要。适用于：查找特定情节、了解章节内容、定位事件发生的章节等。",
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "查询问题，如'罗峰在哪些章节中遇到了挑战？'"
            },
            "work_id": {
                "type": "string",
                "description": "作品ID"
            },
            "top_k": {
                "type": "integer",
                "description": "返回章节数量，默认3",
                "default": 3
            }
        },
        "required": ["query", "work_id"]
    }
}

CONFLICT_QUERY_TOOL = {
    "name": "query_conflicts",
    "description": "查询矛盾信息。使用语义搜索找到与问题最相关的矛盾。适用于：查找特定类型的矛盾、了解矛盾发展、分析冲突等。",
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "查询问题，如'主角的内心矛盾'"
            },
            "work_id": {
                "type": "string",
                "description": "作品ID"
            },
            "conflict_type": {
                "type": "string",
                "description": "矛盾类型过滤（可选），如'人物冲突'、'内心矛盾'等",
                "default": None
            },
            "top_k": {
                "type": "integer",
                "description": "返回数量，默认5",
                "default": 5
            }
        },
        "required": ["query", "work_id"]
    }
}

"""搜索相关 Agent 工具"""

from typing import Optional
from app.novel_services.query.semantic_search import SemanticSearchService
from app.services.project.project_context import project_context
from app.tools.base import Tool, ToolParameter, ToolResult, ToolCategory, ParameterType
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def search_chapters_semantic(
    query: str,
    limit: int = 5,
    **kwargs
) -> ToolResult:
    """语义搜索章节（Agent工具接口）
    
    根据内容语义搜索相关章节，支持模糊查询和跨章节搜索。
    
    Args:
        query: 搜索内容，描述要查找的章节特征或关键词
        limit: 返回章节数量，默认5个
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        # 1. 参数验证
        if not query:
            return ToolResult(
                success=False,
                error="搜索查询不能为空"
            )
        
        # 2. 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="当前没有打开任何项目，请先打开一个项目"
            )
        
        # 3. 获取项目信息
        project_path = project_context.get_project_path()
        work_name = project_context.get_work_name() or "未知作品"
        
        logger.info(f"🔍 语义搜索: {query}")
        
        # 4. 初始化搜索服务
        search_service = SemanticSearchService(project_path)
        await search_service.initialize()
        
        # 5. 执行搜索
        search_result = await search_service.search_chapters(
            query=query,
            limit=limit,
            score_threshold=0.6
        )
        
        # 6. 格式化输出
        source = search_result.get("source", "unknown")
        results = search_result.get("results", [])
        total = search_result.get("total", 0)
        
        if total == 0:
            return ToolResult(
                success=True,
                data={
                    "source": source,
                    "results": [],
                    "total": 0
                },
                message=f"未找到与「{query}」相关的章节"
            )
        
        # 7. 构建输出消息
        message = _format_search_results(query, results, source)
        
        # 8. 记录数据来源
        logger.info(f"📂 数据来源: {source}")
        logger.info(f"✅ 找到 {total} 个相关章节")
        
        return ToolResult(
            success=True,
            data={
                "source": source,
                "results": results,
                "total": total
            },
            message=message,
            extractable_values={
                "CHAPTER_ORDER": results[0].get("chapter_id") or results[0].get("chapter_num") if results else "",
                "CHAPTER_ID": results[0].get("chapter_id") or results[0].get("id") if results else "",
                "CHAPTER_IDS": [r.get("chapter_id") or r.get("id") for r in results if r.get("chapter_id") or r.get("id")],
                "CHAPTER_ORDERS": [r.get("chapter_num") for r in results if r.get("chapter_num")]
            }
        )
    
    except Exception as e:
        logger.error(f"❌ 语义搜索失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"语义搜索失败: {str(e)}"
        )


def _format_search_results(query: str, results: list, source: str) -> str:
    """格式化搜索结果输出
    
    Args:
        query: 搜索查询
        results: 搜索结果列表
        source: 数据来源
        
    Returns:
        格式化的Markdown文本
    """
    output_lines = []
    
    # 标题
    output_lines.append(f"# 搜索结果：{query}")
    output_lines.append("")
    output_lines.append(f"找到 {len(results)} 个相关章节（数据来源：{source}）")
    output_lines.append("")
    
    # 结果列表
    for i, chapter in enumerate(results, 1):
        chapter_num = chapter.get("chapter_num", "?")
        title = chapter.get("title", "未知章节")
        summary = chapter.get("summary", "")
        score = chapter.get("score", 0.0)
        
        output_lines.append(f"## {i}. 第{chapter_num}章「{title}」")
        output_lines.append("")
        
        if summary:
            output_lines.append(f"**概括**: {summary}")
            output_lines.append("")
        
        output_lines.append(f"**相关度**: {score:.2f}")
        output_lines.append("")
    
    return "\n".join(output_lines)


search_chapters_semantic_tool = Tool(
    name="search_chapters_semantic",
    description="根据语义搜索相关章节，支持模糊查询和跨章节搜索",
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="query", type=ParameterType.STRING,
                      description="搜索内容，描述要查找的章节特征或关键词", required=True),
        ToolParameter(name="limit", type=ParameterType.INTEGER,
                      description="返回章节数量，默认 5", required=False),
    ],
    function=search_chapters_semantic,
)

"""统一搜索工具 - 单核Agent的知识入口

并发两个源：章节正文关键词匹配 + L1 实体/事件向量检索。
对标 Cursor 的 codebase_search —— 一次调用问遍全书。
"""

from app.tools.base import Tool, ToolParameter, ToolResult, ParameterType, ToolCategory
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def _search_fn(
    query: str = "",
    limit: int = 10,
) -> ToolResult:
    """统一搜索入口: 语义搜索 + 知识图谱 + L1索引

    并发查询多个数据源，合并返回最相关的结果。

    Args:
        query: 自然语言查询（如 "张三的当前位置", "第200章的主要事件"）
        limit: 每个源的最大返回数
    """
    if not query:
        return ToolResult(success=False, error="query 参数为必需")

    import asyncio
    from app.tools.registry import get_tool_registry

    registry = get_tool_registry()
    results: dict = {"query": query, "sources": []}
    message_parts: list = [f"## 搜索结果: {query}\n"]

    async def _try_call(tool_name: str, **params):
        try:
            tool = registry.get(tool_name)
            if tool:
                result = await tool.execute(**params)
                return result
        except Exception as e:
            logger.warning(f"工具 {tool_name} 调用失败: {e}")
        return None

    # 并发查询两个源
    tasks = [
        _try_call("search_chapters", query=query, limit=limit),
        _try_call("search_entities_events", query=query, search_type="all", limit=limit // 2),
    ]

    chapter_result, entity_result = await asyncio.gather(*tasks)

    if chapter_result and chapter_result.success:
        results["chapters"] = chapter_result.data
        results["sources"].append("chapters")
        message_parts.append(f"\n### 章节正文命中\n{chapter_result.message or str(chapter_result.data)[:2000]}")

    if entity_result and entity_result.success:
        results["entities"] = entity_result.data
        results["sources"].append("entities")
        message_parts.append(f"\n### 角色/事件结果\n{entity_result.message or str(entity_result.data)[:2000]}")

    if not results["sources"]:
        return ToolResult(
            success=False,
            error=f"未找到与 '{query}' 相关的结果。尝试更具体的查询。",
        )

    full_message = "\n".join(message_parts)
    return ToolResult(
        success=True,
        data=results,
        message=full_message[:4000],
    )


search_tool = Tool(
    name="search",
    description=(
        "统一搜索：同时查章节正文（关键词精确匹配）与 L1 提取出的角色/事件/关系（语义匹配）。"
        "典型用法: search(query='血色戒指') 找提到这东西的章；"
        "search(query='张三的实力变化') 找角色轨迹。"
        "正文那一路是精确匹配，不是语义搜索——用书中真出现的词才命中。"
    ),
    category=ToolCategory.SEARCH,
    parameters=[
        ToolParameter(name="query", type=ParameterType.STRING,
                      description="自然语言查询，描述你想找什么", required=True),
        ToolParameter(name="limit", type=ParameterType.INTEGER,
                      description="每个源的最大返回数，默认 10", required=False),
    ],
    function=_search_fn,
)

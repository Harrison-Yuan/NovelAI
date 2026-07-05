"""统一搜索工具 - 单核Agent的知识入口

整合: 语义搜索 + L1索引 + 知识图谱
对标 Cursor 的 codebase_search — 用自然语言描述需求，返回相关结果。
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

    # 并发查询三个源
    tasks = [
        _try_call("search_chapters_semantic", query=query, limit=limit),
        _try_call("query_graph", query_type="auto", query=query, limit=limit // 2),
        _try_call("search_entities_events", query=query, search_type="all", limit=limit // 2),
    ]

    semantic_result, graph_result, entity_result = await asyncio.gather(*tasks)

    if semantic_result and semantic_result.success:
        results["semantic"] = semantic_result.data
        results["sources"].append("semantic")
        message_parts.append(f"\n### 语义搜索结果\n{semantic_result.message or str(semantic_result.data)[:2000]}")

    if graph_result and graph_result.success:
        results["graph"] = graph_result.data
        results["sources"].append("graph")
        message_parts.append(f"\n### 知识图谱结果\n{graph_result.message or str(graph_result.data)[:2000]}")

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
        "统一搜索：用自然语言搜索小说的章节内容、角色信息、事件、世界观设定和知识图谱。"
        "典型用法: search(query='张三的当前位置'), search(query='第200章的主要事件')"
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

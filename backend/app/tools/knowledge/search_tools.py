"""章节正文检索 Agent 工具"""

from app.novel_services.query.chapter_search import ChapterSearchService
from app.services.project.project_context import project_context
from app.services.search.search_common import SearchError, normalize_query
from app.tools.base import Tool, ToolParameter, ToolResult, ToolCategory, ParameterType, fail, ErrorCode
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def search_chapters(query: str, limit: int = 5, **kwargs) -> ToolResult:
    """按关键词在全部章节正文里检索（Agent 工具接口）

    Args:
        query: 要查找的词或短语
        limit: 返回章节数量，默认 5
    """
    try:
        try:
            query = normalize_query(query)
        except SearchError as e:
            return fail(str(e), ErrorCode.INVALID_INPUT)

        if not project_context.is_project_open():
            return ToolResult(success=False, error="当前没有打开任何项目，请先打开一个项目")

        project_path = project_context.get_project_path()
        outcome = await ChapterSearchService(project_path).search_chapters(
            query=query, limit=limit
        )
        results = outcome["results"]

        if not results:
            return ToolResult(
                success=True,
                data={"results": [], "total": 0},
                message=f"没有任何一章的正文包含「{query}」。"
                        f"换个更短的关键词再试，或用 index_status 看已提取的章节摘要。",
            )

        return ToolResult(
            success=True,
            data={"results": results, "total": len(results)},
            message=_format_results(query, results),
        )

    except Exception as e:
        logger.error(f"❌ 章节检索失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"章节检索失败: {str(e)}")


def _format_results(query: str, results: list) -> str:
    """命中列表 → Markdown

    每条都要带上 chapter_id：模型拿到它才能直接把某一章回传给
    read_file / extract_chapter_l1，而不必回头用"第 N 章"或文件名去凑身份。
    """
    lines = [f"# 正文含「{query}」的章节：{len(results)} 章", ""]
    for i, chapter in enumerate(results, 1):
        lines.append(f"## {i}. 第{chapter['order']}章「{chapter['title']}」")
        lines.append(f"（chapter_id: {chapter['chapter_id']}）")
        lines.append("")
        if chapter.get("snippet"):
            lines.append(f"> {chapter['snippet']}")
            lines.append("")
    return "\n".join(lines)


search_chapters_tool = Tool(
    name="search_chapters",
    description=(
        "按关键词检索全部章节的正文，返回命中的章节与其身份。"
        "这是精确文本匹配（不是语义搜索）：给词或短语，别给一句提问。"
        "要找概念（角色状态、伏笔、设定）而非字面词时，改用 index_status 看已提取的"
        "章节索引，或直接 read_file 读某一章的 .novelai/indexes/l1_index/chapter_NNNNN.json。"
    ),
    category=ToolCategory.SEARCH,
    parameters=[
        ToolParameter(name="query", type=ParameterType.STRING,
                      description="要查找的词或短语，如「血色戒指」", required=True),
        ToolParameter(name="limit", type=ParameterType.INTEGER,
                      description="返回章节数量，默认 5", required=False),
    ],
    function=search_chapters,
)

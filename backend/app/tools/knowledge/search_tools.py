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

        if limit < 1:
            # limit=0 会让检索在第一章节上就停手，返回空列表 —— 而下面那条空结果文案是
            # "没有任何一章的正文包含「q」"。凑巧没写过是一回事，一章都没翻开过就断言
            # "书里没有"，是另一回事。
            return ToolResult(
                success=False,
                error=f"limit 至少为 1（收到 {limit}）。想看更少结果就传 1，不要用 0。",
            )

        project_path = project_context.get_project_path()
        outcome = await ChapterSearchService(project_path).search_chapters(
            query=query, limit=limit
        )
        results = outcome["results"]
        # "还有章节没打开过"只能由扫的人知道，所以这个信号来自服务层而不是 len(results)
        truncated = outcome["truncated"]

        if not results:
            from app.services.chapter.chapter_proposal import unmerged_review_note

            return ToolResult(
                success=True,
                data={"results": [], "total": 0},
                message=f"没有任何一章的正文包含「{query}」。"
                        f"换个更短的关键词再试，或用 index_status 看已提取的章节摘要。"
                        # 逐章读的是磁盘正文，所以待审提案里的字天生搜不到。不补这一句，
                        # "没搜到"会被当成"书里没有"，模型于是新增一条撞上待审改动的设定。
                        + unmerged_review_note(project_path),
            )

        return ToolResult(
            success=True,
            data={"results": results, "total": len(results)},
            message=_format_results(query, results, truncated),
        )

    except Exception as e:
        logger.error(f"❌ 章节检索失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"章节检索失败: {str(e)}")


def _format_results(query: str, results: list, truncated: bool = False) -> str:
    """命中列表 → Markdown

    每条都要带上 chapter_id：模型拿到它才能直接把某一章回传给
    read_file / extract_chapter_l1，而不必回头用"第 N 章"或文件名去凑身份。

    标题里那个数字必须和"扫没扫完"一起说：`len(results)` 是**这次收集到多少章**，
    不是**全书有多少章命中**。凑够 limit 就提前停手时，后面的章节连文件都没打开过，
    此时写"正文含「q」的章节：5 章"就是在对全书下结论，而依据只有前半本。
    """
    lines = [f"# 正文含「{query}」的章节：{len(results)} 章"]
    if truncated:
        lines += [
            "",
            f"⚠️ 已凑满 {len(results)} 章提前停止，后面的章节没有翻开过。"
            "上面不是全书的完整命中数，别据此断定「其余章节里没有」。要更全就调大 limit。",
        ]
    lines.append("")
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
        "按关键词逐章检索正文，返回命中的章与 chapter_id。默认只取前 5 章就停手，"
        "**凑满即停 = 后面的章节没翻过**，此时的条数不是全书命中数，要更全就调大 limit。"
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

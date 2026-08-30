"""
L1 索引覆盖度自查工具

模型侧此前只能"事后失败"才知道索引缺失：analyze_structure / search_entities_events
的 error 文案挡住后才反应过来。本工具把这件事前置成一次自查——
做跨章分析前先问一句"索引够不够"，缺就并行 extract_chapter_l1 补齐。

判定口径不在此处实现，统一走 l1_coverage.compute_l1_coverage（与构建链路同一真源）。
"""

from app.tools.base import (
    Tool,
    ToolResult,
    ToolCategory,
    ErrorCode,
    DataGrade,
    fail,
    ok,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 缺口清单的展示上限：再大也只报数量，避免几十页 ID 灌进上下文
MAX_LISTED = 20


async def index_status(**kwargs) -> ToolResult:
    """查询 L1 索引覆盖度与缺口清单

    Returns:
        ToolResult.message = 覆盖度 + 缺口 + 下一步动作（LLM 只读 message）
        ToolResult.data = {"total": int, "indexed": int, "pending_count": int}
    """
    try:
        from app.services.project.project_context import project_context
        from app.services.summary.l1_coverage import compute_l1_coverage

        project_path = project_context.get_project_path()
        if not project_path:
            return fail("未打开任何作品项目", ErrorCode.PROJECT_CLOSED)

        cov = compute_l1_coverage(project_path)

        if cov.total == 0:
            return ok(
                data={"total": 0, "indexed": 0, "pending_count": 0},
                message="## L1 索引覆盖：作品还没有章节文件",
                grade=DataGrade.EMPTY,
            )

        if cov.complete:
            return ok(
                data={"total": cov.total, "indexed": cov.indexed, "pending_count": 0},
                message=f"## L1 索引覆盖：{cov.indexed}/{cov.total} 全部可用\n无缺口，可直接使用跨章分析类工具。",
            )

        lines = [f"## L1 索引覆盖：{cov.indexed}/{cov.total}（{len(cov.pending)} 章有缺口）"]
        for gap in cov.pending[:MAX_LISTED]:
            why = "正文已改写，索引过时" if gap["reason"] == "stale" else "从未提取"
            lines.append(f"- 第{gap['order']}章「{gap['title']}」 chapter_id={gap['chapter_id']}（{why}）")
        if len(cov.pending) > MAX_LISTED:
            lines.append(f"- …另有 {len(cov.pending) - MAX_LISTED} 章未列出")
        lines.append(
            "\n下一步：跨章分析/检索前，先按 chapter_id 并行调用 extract_chapter_l1 补齐这些章，"
            "不要直接重试 analyze_structure（它会静默跳过缺索引的章，把「没索引」误报成「没内容」）。"
        )

        return ok(
            data={
                "total": cov.total,
                "indexed": cov.indexed,
                "pending_count": len(cov.pending),
            },
            message="\n".join(lines),
        )

    except Exception as e:
        logger.error(f"❌ 索引覆盖度查询失败: {e}", exc_info=True)
        return fail(f"索引覆盖度查询失败: {e}", ErrorCode.INTERNAL)


index_status_tool = Tool(
    name="index_status",
    description=(
        "查询作品 L1 索引的覆盖度与缺口清单。做跨章分析（analyze_structure）、"
        "语义检索（search）或实体检索前调用，确认相关章节是否已有可用索引；"
        "返回缺口的 chapter_id 与原因，据此决定是否先用 extract_chapter_l1 补齐。"
        "无参数，一次调用即可拿到「够不够用 + 缺哪几章 + 下一步做什么」。"
    ),
    category=ToolCategory.INSPECT,
    parameters=[],
    function=index_status,
)

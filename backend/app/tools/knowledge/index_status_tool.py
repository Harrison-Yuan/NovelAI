"""
L1 索引覆盖度自查工具

模型侧此前只能"事后失败"才知道索引缺失：analyze_structure / search_chapters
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
        from app.langgraph_agent.run_context import current_project_path
        from app.services.summary.l1_coverage import compute_l1_coverage

        project_path = current_project_path()
        if not project_path:
            return fail("未打开任何作品项目", ErrorCode.PROJECT_CLOSED)

        cov = compute_l1_coverage(project_path)
        orphan_note = _orphan_note(cov)

        if cov.total == 0:
            return ok(
                data={
                    "total": 0, "indexed": 0, "pending_count": 0,
                    "orphan_count": len(cov.orphans),
                },
                message="## L1 索引覆盖：作品还没有章节文件" + orphan_note,
                grade=DataGrade.EMPTY,
            )

        if cov.complete:
            # 「无缺口」这一句只在**两个方向都干净**时才说得完整：孤儿不是待补的缺口，
            # 但它是"盘上多出来的东西"，瞒着它报"全部可用"就是把残留说成齐了。
            return ok(
                data={
                    "total": cov.total, "indexed": cov.indexed, "pending_count": 0,
                    "orphan_count": len(cov.orphans),
                },
                message=(
                    f"## L1 索引覆盖：{cov.indexed}/{cov.total} 全部可用\n"
                    f"{'待补的章没有缺口。' if cov.orphans else '无缺口，可直接使用跨章分析类工具。'}"
                    + orphan_note
                ),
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
        lines.append(orphan_note)

        return ok(
            data={
                "total": cov.total,
                "indexed": cov.indexed,
                "pending_count": len(cov.pending),
                "orphan_count": len(cov.orphans),
            },
            message="\n".join(lines),
        )

    except Exception as e:
        logger.error(f"❌ 索引覆盖度查询失败: {e}", exc_info=True)
        return fail(f"索引覆盖度查询失败: {e}", ErrorCode.INTERNAL)


def _orphan_note(cov) -> str:
    """孤儿 L1 那一格（盘上有索引、这一章的正文不在磁盘上）。没有孤儿时是空字符串。

    ⚠️ 必须**分成两句说**，因为"正文不在磁盘上"有两种完全不同的原因（`kind`，
    产地在 `l1_coverage.classify_orphans`）：
    · `residue` = 章节被删了、清单也不再登记 ⇒ 残留，系统会在开书对账时自动清掉，
      模型**不该**动它（尤其不许 `extract_chapter_l1`，那会把已删章节的剧情提回账本）；
    · `ghost` = 清单仍登记着那一章，只是正文文件暂时不见了 ⇒ 那一章**还在作者的书里**，
      把它说成"已不在书里"是假话，而残留会被自动清、ghost 不会。
    合成一句 = 把两种事实演成一种，而模型接下来照着它向作者汇报。
    """
    if not cov.orphans:
        return ""
    residue = [o for o in cov.orphans if o.get("kind") != "ghost"]
    ghost = [o for o in cov.orphans if o.get("kind") == "ghost"]
    lines = []
    if residue:
        shown = "、".join(o["chapter_id"] for o in residue[:MAX_LISTED])
        more = f" 等 {len(residue)} 份" if len(residue) > MAX_LISTED else ""
        lines.append(
            f"👻 {len(residue)} 份 L1 索引对应的章节已不在书里：{shown}{more}。"
            "那是删除时没清干净的残留，**不是待补的缺口** —— 别对它们调 extract_chapter_l1"
            "（那会把已删章节的剧情重新提回账本）；系统会在打开作品时自动清掉，你不用处置。"
            "账本读侧已把它们排除；据这些编号回答作者时说「索引残留」，"
            "不要说「这本书里没有这段情节」。"
        )
    if ghost:
        shown = "、".join(o["chapter_id"] for o in ghost[:MAX_LISTED])
        more = f" 等 {len(ghost)} 份" if len(ghost) > MAX_LISTED else ""
        lines.append(
            f"🫥 {len(ghost)} 份 L1 索引的章节**仍在清单上**但正文文件不见了：{shown}{more}。"
            "这不是残留也**不是删除** —— 那一章作者还认，只是文件暂时缺失"
            "（`chapter_problems` 里的 ghost 那一格）。系统**不会**清掉这些索引，"
            "也别对它们调 extract_chapter_l1；要说就说「这一章的正文文件当前找不到」。"
        )
    return "\n\n" + "\n\n".join(lines)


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

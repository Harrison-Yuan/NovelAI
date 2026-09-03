"""章节版本差异读取工具 — R3 消费端（Agent 侧）

Agent 对话内查看某版本相对上一版本的变化（unified diff）。
数据源与前端 DiffViewer / GET /api/project/chapter/version-diff 完全一致：
统一走 ChapterVersionManager.read_diff（两版快照现算，差异不落盘）。
"""
from typing import Optional, Any

from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType,
    ToolCategory, RiskLevel, ok, fail, ErrorCode,
)


def _run_ctx():
    """当前会话运行上下文（拿 project_path 归属）"""
    from app.langgraph_agent.run_context import get_run_context
    return get_run_context()


def _effective_project_path(ctx) -> Any | None:
    """项目路径：优先 RunContext，兜底 project_context（桌面端单项目）"""
    if ctx and ctx.project_path:
        return ctx.project_path
    from app.services.project.project_context import project_context
    return project_context.get_project_path() if project_context.is_project_open() else None


async def _read_chapter_version_diff_fn(
    chapter_id: str,
    version: int,
) -> ToolResult:
    ctx = _run_ctx()
    project_path = _effective_project_path(ctx)
    if not project_path:
        return fail("未打开项目，无法读取章节版本差异", ErrorCode.PROJECT_CLOSED)

    from app.novel_services.data.chapter_version_manager import ChapterVersionManager
    from app.services.chapter.chapter_identity import parse_id

    # 版本目录名就是 chapter_id：非规范标识（如文件名 stem "chapter_00202_开局"）
    # 一定查不到任何版本，与其返回一个含糊的 NOT_FOUND，不如在入口就把口径讲清楚
    # —— 与 HTTP 端点 _chapter_no_or_400 同一道边界校验。
    if parse_id(chapter_id) is None:
        return fail(
            f"chapter_id 必须是规范章节标识（形如 chapter_00202），收到: {chapter_id}",
            ErrorCode.INVALID_INPUT,
        )

    mgr = ChapterVersionManager(project_path)
    result = mgr.read_diff(chapter_id, version)
    if result is None:
        # 报出可用版本号：否则模型只能瞎猜，猜错就又是一次无效调用
        available = [v.get("version") for v in mgr.list_versions(chapter_id)]
        return fail(
            f"章节 {chapter_id} 的 v{version} 不存在，"
            f"该章当前可用版本: {available or '无（尚无历史版本）'}",
            ErrorCode.NOT_FOUND,
        )

    diff = result.get("diff", "")
    from_version = result.get("from_version")
    reason = result.get("reason")

    if reason:
        # "没有差异"有三种完全不同的事实，必须分开口述给模型：
        # 把 baseline_missing 说成"无变化"，等于让 AI 向作者保证"这一版什么都没改"。
        reasons = {
            "initial": f"v{version} 是该章节的第一个版本，没有上一版可比",
            "baseline_missing": (
                f"v{version} 的上一版已被版本库 FIFO 淘汰（只保留最新若干版），无从比较"
            ),
            "unchanged": f"v{version} 与 v{from_version} 一字不差（重复备份产生的空版本）",
        }
        return ok(
            data=result,
            message=f"ℹ️ 章节 {chapter_id}：{reasons.get(reason, reason)}",
        )

    # 过长时截断，避免撑爆上下文；完整 diff 仍在 data 中
    diff_preview = diff if len(diff) <= 4000 else diff[:4000] + "\n…（差异过长已截断）"
    msg = (
        f"📝 章节 {chapter_id} v{version} 相对 v{from_version} 的差异（unified diff）：\n"
        f"{diff_preview}"
    )
    return ok(
        data={"diff": diff, "version": version, "from_version": from_version},
        message=msg,
    )


read_chapter_version_diff_tool = Tool(
    name="read_chapter_version_diff",
    description=(
        "读取章节某版本相对上一版本的差异（unified diff），用于审计 AI 修改、"
        "对比润色/重写前后的具体变化。返回逐行 diff（+ 新增 / - 删除），"
        "可据此向用户精确汇报改动内容。"
        "每次 AI 写入/编辑章节前框架都会先存一版当时的全文快照，故最新一版通常就是"
        "「本轮改动之前」的正文；reason 非空表示这一版无可展示差异"
        "（初始版本 / 基准已被淘汰 / 两版一字不差），据实说明即可。"
    ),
    category=ToolCategory.READ,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(
            name="chapter_id", type=ParameterType.STRING,
            description="章节 ID（如 chapter_00202）", required=True,
        ),
        ToolParameter(
            name="version", type=ParameterType.INTEGER,
            description="版本号（≥1）。不存在时报错会列出该章可用版本号", required=True,
        ),
    ],
    function=_read_chapter_version_diff_fn,
)

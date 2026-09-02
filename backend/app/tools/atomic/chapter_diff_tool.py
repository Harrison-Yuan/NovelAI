"""章节版本差异读取工具 — R3 消费端（Agent 侧）

Agent 对话内查看某版本相对上一版本的增量变化（unified diff）。
数据源与前端 DiffViewer / GET /api/project/chapter/version-diff 完全一致：
统一走 ChapterVersionManager.read_diff（读取 .patch 文件）。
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

    # 版本目录名就是 chapter_id，未经校验直接拼路径会让
    # "chapter_00202_开局"（文件名 stem）这类输入凭空 mkdir 出一个孤儿目录，
    # 然后返回 NOT_FOUND —— 与 HTTP 端点 _chapter_no_or_400 同一道边界校验。
    if parse_id(chapter_id) is None:
        return fail(
            f"chapter_id 必须是规范章节标识（形如 chapter_00202），收到: {chapter_id}",
            ErrorCode.INVALID_INPUT,
        )

    result = ChapterVersionManager(project_path).read_diff(chapter_id, version)
    if result is None:
        return fail(
            f"章节 {chapter_id} 的 v{version} 不存在",
            ErrorCode.NOT_FOUND,
        )

    diff = result.get("diff", "")
    from_version = result.get("from_version")

    if not result.get("present"):
        msg = (
            f"ℹ️ 章节 {chapter_id} 的 v{version} 是初始版本，无增量差异"
            if from_version is None
            else f"ℹ️ 章节 {chapter_id} 的 v{version} 无增量补丁（diff 为空）"
        )
        return ok(data=result, message=msg)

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
        "读取章节某版本相对上一版本的增量差异（unified diff），用于审计 AI 修改、"
        "对比润色/重写前后的具体变化。返回逐行 diff（+ 新增 / - 删除），"
        "可据此向用户精确汇报改动内容。version=1（初始版本）或无补丁时返回空 diff。"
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
            description="版本号（≥1）", required=True,
        ),
    ],
    function=_read_chapter_version_diff_fn,
)

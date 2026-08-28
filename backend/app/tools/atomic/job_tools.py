"""任务队列工具 — Agent 触发/查询后台任务（对齐 harness jobs Consumer）

Agent 对话内发起长任务：
1. submit_job(job_type, payload) → 提交后台队列，立即返回 job_id
2. 用户/Agent 可在任意轮次 query_job(job_id) 查询状态/进度/结果
3. 任务完成/失败会通过 notices 注入下一轮上下文（📌 外部环境变化）

job_type 需已注册（app/services/job_handlers.py），未注册返回明确错误。
"""
from typing import Optional, Dict, Any

from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType,
    ToolCategory, RiskLevel, ok, fail, ErrorCode,
)


def _run_ctx():
    """当前会话运行上下文（拿 user_id / project_path 归属）"""
    from app.langgraph_agent.run_context import get_run_context
    return get_run_context()


def _effective_project_path(ctx) -> Optional[Any]:
    """项目路径：优先 RunContext，兜底 project_context（桌面端单项目）"""
    if ctx and ctx.project_path:
        return ctx.project_path
    from app.services.project.project_context import project_context
    return project_context.get_project_path() if project_context.is_project_open() else None


# ==================== submit_job ====================

async def _submit_job_fn(
    job_type: str,
    payload: Optional[Dict[str, Any]] = None,
    task_name: str = "",
) -> ToolResult:
    from app.services.background_tasks import task_manager

    ctx = _run_ctx()
    user_id = ctx.user_id if (ctx and ctx.user_id is not None) else 0
    project_path = _effective_project_path(ctx)

    if job_type not in task_manager._job_handlers:
        available = ", ".join(task_manager.list_job_types()) or "（无）"
        return fail(
            f"未注册的任务类型: {job_type}，可用: [{available}]",
            ErrorCode.INVALID_INPUT,
        )
    try:
        task_id = await task_manager.submit_job(
            job_type,
            payload or {},
            user_id,
            project_path=project_path,
            task_name=task_name.strip() or None,
        )
        return ok(
            data={"job_id": task_id, "status": "pending"},
            message=(
                f"📋 任务「{task_name.strip() or job_type}」已提交后台队列（job_id: {task_id}）。"
                "可在任意轮次用 query_job 查询进度；完成/失败会通过环境通知注入。"
            ),
        )
    except Exception as e:
        return fail(f"任务提交失败: {e}", ErrorCode.INTERNAL)


submit_job_tool = Tool(
    name="submit_job",
    description=(
        "提交一个长任务到后台队列异步执行（不阻塞当前对话）。适合全篇扫描/批量处理/"
        "一致性检查等耗时操作：提交后立即返回 job_id，可继续对话，之后用 query_job "
        "查询进度，任务完成会收到环境通知。job_type 必须为已注册任务类型。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.MEDIUM,
    parameters=[
        ToolParameter(
            name="job_type", type=ParameterType.STRING,
            description="任务类型（如 chapter_audit 章节盘点）", required=True,
        ),
        ToolParameter(
            name="payload", type=ParameterType.OBJECT,
            description="任务参数（按类型而定）", required=False,
        ),
        ToolParameter(
            name="task_name", type=ParameterType.STRING,
            description="任务显示名（默认为 job_type）", required=False,
        ),
    ],
    function=_submit_job_fn,
)


# ==================== query_job ====================

async def _query_job_fn(job_id: str) -> ToolResult:
    from app.services.background_tasks import task_manager

    ctx = _run_ctx()
    project_path = _effective_project_path(ctx)

    task = task_manager.restore_job(job_id, project_path=project_path)
    if not task:
        return fail(f"任务不存在: {job_id}", ErrorCode.NOT_FOUND)

    data = task.to_dict()
    status_zh = {
        "pending": "排队中",
        "running": "执行中",
        "completed": "已完成",
        "failed": "失败",
        "cancelled": "已取消",
    }.get(data.get("status"), data.get("status"))

    msg = (
        f"📊 任务「{data.get('task_name', '')}」[{status_zh}] {data.get('progress', 0)}%\n"
        f"{data.get('message', '')}"
    )
    if data.get("error"):
        msg += f"\n错误: {data['error']}"
    if data.get("result"):
        msg += f"\n结果: {data['result']}"
    return ok(data=data, message=msg)


query_job_tool = Tool(
    name="query_job",
    description=(
        "查询后台任务的状态/进度/结果（job_id 来自 submit_job 的返回值）。"
        "提交长任务后可用本工具确认是否完成、读取结果或错误。"
    ),
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(
            name="job_id", type=ParameterType.STRING,
            description="任务 ID（submit_job 返回的 job_id）", required=True,
        ),
    ],
    function=_query_job_fn,
)

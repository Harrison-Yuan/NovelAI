"""委派工具：把一件可以独立完成的活交给一个 one-shot 子运行去做。

形态由 `docs/harness-alignment.md` §「决策：不引入 subagent」的「重新评估的结果」钉死：
**只做 one-shot（派出去、等结果），不做 continuable**。实现在
`langgraph_agent/subagent.py`，这里只是它面向模型的那张脸。

与 `submit_job`（后台任务队列）的分工是**执行者会不会思考**：
job 跑的是预先写好的批处理（全篇扫描、批量抽取），子运行跑的是一整轮 agent 循环
（自己读、自己判断、自己改），它需要的是隔离的上下文，不是一条排队的位置。
"""
from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType,
    ToolCategory, RiskLevel, ok, fail, ErrorCode,
)


async def _spawn_fn(task: str) -> ToolResult:
    """派一个子运行去做 `task`，等它跑完把结论带回来。

    失败路径**都返回 ToolResult 而不是抛**：委派失败是这一轮的一次事实（作者要在
    面板上看到"这次委派没成，原因是…"），异常冒泡则会连着整轮一起翻掉。
    """
    from app.langgraph_agent.event_log import get_current_event_log
    from app.langgraph_agent.run_context import current_project_path, get_run_context
    from app.langgraph_agent.subagent import STATE_TIMEOUT, run_subagent_once

    parent_log = get_current_event_log()
    if parent_log is None:
        return fail(
            "当前不在任何一次运行之内，无法委派（血缘与结算都要挂在父会话上）。",
            ErrorCode.INTERNAL,
        )
    project_path = current_project_path()
    if not project_path:
        return fail(
            "没有打开任何作品：子运行会真的读写文件，必须有一个明确落点。",
            ErrorCode.PROJECT_CLOSED,
        )

    ctx = get_run_context()
    try:
        outcome = await run_subagent_once(
            task, parent_log=parent_log, project_path=project_path,
            user_id=ctx.user_id if ctx else None,
        )
    except ValueError as e:
        # 血缘闸拒绝（超深 / 成环 / 子会话已存在）：这是"这个请求本身不能做"
        return fail(f"这次委派被拒绝：{e}", ErrorCode.INVALID_INPUT)
    except Exception as e:
        return fail(f"子运行启动失败：{e}", ErrorCode.INTERNAL)

    # 只有**指针**三格。子的 counts / 账不进这里 —— 它们活在子自己的投影里，
    # 抄一份到父侧就是第二个事实源，而且子继续跑时父侧那份会先变成假话。
    # （给模型看的结论文本里另有摘要，那是话，不是字段。）
    data = {
        "child_session_id": outcome.child_session_id,
        "delegation_depth": outcome.delegation_depth,
        "state": outcome.state,
    }
    if outcome.ok:
        return ok(data=data, message=outcome.to_tool_message())
    code = ErrorCode.TIMEOUT if outcome.state == STATE_TIMEOUT else ErrorCode.INTERNAL
    return ToolResult(
        success=False, error=outcome.to_tool_message(), error_code=code, data=data,
    )


spawn_subagent_tool = Tool(
    name="spawn_subagent",
    description=(
        "委派一个独立上下文的子 Agent 去完成一件自包含的活，等它做完把结果带回来。"
        "适用于「同一轮里要产出多份彼此独立的稿」（例如同时写三个角色的视角）或"
        "「一件会撑爆当前上下文的大事」（例如通读二十章做一致性核对）。"
        "子运行**不继承**当前对话：task 必须自包含 —— 写清目标、涉及哪些章节、"
        "产出什么格式。可以在一次回复里并行发出多个 spawn_subagent。"
        "你拿到的是它的最终结论；它的完整过程（读了什么、改了什么、为什么失败）"
        "单独存成一条会话，作者可随时展开查看。"
    ),
    category=ToolCategory.RUN,
    risk_level=RiskLevel.HIGH,
    parameters=[
        ToolParameter(
            name="task", type=ParameterType.STRING, required=True,
            description=(
                "交给子的完整任务描述：目标 + 范围（哪几章/哪个文件）+ 要求的产出形态。"
                "子看不到当前对话，凡是它需要知道的都得写在这里。"
            ),
        ),
    ],
    function=_spawn_fn,
)

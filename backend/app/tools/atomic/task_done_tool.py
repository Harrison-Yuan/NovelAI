"""task_done 工具 — 显式声明任务完成（对齐 trae-agent 的 TaskDoneTool）

Trae 核心设计：任务完成 = LLM 主动调用 task_done 声明，而非隐式
"无工具调用即完成"。避免 LLM 思考完既无输出也无工具调用时被误判
为完成（导致 0 字空转）。

此工具由 agent_node 框架层拦截（检测到即视为完成信号），不实际执行副作用。
"""

from app.tools.base import Tool, ToolParameter, ToolResult, ParameterType, ToolCategory


async def _task_done_fn(summary: str = "") -> ToolResult:
    """任务完成信号（框架层拦截，不实际执行）

    Args:
        summary: 任务完成摘要（可选），描述完成了什么
    """
    return ToolResult(success=True, data={"done": True}, message=summary or "任务完成")


task_done_tool = Tool(
    name="task_done",
    description=(
        "任务完成信号。声明本轮任务完成。⚠️ 调用前必须先完成验证："
        "（1）创作的章节必须已通过 write_file 落盘且经 deslop_chapter 自检；"
        "（2）修改的成果必须实际生效；"
        "（3）未调用任何工具直接回答的查询任务，须确认回答完整。"
        "验证未完成时禁止调用。调用后 Agent 会输出你的最终结果。"
    ),
    category=ToolCategory.INTERACT,
    parameters=[
        ToolParameter(name="summary", type=ParameterType.STRING,
                      description="任务完成摘要（可选）：一句话说明完成了什么", required=False),
    ],
    function=_task_done_fn,
)

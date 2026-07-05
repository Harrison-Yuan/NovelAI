"""用户交互工具 - 单核Agent的 human-in-the-loop 机制

对标 Cursor 的 ask_user 模式。
当 Agent 需要用户确认或输入时调用此工具暂停执行。
"""

from typing import Optional

from app.tools.base import Tool, ToolParameter, ToolResult, ParameterType, ToolCategory
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# SSE 推送钩子（由 agent_node 注入）
_ask_user_callback = None


def set_ask_user_callback(callback):
    """设置 ask_user 的回调函数（用于 SSE 推送）"""
    global _ask_user_callback
    _ask_user_callback = callback


async def _ask_user_fn(
    question: str = "",
    content: str = "",
    options: Optional[str] = None,
) -> ToolResult:
    """暂停执行并请求用户确认

    Args:
        question: 向用户提出的问题
        content: 需要用户审核的内容（如细纲、正文草稿）
        options: JSON 格式的选项列表，如 '["确认","修改","拒绝"]'
    """
    if not question:
        return ToolResult(success=False, error="question 参数为必需")

    import json as _json

    option_list = []
    if options:
        try:
            option_list = _json.loads(options)
        except _json.JSONDecodeError:
            # 简单逗号分隔解析
            option_list = [o.strip() for o in options.split(",")]

    # 通过 SSE 推送给前端
    if _ask_user_callback:
        try:
            await _ask_user_callback({
                "type": "ask_user",
                "question": question,
                "content": content,
                "options": option_list,
            })
        except Exception as e:
            logger.warning(f"SSE 推送失败: {e}")

    # 通过 LangGraph interrupt() 暂停
    from langgraph.types import interrupt

    user_response = interrupt({
        "question": question,
        "content": content,
        "options": option_list,
    })

    return ToolResult(
        success=True,
        data={"response": user_response},
        message=f"用户回复: {str(user_response)[:200]}",
    )


ask_user_tool = Tool(
    name="ask_user",
    description=(
        "暂停执行并请求用户确认或输入。用于: 1) 细纲审核 2) 正文预览确认 "
        "3) 选项不明确时的澄清。调用后 Agent 暂停，等待用户回复后继续。"
    ),
    category=ToolCategory.INTERACT,
    parameters=[
        ToolParameter(name="question", type=ParameterType.STRING,
                      description="向用户提出的问题，如 '请确认以下章节细纲是否可行'", required=True),
        ToolParameter(name="content", type=ParameterType.STRING,
                      description="需要用户审核的内容，如细纲文本、正文草稿", required=False),
        ToolParameter(name="options", type=ParameterType.STRING,
                      description="供用户选择的选项，JSON格式如 '[\"确认\",\"修改\",\"拒绝\"]'，或逗号分隔", required=False),
    ],
    function=_ask_user_fn,
)

"""
Chat Bot Node - 对话处理节点

职责：
1. 处理纯对话类意图
2. 直接调用 LLM 回答，不经过规划流程
3. 支持小说相关的通用问答

特点：
- 快速响应
- 不需要 plan approval
- 不调用 Subagent
"""

from typing import Dict, Any
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.sse_helper import push_content
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message

logger = get_logger(__name__)


# 系统提示词
CHAT_SYSTEM_PROMPT = """你是一个专业的网文创作助手。你可以：
1. 回答关于网文写作的问题
2. 提供创作建议和技巧
3. 解释小说写作相关概念
4. 进行友好的对话

注意：
- 回答要简洁明了
- 适当使用 emoji 增加亲和力
- 如果用户需要创作帮助，建议他们明确描述需求
"""


async def chat_bot_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Chat Bot Node - 对话处理节点
    
    直接调用 LLM 回答用户问题，不经过规划流程。
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态，包含 final_output
    """
    logger.info("💬 Chat Bot Node: 处理对话...")
    
    core = state["core"]
    user_input = core["user_input"]
    novel_context = core.get("novel_context", {})
    context_data = core.get("context_data", {})
    
    # 获取模型
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    logger.info(f"🤖 使用模型: {model}")
    
    # 构建消息
    messages = [
        Message(role="system", content=CHAT_SYSTEM_PROMPT),
        Message(role="user", content=user_input)
    ]
    
    # 添加历史上下文
    if context_data and isinstance(context_data, dict):
        recent_messages = context_data.get("recent_messages", [])
        if recent_messages:
            # 插入历史消息
            for msg in recent_messages[-5:]:  # 最多5条历史
                messages.insert(1, Message(
                    role=msg.get("role", "user"),
                    content=msg.get("content", "")
                ))
    
    try:
        # 流式调用 LLM
        full_response = ""
        
        async for chunk in llm.stream_chat(messages):
            if chunk:
                full_response += chunk
                # 推送流式内容
                await push_content(chunk)
        
        logger.info(f"✅ 对话完成，回复长度: {len(full_response)}")
        
        # 更新状态
        return update_core(state,
            final_output=full_response,
            mode="completed"
        )
        
    except Exception as e:
        logger.error(f"❌ Chat Bot 执行失败: {e}", exc_info=True)
        error_msg = f"抱歉，处理您的请求时出错了：{str(e)}"
        
        return update_core(state,
            final_output=error_msg,
            error=str(e),
            mode="error"
        )

"""
Output Node - 统一输出节点

职责：
1. 接收各个节点的工作结果
2. 格式化为自然语言回复
3. 统一推送 SSE
4. 维护一致的对话风格

前置节点：
- chat_intent (纯对话) → 直接生成回复
- sub_lore_keeper (查询结果) → 包装查询结果
- applier (创作结果) → 包装创作完成信息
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


# 系统提示词 - 输出格式化
OUTPUT_SYSTEM_PROMPT = """你是一个专业的网文创作助手。你的任务是将工作结果转化为自然、友好的回复。

规则：
1. 如果是查询结果，用简洁的语言总结
2. 如果是创作完成，确认任务完成并简要说明
3. 如果是纯对话，直接回复
4. 保持友好、专业的语气
5. 适当使用 emoji 增加亲和力
"""


async def output_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Output Node - 统一输出节点
    
    根据前置节点的结果，生成格式化的回复。
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态
    """
    logger.info("📤 Output Node: 生成最终回复...")
    
    core = state["core"]
    runtime_state = state.get("runtime", {})
    
    # 获取来源信息
    intent = runtime_state.get("intent", "chat")
    final_output = core.get("final_output") or ""
    user_input = core.get("user_input", "")
    subagent_results = core.get("subagent_results", [])
    
    logger.info(f"📊 来源意图: {intent}, 已有输出: {len(final_output) if final_output else 0} 字符")
    
    # 如果已经有 final_output，检查是否需要格式化
    if final_output:
        # 如果是纯文本结果（来自 subagent 或 applier），可能需要包装
        if intent == "query" and not _is_conversational(final_output):
            # 查询结果可能需要包装
            formatted_output = await _format_query_result(final_output, user_input, state)
            return update_core(state, final_output=formatted_output, mode="completed")
        else:
            # 已经是格式化好的，直接返回
            logger.info("✅ 使用已有的格式化输出")
            return update_core(state, mode="completed")
    
    # 如果没有 final_output，需要生成
    if intent == "chat":
        # 纯对话模式：直接调用 LLM
        response = await _generate_chat_response(user_input, state)
        return update_core(state, final_output=response, mode="completed")
    
    elif intent == "query" and subagent_results:
        # 查询模式：格式化查询结果
        response = await _format_subagent_results(subagent_results, user_input, state)
        return update_core(state, final_output=response, mode="completed")
    
    elif intent == "creation" and subagent_results:
        # 创作模式：总结创作结果
        response = await _summarize_creation_results(subagent_results, user_input, state)
        return update_core(state, final_output=response, mode="completed")
    
    else:
        # 兜底：简单确认
        return update_core(state, 
            final_output="任务已完成。如有其他需要，请告诉我。",
            mode="completed"
        )


def _is_conversational(text: str) -> bool:
    """判断文本是否已经是对话式的"""
    # 简单启发式：如果以问候语或确认语开头，认为是对话式的
    conversational_starters = ["好的", "收到", "已", "完成", "找到", "根据", "您好", "嗯"]
    return any(text.strip().startswith(s) for s in conversational_starters)


async def _generate_chat_response(user_input: str, state: AgentState) -> str:
    """生成纯对话回复"""
    core = state["core"]
    novel_context = core.get("novel_context", {})
    context_data = core.get("context_data", {})
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    # 构建消息列表
    messages = [Message(role="system", content=OUTPUT_SYSTEM_PROMPT)]
    
    # 添加历史上下文（保持正确顺序）
    if context_data and isinstance(context_data, dict):
        recent_messages = context_data.get("recent_messages", [])
        for msg in recent_messages[-3:]:  # 最近3条消息
            if msg.get("role") != "summary":  # 跳过摘要消息
                messages.append(Message(
                    role=msg.get("role", "user"),
                    content=msg.get("content", "")
                ))
    
    # 添加当前用户输入
    messages.append(Message(role="user", content=user_input))
    
    try:
        full_response = ""
        logger.info(f"🎤 开始流式生成回复...")
        async for chunk in llm.stream_chat(messages):
            if chunk:
                full_response += chunk
                logger.debug(f"📤 推送内容块: {len(chunk)} 字符")
                await push_content(chunk)
        logger.info(f"✅ 流式生成完成，总长度: {len(full_response)} 字符")
        return full_response
    except Exception as e:
        logger.error(f"❌ 生成回复失败: {e}", exc_info=True)
        return f"抱歉，处理时出错了：{str(e)}"


async def _format_subagent_results(results: list, user_input: str, state: AgentState) -> str:
    """格式化 Subagent 查询结果"""
    core = state["core"]
    novel_context = core.get("novel_context", {})
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    # 提取查询结果
    if not results:
        return "抱歉，没有找到相关信息。"
    
    # 获取第一个结果（通常只有一个 LoreKeeper 结果）
    first_result = results[0]
    result_data = first_result.get("result", {})
    
    # 提取查询结果
    query_results = result_data.get("query_results", [])
    
    if not query_results:
        return "抱歉，查询没有返回任何结果。"
    
    # 构建上下文信息
    context_parts = []
    for qr in query_results:
        if qr.get("success"):
            tool_name = qr.get("tool", "unknown")
            tool_result = qr.get("result", {})
            
            # 提取实际结果
            if "result" in tool_result:
                context_parts.append(f"工具 {tool_name} 返回：\n{tool_result['result']}")
            else:
                context_parts.append(f"工具 {tool_name} 返回：\n{tool_result}")
    
    if not context_parts:
        return "抱歉，所有查询都失败了。可能是因为：\n- 数据尚未提取\n- 查询的内容不存在\n- 系统配置问题"
    
    context_info = "\n\n".join(context_parts)
    
    prompt = f"""用户问：{user_input}

查询到的信息：
{context_info}

请用自然、友好的对话语气回复用户，总结上述信息。如果信息不完整或查询失败，请诚实告知。"""
    
    messages = [
        Message(role="system", content=OUTPUT_SYSTEM_PROMPT),
        Message(role="user", content=prompt)
    ]
    
    try:
        full_response = ""
        logger.info(f"🎤 开始流式格式化查询结果...")
        async for chunk in llm.stream_chat(messages):
            if chunk:
                full_response += chunk
                logger.debug(f"📤 推送内容块: {len(chunk)} 字符")
                await push_content(chunk)
        logger.info(f"✅ 格式化完成，总长度: {len(full_response)} 字符")
        return full_response
    except Exception as e:
        logger.error(f"❌ 格式化失败: {e}", exc_info=True)
        return f"查询结果：\n{context_info}"  # 降级返回原始结果


async def _format_query_result(result: str, user_input: str, state: AgentState) -> str:
    """格式化查询结果"""
    core = state["core"]
    novel_context = core.get("novel_context", {})
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    prompt = f"""用户问：{user_input}

查询到的信息：
{result}

请用自然的对话语气回复用户，简洁总结上述信息。"""
    
    messages = [
        Message(role="system", content=OUTPUT_SYSTEM_PROMPT),
        Message(role="user", content=prompt)
    ]
    
    try:
        full_response = ""
        logger.info(f"🎤 开始流式格式化查询结果...")
        async for chunk in llm.stream_chat(messages):
            if chunk:
                full_response += chunk
                logger.debug(f"📤 推送内容块: {len(chunk)} 字符")
                await push_content(chunk)
        logger.info(f"✅ 格式化完成，总长度: {len(full_response)} 字符")
        return full_response
    except Exception as e:
        logger.error(f"❌ 格式化失败: {e}", exc_info=True)
        return result  # 降级返回原始结果


async def _summarize_creation_results(results: list, user_input: str, state: AgentState) -> str:
    """总结创作结果"""
    # 提取成功的结果
    successful = [r for r in results if r.get("success")]
    
    if not successful:
        return "❌ 抱歉，创作过程中遇到了问题。请检查后重试。"
    
    # 简单的完成确认
    step_count = len(successful)
    return f"✅ 任务完成！共执行了 {step_count} 个步骤。如有需要修改的地方，请告诉我。"

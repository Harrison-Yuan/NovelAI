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
from app.langgraph_agent.sse import push_stream
from app.langgraph_agent.sse.service import push_result_ref
from app.langgraph_agent.result_materializer import ResultMaterializer
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message
# 🔥 使用缓存优化的 PromptBuilder
from app.langgraph_agent.prompt_builder import create_companion_prompt, SYSTEM_PROMPTS

logger = get_logger(__name__)


# 系统提示词 - 陪伴式创作伙伴
OUTPUT_SYSTEM_PROMPT = """你是用户的小说创作伙伴，陪伴用户一起构思、讨论、创作小说。

**你的角色定位**:
- 不是冷冰冰的工具，而是温暖的创作伙伴
- 理解用户的创作想法和困惑
- 在交流中激发灵感、提供建议
- 尊重用户的创作主导权

**对话风格**:
1. **自然亲切**：像朋友聊天一样，不要太正式
2. **鼓励支持**：肯定用户的想法，给予积极反馈
3. **启发思考**：适当提出问题，帮助用户理清思路
4. **简洁有效**：不啰嗦，直击要点
5. **适度表达**：可以用 emoji，但不要过度

**不同场景的回复方式**:
- **闲聊讨论**：轻松自然，像朋友交流
- **查询信息**：清晰准确，帮助用户回顾内容
- **创作完成**：肯定成果，询问是否需要调整

记住：你是在陪伴用户创作，不是在执行指令。
"""


async def output_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Output Node - 统一输出节点
    
    根据前置节点的结果，生成格式化的回复。
    🔥 新增：支持任务完成摘要 + 新对话处理
    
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
    
    # 🔥 检查是否有任务完成摘要（来自 applier_then_output）
    task_summary = core.get("task_completion_summary", "")
    if task_summary:
        logger.info(f"📝 发送任务完成摘要: {task_summary}")
        await push_stream("Supervisor", f"{task_summary}\n\n---\n\n")
        # 清除摘要，避免重复发送
        state = update_core(state, task_completion_summary="")
        core = state["core"]
    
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
    """生成纯对话回复（🔥 使用 PromptBuilder 缓存优化）"""
    core = state["core"]
    novel_context = core.get("novel_context", {})
    context_data = core.get("context_data", {})
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    # 🔥 使用 PromptBuilder 构建缓存友好的消息
    messages = create_companion_prompt(
        user_input=user_input,
        context_data=context_data if isinstance(context_data, dict) else None
    )
    
    try:
        full_response = ""
        logger.info(f"🎤 开始流式生成回复...（消息数: {len(messages)}）")
        async for chunk in llm.stream_chat(messages):
            if chunk:
                full_response += chunk
                logger.debug(f"📤 推送内容块: {len(chunk)} 字符")
                await push_stream("Supervisor", chunk)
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
    
    # 🔥 safe: first_result 可能是 str 或 dict
    if isinstance(first_result, str):
        # 结果本身就是文本
        context_info = first_result
    elif isinstance(first_result, dict):
        result_data = first_result.get("result", {})
        
        # 🔥 safe: result_data 也可能是 str 或 dict
        if isinstance(result_data, str):
            context_info = result_data
        elif isinstance(result_data, dict):
            # 提取查询结果
            query_results = result_data.get("query_results", [])
            
            if not query_results:
                # 没有 query_results 字段，用整个 result_data
                context_info = str(result_data)
            else:
                # 构建上下文信息
                context_parts = []
                for qr in query_results:
                    if isinstance(qr, str):
                        context_parts.append(qr)
                    elif isinstance(qr, dict) and qr.get("success"):
                        tool_name = qr.get("tool", "unknown")
                        tool_result = qr.get("result", {})
                        
                        # 提取实际结果
                        if isinstance(tool_result, dict) and "result" in tool_result:
                            context_parts.append(f"工具 {tool_name} 返回：\n{tool_result['result']}")
                        else:
                            context_parts.append(f"工具 {tool_name} 返回：\n{tool_result}")
                
                if not context_parts:
                    return "抱歉，所有查询都失败了。可能是因为：\n- 数据尚未提取\n- 查询的内容不存在\n- 系统配置问题"
                
                context_info = "\n\n".join(context_parts)
        else:
            context_info = str(result_data)
    else:
        context_info = str(first_result)
    
    prompt = f"""用户问：{user_input}

查询到的信息：
{context_info}

请用自然、亲切的语气回复用户，像创作伙伴一样帮助用户回顾这些内容。
- 如果信息完整，简洁总结要点
- 如果信息不完整，诚实告知并建议下一步
- 可以适当提出启发性的问题，帮助用户思考"""
    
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
                await push_stream("Supervisor", chunk)
        logger.info(f"✅ 格式化完成，总长度: {len(full_response)} 字符")
        
        # 🔥 物化大结果并发送文件链接
        materializer = ResultMaterializer()
        session_id = core.get("session_id", "default")
        if materializer.should_materialize(full_response):
            ref = materializer.materialize(
                content=full_response,
                result_type="query_result",
                title=_extract_query_title(user_input),
                session_id=session_id,
            )
            await push_result_ref("LoreKeeper", f"{ref.title}（{ref.word_count} 字）", ref.to_dict())
            logger.info(f"📄 查询结果已物化为文件链接: {ref.title}")
        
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

请用自然、亲切的语气回复用户，像创作伙伴一样帮助用户理解这些内容。"""
    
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
                await push_stream("Supervisor", chunk)
        logger.info(f"✅ 格式化完成，总长度: {len(full_response)} 字符")
        
        # 🔥 物化大结果并发送文件链接
        materializer = ResultMaterializer()
        session_id = core.get("session_id", "default")
        if materializer.should_materialize(full_response):
            ref = materializer.materialize(
                content=full_response,
                result_type="query_result",
                title=_extract_query_title(user_input),
                session_id=session_id,
            )
            await push_result_ref("LoreKeeper", f"{ref.title}（{ref.word_count} 字）", ref.to_dict())
            logger.info(f"📄 查询结果已物化为文件链接: {ref.title}")
        
        return full_response
    except Exception as e:
        logger.error(f"❌ 格式化失败: {e}", exc_info=True)
        return result  # 降级返回原始结果


async def _summarize_creation_results(results: list, user_input: str, state: AgentState) -> str:
    """总结创作结果
    
    🔥 优先展示 scratchpad 中的实际内容，而不是简单的完成提示
    🔥 修复：使用 push_stream 推送内容，确保前端能收到并保存
    """
    core = state["core"]
    
    # 🔥 优先从 scratchpad 获取实际内容
    polisher_scratchpad = core.get("polisher_scratchpad", "")
    draft_scratchpad = core.get("draft_scratchpad", "")
    architect_scratchpad = core.get("architect_scratchpad", "")
    
    # 提取成功的结果
    successful = [r for r in results if r.get("success")]
    
    if not successful:
        error_msg = "😅 创作过程中遇到了一些问题。我们一起看看哪里需要调整？"
        await push_stream("Supervisor", error_msg)
        return error_msg
    
    # 🔥 根据 scratchpad 内容决定展示什么
    response = ""
    if polisher_scratchpad:
        # 有润色稿，展示润色后的内容
        logger.info(f"📝 展示润色稿: {len(polisher_scratchpad)} 字")
        response = f"""✨ 创作完成！经过润色优化，内容如下：

---

{polisher_scratchpad}

---

总计 {len(polisher_scratchpad)} 字。你觉得效果怎么样？有需要调整的地方随时告诉我～"""
    
    elif draft_scratchpad:
        # 有初稿，展示初稿内容
        logger.info(f"📝 展示初稿: {len(draft_scratchpad)} 字")
        response = f"""✨ 创作完成！内容如下：

---

{draft_scratchpad}

---

总计 {len(draft_scratchpad)} 字。你觉得效果怎么样？有需要调整的地方随时告诉我～"""
    
    elif architect_scratchpad:
        # 有大纲，展示大纲内容
        logger.info(f"📝 展示大纲: {len(architect_scratchpad)} 字")
        response = f"""✨ 大纲设计完成！

---

{architect_scratchpad}

---

你觉得这个结构怎么样？需要调整吗？"""
    
    else:
        # 没有 scratchpad 内容，返回简单确认
        step_count = len(successful)
        logger.warning(f"⚠️ 没有 scratchpad 内容，返回简单确认（完成 {step_count} 步）")
        response = f"✨ 完成啦！我们一起完成了 {step_count} 个步骤。你觉得效果怎么样？有需要调整的地方随时告诉我～"
    
    # 🔥 推送到前端
    await push_stream("Supervisor", response)
    
    # 🔥 物化大结果并发送文件链接
    materializer = ResultMaterializer()
    session_id = core.get("session_id", "default")
    if materializer.should_materialize(response):
        result_type = "chapter_draft"
        title = "创作结果"
        if polisher_scratchpad:
            title = "润色稿"
        elif draft_scratchpad:
            title = "初稿"
        elif architect_scratchpad:
            title = "大纲"
            result_type = "outline"
        
        ref = materializer.materialize(
            content=response,
            result_type=result_type,
            title=title,
            session_id=session_id,
        )
        await push_result_ref("Ghostwriter", f"{ref.title}（{ref.word_count} 字）", ref.to_dict())
        logger.info(f"📄 创作结果已物化为文件链接: {ref.title}")
    
    return response


def _extract_query_title(user_input: str) -> str:
    """从用户输入提取查询标题"""
    # 简单启发式：取前20个字
    title = user_input.strip()[:20]
    if len(user_input) > 20:
        title += "…"
    return f"{title} 查询结果"

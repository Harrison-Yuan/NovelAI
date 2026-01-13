"""
输出流节点
生成并流式输出最终响应
"""

from typing import Dict, Any
from app.langgraph_agent.state import AgentState
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.langgraph_agent.sliding_window import get_sliding_window_manager

logger = get_logger(__name__)


async def stream_output_node(state: AgentState) -> Dict[str, Any]:
    """
    输出流节点
    
    生成最终响应并准备输出：
    - 如果有工具结果，总结执行情况
    - 如果是对话，生成回复
    - 如果有编辑操作，说明修改内容
    
    Args:
        state: 当前状态
        
    Returns:
        更新后的状态
    """
    logger.info("📤 开始生成输出...")
    
    # 使用新的状态结构
    core = state["core"]
    runtime = state["runtime"]
    metrics = state["metrics"]
    
    intent = runtime.get("intent", "chat")
    user_input = core.get("user_input", "")
    tasks = core.get("tasks", [])
    tool_results = list(core.get("task_results", {}).values())  # 从字典转为列表
    edit_operations = []  # 编辑操作已移除
    llm_response = core.get("final_output", "")
    context = core.get("novel_context") or {}  # 使用or确保不是None
    
    # 🔥 从 context_data 获取上下文（新架构）
    context_data = core.get("context_data") or {}
    recent_messages = context_data.get("recent_messages", [])
    compressed_summary = context_data.get("compressed_summary")
    
    try:
        # 🔥 提前获取 session_id，确保所有分支都能访问
        session_id = core.get("session_id", "default")
        
        # 获取 LLM（从上下文中获取模型选择，如果没有则使用默认模型）
        model = context.get('model')  # None 会使用默认模型
        llm = get_llm_provider(model)
        
        # 🔥 新增：检查是否等待用户确认（使用新状态字段）
        awaiting_confirmation = core.get("awaiting_confirmation", False)
        plan_document = core.get("plan_document")
        
        if awaiting_confirmation and plan_document:
            # 使用新状态字段展示计划
            logger.info("📋 Planning Mode: 展示计划文档（新状态）")
            
            final_output = plan_document
            
            from app.langgraph_agent.state import update_core, update_runtime
            from app.langgraph_agent.sse_helper import push_content
            
            # 推送内容到前端
            await push_content(final_output, index=1)
            
            updated_state = update_core(state, final_output=final_output)
            updated_state = update_runtime(updated_state, 
                output_buffer=[final_output],
                current_thought="等待用户确认执行计划..."
            )
            
            return updated_state
        
        # 🔥 旧逻辑：Planning Mode 检测（使用 ArtifactStore，向后兼容）
        from app.langgraph_agent.artifacts import ArtifactStore
        artifact_store = ArtifactStore()
        pending_artifact = artifact_store.get_pending(session_id)
        
        if pending_artifact and not tasks:
            # Planning Mode: 展示创作计划给用户审批
            logger.info(f"📋 Planning Mode: 展示创作计划 artifact_id={pending_artifact.artifact_id}")
            
            # 使用 Artifact 的 Markdown 格式展示
            artifact_display = pending_artifact.to_markdown()
            
            # 添加审批提示
            final_output = f"""{artifact_display}

---

📝 **请确认以上创作计划**：
- 回复「确认」或「开始」执行创作
- 回复修改建议（如"把字数改成3000"）进行调整
- 回复「取消」放弃本次创作
"""
            
            from app.langgraph_agent.state import update_core, update_runtime
            from app.langgraph_agent.sse_helper import push_content
            
            # 推送内容到前端
            await push_content(final_output, index=1)
            
            updated_state = update_core(state, final_output=final_output)
            updated_state = update_runtime(updated_state, 
                output_buffer=[final_output],
                current_thought="等待用户确认创作计划..."
            )
            
            return updated_state
        
        # 根据不同情况生成响应
        if not tasks:
            # 简单对话，直接生成回复
            logger.info("💬 生成对话回复")
            
            system_prompt = """你是一个专业的AI小说创作助手。友好、专业地回答用户的问题。

🚨 **最重要**：你只能回答与当前小说项目相关的问题。
- 如果用户询问小说中的角色、地点、事件，请引导他们使用查询功能
- 禁止使用你的通用知识（真实人物、历史事件、百科知识）
- 如果不确定，请说"请问您是想查询小说中的XXX吗？"
"""
            
            # 🔥 构建对话历史（简单对话也需要上下文）
            history_text = ""
            if recent_messages:
                for msg in recent_messages[-6:]:  # 最近3轮对话
                    role = "用户" if msg.get("role") == "user" else "助手"
                    content = msg.get("content", "")[:200]  # 限制长度
                    history_text += f"{role}: {content}\n"
            
            user_prompt = f"""对话历史:
{history_text if history_text else '(无历史)'}

当前用户: {user_input}

请回复:"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            # 使用流式调用
            output_chunks = []
            from app.langgraph_agent.sse_helper import push_content
            async for chunk in llm.stream_chat(messages, temperature=0.8, max_tokens=8192, session_id=session_id):
                output_chunks.append(chunk)
                # 🔥 实时推送 chunk 到前端
                await push_content(chunk, index=len(output_chunks))
            
            final_output = "".join(output_chunks)
            
        else:
            # 有任务执行，总结结果
            logger.debug("总结任务执行结果")
            
            # 统计执行情况
            completed = sum(1 for t in tasks if t.get("status") == "completed")
            failed = sum(1 for t in tasks if t.get("status") == "failed")
            
            # 构建结果摘要（包含工具的实际输出）
            results_summary = []
            success_count = 0
            
            for i, task in enumerate(tasks):
                status = task.get("status", "pending")
                desc = task.get("description", "未知任务")
                tool_name = task.get("tool_name", "")
                task_id = task.get("task_id", "")
                
                if status == "completed":
                    # 成功任务：展示工具输出
                    # 查找对应的工具结果（按任务ID匹配，更精确）
                    tool_output = None
                    for result in tool_results:
                        # 优先按任务ID匹配，如果没有则按工具名匹配
                        result_task_id = result.get("task_id", "")
                        if (result_task_id and result_task_id == task_id) or (not result_task_id and result.get("tool_name") == tool_name):
                            # 🔥 统一使用 message 字段
                            if result.get("message"):
                                tool_output = result.get("message")
                                logger.info(f"✅ 使用 message 字段 (长度: {len(tool_output)})")
                            elif result.get("success"):
                                tool_output = f"✅ 工具 {tool_name} 执行成功"
                                logger.warning(f"⚠️ 工具 {tool_name} 未返回 message 字段")
                            break
                    
                    # 🔥 数据来源验证
                    tool_result_data = None
                    for result in tool_results:
                        if result.get("task_id") == task_id:
                            tool_result_data = result.get("data", {})
                            break
                    
                    # 验证数据来源
                    if tool_result_data:
                        source = tool_result_data.get("source")
                        if source:
                            logger.info(f"✅ 数据来源验证通过: {source}")
                        else:
                            logger.warning(f"⚠️ 工具返回的数据缺少 source 字段")
                    
                    if tool_output:
                        results_summary.append(f"✅ {desc}\n   结果: {tool_output}")
                        success_count += 1
                        logger.debug(f"任务 {task_id} ({desc}) 的输出: {tool_output[:100]}")
                    else:
                        logger.warning(f"任务 {task_id} ({desc}) 完成但没有找到工具输出")
                        success_count += 1
                elif status == "failed":
                    # 失败任务展示关键信息
                    error = task.get("error", "未知错误")
                    results_summary.append(f"❌ 失败: {desc}\n   原因: {error}")
                else:
                    # 未执行的任务
                    results_summary.append(f"⏸️ 未执行: {desc}")
            
            # 构建最终摘要文本
            summary_parts = []
            if success_count > 0:
                summary_parts.append(f"✅ 成功完成 {success_count} 个任务")
            if results_summary:
                summary_parts.extend(results_summary)
            
            results_text = "\n".join(summary_parts)
            
            # 🔥 添加日志：检查results_text内容
            logger.info(f"📝 构建的results_text长度: {len(results_text)}")
            logger.info(f"   前200字符: {results_text[:200]}")
            
            
            # 如果有编辑操作，添加说明
            edit_text = ""
            if edit_operations:
                edit_summaries = []
                for op in edit_operations:
                    op_type = op.get("type", "unknown")
                    reasoning = op.get("reasoning", "")
                    edit_summaries.append(f"- {op_type}: {reasoning}")
                edit_text = "\n\n编辑操作:\n" + "\n".join(edit_summaries)
            
            # 构建上下文信息文本
            context_text = ""
            if context:
                work_id = context.get("work_id")
                current_chapter = context.get("current_chapter")
                
                if work_id:
                    context_text += f"\n当前作品ID: {work_id}"
                if current_chapter:
                    context_text += f"\n当前章节ID: {current_chapter}"
            
            # 生成最终响应
            system_prompt = """你是一个AI小说创作助手。根据任务执行结果生成回复。

**你必须严格遵守 memory-bank 中的所有规则！**

## 核心规则

1. **禁止使用通用知识**
   - 所有信息必须来自工具查询结果
   - 查询无结果时直接告知用户"在当前小说中未找到"
   - 禁止使用真实人物、历史事件等填充回复

2. **输出格式**
   - **严格使用 Markdown 格式输出**
   - 直接陈述结果，禁止使用"根据查询结果..."等开头语
   - 章节格式：第X章「章节标题」
   - 使用列表、标题、加粗等 Markdown 语法组织内容
   - 回复不超过500字
"""
            
            # 构建对话历史文本
            history_text = ""
            if recent_messages:
                history_text = "\n\n对话历史（最近几轮）:"
                for msg in recent_messages[-6:]:  # 只显示最近3轮对话
                    role = "用户" if msg.get("role") == "user" else "助手"
                    content = msg.get("content", "")[:100]  # 限制长度
                    history_text += f"\n{role}: {content}"
            
            user_prompt = f"""用户请求: {user_input}
{context_text}
{history_text}

任务执行结果:
{results_text}
{edit_text}

请直接回复:"""
            
            # 🔥 直接使用 context_data 中的数据（新架构，不再使用滑动窗口管理器）
            context_messages = recent_messages[-8:] if recent_messages else []
            
            # 构建消息列表
            messages = [
                Message(role="system", content=system_prompt)
            ]
            
            # 添加压缩摘要（如果有）
            summaries = [msg for msg in context_messages if msg.get("role") == "summary"]
            if summaries:
                summary_content = summaries[0].get("content", "")
                messages.append(Message(
                    role="system",
                    content=f"## 早期对话摘要\n\n{summary_content}"
                ))
                logger.info(f"📝 已添加压缩摘要 ({len(summary_content)} 字符)")
            
            # 添加最近的对话历史
            recent_messages = [msg for msg in context_messages if msg.get("role") != "summary"]
            for msg in recent_messages:
                messages.append(Message(
                    role=msg.get("role"),
                    content=msg.get("content", "")
                ))
            logger.info(f"💬 已添加 {len(recent_messages)} 条最近消息")
            
            # 添加当前请求
            messages.append(Message(role="user", content=user_prompt))
            
            # 🔥 添加 prompt size 日志以定位 token 消耗
            total_chars = len(system_prompt) + len(user_prompt)
            for msg in recent_messages:
                total_chars += len(msg.get("content", ""))
            logger.info(f"📊 输出生成 Prompt 大小:")
            logger.info(f"   - system_prompt: {len(system_prompt)} 字符")
            logger.info(f"   - user_prompt: {len(user_prompt)} 字符")
            logger.info(f"   - results_text: {len(results_text)} 字符")
            logger.info(f"   - 总计: ~{total_chars//4} tokens")
            
            # 🔥 根据任务类型动态调整温度参数
            # 查询类任务：低温度（0.1-0.3）确保数据准确性
            # 创作类任务：高温度（0.7-0.8）保持创造力
            # 其他任务：中等温度（0.5）
            query_tools = {"query_entities", "query_relationships", "query_events", "query_conflicts", "query_chapter_l1_data", "get_chapter_detail"}
            creative_tools = {"generate_content", "generate_outline", "generate_character"}
            
            # 检查任务中使用的工具类型
            tool_names = {task.get("tool_name") for task in tasks if task.get("tool_name")}
            
            if tool_names & query_tools:
                # 包含查询工具，使用低温度确保准确性
                temperature = 0.2
                logger.info(f"🌡️ 使用低温度 {temperature}（查询类任务，确保数据准确）")
            elif tool_names & creative_tools:
                # 包含创作工具，使用高温度保持创造力
                temperature = 0.8
                logger.info(f"🌡️ 使用高温度 {temperature}（创作类任务，保持创造力）")
            else:
                # 其他任务，使用中等温度
                temperature = 0.5
                logger.info(f"🌡️ 使用中等温度 {temperature}（通用任务）")
            
            # 使用流式调用
            output_chunks = []
            chunk_count = 0
            from app.langgraph_agent.sse_helper import push_content
            # 🔥 传递 session_id 以便记录 token 统计
            async for chunk in llm.stream_chat(messages, temperature=temperature, max_tokens=8192, session_id=session_id):
                output_chunks.append(chunk)
                chunk_count += 1
                # 🔥 实时推送 chunk 到前端
                await push_content(chunk, index=chunk_count)
                # 记录前5个和后5个chunk
                if chunk_count <= 5:
                    logger.debug(f"Chunk {chunk_count}: '{chunk}' (len={len(chunk)})")
            
            final_output = "".join(output_chunks)
            
            # ✅ 消息保存已由 ws_agent.py 的入口函数处理，这里不再重复保存
            # 🔥 后台异步压缩（不阻塞响应）
            try:
                import asyncio
                asyncio.create_task(_check_and_compress(session_id))
                logger.info(f"🔄 已启动后台压缩任务")
            except Exception as e:
                logger.warning(f"⚠️ 启动后台压缩任务失败: {e}")
            
            # 🔥 添加详细日志追踪截断问题
            logger.info(f"✅ 输出生成完成:")
            logger.info(f"   - 总chunks数: {len(output_chunks)}")
            logger.info(f"   - 总字符数: {len(final_output)}")
            logger.info(f"   - 前200字符: {final_output[:200]}")
            logger.info(f"   - 后200字符: {final_output[-200:]}")
            logger.info(f"   - 完整输出: {final_output}")  # 🔥 记录完整输出
        
        # 使用辅助函数更新状态
        from app.langgraph_agent.state import update_core, update_runtime, increment_llm_calls
        
        updated_state = update_core(state,
            final_output=final_output
        )
        
        updated_state = update_runtime(updated_state,
            output_buffer=output_chunks,
            current_thought="正在生成最终回复..."
        )
        
        updated_state = increment_llm_calls(updated_state)
        
        return updated_state
        
    except Exception as e:
        logger.error(f"❌ 输出生成失败: {e}")
        
        # 使用辅助函数更新错误状态
        from app.langgraph_agent.state import update_core
        
        error_output = f"抱歉，处理您的请求时遇到了问题：{str(e)}"
        
        return update_core(state,
            final_output=error_output,
            status="failed",
            error=f"输出生成失败: {str(e)}"
        )


async def _check_and_compress(session_id: str):
    """检查并压缩会话（后台异步执行，不阻塞响应）"""
    try:
        window_manager = get_sliding_window_manager()
        
        # 读取历史
        session_data = project_context.get_chat_history(session_id)
        all_messages = session_data.get("messages", [])
        
        # 分离摘要和普通消息
        regular_messages = [msg for msg in all_messages if msg.get("role") != "summary"]
        
        # 检查是否需要压缩
        should_compress, reason = await window_manager.should_compress(regular_messages)
        
        if should_compress:
            logger.info(f"🗜️  后台压缩触发: {reason}")
            await window_manager.compress_session(session_id)
            logger.info(f"✅ 后台压缩完成，下次对话将使用压缩数据")
        else:
            logger.debug(f"✅ 无需压缩: {len(regular_messages)} 条消息")
    
    except Exception as e:
        logger.warning(f"⚠️ 后台压缩失败: {e}", exc_info=True)

"""
输出流节点
生成并流式输出最终响应
"""

from typing import Dict, Any
from app.langgraph_agent.state import AgentState
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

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
    
    intent = state.get("intent", "chat")
    user_input = state.get("user_input", "")
    tasks = state.get("tasks", [])
    tool_results = state.get("tool_results", [])
    edit_operations = state.get("edit_operations", [])
    llm_response = state.get("llm_response", "")
    context = state.get("context", {})
    conversation_history = state.get("conversation_history", [])
    
    try:
        # 获取 LLM
        llm = get_llm_provider()
        
        # 根据不同情况生成响应
        if not tasks:
            # 简单对话，直接生成回复
            logger.info("💬 生成对话回复")
            
            system_prompt = """你是一个专业的AI小说创作助手。友好、专业地回答用户的问题。"""
            
            user_prompt = f"用户: {user_input}\n\n请回复:"
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            response = await llm.chat(messages, temperature=0.8, max_tokens=500)
            final_output = response.content.strip()
            
            # 将输出分成小块，用于流式推送
            output_chunks = []
            chunk_size = 20  # 每块字符数
            for i in range(0, len(final_output), chunk_size):
                output_chunks.append(final_output[i:i+chunk_size])
            
        else:
            # 有任务执行，总结结果
            logger.info("📊 总结任务执行结果")
            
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
                
                if status == "completed":
                    # 成功任务：展示工具输出
                    # 查找对应的工具结果
                    tool_output = None
                    for result in tool_results:
                        if result.get("tool_name") == tool_name:
                            # 获取工具的实际输出
                            if result.get("success") and result.get("data"):
                                data = result["data"]
                                # 对于 code_interpreter，提取 output 字段
                                if tool_name == "code_interpreter" and "output" in data:
                                    tool_output = data["output"]
                                # 对于其他工具，可以提取关键信息
                                elif isinstance(data, dict):
                                    # 尝试提取有用的信息
                                    tool_output = str(data)[:200]  # 限制长度
                            break
                    
                    if tool_output:
                        results_summary.append(f"✅ {desc}\n   结果: {tool_output}")
                        success_count += 1
                    else:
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
            system_prompt = """你是一个AI小说创作助手。根据任务执行情况和小说上下文生成友好的响应。

**绝对禁止的行为**：
1. ❌ 绝对不能编造或虚构任何工具调用的结果
2. ❌ 绝对不能说"已删除"、"已创建"、"已修改"等，除非对应的工具明确标记为"✅ 完成"
3. ❌ 绝对不能推测或假设未执行的操作的结果
4. ❌ 绝对不能描述失败任务的成功结果

**必须遵守的规则**：
1. ✅ 只能描述标记为"✅"的任务的实际结果
2. ✅ 对于标记为"❌"的任务，必须说明失败原因
3. ✅ 对于标记为"⏸️"的任务，必须说明未执行
4. ✅ 保持100%的诚实和准确性
5. ✅ 使用小说上下文信息（如果提供）来生成更准确的回复

**示例**：
如果只执行了 get_chapter_tree 和 analyze_consistency，绝对不能说"已删除章节"。
只能说"已查看章节树"和"已分析一致性"。"""
            
            # 构建对话历史文本
            history_text = ""
            if conversation_history:
                history_text = "\n\n对话历史（最近几轮）:"
                for msg in conversation_history[-6:]:  # 只显示最近3轮对话
                    role = "用户" if msg.get("role") == "user" else "助手"
                    content = msg.get("content", "")[:100]  # 限制长度
                    history_text += f"\n{role}: {content}"
            
            user_prompt = f"""用户请求: {user_input}
{context_text}
{history_text}

实际执行的任务（每个任务前的符号表示真实状态）:
{results_text}
{edit_text}

请严格按照上述任务的真实执行状态、小说上下文和对话历史生成回复，**绝对不能编造任何未执行的操作**:"""
            
            # 构建消息列表（包含对话历史）
            messages = [
                Message(role="system", content=system_prompt)
            ]
            
            # 添加对话历史（最近4轮）
            for msg in conversation_history[-8:]:
                messages.append(Message(
                    role=msg.get("role"),
                    content=msg.get("content", "")
                ))
            
            # 添加当前请求
            messages.append(Message(role="user", content=user_prompt))
            
            response = await llm.chat(messages, temperature=0.7, max_tokens=400)
            final_output = response.content.strip()
            
            # 将输出分成小块，用于流式推送
            output_chunks = []
            chunk_size = 20  # 每块字符数
            for i in range(0, len(final_output), chunk_size):
                output_chunks.append(final_output[i:i+chunk_size])
        
        logger.info(f"✅ 输出生成完成: {len(final_output)} 字符")
        
        return {
            "final_output": final_output,
            "llm_response": final_output,
            "output_chunks": output_chunks,
            "thinking": "正在生成最终回复..."
        }
        
    except Exception as e:
        logger.error(f"❌ 输出生成失败: {e}")
        
        # 生成简单的错误响应
        error_output = f"抱歉，处理您的请求时遇到了问题：{str(e)}"
        
        return {
            "final_output": error_output,
            "error": f"输出生成失败: {str(e)}"
        }


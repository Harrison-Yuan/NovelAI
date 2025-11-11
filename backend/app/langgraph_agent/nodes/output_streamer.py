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
            
            # 构建结果摘要
            results_summary = []
            for i, task in enumerate(tasks):
                status = task.get("status", "pending")
                desc = task.get("description", "未知任务")
                
                if status == "completed":
                    results_summary.append(f"✅ 任务 {i+1}: {desc}")
                elif status == "failed":
                    error = task.get("error", "未知错误")
                    results_summary.append(f"❌ 任务 {i+1}: {desc} (失败: {error})")
                else:
                    results_summary.append(f"⏸️ 任务 {i+1}: {desc} (未完成)")
            
            results_text = "\n".join(results_summary)
            
            # 如果有编辑操作，添加说明
            edit_text = ""
            if edit_operations:
                edit_summaries = []
                for op in edit_operations:
                    op_type = op.get("type", "unknown")
                    reasoning = op.get("reasoning", "")
                    edit_summaries.append(f"- {op_type}: {reasoning}")
                edit_text = "\n\n编辑操作:\n" + "\n".join(edit_summaries)
            
            # 生成最终响应
            system_prompt = """你是一个AI助手。根据任务执行情况生成友好的响应。"""
            
            user_prompt = f"""用户请求: {user_input}

执行了 {len(tasks)} 个任务:
{results_text}
{edit_text}

请生成友好的总结性回复（简洁、清晰）:"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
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


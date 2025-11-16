"""
工具执行节点
执行规划好的工具调用
"""

from typing import Dict, Any
from app.langgraph_agent.state import AgentState
from app.tools.registry import get_tool_registry
from app.langgraph_agent.context_store import context_store
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def execute_tools_node(state: AgentState) -> Dict[str, Any]:
    """
    工具执行节点
    
    执行当前任务的工具调用：
    - 获取当前任务
    - 调用相应的工具
    - 记录执行结果
    - 更新任务状态
    
    Args:
        state: 当前状态
        
    Returns:
        更新后的状态
    """
    logger.info("🔧 开始执行工具...")
    
    tasks = state.get("tasks", [])
    current_index = state.get("current_task_index", 0)
    tool_results = state.get("tool_results", [])
    context = state.get("context", {})
    
    try:
        # 检查是否有任务要执行
        if not tasks or current_index >= len(tasks):
            logger.info("没有更多任务需要执行")
            return {
                "current_task_index": current_index,
                "tool_results": tool_results
            }
        
        # 获取当前任务
        current_task = tasks[current_index]
        tool_name = current_task.get("tool_name")
        tool_args = current_task.get("tool_args", {})
        
        if not tool_name:
            logger.warning(f"任务 {current_index + 1} 没有指定工具")
            # 标记任务为失败并继续
            tasks[current_index]["status"] = "failed"
            tasks[current_index]["error"] = "未指定工具"
            return {
                "tasks": tasks,
                "current_task_index": current_index + 1,
                "tool_results": tool_results
            }
        
        logger.info(f"执行工具: {tool_name}")
        
        # 获取工具注册表
        registry = get_tool_registry()
        
        # 添加上下文信息到工具参数
        if "work_id" not in tool_args and context.get("work_id"):
            tool_args["work_id"] = context["work_id"]
        if "user_id" not in tool_args and context.get("user_id"):
            tool_args["user_id"] = context["user_id"]
        
        # 从全局存储获取 db 和 user 对象
        session_id = state.get("session_id")
        ctx = context_store.get(session_id)
        
        if "db" not in tool_args and ctx.get("db"):
            tool_args["db"] = ctx["db"]
            logger.debug(f"Injected db from context store")
        
        if "user" not in tool_args and ctx.get("user"):
            tool_args["user"] = ctx["user"]
            logger.debug(f"Injected user from context store")
        
        # 准备工具调用状态（开始执行）
        tool_call_start = {
            "tool": tool_name,
            "parameters": tool_args,
            "status": "running",
            "task_description": current_task.get("description", "")
        }
        
        # 执行工具
        result = await registry.execute(tool_name, tool_args)
        
        # 记录结果
        tool_result = {
            "task_id": current_task.get("task_id"),
            "tool_name": tool_name,
            "success": result.success,
            "data": result.data if result.success else None,
            "error": result.error if not result.success else None,
            "metadata": result.metadata
        }
        
        tool_results.append(tool_result)
        
        # 更新任务状态
        if result.success:
            tasks[current_index]["status"] = "completed"
            tasks[current_index]["result"] = result.data
            # 成功：简洁日志
            logger.info(f"✅ {tool_name} - 完成")
            tool_call_final = {
                "tool": tool_name,
                "parameters": tool_args,
                "status": "completed",
                "result": {"success": True, "data": result.data}
            }
        else:
            tasks[current_index]["status"] = "failed"
            tasks[current_index]["error"] = result.error
            # 失败：详细日志，包含任务描述和错误信息
            logger.error(f"❌ {tool_name} - 失败")
            logger.error(f"   任务: {current_task.get('description', '')}")
            logger.error(f"   错误: {result.error}")
            tool_call_final = {
                "tool": tool_name,
                "parameters": tool_args,
                "status": "failed",
                "result": {"success": False, "error": result.error}
            }
        
        # 移到下一个任务
        next_index = current_index + 1
        
        # 生成输出内容 - 成功简洁展示，失败展示详细信息
        output_chunks = []
        
        if result.success:
            # 成功：只显示工具名和状态
            output_chunks = [
                f"🔧 执行工具: **{tool_name}**",
                f"\n✅ 状态: 完成"
            ]
        else:
            # 失败：显示完整信息包括错误原因
            output_chunks = [
                f"🔧 执行工具: **{tool_name}**",
                f"\n📝 任务: {current_task.get('description', '')}",
                f"\n❌ 状态: 失败",
                f"\n❌ 错误: {result.error}"
            ]
        
        return {
            "tasks": tasks,
            "current_task_index": next_index,
            "tool_results": tool_results,
            "tool_calls": [tool_call_final],  # 工具调用记录
            "output_chunks": output_chunks,
            "thinking": f"正在执行: {tool_name}"
        }
        
    except Exception as e:
        logger.error(f"❌ 工具执行异常: {e}")
        
        # 标记当前任务为失败
        if current_index < len(tasks):
            tasks[current_index]["status"] = "failed"
            tasks[current_index]["error"] = str(e)
        
        return {
            "tasks": tasks,
            "current_task_index": current_index + 1,
            "tool_results": tool_results,
            "error": f"工具执行异常: {str(e)}"
        }


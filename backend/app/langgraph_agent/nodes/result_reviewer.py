"""
结果审查节点
审查工具执行结果，决定是否继续执行
"""

from typing import Dict, Any
from app.langgraph_agent.state import AgentState
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def review_results_node(state: AgentState) -> Dict[str, Any]:
    """
    结果审查节点
    
    审查工具执行结果：
    - 检查是否所有任务都已完成
    - 检查是否有失败的任务
    - 决定是否需要继续执行或结束
    - 准备编辑操作（如果有）
    
    Args:
        state: 当前状态
        
    Returns:
        更新后的状态
    """
    logger.info("🔍 开始审查执行结果...")
    
    tasks = state.get("tasks", [])
    current_index = state.get("current_task_index", 0)
    tool_results = state.get("tool_results", [])
    max_iterations = state.get("max_iterations", 10)
    current_iteration = state.get("current_iteration", 0)
    
    try:
        # 统计任务状态
        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.get("status") == "completed")
        failed_tasks = sum(1 for t in tasks if t.get("status") == "failed")
        pending_tasks = sum(1 for t in tasks if t.get("status") == "pending")
        
        logger.info(f"📊 任务状态: 总计={total_tasks}, 完成={completed_tasks}, 失败={failed_tasks}, 待处理={pending_tasks}")
        
        # 收集编辑操作
        edit_operations = []
        for result in tool_results:
            if result.get("success") and result.get("metadata"):
                metadata = result["metadata"]
                if "edit_operation" in metadata:
                    edit_operations.append(metadata["edit_operation"])
        
        # 增加迭代计数
        new_iteration = current_iteration + 1
        
        # 决定是否继续
        should_continue = False
        needs_replan = False
        
        # 检查是否有任务需要根据前一个任务的结果重新规划
        # 如果有任务的参数包含占位符（如"需要从...获取"），则需要重新规划
        logger.info(f"🔍 检查是否需要动态规划，待处理任务数: {pending_tasks}")
        for task in tasks:
            logger.debug(f"   任务: {task.get('description')}, 状态: {task.get('status')}")
            if task.get("status") == "pending":
                tool_args = task.get("tool_args", {})
                logger.debug(f"   参数: {tool_args}")
                # 检查参数中是否有字符串类型的占位符
                for key, value in tool_args.items():
                    if isinstance(value, str):
                        # 检查是否是描述性文本而不是实际的ID或数据
                        if any(keyword in value for keyword in ["需要", "获取", "查看", "从", "中", "的"]) and len(value) > 10:
                            needs_replan = True
                            logger.info(f"📌 检测到任务需要动态规划: {task.get('description')}, 参数 {key}={value}")
                            break
                    elif isinstance(value, list):
                        for item in value:
                            if isinstance(item, str):
                                # 检查列表中的字符串是否是描述性文本
                                if any(keyword in item for keyword in ["需要", "获取", "查看", "从", "中", "的"]) and len(item) > 10:
                                    needs_replan = True
                                    logger.info(f"📌 检测到任务需要动态规划: {task.get('description')}, 参数 {key} 包含占位符")
                                    break
                if needs_replan:
                    break
        
        # 检查是否还有待处理的任务
        if pending_tasks > 0 and new_iteration < max_iterations:
            should_continue = True
            logger.info("📌 还有待处理任务，继续执行")
        elif new_iteration >= max_iterations:
            logger.warning(f"⚠️  达到最大迭代次数 ({max_iterations})")
        else:
            logger.info("✅ 所有任务已完成或无更多任务")
        
        return {
            "current_iteration": new_iteration,
            "should_continue": should_continue,
            "needs_replan": needs_replan,
            "edit_operations": edit_operations
        }
        
    except Exception as e:
        logger.error(f"❌ 结果审查失败: {e}")
        return {
            "current_iteration": current_iteration + 1,
            "should_continue": False,
            "error": f"结果审查失败: {str(e)}"
        }


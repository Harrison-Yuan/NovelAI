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
    
    审查所有任务执行结果
    
    决定是否需要动态规划或继续执行
    """
    logger.info("📊 审查任务执行结果...")
    
    # 🔥 关键修复：检查前置任务是否失败
    if not state.get("review_passed", True):
        action = state.get("review_action")
        if action == "fail":
            reason = state.get("review_reason", "前置任务执行失败")
            logger.error(f"❌ 前置任务失败: {reason}")
            logger.info("⏹️ 停止执行后续任务")
            
            # 设置停止标志，不继续执行
            return {
                "should_continue": False,
                "needs_replan": False,
                "final_answer": f"执行失败：{reason}"
            }
    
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
        
        # 优先级 2: 失败时自动触发重新规划
        if failed_tasks > 0:
            # 收集失败任务信息
            failed_task_info = []
            for task in tasks:
                if task.get("status") == "failed":
                    failed_task_info.append({
                        "description": task.get("description"),
                        "tool_name": task.get("tool_name"),
                        "error": task.get("error")
                    })
            
            logger.warning(f"⚠️ 检测到 {failed_tasks} 个失败任务")
            for info in failed_task_info:
                logger.warning(f"   失败任务: {info['description']}")
                logger.warning(f"   错误: {info['error']}")
            
            # 检查是否已经尝试过重新规划（防止无限循环）
            # 如果当前迭代 > 1 且没有待处理任务，说明重新规划没有产生新任务，应该停止
            if current_iteration > 1 and pending_tasks == 0:
                logger.error(f"❌ 重新规划未产生新任务，停止执行")
                return {
                    "needs_replan": False,
                    "should_continue": False,
                    "current_iteration": current_iteration + 1,
                    "final_status": "failed",
                    "error": f"有 {failed_tasks} 个任务失败，重新规划未能解决问题"
                }
            
            logger.warning(f"⚠️ 触发重新规划")
            return {
                "needs_replan": True,
                "replan_reason": f"有 {failed_tasks} 个任务失败，需要调整策略重试",
                "should_continue": False,
                "current_iteration": current_iteration + 1
            }
        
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
                        # 检查是否是占位符（PLACEHOLDER）或描述性文本
                        if "PLACEHOLDER" in value or (any(keyword in value for keyword in ["需要", "获取", "查看", "从", "中", "的"]) and len(value) > 10):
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


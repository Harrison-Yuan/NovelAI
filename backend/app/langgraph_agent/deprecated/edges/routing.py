"""
条件边路由逻辑
"""

from typing import Literal
from app.langgraph_agent.state import AgentState


def should_execute_tools(state: AgentState) -> Literal["execute", "respond"]:
    """
    判断是否需要执行工具
    
    如果有任务需要执行，返回 "execute"
    否则返回 "respond"（直接响应）
    
    🔥 新增：如果正在等待用户确认（awaiting_confirmation=True），返回 "respond"
    """
    from app.core.logging_config import get_logger
    logger = get_logger(__name__)
    
    # 使用新的状态结构
    core = state["core"]
    
    # 🔥 检查是否等待用户确认（Planning Mode）
    awaiting_confirmation = core.get("awaiting_confirmation", False)
    if awaiting_confirmation:
        logger.info("🔀 路由判断: 等待用户确认计划")
        logger.info("   → 路由到: respond (展示计划)")
        return "respond"
    
    tasks = core.get("tasks", [])
    current_index = core.get("current_task_index", 0)
    
    logger.info(f"🔀 路由判断: tasks数量={len(tasks)}, current_index={current_index}")
    if tasks:
        logger.debug(f"   任务列表: {[t.get('description', t.get('tool_name', '?')) if isinstance(t, dict) else str(t) for t in tasks[:3]]}")
    
    # 检查是否还有待处理的任务
    if tasks and current_index < len(tasks):
        # 有任务要执行
        logger.info(f"   → 路由到: execute (执行工具)")
        return "execute"
    else:
        # 没有任务或已全部完成，直接响应
        logger.info(f"   → 路由到: respond (直接响应)")
        return "respond"


def should_continue(state: AgentState) -> Literal["continue", "done"]:
    """
    判断是否继续执行工具
    
    如果还有更多任务要执行，返回 "continue"
    否则返回 "done"
    """
    # 使用新的状态结构
    core = state["core"]
    runtime = state["runtime"]
    
    should_continue = runtime.get("should_continue", False)
    tasks = core.get("tasks", [])
    current_index = core.get("current_task_index", 0)
    
    # 检查是否应该继续
    if should_continue and current_index < len(tasks):
        # 还有任务要执行
        return "continue"
    else:
        # 所有任务完成或不应继续
        return "done"


"""
Task Review Node - 任务级审核节点

职责：
1. 等待用户对单个任务的审核结果
2. 处理用户的审核动作（继续/调整/跳过/终止）
3. 更新状态并决定下一步行动
"""

from typing import Dict, Any
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.context import AgentContext
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def task_review_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Task Review Node - 任务级审核节点
    
    等待用户对单个任务的审核结果，并根据用户选择更新状态
    
    用户选项：
    - continue: 继续执行下一步
    - skip: 跳过当前步骤，继续下一步
    - adjust: 调整计划（回到 Planner）
    - terminate: 终止执行
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态
    """
    logger.info("👤 Task Review: 等待用户审核任务结果...")
    
    core = state["core"]
    pending_task_index = core.get("pending_task_index", 0)
    task_review_action = core.get("task_review_action")
    
    # 检查是否已经审核过
    if task_review_action:
        logger.info(f"✅ 用户选择: {task_review_action}")
        
        # 根据用户选择更新状态
        if task_review_action == "continue":
            # 继续执行下一步
            logger.info("▶️ 继续执行下一个任务...")
            return update_core(state,
                mode="executing",
                pending_task_review=False,
                pending_task_index=None,
                task_review_action=None
            )
        
        elif task_review_action == "skip":
            # 跳过当前步骤，继续下一步
            logger.info("⏭️ 跳过当前任务，继续下一步...")
            current_index = core.get("current_step_index", 0)
            return update_core(state,
                current_step_index=current_index + 1,
                mode="executing",
                pending_task_review=False,
                pending_task_index=None,
                task_review_action=None
            )
        
        elif task_review_action == "adjust":
            # 调整计划（回到 Planner）
            logger.info("🔄 用户要求调整计划...")
            return update_core(state,
                mode="adjusting_plan",
                pending_task_review=False,
                pending_task_index=None,
                task_review_action=None
            )
        
        elif task_review_action == "terminate":
            # 终止执行
            logger.info("🛑 用户终止执行...")
            return update_core(state,
                mode="terminated",
                status="completed",
                pending_task_review=False,
                pending_task_index=None,
                task_review_action=None,
                final_output="用户终止了任务执行"
            )
    
    # 如果还没有审核结果，保持等待状态
    logger.info("⏸️ 等待用户审核...")
    return state


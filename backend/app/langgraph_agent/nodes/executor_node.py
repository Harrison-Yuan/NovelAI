"""
Executor Node - 纯调度器（Dispatcher Only）

🔥 修复后职责（只做调度，不执行 Subagent）：
1. 检查当前步骤索引
2. 推送任务进度（只推一次）
3. 返回状态，由 Graph 路由决定下一步

Subagent 执行由 graph.py 中的 sub_*_node 负责
"""

from typing import Dict, Any
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.mode_manager import ModeManager
from app.langgraph_agent.state import WorkMode
# 🔥 工具结果压缩器
from app.langgraph_agent.tool_result_compressor import compress_all_results_to_md

# SSE 事件推送
from app.langgraph_agent.sse_helper import push_task_progress
from app.core.logging_config import get_logger
from app.core.log_utils import truncate_string

logger = get_logger(__name__)


def prepare_subagent_context(
    state: AgentState,
    current_step: Dict[str, Any],
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    准备 Subagent 执行所需的上下文
    
    🔥 这个函数现在由 graph.py 的 sub_*_node 调用
    🔥 使用压缩后的工具结果减少 token 消耗
    
    Args:
        state: 当前状态
        current_step: 当前步骤
        runtime: 运行时上下文
        
    Returns:
        Subagent 上下文字典
    """
    core = state["core"]
    
    # 🔥 压缩之前的执行结果为 MD 格式
    previous_results = core.get("subagent_results", [])
    previous_results_md = compress_all_results_to_md(previous_results) if previous_results else ""
    
    context = {
        "work_id": core.get("work_id"),
        "user_id": core.get("user_id"),
        "session_id": core.get("session_id"),
        "novel_context": core.get("novel_context", {}),
        
        # 运行时资源
        "db": runtime.context.db,
        "user": runtime.context.user,
        
        # 步骤要求的上下文
        "required_context": current_step.get("requires_context", []),
        
        # 🔥 压缩后的之前步骤结果（MD 格式）
        "previous_results": previous_results,  # 原始数据（向后兼容）
        "previous_results_md": previous_results_md,  # 🔥 压缩后的 MD
        
        # 对话历史
        "context_data": core.get("context_data", {}),
    }
    
    return context


async def executor_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Executor Node - 纯调度器
    
    🔥 修复后架构：只负责调度和进度推送，不执行 Subagent
    
    流程：
    1. 检查计划是否批准
    2. 首次进入时切换到 EXECUTION 模式
    3. 检查是否所有步骤完成
    4. 推送当前步骤进度
    5. 返回状态（不执行 subagent，由路由决定）
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态
    """
    logger.info("🎯 Executor Node: 调度器启动...")
    
    core = state["core"]
    
    # 检查计划是否已批准
    plan_approved = core.get("plan_approved", False)
    mode = core.get("mode", "")
    
    if mode == "awaiting_approval" and not plan_approved:
        logger.info("⏸️ 计划尚未批准，等待中...")
        return state
    
    # 获取计划和当前索引
    high_level_plan = core.get("high_level_plan", [])
    current_step_index = core.get("current_step_index", 0)
    
    # 🔥 首次进入 EXECUTION 阶段时切换模式
    if current_step_index == 0 and mode != "execution":
        await ModeManager.transition_to(WorkMode.EXECUTION, "计划已确认，开始自动执行")
        
        state = update_core(state,
            mode="execution",
            work_mode=WorkMode.EXECUTION.value,
            phase_summary=f"正在执行 {len(high_level_plan)} 个步骤..."
        )
        core = state["core"]
        logger.info(f"🚀 进入 EXECUTION 模式，共 {len(high_level_plan)} 步")
    
    # 检查是否所有步骤都已完成
    if current_step_index >= len(high_level_plan):
        logger.info("✅ 所有步骤已完成，即将进入 REVIEW 阶段")
        
        # 切换到 REVIEW 模式
        await ModeManager.transition_to(WorkMode.REVIEW, "执行完成，等待审核")
        
        return update_runtime(state,
            plan_completed=True,
            current_subagent=None
        )
    
    # 获取当前步骤信息
    current_step = high_level_plan[current_step_index]
    step_type = current_step.get("type", "query")
    objective = current_step.get("objective", current_step.get("description", ""))
    feedback_level = current_step.get("feedback_level", "progress")
    
    logger.info(f"📋 当前步骤 {current_step_index + 1}/{len(high_level_plan)}: [{step_type}] {truncate_string(objective, 80)}")
    
    # 🔥 推送任务进度（只在这里推一次）
    if feedback_level != "silent":
        await push_task_progress(
            step_index=current_step_index,
            step=current_step,
            total_steps=len(high_level_plan)
        )
    
    # 🔥 不执行 Subagent，只更新状态
    # Subagent 执行由 graph.py 的 sub_*_node 负责
    return update_runtime(state,
        current_subagent=step_type,
        plan_completed=False
    )

"""
Loop Manager Node - 回滚控制节点

职责：
1. 处理用户拒绝或修改请求
2. 重置执行状态，准备重新规划
3. 管理重试次数

触发条件：
- human_review 返回 "rejected"
- 用户要求修改计划
"""

from typing import Dict, Any
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.sse_helper import push_status
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# 最大重试次数
MAX_RETRIES = 3


async def loop_manager_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Loop Manager Node - 回滚控制节点
    
    处理用户拒绝或修改请求，重置状态准备重新规划。
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态，准备进入 planner
    """
    logger.info("🔄 Loop Manager Node: 处理回滚请求...")
    
    core = state["core"]
    metrics = state.get("metrics", {})
    
    # 获取当前重试次数
    retry_count = metrics.get("retry_count", 0)
    review_feedback = core.get("review_feedback", "")
    
    logger.info(f"📊 当前重试次数: {retry_count}/{MAX_RETRIES}")
    
    # 检查是否超过重试次数
    if retry_count >= MAX_RETRIES:
        logger.warning(f"⚠️ 超过最大重试次数 ({MAX_RETRIES})，终止执行")
        
        await push_status("error", "重试次数过多，请重新描述您的需求")
        
        return update_core(state,
            final_output="抱歉，多次尝试后仍无法满足您的要求。请重新描述您的需求，我会尽力帮助您。",
            mode="error"
        )
    
    # 推送状态
    await push_status("replanning", f"正在根据您的反馈重新规划... ({retry_count + 1}/{MAX_RETRIES})")
    
    # 重置执行状态，保留用户反馈
    updated_state = update_core(state,
        # 清空之前的规划结果
        high_level_plan=[],
        current_step_index=0,
        subagent_results=[],
        
        # 保留用户反馈，供 planner 参考
        user_feedback=review_feedback,
        
        # 重置审核状态
        review_status="pending",
        review_required=True,
        plan_approved=False,
        
        # 更新模式
        mode="replanning"
    )
    
    # 更新重试计数
    updated_state["metrics"] = {
        **metrics,
        "retry_count": retry_count + 1
    }
    
    logger.info("✅ 状态已重置，准备重新规划")
    
    return updated_state


def should_continue_or_abort(state: AgentState) -> str:
    """
    判断是否继续重试或终止
    
    用于 graph 的条件边
    
    Returns:
        "planner" | "end"
    """
    metrics = state.get("metrics", {})
    retry_count = metrics.get("retry_count", 0)
    
    if retry_count >= MAX_RETRIES:
        logger.info("❌ 超过重试次数，终止")
        return "end"
    else:
        logger.info("🔄 继续重新规划")
        return "planner"

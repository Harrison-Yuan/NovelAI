"""
LangGraph Agent 主图 - 新架构 (5 节点 + Subagent Loop)

架构：
Planner → Executor → [Subagent Loop] → Human Review → Applier → END

节点说明：
1. Planner: 战略规划，生成 high_level_plan
2. Executor: 调度器，循环执行 Subagent
3. Human Review: 人工审核
4. Applier: 应用变更和生成响应
"""

from langgraph.graph import StateGraph, END
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.nodes import (
    planner_node,
    executor_node,
    human_review_node,
    applier_node,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 全局状态图实例
_agent_graph = None


def should_continue_executor_loop(state: AgentState) -> str:
    """
    判断 Executor 是否需要继续执行下一个步骤
    
    Returns:
        - "continue": 继续执行下一个 Subagent
        - "done": 所有步骤完成，进入 Human Review
    """
    core = state["core"]
    current_index = core.get("current_step_index", 0)
    plan = core.get("high_level_plan", [])
    
    if current_index >= len(plan):
        logger.info(f"✅ 所有 {len(plan)} 个步骤已完成")
        return "done"
    else:
        logger.info(f"📌 执行步骤 {current_index + 1}/{len(plan)}")
        return "continue"


def should_apply_or_replan(state: AgentState) -> str:
    """
    判断 Human Review 结果
    
    Returns:
        - "approved": 用户批准，应用结果
        - "modified": 用户修改后批准，应用修改后的结果
        - "rejected": 用户拒绝，重新规划
    """
    core = state["core"]
    review_status = core.get("review_status", "pending")
    
    logger.info(f"👤 Human Review 结果: {review_status}")
    
    if review_status in ["approved", "modified"]:
        return review_status
    elif review_status == "rejected":
        return "rejected"
    else:
        # 默认批准（如果没有审核要求）
        review_required = core.get("review_required", True)
        if not review_required:
            logger.info("📝 跳过审核，自动批准")
            return "approved"
        return "approved"


def create_agent_graph():
    """
    创建新架构的 LangGraph Agent 状态图
    
    Returns:
        编译后的状态图
    """
    logger.info("🔧 创建 LangGraph Agent 状态图（新架构）...")
    
    # 创建状态图
    workflow = StateGraph(
        state_schema=AgentState,
        context_schema=AgentContext
    )
    
    # ========== 1. 添加节点 ==========
    workflow.add_node("planner", planner_node)
    workflow.add_node("executor", executor_node)
    workflow.add_node("human_review", human_review_node)
    workflow.add_node("applier", applier_node)
    
    logger.info("   添加节点: planner, executor, human_review, applier")
    
    # ========== 2. 设置入口点 ==========
    workflow.set_entry_point("planner")
    logger.info("   入口点: planner")
    
    # ========== 3. 添加边 ==========
    
    # Planner → Executor
    workflow.add_edge("planner", "executor")
    logger.info("   边: planner → executor")
    
    # Executor → [Loop or Human Review]
    workflow.add_conditional_edges(
        "executor",
        should_continue_executor_loop,
        {
            "continue": "executor",  # 继续 Subagent Loop
            "done": "human_review"   # 所有步骤完成
        }
    )
    logger.info("   条件边: executor → [continue: executor | done: human_review]")
    
    # Human Review → [Applier or Replan]
    workflow.add_conditional_edges(
        "human_review",
        should_apply_or_replan,
        {
            "approved": "applier",
            "modified": "applier",
            "rejected": "planner"  # 重新规划
        }
    )
    logger.info("   条件边: human_review → [approved/modified: applier | rejected: planner]")
    
    # Applier → END
    workflow.add_edge("applier", END)
    logger.info("   边: applier → END")
    
    # ========== 4. 编译状态图 ==========
    compiled_graph = workflow.compile(
        checkpointer=None,  # 暂不使用 checkpointer
        debug=True
    )
    
    logger.info("✅ LangGraph Agent 状态图创建完成（新架构）")
    logger.info(f"   节点数: 4 个 (planner, executor, human_review, applier)")
    logger.info(f"   架构: Planner → Executor Loop → Human Review → Applier")
    
    return compiled_graph


def get_agent_graph():
    """
    获取全局状态图实例（单例模式）
    
    Returns:
        编译后的状态图
    """
    global _agent_graph
    
    if _agent_graph is None:
        _agent_graph = create_agent_graph()
    
    return _agent_graph

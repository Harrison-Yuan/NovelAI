"""
LangGraph Agent Main Graph

新的 4 节点架构：
Planner → Executor → Human Review → Applier

三流架构支持：
- Plan Stream: interrupt_before=['executor'] 实现计划审批
- Thought Stream: Subagent 内部思考过程
- Content Stream: LLM token 流
"""

from typing import Dict, Any, Literal
from langgraph.graph import StateGraph, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.memory import MemorySaver  # 🔥 新增：Checkpointer

from app.langgraph_agent.state import AgentState
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.nodes import (
    planner_node,
    executor_node,
    human_review_node,
    applier_node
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


def create_agent_graph() -> CompiledStateGraph:
    """
    创建并编译 LangGraph Agent 主图
    
    三流架构支持：
    - 使用 MemorySaver checkpointer 支持 interrupt
    - interrupt_before=['executor'] 在执行前暂停，等待计划批准
    
    Returns:
        编译后的 StateGraph
    """
    logger.info("🔧 创建 Agent Graph（4节点架构 + Interrupt）...")
    
    # 1. 创建 StateGraph
    workflow = StateGraph(
        state_schema=AgentState,
        context_schema=AgentContext
    )
    
    # 2. 添加节点
    workflow.add_node("planner", planner_node)
    workflow.add_node("executor", executor_node)
    workflow.add_node("human_review", human_review_node)
    workflow.add_node("applier", applier_node)
    
    # 3. 设置入口点
    workflow.set_entry_point("planner")
    
    # 4. 添加边
    # Planner → Executor
    workflow.add_edge("planner", "executor")
    
    # Executor → (继续循环 / 人工审核)
    workflow.add_conditional_edges(
        "executor",
        should_continue_executor_loop,
        {
            "continue": "executor",
            "done": "human_review"
        }
    )
    
    # Human Review → (批准/修改 → Applier, 拒绝 → Planner)
    workflow.add_conditional_edges(
        "human_review",
        should_apply_or_replan,
        {
            "approved": "applier",
            "modified": "applier",
            "rejected": "planner"
        }
    )
    
    # Applier → END
    workflow.add_edge("applier", END)
    
    # 5. 编译（🔥 启用 interrupt 机制）
    compiled_graph = workflow.compile(
        checkpointer=MemorySaver(),  # 🔥 使用内存 checkpointer（开发环境）
        interrupt_before=["executor"],  # 🔥 在 executor 前暂停，等待计划批准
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

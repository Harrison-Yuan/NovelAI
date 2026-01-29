"""
LangGraph Agent 节点 - 三阶段模式 (PLANNING → EXECUTION → REVIEW)
"""

# 管理层节点
from app.langgraph_agent.nodes.intent_router_node import intent_router_node, get_next_node
from app.langgraph_agent.nodes.output_node import output_node
from app.langgraph_agent.nodes.planner_node import planner_node
from app.langgraph_agent.nodes.executor_node import executor_node
from app.langgraph_agent.nodes.human_review_node import human_review_node
from app.langgraph_agent.nodes.loop_manager_node import loop_manager_node, should_continue_or_abort
from app.langgraph_agent.nodes.applier_node import applier_node
# 🔥 三阶段模式：移除 task_review_node（不再逐步审核）
# from app.langgraph_agent.nodes.task_review_node import task_review_node

__all__ = [
    # 管理层
    "intent_router_node",
    "get_next_node",
    "output_node",
    "planner_node",
    "executor_node",
    "human_review_node",
    "loop_manager_node",
    "should_continue_or_abort",
    "applier_node",
    # "task_review_node",  # 🔥 已移除
]


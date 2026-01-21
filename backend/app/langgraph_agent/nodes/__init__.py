"""
LangGraph Agent 节点
"""

# ✅ 阶段1+2+3+4重构：统一节点
from app.langgraph_agent.nodes.understand_context import understand_context_node
from app.langgraph_agent.nodes.analyze_and_plan import analyze_and_plan_node
from app.langgraph_agent.nodes.validate_and_review import validate_and_review_node
from app.langgraph_agent.nodes.reflect_and_improve import reflect_and_improve_node

# 核心执行节点
from app.langgraph_agent.nodes.tool_executor import execute_tools_node
from app.langgraph_agent.nodes.output_streamer import stream_output_node

# 🆕 新架构节点
from app.langgraph_agent.nodes.executor_node import executor_node
from app.langgraph_agent.nodes.human_review_node import human_review_node
from app.langgraph_agent.nodes.applier_node import applier_node

__all__ = [
    # 旧节点（保留以兼容）
    "understand_context_node",
    "analyze_and_plan_node",
    "execute_tools_node",
    "validate_and_review_node",
    "stream_output_node",
    "reflect_and_improve_node",
    
    # 新节点
    "executor_node",
    "human_review_node",
    "applier_node",
]

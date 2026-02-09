"""
LangGraph Agent 节点 - Supervisor 架构 (层级主管模式)

🔥 激进改造：删除 Planner、Executor、Loop_Manager
   只保留 Supervisor 作为唯一的大脑
"""

# 入口层节点
from app.langgraph_agent.nodes.intent_router_node import intent_router_node, get_next_node

# 核心层节点（唯一大脑）
from app.langgraph_agent.nodes.supervisor_node import supervisor_node, route_supervisor

# 专家层节点（4个 Workers）
from app.langgraph_agent.nodes.lore_keeper_node import lore_keeper_node
from app.langgraph_agent.nodes.ghostwriter_node import ghostwriter_node
from app.langgraph_agent.nodes.architect_node import architect_node
from app.langgraph_agent.nodes.polisher_node import polisher_node

# 交互层节点
from app.langgraph_agent.nodes.human_review_node import human_review_node
from app.langgraph_agent.nodes.applier_node import applier_node

# 输出层节点
from app.langgraph_agent.nodes.output_node import output_node


__all__ = [
    # 入口层
    "intent_router_node",
    "get_next_node",
    
    # 核心层（唯一大脑）
    "supervisor_node",
    "route_supervisor",
    
    # 专家层（4个 Workers）
    "lore_keeper_node",
    "ghostwriter_node",
    "architect_node",
    "polisher_node",
    
    # 交互层
    "human_review_node",
    "applier_node",
    
    # 输出层
    "output_node",
]

"""
LangGraph Agent 节点 - Supervisor + 子图架构

🔥 架构升级：4 个 Worker 节点现在是独立的 LangGraph 子图
   子图的 State Transform 包装器已移至 graph.py
   此处只保留非 Worker 节点的导出
"""

# 入口层节点
from app.langgraph_agent.nodes.intent_router_node import intent_router_node, get_next_node

# 核心层节点（唯一大脑）
from app.langgraph_agent.nodes.supervisor_node import supervisor_node, route_supervisor

# 交互层节点
from app.langgraph_agent.nodes.human_review_node import human_review_node
from app.langgraph_agent.nodes.applier_node import applier_node

# 输出层节点
from app.langgraph_agent.nodes.output_node import output_node

# ❌ 已移除：4 个 Worker 中间包装节点
# 它们已被 graph.py 中的 state-transform 包装器替代
# from app.langgraph_agent.nodes.lore_keeper_node import lore_keeper_node
# from app.langgraph_agent.nodes.ghostwriter_node import ghostwriter_node
# from app.langgraph_agent.nodes.architect_node import architect_node
# from app.langgraph_agent.nodes.polisher_node import polisher_node


__all__ = [
    # 入口层
    "intent_router_node",
    "get_next_node",
    
    # 核心层（唯一大脑）
    "supervisor_node",
    "route_supervisor",
    
    # 交互层
    "human_review_node",
    "applier_node",
    
    # 输出层
    "output_node",
]

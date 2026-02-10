"""
Subagent 子图模块 - 四个专家子图

🔥 架构升级：每个 Subagent 现在是独立的 LangGraph StateGraph
   - LoreKeeper:  ReAct 模式 (plan → execute → observe)
   - Architect:   Linear Chain (analyze → design)
   - Ghostwriter: Reflection (draft → critic ⇄ refine)
   - Polisher:    Linear Chain (analyze → rewrite → safety_check)
"""

# 子图状态定义
from app.langgraph_agent.subagents.states import (
    LoreKeeperState,
    ArchitectState,
    GhostwriterState,
    PolisherState,
)

# 子图工厂函数
from app.langgraph_agent.subagents.lore_keeper_subagent import get_lore_keeper_graph
from app.langgraph_agent.subagents.architect_subagent import get_architect_graph
from app.langgraph_agent.subagents.ghostwriter_subagent import get_ghostwriter_graph
from app.langgraph_agent.subagents.polisher_subagent import get_polisher_graph

__all__ = [
    # 子图状态
    "LoreKeeperState",
    "ArchitectState",
    "GhostwriterState",
    "PolisherState",
    
    # 子图工厂
    "get_lore_keeper_graph",
    "get_architect_graph",
    "get_ghostwriter_graph",
    "get_polisher_graph",
]

"""
Subagent 子图模块 - 四个专家子图

🔥 目录结构：每个子图一个独立目录（graph.py + nodes.py + prompts.py）
   - lore_keeper/: ReAct 模式 (plan → execute → observe)
   - architect/:   Linear Chain (analyze → design)
   - ghostwriter/: Reflection (draft → critic ⇄ refine)
   - polisher/:    Linear Chain (analyze_style → rewrite → safety_check)
"""

# 子图状态定义
from app.langgraph_agent.subagents.states import (
    LoreKeeperState,
    ArchitectState,
    GhostwriterState,
    PolisherState,
)

# 子图工厂函数（从子目录导入）
from app.langgraph_agent.subagents.lore_keeper import get_lore_keeper_graph
from app.langgraph_agent.subagents.architect import get_architect_graph
from app.langgraph_agent.subagents.ghostwriter import get_ghostwriter_graph
from app.langgraph_agent.subagents.polisher import get_polisher_graph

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

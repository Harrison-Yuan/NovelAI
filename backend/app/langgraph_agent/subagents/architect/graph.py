"""
Architect 子图定义 - Linear Chain

拓扑：analyze → design → END
"""

from langgraph.graph import StateGraph, END, START
from app.langgraph_agent.subagents.states import ArchitectState
from app.langgraph_agent.subagents.architect.nodes import analyze_node, design_node
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def create_architect_graph():
    """创建 Architect 子图 - Linear Chain"""
    builder = StateGraph(ArchitectState)

    builder.add_node("analyze", analyze_node)
    builder.add_node("design", design_node)

    builder.add_edge(START, "analyze")
    builder.add_edge("analyze", "design")
    builder.add_edge("design", END)

    compiled = builder.compile()
    logger.info("✅ Architect 子图创建完成 (Linear Chain: analyze → design)")
    return compiled


_architect_graph = None


def get_architect_graph():
    """获取 Architect 子图实例（单例）"""
    global _architect_graph
    if _architect_graph is None:
        _architect_graph = create_architect_graph()
    return _architect_graph

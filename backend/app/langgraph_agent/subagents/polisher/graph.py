"""
Polisher 子图定义 - Linear Chain

拓扑：analyze_style → rewrite → safety_check → END
"""

from langgraph.graph import StateGraph, END, START
from app.langgraph_agent.subagents.states import PolisherState
from app.langgraph_agent.subagents.polisher.nodes import (
    analyze_style_node, rewrite_node, safety_check_node
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def create_polisher_graph():
    """创建 Polisher 子图 - Linear Chain"""
    builder = StateGraph(PolisherState)

    builder.add_node("analyze_style", analyze_style_node)
    builder.add_node("rewrite", rewrite_node)
    builder.add_node("safety_check", safety_check_node)

    builder.add_edge(START, "analyze_style")
    builder.add_edge("analyze_style", "rewrite")
    builder.add_edge("rewrite", "safety_check")
    builder.add_edge("safety_check", END)

    compiled = builder.compile()
    logger.info("✅ Polisher 子图创建完成 (Linear: analyze_style → rewrite → safety_check)")
    return compiled


_polisher_graph = None


def get_polisher_graph():
    """获取 Polisher 子图实例（单例）"""
    global _polisher_graph
    if _polisher_graph is None:
        _polisher_graph = create_polisher_graph()
    return _polisher_graph

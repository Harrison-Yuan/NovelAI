"""
Polisher 子图定义 - Linear Chain

拓扑：analyze_style → rewrite → END
"""

from langgraph.graph import StateGraph, END, START
from app.langgraph_agent.subagents.states import PolisherState
from app.langgraph_agent.subagents.polisher.nodes import (
    analyze_style_node, rewrite_node
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def create_polisher_graph():
    """创建 Polisher 子图 - Linear Chain"""
    builder = StateGraph(PolisherState)

    builder.add_sequence([
        ("analyze_style", analyze_style_node),
        ("rewrite", rewrite_node),
    ])
    builder.add_edge(START, "analyze_style")
    builder.add_edge("rewrite", END)

    compiled = builder.compile()
    logger.info("✅ Polisher 子图创建完成 (analyze_style → rewrite)")
    return compiled


def get_polisher_graph():
    """获取 Polisher 子图实例

    🔥 每次创建新实例，确保代码修改立即生效
    """
    return create_polisher_graph()

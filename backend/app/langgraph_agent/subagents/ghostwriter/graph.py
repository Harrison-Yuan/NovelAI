"""
Ghostwriter 子图定义 - 直出模式

拓扑：draft → output

🔥 简化说明：
- 移除 critic-refine 循环（同模型自评效果有限，且增加 3-4x 延迟）
- 质量把控交给 human_review（用户审核细纲）和 Polisher（可选润色）
"""

from langgraph.graph import StateGraph, END, START
from app.langgraph_agent.subagents.states import GhostwriterState
from app.langgraph_agent.subagents.ghostwriter.nodes import (
    draft_node, output_node
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def create_ghostwriter_graph():
    """创建 Ghostwriter 子图 - 直出模式（draft → output）"""
    builder = StateGraph(GhostwriterState)

    builder.add_node("draft", draft_node)
    builder.add_node("output", output_node)

    builder.add_edge(START, "draft")
    builder.add_edge("draft", "output")
    builder.add_edge("output", END)

    compiled = builder.compile()
    logger.info("✅ Ghostwriter 子图创建完成 (直出: draft → output)")
    return compiled


_ghostwriter_graph = None


def get_ghostwriter_graph():
    """获取 Ghostwriter 子图实例（单例）"""
    global _ghostwriter_graph
    if _ghostwriter_graph is None:
        _ghostwriter_graph = create_ghostwriter_graph()
    return _ghostwriter_graph

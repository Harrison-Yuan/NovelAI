"""
Ghostwriter 子图定义 - Reflection 模式

拓扑：draft → critic → [refine → critic] → output

🔥 恢复 critic-refine 循环：
- 确保生成内容符合字数要求（3000字左右）
- 质量评分机制（6维度评分）
- 最多3轮迭代优化
- 评分>=85分或达到最大迭代次数后输出
"""

from langgraph.graph import StateGraph, END, START
from app.langgraph_agent.subagents.states import GhostwriterState
from app.langgraph_agent.subagents.ghostwriter.nodes import (
    draft_node, critic_node, refine_node, output_node, should_refine
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def create_ghostwriter_graph():
    """创建 Ghostwriter 子图 - Reflection 模式（draft → critic → refine → output）"""
    builder = StateGraph(GhostwriterState)

    builder.add_node("draft", draft_node)
    builder.add_node("critic", critic_node)
    builder.add_node("refine", refine_node)
    builder.add_node("output", output_node)

    builder.add_edge(START, "draft")
    builder.add_edge("draft", "critic")
    builder.add_conditional_edges(
        "critic",
        should_refine,
        {
            "refine": "refine",
            "output": "output"
        }
    )
    builder.add_edge("refine", "critic")
    builder.add_edge("output", END)

    compiled = builder.compile()
    logger.info("✅ Ghostwriter 子图创建完成 (Reflection: draft → critic → refine → output)")
    return compiled


_ghostwriter_graph = None


def get_ghostwriter_graph():
    """获取 Ghostwriter 子图实例（单例）"""
    global _ghostwriter_graph
    if _ghostwriter_graph is None:
        _ghostwriter_graph = create_ghostwriter_graph()
    return _ghostwriter_graph

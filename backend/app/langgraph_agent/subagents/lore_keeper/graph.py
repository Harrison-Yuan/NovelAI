"""
LoreKeeper 子图定义 - ReAct 模式

拓扑：plan → execute_tool → observe → (needs_more?) → plan ↩ / output
"""

from langgraph.graph import StateGraph, END, START
from app.langgraph_agent.subagents.states import LoreKeeperState
from app.langgraph_agent.subagents.lore_keeper.nodes import (
    plan_node, execute_tool_node, observe_node, output_node, should_continue
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def create_lore_keeper_graph():
    """创建 LoreKeeper 子图 - ReAct 模式"""
    builder = StateGraph(LoreKeeperState)

    builder.add_node("plan", plan_node)
    builder.add_node("execute_tool", execute_tool_node)
    builder.add_node("observe", observe_node)
    builder.add_node("output", output_node)

    builder.add_edge(START, "plan")
    builder.add_edge("plan", "execute_tool")
    builder.add_edge("execute_tool", "observe")
    builder.add_conditional_edges("observe", should_continue, {"plan": "plan", "output": "output"})
    builder.add_edge("output", END)

    compiled = builder.compile()
    logger.info("✅ LoreKeeper 子图创建完成 (ReAct: plan → execute → observe ⇄ plan → output)")
    return compiled


_lore_keeper_graph = None


def get_lore_keeper_graph():
    """获取 LoreKeeper 子图实例（单例）"""
    global _lore_keeper_graph
    if _lore_keeper_graph is None:
        _lore_keeper_graph = create_lore_keeper_graph()
    return _lore_keeper_graph

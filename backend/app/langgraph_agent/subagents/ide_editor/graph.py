"""
IDEEditor Subagent - 子图定义

拓扑：plan_edit → execute_write → verify_write → output_node

设计铁律：
- 此子图不调用任何 LLM（纯 Python 执行层）
- 所有输入来自主图注入（content、chapter_id、project_path 等）
- 错误恢复在 execute_write 内部闭环完成
- 结果通过 IDEEditorState 回写主图 ide_editor_scratchpad
"""

from langgraph.graph import StateGraph, END, START
from app.langgraph_agent.subagents.states import IDEEditorState
from app.langgraph_agent.subagents.ide_editor.nodes import (
    plan_edit_node,
    execute_write_node,
    verify_write_node,
    output_node,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def create_ide_editor_graph():
    """
    创建 IDEEditor 子图

    拓扑（全 Python，无 LLM）：
        START → plan_edit → execute_write → verify_write → output → END
    """
    builder = StateGraph(IDEEditorState)

    builder.add_node("plan_edit", plan_edit_node)
    builder.add_node("execute_write", execute_write_node)
    builder.add_node("verify_write", verify_write_node)
    builder.add_node("output", output_node)

    builder.add_edge(START, "plan_edit")
    builder.add_edge("plan_edit", "execute_write")
    builder.add_edge("execute_write", "verify_write")
    builder.add_edge("verify_write", "output")
    builder.add_edge("output", END)

    compiled = builder.compile()
    logger.info("✅ IDEEditor 子图创建完成 (plan_edit → execute_write → verify_write → output)")
    return compiled


_ide_editor_graph = None


def get_ide_editor_graph():
    """获取 IDEEditor 子图实例（单例）"""
    global _ide_editor_graph
    if _ide_editor_graph is None:
        _ide_editor_graph = create_ide_editor_graph()
    return _ide_editor_graph

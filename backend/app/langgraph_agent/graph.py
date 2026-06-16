"""
LangGraph Agent Graph - 单核 Agent + 原子工具架构 (v3)

架构对比:
- v2: intent_router → Supervisor → 5xWorker子图 → human_review → output (11节点)
- v3: START → agent_node (单LLM + 工具使用循环) → END (2节点)

核心改动:
1. 删除 intent_router、Supervisor、5个 Worker 子图、human_review、applier
2. 单 agent_node: LLM 自主决策 + 工具调用循环
3. ask_user 通过 LangGraph interrupt() 实现 human-in-the-loop
4. 工具从 ~40 个精简为 6 个原子工具 (glob/grep/read/write/search/ask_user)
5. 项目上下文注入 System Prompt，无需 context_prefiller
"""

from langgraph.graph import StateGraph, END, START
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from app.langgraph_agent.state import AgentState
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.nodes.agent_node import agent_node
from app.langgraph_agent.sse import push_content
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 全局实例
_agent_graph = None
_checkpointer = None
_checkpointer_conn = None


async def initialize_checkpointer():
    """初始化 checkpointer"""
    global _checkpointer, _checkpointer_conn

    if _checkpointer is not None:
        return

    import aiosqlite

    from app.services.project.project_context import project_context
    from app.services.summary.storage_config import StorageConfig

    if project_context.is_project_open():
        project_path = project_context.get_project_path()
        conn_string = str(StorageConfig.get_checkpoint_db_path(project_path))
    else:
        from pathlib import Path
        temp_path = Path.home() / ".novelai" / "temp" / "checkpoints"
        temp_path.mkdir(parents=True, exist_ok=True)
        conn_string = str(temp_path / "agent.db")

    _checkpointer_conn = await aiosqlite.connect(conn_string)
    serializer = JsonPlusSerializer()
    _checkpointer = AsyncSqliteSaver(_checkpointer_conn, serde=serializer)
    await _checkpointer.setup()
    logger.info(f"✅ Checkpointer 初始化: {conn_string}")


async def cleanup_checkpointer():
    """清理 checkpointer"""
    global _checkpointer, _checkpointer_conn
    if _checkpointer_conn:
        await _checkpointer_conn.close()
        _checkpointer_conn = None
        _checkpointer = None
        logger.info("✅ Checkpointer 已清理")


def get_checkpointer_sync():
    """获取 checkpointer 实例（同步）"""
    global _checkpointer
    if _checkpointer is None:
        raise RuntimeError("Checkpointer 未初始化")
    return _checkpointer


async def get_checkpointer() -> AsyncSqliteSaver:
    """获取 checkpointer 实例（异步）"""
    return get_checkpointer_sync()


def reset_checkpointer():
    """重置 checkpointer"""
    global _checkpointer
    _checkpointer = None


# ==================== 输出节点 ====================

async def output_node(state: AgentState, runtime) -> dict:
    """输出节点 - SSE 推送最终结果"""
    core = state["core"]
    final_output = core.get("final_output", "")
    if final_output:
        await push_content(f"\n\n{final_output}\n\n")
    else:
        await push_content("\n\n任务已完成\n\n")
    return state


# ==================== 图构建 ====================

def create_agent_graph() -> CompiledStateGraph:
    """创建单核 Agent 图

    拓扑: START → agent_node → END
          agent_node 通过 interrupt() 暂停（ask_user 时）
    """
    logger.info("🔧 创建 Agent Graph（v3: 单核 + 原子工具）...")

    workflow = StateGraph(
        state_schema=AgentState,
        context_schema=AgentContext,
    )

    workflow.add_node("agent", agent_node)
    workflow.add_node("output", output_node)

    workflow.add_edge(START, "agent")
    workflow.add_edge("agent", "output")
    workflow.add_edge("output", END)

    checkpointer = get_checkpointer_sync()

    compiled = workflow.compile(
        checkpointer=checkpointer,
        debug=True,
    )

    logger.info("✅ Agent Graph v3 创建完成")
    logger.info("   拓扑: START → agent → output → END")
    logger.info("   工具: glob / grep / read_file / write_file / search / ask_user")
    logger.info("   human-in-the-loop: ask_user(LangGraph interrupt)")
    return compiled


def get_agent_graph():
    """获取全局图实例"""
    global _agent_graph
    if _agent_graph is None:
        _agent_graph = create_agent_graph()
    return _agent_graph


def reset_agent_graph():
    """重置图实例"""
    global _agent_graph
    _agent_graph = None
    reset_checkpointer()
    logger.info("🔄 Agent Graph 已重置")

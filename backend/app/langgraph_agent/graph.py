"""
graph.py — 兼容层

已迁移到 AgentRuntime + SqliteCheckpointer。
保留此文件仅用于向后兼容，逐步迁移完成后删除。
"""
from app.langgraph_agent.checkpointer import SqliteCheckpointer
from app.langgraph_agent.runtime import AgentRuntime, get_runtime, PauseSignal
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 旧的引用点（main.py startup/shutdown）
async def initialize_checkpointer():
    """兼容：初始化 checkpointer — 委托给 runtime"""
    from app.services.project.project_context import project_context
    pp = project_context.get_project_path()
    if pp:
        runtime = get_runtime()
        await runtime.initialize(pp)
        logger.info("✅ Checkpointer 已初始化（通过 AgentRuntime）")


async def cleanup_checkpointer():
    """兼容：清理 checkpointer"""
    runtime = get_runtime()
    await runtime.cleanup()
    logger.info("✅ Checkpointer 已清理")


def get_checkpointer_sync():
    """兼容：获取 checkpointer 实例"""
    from app.services.project.project_context import project_context
    pp = project_context.get_project_path()
    if not pp:
        raise RuntimeError("未打开项目")
    from app.services.summary.storage_config import StorageConfig
    db_path = StorageConfig.get_checkpoint_db_path(pp)
    return SqliteCheckpointer(db_path)


async def get_checkpointer():
    """兼容：获取 checkpointer 实例（异步）"""
    return get_checkpointer_sync()


def get_agent_graph():
    """兼容：获取图实例 — 返回兼容包装器"""
    logger.warning("⚠️ get_agent_graph() 已废弃，请使用 get_runtime().run()")
    return _GraphCompatWrapper()


class _GraphCompatWrapper:
    """图兼容包装器 — 提供 aget_state / aupdate_state 存根"""

    async def aget_state(self, config):
        from app.langgraph_agent.runtime import get_runtime
        return None

    async def aupdate_state(self, config, values):
        pass

    def __getattr__(self, name):
        return lambda *a, **kw: None


def create_agent_graph():
    """兼容：创建图 — 已无实际作用"""
    logger.debug("create_agent_graph() 已废弃，返回 runtime 实例")
    return get_runtime()


def reset_agent_graph():
    """兼容：重置图"""
    from app.langgraph_agent.runtime import reset_runtime
    reset_runtime()


def reset_checkpointer():
    """兼容：重置 checkpointer"""
    pass

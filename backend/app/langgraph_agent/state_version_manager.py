"""
state_version_manager.py — 兼容存根

LangGraph 版本管理已移除，保留此文件防止已有导入报错。
"""
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def get_state_version_manager():
    """已废弃，返回空管理器"""
    logger.warning("state_version_manager 已废弃")
    return _StubVersionManager()


class _StubVersionManager:
    async def list_versions(self, *a, **kw): return []
    async def get_version(self, *a, **kw): return None
    async def rollback_to_version(self, *a, **kw): return False

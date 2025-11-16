"""
全局上下文存储
用于存储不可序列化的对象（如 db Session 和 User 对象）
"""

from typing import Dict, Any
from threading import Lock
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ContextStore:
    """全局上下文存储（线程安全）"""
    
    def __init__(self):
        self._store: Dict[str, Dict[str, Any]] = {}
        self._lock = Lock()
    
    def set(self, session_id: str, db: Any, user: Any):
        """存储 session 的 db 和 user"""
        with self._lock:
            self._store[session_id] = {
                "db": db,
                "user": user
            }
            logger.debug(f"Stored context for session: {session_id}")
    
    def get(self, session_id: str) -> Dict[str, Any]:
        """获取 session 的 db 和 user"""
        with self._lock:
            ctx = self._store.get(session_id, {})
            if not ctx:
                logger.warning(f"No context found for session: {session_id}")
            return ctx
    
    def remove(self, session_id: str):
        """移除 session 的上下文"""
        with self._lock:
            if session_id in self._store:
                del self._store[session_id]
                logger.debug(f"Removed context for session: {session_id}")
    
    def clear_all(self):
        """清空所有上下文（用于测试或重启）"""
        with self._lock:
            count = len(self._store)
            self._store.clear()
            logger.info(f"Cleared all contexts: {count} sessions")


# 全局实例
context_store = ContextStore()

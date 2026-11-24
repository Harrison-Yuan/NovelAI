"""会话锁管理器（独立模块，供聊天/会话管理端点共用）

防止同一会话的并发请求导致消息顺序错乱（2026 重构从 ws_agent 抽出）。
"""
import asyncio
from typing import Dict


class SessionLockManager:
    """管理会话锁，确保同一会话的消息按顺序处理"""

    def __init__(self):
        self._locks: Dict[str, asyncio.Lock] = {}
        self._lock_for_locks = asyncio.Lock()  # 保护 _locks 字典的锁

    async def get_lock(self, session_id: str) -> asyncio.Lock:
        """获取指定会话的锁"""
        async with self._lock_for_locks:
            if session_id not in self._locks:
                self._locks[session_id] = asyncio.Lock()
            return self._locks[session_id]

    async def cleanup_lock(self, session_id: str):
        """清理不再使用的锁"""
        async with self._lock_for_locks:
            if session_id in self._locks:
                # 只有在锁未被持有时才删除
                lock = self._locks[session_id]
                if not lock.locked():
                    del self._locks[session_id]


# 全局会话锁管理器
session_lock_manager = SessionLockManager()

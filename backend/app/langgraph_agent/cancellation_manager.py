"""
请求取消管理器

提供请求取消、检查取消状态等功能
"""

import asyncio
from typing import Dict, Optional
from datetime import datetime

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class CancellationManager:
    """
    请求取消管理器
    
    功能：
    - 创建取消令牌
    - 取消请求
    - 检查取消状态
    - 自动清理过期令牌
    """
    
    def __init__(self):
        """初始化取消管理器"""
        self._cancellation_tokens: Dict[str, asyncio.Event] = {}
        self._token_metadata: Dict[str, Dict] = {}
        self._running_tasks: Dict[str, asyncio.Task] = {}
    
    def create_token(self, session_id: str) -> asyncio.Event:
        """
        创建取消令牌
        
        Args:
            session_id: 会话ID
        
        Returns:
            取消事件对象
        """
        # 如果已存在，先清理
        if session_id in self._cancellation_tokens:
            self.cleanup(session_id)
        
        # 创建新令牌
        token = asyncio.Event()
        self._cancellation_tokens[session_id] = token
        self._token_metadata[session_id] = {
            "created_at": datetime.now(),
            "cancelled": False,
            "cancel_reason": None
        }
        
        logger.debug(f"创建取消令牌: {session_id}")
        return token

    def register_task(self, session_id: str, task: asyncio.Task) -> None:
        """注册正在运行的 Task（取消时同步取消，真正终止 LLM 生成）

        传输层取消：task.cancel() 抛出 CancelledError → httpx 流清理连接
        → 服务端感知断开 → 停止生成（省 token）。
        """
        self._running_tasks[session_id] = task
        logger.debug(f"注册运行任务: {session_id} (task={id(task)})")

    def cancel(self, session_id: str, reason: str = "User cancelled"):
        """
        取消请求
        
        Args:
            session_id: 会话ID
            reason: 取消原因
        """
        if session_id in self._cancellation_tokens:
            self._cancellation_tokens[session_id].set()
            self._token_metadata[session_id]["cancelled"] = True
            self._token_metadata[session_id]["cancel_reason"] = reason
            self._token_metadata[session_id]["cancelled_at"] = datetime.now()
            
            logger.info(f"✅ 请求已取消: {session_id}, 原因: {reason}")
        else:
            logger.warning(f"取消令牌不存在: {session_id}")

        # 🔥 传输层取消：同步终止运行中的 Task（httpx 连接清理 → 服务端停止生成）
        task = self._running_tasks.get(session_id)
        if task and not task.done():
            task.cancel()
            logger.info(f"🛑 已取消运行任务: {session_id} (task={id(task)})")
    
    def is_cancelled(self, session_id: str) -> bool:
        """
        检查是否已取消
        
        Args:
            session_id: 会话ID
        
        Returns:
            是否已取消
        """
        if session_id in self._cancellation_tokens:
            return self._cancellation_tokens[session_id].is_set()
        return False
    
    def get_cancel_reason(self, session_id: str) -> Optional[str]:
        """
        获取取消原因
        
        Args:
            session_id: 会话ID
        
        Returns:
            取消原因，如果未取消返回 None
        """
        if session_id in self._token_metadata:
            return self._token_metadata[session_id].get("cancel_reason")
        return None
    
    def cleanup(self, session_id: str):
        """
        清理令牌
        
        Args:
            session_id: 会话ID
        """
        if session_id in self._cancellation_tokens:
            del self._cancellation_tokens[session_id]
            logger.debug(f"清理取消令牌: {session_id}")
        
        if session_id in self._token_metadata:
            del self._token_metadata[session_id]
        
        if session_id in self._running_tasks:
            del self._running_tasks[session_id]
            logger.debug(f"清理运行任务: {session_id}")
    
    def cleanup_all(self):
        """清理所有令牌"""
        count = len(self._cancellation_tokens)
        self._cancellation_tokens.clear()
        self._token_metadata.clear()
        logger.info(f"清理所有取消令牌: {count} 个")
    
    def get_active_sessions(self) -> list:
        """
        获取所有活跃的会话
        
        Returns:
            会话ID列表
        """
        return list(self._cancellation_tokens.keys())
    
    def get_token_info(self, session_id: str) -> Optional[Dict]:
        """
        获取令牌信息
        
        Args:
            session_id: 会话ID
        
        Returns:
            令牌元数据，如果不存在返回 None
        """
        if session_id in self._token_metadata:
            info = self._token_metadata[session_id].copy()
            info["is_cancelled"] = self.is_cancelled(session_id)
            return info
        return None
    
    async def wait_for_cancellation(
        self,
        session_id: str,
        timeout: Optional[float] = None
    ) -> bool:
        """
        等待取消信号
        
        Args:
            session_id: 会话ID
            timeout: 超时时间（秒），None 表示无限等待
        
        Returns:
            是否被取消（True）或超时（False）
        """
        if session_id not in self._cancellation_tokens:
            return False
        
        token = self._cancellation_tokens[session_id]
        
        try:
            if timeout:
                await asyncio.wait_for(token.wait(), timeout=timeout)
            else:
                await token.wait()
            return True
        except asyncio.TimeoutError:
            return False


# 全局实例
_cancellation_manager: Optional[CancellationManager] = None


def get_cancellation_manager() -> CancellationManager:
    """
    获取全局取消管理器实例
    
    Returns:
        CancellationManager 实例
    """
    global _cancellation_manager
    
    if _cancellation_manager is None:
        _cancellation_manager = CancellationManager()
    
    return _cancellation_manager


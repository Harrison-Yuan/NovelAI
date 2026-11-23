"""
请求取消管理器

提供请求取消、检查取消状态等功能。

取消是一棵树：一次运行可以派生子运行，子运行有自己的会话 id。父被取消时
后代必须一起停，否则父的连接断了、子还在后台一轮轮生成 —— 那既花用户的钱，
又往用户的作品目录里写东西，而且没有任何界面能再取消它。

因此令牌按会话分桶并记录直接父级，cancel() 自顶向下收敛；释放由持有方在
运行结束时逐层做（cleanup）。
"""

import asyncio
from typing import Dict, List, Optional, Set
from datetime import datetime

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class CancellationManager:
    """
    请求取消管理器
    
    功能：
    - 创建取消令牌（可声明直接父会话）
    - 取消请求（级联到全部后代）
    - 检查取消状态
    - 注册/清理运行中的 Task
    """
    
    def __init__(self):
        """初始化取消管理器"""
        self._cancellation_tokens: Dict[str, asyncio.Event] = {}
        self._token_metadata: Dict[str, Dict] = {}
        # 一个会话可以挂多个 Task：主循环之外还有它派生出去的子运行。
        # 此前是 session_id -> 单个 Task，第二个注册者会顶掉第一个，
        # 于是子运行的 task 无处登记，父取消时它成为无人管辖的孤儿。
        self._running_tasks: Dict[str, Set[asyncio.Task]] = {}
        self._children: Dict[str, Set[str]] = {}

    def create_token(
        self, session_id: str, parent_session_id: Optional[str] = None
    ) -> asyncio.Event:
        """
        创建取消令牌

        Args:
            session_id: 会话ID
            parent_session_id: 直接父会话ID；子运行时传入，取消才会级联到它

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
            "cancel_reason": None,
            "parent_session": parent_session_id,
        }
        if parent_session_id is not None:
            self._children.setdefault(parent_session_id, set()).add(session_id)

        logger.debug(f"创建取消令牌: {session_id} (父: {parent_session_id})")
        return token

    def descendants(self, session_id: str) -> List[str]:
        """该会话的全部后代会话 id（自顶向下，带环保护）。"""
        out: List[str] = []
        seen = {session_id}
        stack = list(self._children.get(session_id, ()))
        while stack:
            sid = stack.pop()
            if sid in seen:
                continue
            seen.add(sid)
            out.append(sid)
            stack.extend(self._children.get(sid, ()))
        return out

    def register_task(self, session_id: str, task: asyncio.Task) -> None:
        """注册正在运行的 Task（取消时同步取消，真正终止 LLM 生成）

        传输层取消：task.cancel() 抛出 CancelledError → httpx 流清理连接
        → 服务端感知断开 → 停止生成（省 token）。

        Task 结束即自行摘除，不留悬挂引用。
        """
        tasks = self._running_tasks.setdefault(session_id, set())
        tasks.add(task)
        task.add_done_callback(
            lambda done, sid=session_id: self._running_tasks.get(sid, set()).discard(done)
        )
        logger.debug(
            f"注册运行任务: {session_id} (task={id(task)}, 该会话共 {len(tasks)} 个)"
        )

    def cancel(self, session_id: str, reason: str = "User cancelled"):
        """
        取消请求，并级联取消它的全部后代。

        Args:
            session_id: 会话ID
            reason: 取消原因
        """
        targets = [session_id, *self.descendants(session_id)]

        for sid in targets:
            token = self._cancellation_tokens.get(sid)
            if token is None:
                if sid == session_id:
                    logger.warning(f"取消令牌不存在: {session_id}")
                continue
            token.set()
            meta = self._token_metadata[sid]
            meta["cancelled"] = True
            meta["cancel_reason"] = reason
            meta["cancelled_at"] = datetime.now()

        if len(targets) > 1:
            logger.info(f"🌳 取消级联到 {len(targets) - 1} 个后代会话: {session_id}")

        # 🔥 传输层取消：自顶向下发出 cancel（父先收到），连接清理后由各自的
        # 持有方自底向上释放。
        for sid in targets:
            for task in list(self._running_tasks.get(sid, ())):
                if not task.done():
                    task.cancel()
                    logger.info(f"🛑 已取消运行任务: {sid} (task={id(task)})")
    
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
        清理令牌（运行结束时由该运行的持有方调用）

        子层应先于父层清理：反序会留下无人管辖的后代，这里按现场告警。
        
        Args:
            session_id: 会话ID
        """
        parent = (self._token_metadata.get(session_id) or {}).get("parent_session")
        if parent and parent in self._children:
            self._children[parent].discard(session_id)
            if not self._children[parent]:
                del self._children[parent]

        leftovers = self._children.pop(session_id, set())
        if leftovers:
            logger.warning(
                f"⚠️ 清理 {session_id} 时仍有 {len(leftovers)} 个子会话在册，"
                f"它们的取消信号将不再经由本会话传播"
            )

        if session_id in self._cancellation_tokens:
            del self._cancellation_tokens[session_id]
            logger.debug(f"清理取消令牌: {session_id}")
        
        if session_id in self._token_metadata:
            del self._token_metadata[session_id]

        abandoned = self._running_tasks.pop(session_id, set())
        if abandoned:
            logger.debug(f"清理运行任务: {session_id}（{len(abandoned)} 个）")
    
    def cleanup_all(self):
        """清理所有令牌"""
        count = len(self._cancellation_tokens)
        self._cancellation_tokens.clear()
        self._token_metadata.clear()
        self._running_tasks.clear()
        self._children.clear()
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


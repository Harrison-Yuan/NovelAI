"""
后台任务管理器 - 完全异步的 Agent 执行

核心思想：
1. Agent 执行完全在后台运行，不阻塞任何 API 请求
2. 使用事件总线（内存队列）实时推送执行状态
3. WebSocket 连接只负责监听事件，不执行任务
4. 支持多个客户端同时监听同一个 session
"""

import asyncio
from typing import Dict, Any, Optional, Callable, Set
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class TaskStatus(Enum):
    """任务状态"""
    PENDING = "pending"      # 等待执行
    RUNNING = "running"      # 执行中
    COMPLETED = "completed"  # 已完成
    FAILED = "failed"        # 失败
    CANCELLED = "cancelled"  # 已取消


@dataclass
class BackgroundTask:
    """后台任务"""
    task_id: str
    session_id: str
    user_id: str
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    result: Optional[Any] = None
    
    # 异步任务对象
    _task: Optional[asyncio.Task] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "error": self.error
        }


class EventBus:
    """事件总线 - 用于实时推送事件到所有监听者"""
    
    def __init__(self):
        # session_id -> Set[asyncio.Queue]
        self._listeners: Dict[str, Set[asyncio.Queue]] = {}
        self._lock = asyncio.Lock()
    
    async def subscribe(self, session_id: str) -> asyncio.Queue:
        """订阅会话事件"""
        queue = asyncio.Queue(maxsize=1000)  # 限制队列大小防止内存溢出
        
        async with self._lock:
            if session_id not in self._listeners:
                self._listeners[session_id] = set()
            self._listeners[session_id].add(queue)
        
        logger.info(f"📡 新订阅者: session={session_id}, 当前订阅数={len(self._listeners[session_id])}")
        return queue
    
    async def unsubscribe(self, session_id: str, queue: asyncio.Queue):
        """取消订阅"""
        async with self._lock:
            if session_id in self._listeners:
                self._listeners[session_id].discard(queue)
                if not self._listeners[session_id]:
                    del self._listeners[session_id]
        
        logger.info(f"📡 取消订阅: session={session_id}")
    
    async def publish(self, session_id: str, event: Dict[str, Any]):
        """发布事件到所有订阅者"""
        async with self._lock:
            listeners = self._listeners.get(session_id, set()).copy()
        
        if not listeners:
            logger.debug(f"📡 无订阅者: session={session_id}, 事件被丢弃")
            return
        
        # 并发推送到所有订阅者
        tasks = []
        for queue in listeners:
            tasks.append(self._safe_put(queue, event))
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _safe_put(self, queue: asyncio.Queue, event: Dict[str, Any]):
        """安全地放入队列（不阻塞）"""
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            logger.warning(f"⚠️ 队列已满，丢弃事件: {event.get('type', 'unknown')}")
        except Exception as e:
            logger.error(f"❌ 推送事件失败: {e}")
    
    def get_listener_count(self, session_id: str) -> int:
        """获取订阅者数量"""
        return len(self._listeners.get(session_id, set()))


class BackgroundTaskManager:
    """后台任务管理器 - 全局单例"""
    
    def __init__(self):
        # 任务存储
        self._tasks: Dict[str, BackgroundTask] = {}
        self._lock = asyncio.Lock()
        
        # 事件总线
        self.event_bus = EventBus()
        
        logger.info("✅ 后台任务管理器已初始化")
    
    async def submit_task(
        self,
        session_id: str,
        user_id: str,
        task_func: Callable,
        *args,
        **kwargs
    ) -> str:
        """
        提交后台任务
        
        Args:
            session_id: 会话 ID
            user_id: 用户 ID
            task_func: 任务函数（必须是 async 函数）
            *args, **kwargs: 传递给任务函数的参数
            
        Returns:
            task_id: 任务 ID
        """
        task_id = f"task_{session_id}_{datetime.now().timestamp()}"
        
        # 创建任务对象
        task = BackgroundTask(
            task_id=task_id,
            session_id=session_id,
            user_id=user_id
        )
        
        async with self._lock:
            self._tasks[task_id] = task
        
        # 🔥 立即启动后台任务
        task._task = asyncio.create_task(
            self._run_task(task, task_func, *args, **kwargs)
        )
        
        logger.info(f"🚀 提交后台任务: task_id={task_id}, session={session_id}")
        
        # 推送任务开始事件
        await self.event_bus.publish(session_id, {
            "type": "task_submitted",
            "task_id": task_id,
            "session_id": session_id,
            "timestamp": datetime.now().isoformat()
        })
        
        return task_id
    
    async def _run_task(
        self,
        task: BackgroundTask,
        task_func: Callable,
        *args,
        **kwargs
    ):
        """运行任务（内部方法）"""
        try:
            # 更新状态为运行中
            task.status = TaskStatus.RUNNING
            task.started_at = datetime.now()
            
            await self.event_bus.publish(task.session_id, {
                "type": "task_started",
                "task_id": task.task_id,
                "session_id": task.session_id,
                "timestamp": task.started_at.isoformat()
            })
            
            logger.info(f"▶️  开始执行任务: {task.task_id}")
            
            # 🔥 执行任务函数
            result = await task_func(*args, **kwargs)
            
            # 更新状态为完成
            task.status = TaskStatus.COMPLETED
            task.completed_at = datetime.now()
            task.result = result
            
            await self.event_bus.publish(task.session_id, {
                "type": "task_completed",
                "task_id": task.task_id,
                "session_id": task.session_id,
                "timestamp": task.completed_at.isoformat()
            })
            
            logger.info(f"✅ 任务完成: {task.task_id}")
            
        except asyncio.CancelledError:
            task.status = TaskStatus.CANCELLED
            task.completed_at = datetime.now()
            
            await self.event_bus.publish(task.session_id, {
                "type": "task_cancelled",
                "task_id": task.task_id,
                "session_id": task.session_id,
                "timestamp": task.completed_at.isoformat()
            })
            
            logger.info(f"⚠️ 任务已取消: {task.task_id}")
            
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.completed_at = datetime.now()
            task.error = str(e)
            
            await self.event_bus.publish(task.session_id, {
                "type": "task_failed",
                "task_id": task.task_id,
                "session_id": task.session_id,
                "error": str(e),
                "timestamp": task.completed_at.isoformat()
            })
            
            logger.error(f"❌ 任务失败: {task.task_id}, error={e}", exc_info=True)
    
    async def cancel_task(self, task_id: str) -> bool:
        """取消任务"""
        async with self._lock:
            task = self._tasks.get(task_id)
        
        if not task:
            logger.warning(f"⚠️ 任务不存在: {task_id}")
            return False
        
        if task._task and not task._task.done():
            task._task.cancel()
            logger.info(f"🛑 取消任务: {task_id}")
            return True
        
        return False
    
    async def get_task(self, task_id: str) -> Optional[BackgroundTask]:
        """获取任务信息"""
        async with self._lock:
            return self._tasks.get(task_id)
    
    async def get_session_tasks(self, session_id: str) -> list[BackgroundTask]:
        """获取会话的所有任务"""
        async with self._lock:
            return [
                task for task in self._tasks.values()
                if task.session_id == session_id
            ]
    
    async def cleanup_completed_tasks(self, max_age_seconds: int = 3600):
        """清理已完成的旧任务"""
        now = datetime.now()
        to_remove = []
        
        async with self._lock:
            for task_id, task in self._tasks.items():
                if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]:
                    if task.completed_at:
                        age = (now - task.completed_at).total_seconds()
                        if age > max_age_seconds:
                            to_remove.append(task_id)
            
            for task_id in to_remove:
                del self._tasks[task_id]
        
        if to_remove:
            logger.info(f"🧹 清理了 {len(to_remove)} 个旧任务")


# 全局单例
_task_manager: Optional[BackgroundTaskManager] = None


def get_task_manager() -> BackgroundTaskManager:
    """获取全局任务管理器"""
    global _task_manager
    if _task_manager is None:
        _task_manager = BackgroundTaskManager()
    return _task_manager


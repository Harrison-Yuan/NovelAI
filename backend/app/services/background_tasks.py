"""
后台任务管理器
用于处理长时间运行的任务，避免阻塞 API 请求
"""
import asyncio
import uuid
from typing import Dict, Any, Callable, Optional
from datetime import datetime
from enum import Enum
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BackgroundTask:
    """后台任务"""
    
    def __init__(self, task_id: str, task_name: str, user_id: int):
        self.task_id = task_id
        self.task_name = task_name
        self.user_id = user_id
        self.status = TaskStatus.PENDING
        self.progress = 0  # 0-100
        self.message = ""
        self.result: Optional[Any] = None
        self.error: Optional[str] = None
        self.created_at = datetime.utcnow()
        self.started_at: Optional[datetime] = None
        self.completed_at: Optional[datetime] = None
        
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "user_id": self.user_id,
            "status": self.status,
            "progress": self.progress,
            "message": self.message,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class BackgroundTaskManager:
    """后台任务管理器（单例）"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self.tasks: Dict[str, BackgroundTask] = {}
        self._lock = asyncio.Lock()
        
    async def create_task(
        self,
        task_name: str,
        user_id: int,
        task_func: Callable,
        *args,
        **kwargs
    ) -> str:
        """
        创建并启动后台任务
        
        Args:
            task_name: 任务名称
            user_id: 用户ID
            task_func: 任务函数（必须是 async 函数）
            *args, **kwargs: 传递给任务函数的参数
            
        Returns:
            task_id: 任务ID
        """
        task_id = str(uuid.uuid4())
        task = BackgroundTask(task_id, task_name, user_id)
        
        async with self._lock:
            self.tasks[task_id] = task
        
        # 启动任务
        asyncio.create_task(self._run_task(task, task_func, *args, **kwargs))
        
        logger.info(f"📋 创建后台任务: {task_name} (ID: {task_id})")
        return task_id
    
    async def _run_task(
        self,
        task: BackgroundTask,
        task_func: Callable,
        *args,
        **kwargs
    ):
        """运行任务"""
        try:
            task.status = TaskStatus.RUNNING
            task.started_at = datetime.utcnow()
            logger.info(f"▶️  开始执行任务: {task.task_name}")
            
            # 执行任务函数
            result = await task_func(task, *args, **kwargs)
            
            task.status = TaskStatus.COMPLETED
            task.progress = 100
            task.result = result
            task.completed_at = datetime.utcnow()
            logger.info(f"✅ 任务完成: {task.task_name}")
            
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error = str(e)
            task.completed_at = datetime.utcnow()
            logger.error(f"❌ 任务失败: {task.task_name} - {str(e)}")
    
    async def get_task(self, task_id: str) -> Optional[BackgroundTask]:
        """获取任务信息"""
        async with self._lock:
            return self.tasks.get(task_id)
    
    async def update_progress(
        self,
        task_id: str,
        progress: int,
        message: str = ""
    ):
        """更新任务进度"""
        async with self._lock:
            task = self.tasks.get(task_id)
            if task:
                task.progress = progress
                task.message = message
                logger.debug(f"📊 任务进度: {task.task_name} - {progress}% - {message}")
    
    async def get_user_tasks(self, user_id: int) -> list[BackgroundTask]:
        """获取用户的所有任务"""
        async with self._lock:
            return [
                task for task in self.tasks.values()
                if task.user_id == user_id
            ]
    
    async def cleanup_old_tasks(self, max_age_hours: int = 24):
        """清理旧任务"""
        now = datetime.utcnow()
        async with self._lock:
            to_remove = []
            for task_id, task in self.tasks.items():
                if task.completed_at:
                    age = (now - task.completed_at).total_seconds() / 3600
                    if age > max_age_hours:
                        to_remove.append(task_id)
            
            for task_id in to_remove:
                del self.tasks[task_id]
            
            if to_remove:
                logger.info(f"🧹 清理了 {len(to_remove)} 个旧任务")


# 全局单例
task_manager = BackgroundTaskManager()

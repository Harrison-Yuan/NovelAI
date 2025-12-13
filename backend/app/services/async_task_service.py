import asyncio
from typing import Dict, Any, Optional, Callable
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.db.session import get_db
from app.models import Work, DeepSeekCall, DeepSeekSession

logger = get_logger(__name__)

class AsyncTaskService:
    """异步任务处理服务"""
    
    def __init__(self):
        self._task_queue = asyncio.Queue()
        self._running = False
        self._worker_task = None
    
    async def start(self):
        """启动异步任务处理器"""
        if not self._running:
            self._running = True
            self._worker_task = asyncio.create_task(self._worker())
            logger.info("异步任务处理器已启动")
    
    async def stop(self):
        """停止异步任务处理器"""
        self._running = False
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        logger.info("异步任务处理器已停止")
    
    async def _worker(self):
        """任务处理工作线程"""
        while self._running:
            try:
                # 等待任务，超时1秒以便检查运行状态
                task = await asyncio.wait_for(self._task_queue.get(), timeout=1.0)
                await self._execute_task(task)
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"执行异步任务时发生错误: {e}")
    
    async def _execute_task(self, task: Dict[str, Any]):
        """执行单个任务"""
        task_type = task.get("type")
        try:
            if task_type == "update_work_field":
                await self._update_work_field(task)
            elif task_type == "save_deepseek_call":
                await self._save_deepseek_call(task)
            elif task_type == "update_session_context":
                await self._update_session_context(task)
            elif task_type == "cognee_memory":
                await self._add_cognee_memory(task)
            elif task_type == "generic_async":
                await self._execute_generic_task(task)
            else:
                logger.warning(f"未知的任务类型: {task_type}")
        except Exception as e:
            logger.error(f"执行任务失败 [{task_type}]: {e}")
    
    async def _update_work_field(self, task: Dict[str, Any]):
        """异步更新作品字段"""
        work_id = task["work_id"]
        field_name = task["field_name"]
        field_value = task["field_value"]
        user_id = task["user_id"]
        
        # 获取新的数据库会话
        db = next(get_db())
        try:
            work = db.query(Work).filter(
                Work.id == work_id,
                Work.user_id == user_id
            ).first()
            
            if work:
                setattr(work, field_name, field_value)
                db.commit()
                logger.info(f"异步更新作品字段成功: work_id={work_id}, field={field_name}")
            else:
                logger.warning(f"作品不存在或无权限: work_id={work_id}, user_id={user_id}")
        except Exception as e:
            db.rollback()
            logger.error(f"异步更新作品字段失败: {e}")
        finally:
            db.close()
    
    async def _save_deepseek_call(self, task: Dict[str, Any]):
        """异步保存DeepSeek调用记录"""
        call_data = task["call_data"]
        
        # 获取新的数据库会话
        db = next(get_db())
        try:
            call_record = DeepSeekCall(**call_data)
            db.add(call_record)
            db.commit()
            logger.info(f"异步保存DeepSeek调用记录成功: session_id={call_data.get('session_id')}")
        except Exception as e:
            db.rollback()
            logger.error(f"异步保存DeepSeek调用记录失败: {e}")
        finally:
            db.close()
    
    async def _update_session_context(self, task: Dict[str, Any]):
        """异步更新会话上下文"""
        session_id = task["session_id"]
        context_data = task["context_data"]
        
        # 获取新的数据库会话
        db = next(get_db())
        try:
            session = db.query(DeepSeekSession).filter(
                DeepSeekSession.id == session_id
            ).first()
            
            if session:
                if context_data:
                    session.context_data.update(context_data)
                session.updated_at = datetime.now()
                db.commit()
                logger.info(f"异步更新会话上下文成功: session_id={session_id}")
            else:
                logger.warning(f"会话不存在: session_id={session_id}")
        except Exception as e:
            db.rollback()
            logger.error(f"异步更新会话上下文失败: {e}")
        finally:
            db.close()
    
    async def add_task(self, task: Dict[str, Any]):
        """添加任务到队列"""
        await self._task_queue.put(task)
    
    def add_work_update_task(self, work_id: str, field_name: str, field_value: Any, user_id: int):
        """添加作品更新任务"""
        task = {
            "type": "update_work_field",
            "work_id": work_id,
            "field_name": field_name,
            "field_value": field_value,
            "user_id": user_id
        }
        asyncio.create_task(self.add_task(task))
    
    def add_deepseek_call_task(self, call_data: Dict[str, Any]):
        """添加DeepSeek调用记录保存任务"""
        task = {
            "type": "save_deepseek_call",
            "call_data": call_data
        }
        asyncio.create_task(self.add_task(task))
    
    def add_session_context_task(self, session_id: int, context_data: Dict[str, Any]):
        """添加会话上下文更新任务"""
        task = {
            "type": "update_session_context",
            "session_id": session_id,
            "context_data": context_data
        }
        asyncio.create_task(self.add_task(task))
    
    async def _add_cognee_memory(self, task: Dict[str, Any]):
        """异步添加 Cognee 记忆"""
        from app.services.cognee_client import add_memory_entry
        
        try:
            await add_memory_entry(
                user_id=task["user_id"],
                work_id=task["work_id"],
                text=task["text"],
                kind=task.get("kind", "conversation"),
                metadata=task.get("metadata", {})
            )
            logger.info(f"✅ Cognee 记忆添加成功: user={task['user_id']}, work={task['work_id']}")
        except Exception as e:
            logger.error(f"❌ Cognee 记忆添加失败: {e}")
    
    async def _execute_generic_task(self, task: Dict[str, Any]):
        """执行通用异步任务"""
        func = task.get("func")
        args = task.get("args", [])
        kwargs = task.get("kwargs", {})
        
        if not func:
            logger.error("通用任务缺少 func 参数")
            return
        
        try:
            if asyncio.iscoroutinefunction(func):
                await func(*args, **kwargs)
            else:
                func(*args, **kwargs)
            logger.info(f"✅ 通用任务执行成功: {func.__name__}")
        except Exception as e:
            logger.error(f"❌ 通用任务执行失败: {func.__name__}, {e}")
    
    def add_cognee_task(self, user_id: str, work_id: str, text: str, kind: str = "conversation", metadata: dict = None):
        """添加 Cognee 记忆任务"""
        task = {
            "type": "cognee_memory",
            "user_id": user_id,
            "work_id": work_id,
            "text": text,
            "kind": kind,
            "metadata": metadata or {}
        }
        asyncio.create_task(self.add_task(task))
    
    def add_generic_task(self, func: Callable, *args, **kwargs):
        """添加通用异步任务"""
        task = {
            "type": "generic_async",
            "func": func,
            "args": args,
            "kwargs": kwargs
        }
        asyncio.create_task(self.add_task(task))
    
    def get_queue_size(self) -> int:
        """获取当前队列大小"""
        return self._task_queue.qsize()

# 全局异步任务服务实例
_async_task_service = None

def get_async_task_service() -> AsyncTaskService:
    """获取异步任务服务实例"""
    global _async_task_service
    if _async_task_service is None:
        _async_task_service = AsyncTaskService()
    return _async_task_service
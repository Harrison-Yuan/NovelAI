import asyncio
from typing import Dict, Any, Optional, Callable, Set
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.db.session import get_db
from app.models import Work, DeepSeekCall, DeepSeekSession

logger = get_logger(__name__)


class AsyncTaskService:
    """异步任务处理服务
    
    采用 producer-consumer 队列模式：
    - 所有耗时后台任务（DB写入、向量化等）统一提交到队列
    - 单个 worker 协程按顺序消费，不阻塞任何 API 请求
    - 支持基于 key 的去重机制（避免短时间内重复提交相同任务）
    """
    
    def __init__(self):
        self._task_queue: asyncio.Queue = asyncio.Queue()
        self._running = False
        self._worker_task = None
        
        # 去重机制：记录"已在队列中"的任务 key
        # key 格式由各任务类型自定义，任务出队后自动移除
        self._pending_keys: Set[str] = set()
    
    async def start(self):
        """启动异步任务处理器"""
        if not self._running:
            self._running = True
            self._worker_task = asyncio.create_task(self._worker())
            logger.info("✅ 异步任务处理器已启动")
    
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
        """任务处理工作协程（单 worker，顺序消费）"""
        while self._running:
            try:
                task = await asyncio.wait_for(self._task_queue.get(), timeout=1.0)
                await self._execute_task(task)
                self._task_queue.task_done()
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"执行异步任务时发生错误: {e}")
    
    async def _execute_task(self, task: Dict[str, Any]):
        """执行单个任务"""
        task_type = task.get("type")
        
        # 出队时移除去重 key
        dedup_key = task.get("_dedup_key")
        if dedup_key:
            self._pending_keys.discard(dedup_key)
        
        try:
            if task_type == "update_work_field":
                await self._update_work_field(task)
            elif task_type == "save_deepseek_call":
                await self._save_deepseek_call(task)
            elif task_type == "update_session_context":
                await self._update_session_context(task)
            elif task_type == "wb_vectorize":
                await self._vectorize_wb_module(task)
            elif task_type == "generic_async":
                await self._execute_generic_task(task)
            else:
                logger.warning(f"未知的任务类型: {task_type}")
        except Exception as e:
            logger.error(f"执行任务失败 [{task_type}]: {e}")
    
    # ==================== WB 向量化 ====================
    
    async def _vectorize_wb_module(self, task: Dict[str, Any]):
        """执行世界圣经模块的向量索引同步"""
        project_path = task["project_path"]
        module = task["module"]
        data = task["data"]
        
        try:
            from pathlib import Path
            from app.services.summary.ln_vector_index import LnVectorIndex
            
            ln_vec = LnVectorIndex(Path(project_path))
            
            if module == "characters":
                count = await ln_vec.index_wb_characters(data)
            elif module == "conflicts":
                count = await ln_vec.index_wb_conflicts(data)
            elif module == "foreshadowing":
                count = await ln_vec.index_wb_foreshadowing(data)
            elif module == "worldbuilding":
                count = await ln_vec.index_wb_worldbuilding(data)
            else:
                logger.warning(f"未知的 WB 模块: {module}")
                return
            
            logger.info(f"✅ WB 向量同步完成 [{module}]: {count} 条文档, project={project_path}")
        except Exception as e:
            logger.warning(f"⚠️ WB 向量同步失败 [{module}]: {e}")
    
    def enqueue_wb_vector_sync(self, project_path: str, module: str, data: Any):
        """将 WB 向量化任务加入后台队列（去重：同一 project+module 只保留一个待处理）
        
        设计：
        - 如果该模块已有任务在队列中等待，跳过（避免快速编辑时重复调用 Embedding API）
        - 任务出队执行后自动解除去重锁，下一次保存会重新入队
        - 完全非阻塞，调用方立即返回
        """
        key = f"wb_vec:{project_path}:{module}"
        if key in self._pending_keys:
            logger.debug(f"⏭️  WB 向量同步已在队列，跳过: {module}")
            return
        
        self._pending_keys.add(key)
        task = {
            "type": "wb_vectorize",
            "project_path": project_path,
            "module": module,
            "data": data,
            "_dedup_key": key,
        }
        
        # 安全地将任务放入队列（在当前 event loop 中同步放入）
        try:
            self._task_queue.put_nowait(task)
            logger.debug(f"📥 WB 向量同步已入队: {module} (队列深度={self._task_queue.qsize()})")
        except asyncio.QueueFull:
            self._pending_keys.discard(key)
            logger.warning(f"⚠️ 任务队列已满，跳过 WB 向量同步: {module}")
    
    # ==================== DB 写入任务 ====================
    
    async def _update_work_field(self, task: Dict[str, Any]):
        """异步更新作品字段"""
        work_id = task["work_id"]
        field_name = task["field_name"]
        field_value = task["field_value"]
        user_id = task["user_id"]
        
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
    
    async def _execute_generic_task(self, task: Dict[str, Any]):
        """执行通用异步任务"""
        func = task.get("func")
        args = task.get("args", ())
        kwargs = task.get("kwargs", {})
        if func:
            await func(*args, **kwargs)
    
    # ==================== 旧版便捷方法 ====================
    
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
    
    def get_pending_keys(self) -> Set[str]:
        """获取当前待处理的去重 key 集合（用于调试）"""
        return set(self._pending_keys)


# 全局异步任务服务实例
_async_task_service: Optional[AsyncTaskService] = None


def get_async_task_service() -> AsyncTaskService:
    """获取异步任务服务实例（全局单例）"""
    global _async_task_service
    if _async_task_service is None:
        _async_task_service = AsyncTaskService()
    return _async_task_service
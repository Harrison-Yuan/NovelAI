"""
后台任务管理器（jobs 任务队列）— 对齐 DeepSeek Harness jobs 机制

职责演进（2026 重构）：
- **任务生命周期**：pending → running → completed/failed/cancelled，带进度/消息
- **持久化**：任务状态落盘 {project}/.novelai/agent/jobs/{job_id}.json，重启可恢复查询
- **并发限制**：信号量控制同时运行数（默认 4），超出排队
- **协同取消**：cancel() 标记取消，任务函数经 task.is_cancelled() 自行退出（不硬中断）
- **事件广播**：jobs/created、jobs/status（对齐 harness 事件，供 notice/前端订阅）
- **任务注册**：register_job_handler + submit_job（业务层注册 job_type → handler，解耦队列与业务）
- **手动提交**：create_task(task_name, user_id, task_func, ...) 保留（无类型约束，供简单后台任务）

既有兼容：
- task_manager / BackgroundTask / TaskStatus / update_progress / get_task 保持不变
"""
import asyncio
import json
import uuid
from typing import Dict, Any, Callable, Optional, List
from datetime import datetime
from enum import Enum
from pathlib import Path

from app.core.gateway import credential_segment, current_credential
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 事件名（对齐 harness jobs 事件域）
EVENT_JOB_CREATED = "jobs/created"
EVENT_JOB_STATUS = "jobs/status"


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BackgroundTask:
    """后台任务（jobs 单元）"""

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
        # 持久化目录（jobs 落盘位置；None = 不持久化）
        self.persist_dir: Optional[Path] = None
        # 协同取消标志
        self._cancelled = False
        # 递给推理网关的用户凭据快照：**只在内存里，永不落盘、永不从盘上恢复**。
        # 与 `user_id` 同源同命——两者都回答"这个 job 以谁的身份跑"，都必须在入队那一刻定下来。
        # 写进 `to_dict` 就是把用户的登录 token 存进作品目录下的明文 JSON（备份、同步、
        # 随手发给别人都会带上它），而 `from_dict` 复活出来的又是一个早已过期的凭据。
        self.credential: str = ""

    # ── 取消 ──

    def is_cancelled(self) -> bool:
        """任务是否被请求取消（任务函数内部周期性检查）"""
        return self._cancelled

    def request_cancel(self) -> None:
        """请求取消（协同：任务函数自行检查退出）"""
        self._cancelled = True

    # ── 序列化 ──

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（落盘 / 广播 / API 响应）

        这里**没有** `credential`：三个出口里有两个是把这份 JSON 写到作品目录或发给前端的，
        凭据一旦进这个字典就等于进了那两处。封条见 tests/test_background_credential.py。
        """
        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "job_type": self.task_name,
            "user_id": self.user_id,
            "status": self.status.value,
            "progress": self.progress,
            "message": self.message,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BackgroundTask":
        """从字典恢复（磁盘反序列化）

        恢复出来的任务 `credential` 是空串，且**没有**从 `data` 里读它的路径——盘上那份
        本来就没有。这类任务只用于展示历史；真要重跑必须重新提交，届时由新的执行段带上新凭据。
        """
        task = cls(
            data.get("task_id", ""),
            data.get("job_type") or data.get("task_name", ""),
            data.get("user_id", 0),
        )
        task.status = TaskStatus(data.get("status", "pending"))
        task.progress = data.get("progress", 0)
        task.message = data.get("message", "")
        task.result = data.get("result")
        task.error = data.get("error")
        task.created_at = _parse_dt(data.get("created_at"))
        task.started_at = _parse_dt(data.get("started_at"))
        task.completed_at = _parse_dt(data.get("completed_at"))
        return task


def _parse_dt(iso: Optional[str]) -> Optional[datetime]:
    """解析 ISO 时间戳（容错）"""
    if not iso:
        return None
    try:
        return datetime.fromisoformat(iso)
    except (ValueError, TypeError):
        return None


class BackgroundTaskManager:
    """后台任务管理器（jobs 任务队列，单例）"""

    def __init__(self, max_concurrent: int = 4):
        self.tasks: Dict[str, BackgroundTask] = {}
        self._lock = asyncio.Lock()
        self._max_concurrent = max_concurrent
        self._semaphore: Optional[asyncio.Semaphore] = None
        self._job_handlers: Dict[str, Callable] = {}

    # ═══════════════ 任务注册（job_type → handler） ═══════════════

    def register_job_handler(self, job_type: str, handler: Callable) -> None:
        """注册任务类型处理器

        Args:
            job_type: 任务类型（如 "consistency_check"）
            handler: 异步函数，签名 (task: BackgroundTask, payload: dict) -> Any
        """
        self._job_handlers[job_type] = handler
        logger.info(f"📋 注册任务类型: {job_type}")

    def list_job_types(self) -> List[str]:
        """已注册的任务类型列表"""
        return sorted(self._job_handlers.keys())

    # ═══════════════ 提交 ═══════════════

    async def create_task(
        self,
        task_name: str,
        user_id: int,
        task_func: Callable,
        *args,
        project_path: Optional[Path] = None,
        **kwargs
    ) -> str:
        """创建并提交后台任务（排队执行，受并发上限约束）

        Args:
            task_name: 任务名称（job_type 语义）
            user_id: 用户ID
            task_func: 任务函数（async，首参为 BackgroundTask）
            project_path: 项目路径（提供则任务状态持久化到项目 jobs 目录）

        Returns:
            task_id
        """
        task_id = str(uuid.uuid4())
        task = BackgroundTask(task_id, task_name, user_id)
        task.persist_dir = self._jobs_dir(project_path)
        self._persist(task)

        async with self._lock:
            self.tasks[task_id] = task

        # 惰性初始化并发信号量（首次提交时存在 running loop）
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(self._max_concurrent)

        # 入队时捕获凭据快照（与 `user_id` 同处、同时机）。槽位排到可能已经是几分钟后，
        # 那时"排它的那次请求"早就不在执行段里了——job 用谁的身份打网关必须是这里定下来的，
        # 不能是 `create_task` 恰好拷贝了哪一份上下文的副产品。
        task.credential = current_credential()

        asyncio.create_task(self._run_with_slot(task, task_func, *args, **kwargs))

        await self._emit_job_event(EVENT_JOB_CREATED, task)
        logger.info(f"📋 提交后台任务: {task_name} (ID: {task_id})")
        return task_id

    async def submit_job(
        self,
        job_type: str,
        payload: Dict[str, Any],
        user_id: int,
        project_path: Optional[Path] = None,
        task_name: Optional[str] = None,
    ) -> str:
        """按注册的任务类型提交 job

        Args:
            job_type: 已注册的任务类型
            payload: 传给 handler 的载荷
            user_id: 用户ID
            project_path: 项目路径（持久化）
            task_name: 可选显示名（缺省 = job_type）

        Returns:
            task_id
        """
        handler = self._job_handlers.get(job_type)
        if handler is None:
            raise ValueError(
                f"未注册的任务类型: {job_type}，可用: {self.list_job_types()}"
            )

        async def _wrapped(task: BackgroundTask):
            return await handler(task, payload)

        return await self.create_task(
            task_name or job_type,
            user_id,
            _wrapped,
            project_path=project_path,
        )

    # ═══════════════ 执行（并发受限） ═══════════════

    async def _run_with_slot(self, task: BackgroundTask, task_func: Callable, *args, **kwargs):
        """获得并发槽位后执行任务（超出上限排队等待）"""
        async with self._semaphore:
            await self._run_task(task, task_func, *args, **kwargs)

    async def _run_task(self, task: BackgroundTask, task_func: Callable, *args, **kwargs):
        """运行任务（生命周期状态机 + 事件广播 + 持久化）"""
        task.status = TaskStatus.RUNNING
        task.started_at = datetime.utcnow()
        self._persist(task)
        await self._emit_job_event(EVENT_JOB_STATUS, task)
        logger.info(f"▶️  开始执行任务: {task.task_name}")

        try:
            # 执行时重绑：handler 跑在一个新执行段里，凭据取自入队那一刻的快照。
            # 快照为空就绑空——由出网点（`resolve_wire_config`）响亮拒绝，不在队列里兜底。
            with credential_segment(task.credential):
                result = await task_func(task, *args, **kwargs)

            if task.is_cancelled():
                task.status = TaskStatus.CANCELLED
                task.message = "任务已取消"
            else:
                task.status = TaskStatus.COMPLETED
                task.progress = 100
                task.result = result
            logger.info(f"✅ 任务完成: {task.task_name} -> {task.status.value}")

        except asyncio.CancelledError:
            task.status = TaskStatus.CANCELLED
            task.message = "任务被中断"
            logger.info(f"⏹ 任务被取消: {task.task_name}")
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error = str(e)
            task.message = f"任务失败: {e}"
            logger.error(f"❌ 任务失败: {task.task_name} - {e}", exc_info=True)
        finally:
            task.completed_at = datetime.utcnow()
            self._persist(task)
            await self._emit_job_event(EVENT_JOB_STATUS, task)

    # ═══════════════ 进度 ═══════════════

    async def update_progress(self, task_id: str, progress: int, message: str = ""):
        """更新任务进度（0-100）并持久化"""
        async with self._lock:
            task = self.tasks.get(task_id)
            if task:
                task.progress = progress
                task.message = message
                self._persist(task)
                logger.debug(f"📊 任务进度: {task.task_name} - {progress}% - {message}")

    # ═══════════════ 取消 ═══════════════

    def cancel(self, task_id: str) -> bool:
        """请求取消任务（协同取消：标记状态，任务函数自行退出）

        Returns:
            是否成功发起取消（任务不存在或已终态返回 False）
        """
        task = self.tasks.get(task_id)
        if not task:
            return False
        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            return False
        task.request_cancel()
        task.status = TaskStatus.CANCELLED
        self._persist(task)
        logger.info(f"⏹ 请求取消任务: {task.task_name} (ID: {task_id})")
        return True

    # ═══════════════ 查询 ═══════════════

    async def get_task(self, task_id: str) -> Optional[BackgroundTask]:
        """获取任务（内存）"""
        async with self._lock:
            return self.tasks.get(task_id)

    async def get_user_tasks(self, user_id: int) -> list[BackgroundTask]:
        """获取用户的所有任务（内存）"""
        async with self._lock:
            return [t for t in self.tasks.values() if t.user_id == user_id]

    def list_jobs(
        self,
        user_id: int,
        status: Optional[str] = None,
        project_path: Optional[Path] = None,
        limit: int = 50,
    ) -> list[BackgroundTask]:
        """列出用户任务（内存 + 磁盘恢复），按创建时间倒序

        Args:
            user_id: 用户ID
            status: 状态过滤（"running" / "completed" 等，None = 全部）
            project_path: 项目路径（恢复该项目的历史 job）
            limit: 返回上限
        """
        jobs = [t for t in self.tasks.values() if t.user_id == user_id]

        # 从磁盘恢复该项目的历史 job（重启不丢）
        jobs_dir = self._jobs_dir(project_path)
        if jobs_dir and jobs_dir.exists():
            for f in jobs_dir.glob("*.json"):
                tid = f.stem
                if not any(t.task_id == tid for t in jobs):
                    restored = self._restore_from_file(f)
                    if restored and restored.user_id == user_id:
                        jobs.append(restored)

        if status:
            try:
                st = TaskStatus(status)
            except ValueError:
                st = None
            if st is not None:
                jobs = [j for j in jobs if j.status == st]

        jobs.sort(key=lambda j: j.created_at, reverse=True)
        return jobs[:limit]

    # ═══════════════ 持久化 ═══════════════

    @staticmethod
    def _jobs_dir(project_path: Optional[Path]) -> Optional[Path]:
        """任务持久化目录：{project}/.novelai/agent/jobs/"""
        if not project_path:
            return None
        from app.services.summary.storage_config import StorageConfig
        return StorageConfig.get_project_storage_dir(Path(project_path)) / "agent" / "jobs"

    def _persist(self, task: BackgroundTask) -> None:
        """任务状态落盘（原子写：临时文件 + rename）"""
        if not task.persist_dir:
            return
        try:
            task.persist_dir.mkdir(parents=True, exist_ok=True)
            target = task.persist_dir / f"{task.task_id}.json"
            tmp = task.persist_dir / f".{task.task_id}.tmp"
            tmp.write_text(
                json.dumps(task.to_dict(), ensure_ascii=False, default=str),
                encoding="utf-8",
            )
            tmp.replace(target)
        except Exception as e:
            logger.debug(f"任务持久化失败 {task.task_id}: {e}")

    def _restore_from_file(self, file: Path) -> Optional[BackgroundTask]:
        """从磁盘文件恢复任务"""
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            task = BackgroundTask.from_dict(data)
            task.persist_dir = file.parent
            return task
        except Exception as e:
            logger.debug(f"任务恢复失败 {file}: {e}")
            return None

    def restore_job(self, task_id: str, project_path: Optional[Path] = None) -> Optional[BackgroundTask]:
        """按 ID 恢复任务（先内存，再磁盘）"""
        task = self.tasks.get(task_id)
        if task:
            return task
        jobs_dir = self._jobs_dir(project_path)
        if jobs_dir:
            f = jobs_dir / f"{task_id}.json"
            if f.exists():
                return self._restore_from_file(f)
        return None

    # ═══════════════ 清理 ═══════════════

    async def cleanup_old_tasks(self, max_age_hours: int = 24):
        """清理内存中过期的终态任务（磁盘历史保留）"""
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

    # ═══════════════ 事件广播 ═══════════════

    async def _emit_job_event(self, event: str, task: BackgroundTask) -> None:
        """广播任务事件（jobs/created / jobs/status）供 notice/前端订阅"""
        try:
            from app.events.bus import get_event_bus
            await get_event_bus().emit(event, task.to_dict())
        except Exception as e:
            logger.debug(f"任务事件广播失败 {event}: {e}")


# 全局单例
task_manager = BackgroundTaskManager()

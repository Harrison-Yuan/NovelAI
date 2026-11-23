"""
Jobs 任务队列 API 端点

对齐 DeepSeek Harness jobs 机制：
- 提交任务（job_type 需已注册 handler）→ 立即返回 job_id，后台执行
- 查询任务状态/进度/结果（内存 + 磁盘持久化恢复）
- 取消任务（协同取消）

任务提交入口：POST /api/jobs {job_type, payload}
业务层先经 task_manager.register_job_handler(job_type, handler) 注册任务类型。
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_current_user, TokenUser
from app.services.project.project_context import project_context
from app.services.background_tasks import task_manager
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/jobs", tags=["jobs"])


class SubmitJobRequest(BaseModel):
    """提交任务请求"""
    job_type: str
    payload: dict = {}
    task_name: Optional[str] = None


def _current_project_path():
    """当前打开的项目路径（未打开返回 None，任务仅内存运行）"""
    return project_context.get_project_path() if project_context.is_project_open() else None


@router.get("")
async def list_jobs(
    status: Optional[str] = None,
    limit: int = 50,
    current_user: TokenUser = Depends(get_current_user),
):
    """列出当前用户的任务（含磁盘历史），按创建时间倒序"""
    try:
        jobs = task_manager.list_jobs(
            int(current_user.id),
            status=status,
            project_path=_current_project_path(),
            limit=min(limit, 200),
        )
        return {"jobs": [j.to_dict() for j in jobs], "total": len(jobs)}
    except Exception as e:
        logger.error(f"List jobs error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("")
async def submit_job(
    request: SubmitJobRequest,
    current_user: TokenUser = Depends(get_current_user),
):
    """提交任务（job_type 需已注册 handler）"""
    try:
        task_id = await task_manager.submit_job(
            request.job_type,
            request.payload,
            int(current_user.id),
            project_path=_current_project_path(),
            task_name=request.task_name,
        )
        task = await task_manager.get_task(task_id)
        return task.to_dict()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Submit job error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/types/list")
async def list_job_types(
    current_user: TokenUser = Depends(get_current_user),
):
    """列出已注册的任务类型"""
    return {"job_types": task_manager.list_job_types()}


@router.get("/{job_id}")
async def get_job(
    job_id: str,
    current_user: TokenUser = Depends(get_current_user),
):
    """获取任务详情（内存 + 磁盘恢复）"""
    task = task_manager.restore_job(job_id, project_path=_current_project_path())
    if not task:
        raise HTTPException(status_code=404, detail=f"任务不存在: {job_id}")
    if task.user_id != int(current_user.id):
        raise HTTPException(status_code=403, detail="无权访问此任务")
    return task.to_dict()


@router.post("/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    current_user: TokenUser = Depends(get_current_user),
):
    """取消任务（协同取消）"""
    task = task_manager.tasks.get(job_id)
    if not task:
        task = task_manager.restore_job(job_id, project_path=_current_project_path())
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {job_id}")
        raise HTTPException(status_code=400, detail="任务已结束，无法取消")
    if task.user_id != int(current_user.id):
        raise HTTPException(status_code=403, detail="无权操作此任务")
    if not task_manager.cancel(job_id):
        raise HTTPException(status_code=400, detail="任务已结束，无法取消")
    return {"job_id": job_id, "cancelled": True, "status": "cancelled"}

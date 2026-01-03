"""
任务管理 API 端点

用于管理Agent执行任务的规划记录
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List
from pydantic import BaseModel
from pathlib import Path

from app.services.task import TaskManager, Task, TaskStatus
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/tasks", tags=["任务管理"])


# ============ Pydantic Models ============

class CreateTaskRequest(BaseModel):
    """创建任务请求"""
    user_request: str
    plan: str


class UpdateStepRequest(BaseModel):
    """更新步骤请求"""
    step_description: str
    completed: bool = False


class AppendLogRequest(BaseModel):
    """追加日志请求"""
    content: str


class CompleteTaskRequest(BaseModel):
    """完成任务请求"""
    summary: str


class FailTaskRequest(BaseModel):
    """失败任务请求"""
    error: str


class TaskResponse(BaseModel):
    """任务响应"""
    task_id: str
    status: str
    user_request: str
    plan: str
    created_at: str
    completed_at: Optional[str] = None
    summary: Optional[str] = None
    steps: List[dict] = []
    logs: List[dict] = []
    
    @classmethod
    def from_task(cls, task: Task) -> "TaskResponse":
        return cls(
            task_id=task.task_id,
            status=task.status.value,
            user_request=task.user_request,
            plan=task.plan,
            created_at=task.created_at,
            completed_at=task.completed_at,
            summary=task.summary,
            steps=task.steps,
            logs=task.logs
        )


class TaskListResponse(BaseModel):
    """任务列表响应"""
    tasks: List[TaskResponse]
    total: int


# ============ Helper ============

def _get_task_manager() -> TaskManager:
    """获取任务管理器"""
    context = project_context
    project_path = context.current_project_path
    
    if not project_path:
        raise HTTPException(status_code=400, detail="未打开项目")
    
    return TaskManager(project_path)


# ============ API Endpoints ============

@router.get("", response_model=TaskListResponse)
async def list_tasks(
    status: Optional[str] = Query(None, description="状态过滤: active, completed, failed"),
    limit: int = Query(50, ge=1, le=100, description="返回数量限制")
):
    """获取任务列表"""
    try:
        manager = _get_task_manager()
        
        # 转换状态
        task_status = None
        if status:
            try:
                task_status = TaskStatus(status)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"无效的状态: {status}")
        
        tasks = manager.list_tasks(status=task_status, limit=limit)
        
        return TaskListResponse(
            tasks=[TaskResponse.from_task(t) for t in tasks],
            total=len(tasks)
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 获取任务列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/active", response_model=Optional[TaskResponse])
async def get_active_task():
    """获取当前活跃的任务"""
    try:
        manager = _get_task_manager()
        task = manager.get_active_task()
        
        if not task:
            return None
        
        return TaskResponse.from_task(task)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 获取活跃任务失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(task_id: str):
    """获取任务详情"""
    try:
        manager = _get_task_manager()
        task = manager.get_task(task_id)
        
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        
        return TaskResponse.from_task(task)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 获取任务失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("", response_model=TaskResponse)
async def create_task(request: CreateTaskRequest):
    """创建新任务"""
    try:
        manager = _get_task_manager()
        task = manager.create_task(
            user_request=request.user_request,
            plan=request.plan
        )
        
        return TaskResponse.from_task(task)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 创建任务失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{task_id}/step", response_model=TaskResponse)
async def update_step(task_id: str, request: UpdateStepRequest):
    """添加或更新执行步骤"""
    try:
        manager = _get_task_manager()
        task = manager.update_step(
            task_id=task_id,
            step_description=request.step_description,
            completed=request.completed
        )
        
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        
        return TaskResponse.from_task(task)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 更新步骤失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{task_id}/log", response_model=TaskResponse)
async def append_log(task_id: str, request: AppendLogRequest):
    """追加执行日志"""
    try:
        manager = _get_task_manager()
        task = manager.append_log(
            task_id=task_id,
            log_content=request.content
        )
        
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        
        return TaskResponse.from_task(task)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 追加日志失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{task_id}/complete", response_model=TaskResponse)
async def complete_task(task_id: str, request: CompleteTaskRequest):
    """完成任务"""
    try:
        manager = _get_task_manager()
        task = manager.complete_task(
            task_id=task_id,
            summary=request.summary
        )
        
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        
        return TaskResponse.from_task(task)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 完成任务失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{task_id}/fail", response_model=TaskResponse)
async def fail_task(task_id: str, request: FailTaskRequest):
    """标记任务失败"""
    try:
        manager = _get_task_manager()
        task = manager.fail_task(
            task_id=task_id,
            error=request.error
        )
        
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        
        return TaskResponse.from_task(task)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 标记任务失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{task_id}/markdown")
async def get_task_markdown(task_id: str):
    """获取任务的原始Markdown内容"""
    try:
        manager = _get_task_manager()
        task = manager.get_task(task_id)
        
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        
        return {"markdown": task.to_markdown()}
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 获取任务Markdown失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

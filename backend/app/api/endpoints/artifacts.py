"""
Artifact API 端点

处理创作计划审批：
- GET /api/project/artifacts/{session_id} - 获取待审批 Artifact
- POST /api/project/artifacts/{artifact_id}/approve - 批准 Artifact
- POST /api/project/artifacts/{artifact_id}/reject - 拒绝 Artifact
- POST /api/project/artifacts/{artifact_id}/modify - 修改并重新规划
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.langgraph_agent.artifacts import ArtifactStore, CreationPlanArtifact
from app.api.deps import get_current_user, TokenUser

logger = get_logger(__name__)

router = APIRouter(prefix="/api/project/artifacts", tags=["artifacts"])


class ArtifactApproveRequest(BaseModel):
    """批准请求"""
    session_id: str


class ArtifactRejectRequest(BaseModel):
    """拒绝请求"""
    session_id: str
    reason: Optional[str] = ""


class ArtifactModifyRequest(BaseModel):
    """修改请求"""
    session_id: str
    feedback: str


@router.get("/{session_id}")
async def get_pending_artifact(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取会话的待审批 Artifact"""
    try:
        store = ArtifactStore()
        artifact = store.get_pending(session_id)
        
        if not artifact:
            return {
                "success": True,
                "data": None,
                "message": "没有待审批的创作计划"
            }
        
        return {
            "success": True,
            "data": {
                "artifact": artifact.to_dict(),
                "markdown": artifact.to_markdown()
            }
        }
    except Exception as e:
        logger.error(f"获取 Artifact 失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{session_id}/list")
async def list_artifacts(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """列出会话的所有 Artifact"""
    try:
        store = ArtifactStore()
        artifacts = store.list_artifacts(session_id)
        
        return {
            "success": True,
            "data": {
                "artifacts": artifacts,
                "total": len(artifacts)
            }
        }
    except Exception as e:
        logger.error(f"列出 Artifact 失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{artifact_id}/approve")
async def approve_artifact(
    artifact_id: str,
    request: ArtifactApproveRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """批准 Artifact，开始执行"""
    try:
        store = ArtifactStore()
        
        # 更新状态
        success = store.update_status(
            artifact_id=artifact_id,
            session_id=request.session_id,
            status="approved"
        )
        
        if not success:
            raise HTTPException(status_code=404, detail="Artifact 不存在")
        
        # 加载 Artifact 获取任务
        artifact = store.load(artifact_id, request.session_id)
        
        return {
            "success": True,
            "message": "创作计划已批准，开始执行",
            "data": {
                "artifact_id": artifact_id,
                "tasks": artifact.tasks if artifact else []
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批准 Artifact 失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{artifact_id}/reject")
async def reject_artifact(
    artifact_id: str,
    request: ArtifactRejectRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """拒绝 Artifact"""
    try:
        store = ArtifactStore()
        
        success = store.update_status(
            artifact_id=artifact_id,
            session_id=request.session_id,
            status="rejected",
            feedback=request.reason
        )
        
        if not success:
            raise HTTPException(status_code=404, detail="Artifact 不存在")
        
        return {
            "success": True,
            "message": "创作计划已拒绝",
            "data": {
                "artifact_id": artifact_id
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"拒绝 Artifact 失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{artifact_id}/modify")
async def modify_artifact(
    artifact_id: str,
    request: ArtifactModifyRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """修改 Artifact，触发重新规划"""
    try:
        store = ArtifactStore()
        
        # 更新状态为 modified
        success = store.update_status(
            artifact_id=artifact_id,
            session_id=request.session_id,
            status="modified",
            feedback=request.feedback
        )
        
        if not success:
            raise HTTPException(status_code=404, detail="Artifact 不存在")
        
        return {
            "success": True,
            "message": "修改建议已记录，将重新规划",
            "data": {
                "artifact_id": artifact_id,
                "feedback": request.feedback,
                "action": "replan"  # 前端收到后发送新消息触发重新规划
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"修改 Artifact 失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

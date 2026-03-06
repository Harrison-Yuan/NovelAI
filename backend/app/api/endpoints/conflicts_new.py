"""
矛盾 API 端点（重构版 - 使用世界圣经）

不再使用数据库，直接使用世界圣经存储
"""

from typing import Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel
from datetime import datetime
import uuid

from app.api.deps import get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import (
    Conflict,
    ConflictType,
    ConflictStatus,
    ConflictParticipant,
    ConflictTimelineEvent,
    DataSource,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request Models ====================

class ConflictCreateRequest(BaseModel):
    """创建矛盾请求"""
    name: str
    type: str  # internal/external/person_vs_person/person_vs_society/person_vs_nature/person_vs_self
    description: str
    intensity: int = 5  # 1-10


class ConflictUpdateRequest(BaseModel):
    """更新矛盾请求"""
    name: Optional[str] = None
    type: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None  # planning/ongoing/escalating/resolved
    intensity: Optional[int] = None


class ParticipantAddRequest(BaseModel):
    """添加参与者请求"""
    entity: str  # 角色名或组织名
    role: str  # protagonist/antagonist/mediator/victim
    stance: str  # 立场描述


class TimelineEventAddRequest(BaseModel):
    """添加时间线事件请求"""
    chapter: int
    event: str
    action: str  # introduced/escalated/resolved


# ==================== API Endpoints ====================

@router.get("")
async def get_conflicts(
    project_path: str = Query(..., description="项目路径"),
    status_filter: Optional[str] = Query(None, description="过滤状态: planning/ongoing/escalating/resolved"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取矛盾列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        conflicts = wb.conflicts.conflicts
        
        # 过滤状态
        if status_filter:
            conflicts = [c for c in conflicts if c.status.value == status_filter]
        
        return ApiResponse(
            success=True,
            data={
                "conflicts": [c.dict() for c in conflicts],
                "total": len(conflicts)
            }
        )
    except Exception as e:
        logger.error(f"获取矛盾列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{conflict_id}")
async def get_conflict(
    conflict_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取矛盾详情"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        conflict = next(
            (c for c in wb.conflicts.conflicts if c.id == conflict_id),
            None
        )
        
        if not conflict:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        return ApiResponse(
            success=True,
            data=conflict.dict()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取矛盾详情失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("")
async def create_conflict(
    project_path: str = Query(..., description="项目路径"),
    conflict_data: ConflictCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建矛盾"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 检查同名矛盾
        existing = next(
            (c for c in wb.conflicts.conflicts if c.name == conflict_data.name),
            None
        )
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"矛盾名称「{conflict_data.name}」已存在"
            )
        
        # 创建矛盾
        new_conflict = Conflict(
            id=f"conflict_{uuid.uuid4().hex[:8]}",
            name=conflict_data.name,
            type=ConflictType[conflict_data.type.upper()],
            description=conflict_data.description,
            status=ConflictStatus.PLANNING,
            intensity=conflict_data.intensity,
            participants=[],
            timeline=[],
            source=DataSource.USER,
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        
        # 添加到列表
        wb.conflicts.conflicts.append(new_conflict)
        
        # 保存
        wb.save_module("conflicts")
        
        logger.info(f"创建矛盾成功: {conflict_data.name}")
        
        return ApiResponse(
            success=True,
            message="创建矛盾成功",
            data=new_conflict.dict()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建矛盾失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("/{conflict_id}")
async def update_conflict(
    conflict_id: str,
    project_path: str = Query(..., description="项目路径"),
    conflict_data: ConflictUpdateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新矛盾"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 查找矛盾
        conflict = next(
            (c for c in wb.conflicts.conflicts if c.id == conflict_id),
            None
        )
        
        if not conflict:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        # 更新字段
        if conflict_data.name is not None:
            conflict.name = conflict_data.name
        if conflict_data.type is not None:
            conflict.type = ConflictType[conflict_data.type.upper()]
        if conflict_data.description is not None:
            conflict.description = conflict_data.description
        if conflict_data.status is not None:
            conflict.status = ConflictStatus[conflict_data.status.upper()]
        if conflict_data.intensity is not None:
            conflict.intensity = conflict_data.intensity
        
        conflict.updated_at = datetime.now()
        
        # 保存
        wb.save_module("conflicts")
        
        logger.info(f"更新矛盾成功: {conflict.name}")
        
        return ApiResponse(
            success=True,
            message="更新矛盾成功",
            data=conflict.dict()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新矛盾失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.delete("/{conflict_id}")
async def delete_conflict(
    conflict_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除矛盾"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 查找矛盾
        conflict = next(
            (c for c in wb.conflicts.conflicts if c.id == conflict_id),
            None
        )
        
        if not conflict:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        # 删除矛盾
        wb.conflicts.conflicts.remove(conflict)
        
        # 保存
        wb.save_module("conflicts")
        
        logger.info(f"删除矛盾成功: {conflict.name}")
        
        return ApiResponse(
            success=True,
            message="删除矛盾成功"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除矛盾失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== 参与者管理 ====================

@router.post("/{conflict_id}/participants")
async def add_participant(
    conflict_id: str,
    project_path: str = Query(..., description="项目路径"),
    participant_data: ParticipantAddRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """添加参与者"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        conflict = next(
            (c for c in wb.conflicts.conflicts if c.id == conflict_id),
            None
        )
        
        if not conflict:
            raise HTTPException(404, "矛盾不存在")
        
        # 添加参与者
        participant = ConflictParticipant(
            entity=participant_data.entity,
            role=participant_data.role,
            stance=participant_data.stance
        )
        
        conflict.participants.append(participant)
        conflict.updated_at = datetime.now()
        
        wb.save_module("conflicts")
        
        return ApiResponse(success=True, message="添加参与者成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"添加参与者失败: {e}")
        raise HTTPException(500, str(e))


# ==================== 时间线管理 ====================

@router.post("/{conflict_id}/timeline")
async def add_timeline_event(
    conflict_id: str,
    project_path: str = Query(..., description="项目路径"),
    event_data: TimelineEventAddRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """添加时间线事件"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        conflict = next(
            (c for c in wb.conflicts.conflicts if c.id == conflict_id),
            None
        )
        
        if not conflict:
            raise HTTPException(404, "矛盾不存在")
        
        # 添加事件
        event = ConflictTimelineEvent(
            chapter=event_data.chapter,
            event=event_data.event,
            action=event_data.action
        )
        
        conflict.timeline.append(event)
        conflict.updated_at = datetime.now()
        
        wb.save_module("conflicts")
        
        return ApiResponse(success=True, message="添加时间线事件成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"添加时间线事件失败: {e}")
        raise HTTPException(500, str(e))

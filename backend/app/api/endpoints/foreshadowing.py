"""
伏笔 API 端点（使用世界圣经）

管理小说中的伏笔和线索
"""

from typing import Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel
from datetime import datetime
import uuid

from app.api.deps import get_current_user, TokenUser
from app.core.entitlements import require_feature
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import (
    Foreshadowing,
    ForeshadowingStatus,
    ForeshadowingHint,
    DataSource,
    entry_to_api,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request Models ====================

class ForeshadowingCreateRequest(BaseModel):
    """创建伏笔请求"""
    title: str
    description: str
    planted_at: int  # 埋下伏笔的章节
    planted_context: str = ""  # 埋下时的上下文
    importance: int = 5  # 1-10


class ForeshadowingUpdateRequest(BaseModel):
    """更新伏笔请求"""
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None  # active/resolved/abandoned
    importance: Optional[int] = None
    resolution: Optional[str] = None  # 解决方式
    resolved_at: Optional[int] = None  # 解决的章节


class HintAddRequest(BaseModel):
    """添加提示请求"""
    chapter: int
    content: str


# ==================== API Endpoints ====================

@router.get("")
async def get_foreshadowing(
    project_path: str = Query(..., description="项目路径"),
    status_filter: Optional[str] = Query(None, description="过滤状态: active/resolved/abandoned"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """获取伏笔列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        foreshadowing = wb.foreshadowing.foreshadowing
        
        # 过滤状态
        if status_filter:
            foreshadowing = [f for f in foreshadowing if f.status.value == status_filter]
        
        return ApiResponse(
            success=True,
            data={
                "foreshadowing": [entry_to_api(f) for f in foreshadowing],
                "total": len(foreshadowing)
            }
        )
    except Exception as e:
        logger.error(f"获取伏笔列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{foreshadowing_id}")
async def get_foreshadowing_detail(
    foreshadowing_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """获取伏笔详情"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        foreshadowing = next(
            (f for f in wb.foreshadowing.foreshadowing if f.id == foreshadowing_id),
            None
        )
        
        if not foreshadowing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="伏笔不存在"
            )
        
        return ApiResponse(
            success=True,
            data=entry_to_api(foreshadowing)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取伏笔详情失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("")
async def create_foreshadowing(
    project_path: str = Query(..., description="项目路径"),
    foreshadowing_data: ForeshadowingCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """创建伏笔"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 检查同名伏笔
        existing = next(
            (f for f in wb.foreshadowing.foreshadowing if f.title == foreshadowing_data.title),
            None
        )
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"伏笔标题「{foreshadowing_data.title}」已存在"
            )
        
        # 创建伏笔
        new_foreshadowing = Foreshadowing(
            id=f"hook_{uuid.uuid4().hex[:8]}",
            title=foreshadowing_data.title,
            description=foreshadowing_data.description,
            planted_at=foreshadowing_data.planted_at,
            planted_context=foreshadowing_data.planted_context,
            status=ForeshadowingStatus.ACTIVE,
            importance=foreshadowing_data.importance,
            hints=[],
            source=DataSource.USER,
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        
        # 添加到列表
        wb.foreshadowing.foreshadowing.append(new_foreshadowing)
        
        # 保存
        wb.save_module("foreshadowing")
        
        logger.info(f"创建伏笔成功: {foreshadowing_data.title}")
        
        return ApiResponse(
            success=True,
            message="创建伏笔成功",
            data=entry_to_api(new_foreshadowing)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建伏笔失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("/{foreshadowing_id}")
async def update_foreshadowing(
    foreshadowing_id: str,
    project_path: str = Query(..., description="项目路径"),
    foreshadowing_data: ForeshadowingUpdateRequest = ...,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """更新伏笔"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 查找伏笔
        foreshadowing = next(
            (f for f in wb.foreshadowing.foreshadowing if f.id == foreshadowing_id),
            None
        )
        
        if not foreshadowing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="伏笔不存在"
            )
        
        # 更新字段
        if foreshadowing_data.title is not None:
            foreshadowing.title = foreshadowing_data.title
        if foreshadowing_data.description is not None:
            foreshadowing.description = foreshadowing_data.description
        if foreshadowing_data.status is not None:
            foreshadowing.status = ForeshadowingStatus[foreshadowing_data.status.upper()]
        if foreshadowing_data.importance is not None:
            foreshadowing.importance = foreshadowing_data.importance
        if foreshadowing_data.resolution is not None:
            foreshadowing.resolution = foreshadowing_data.resolution
        if foreshadowing_data.resolved_at is not None:
            foreshadowing.resolved_at = foreshadowing_data.resolved_at
        
        foreshadowing.updated_at = datetime.now()
        
        # 保存
        wb.save_module("foreshadowing")
        
        logger.info(f"更新伏笔成功: {foreshadowing.title}")
        
        return ApiResponse(
            success=True,
            message="更新伏笔成功",
            data=entry_to_api(foreshadowing)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新伏笔失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.delete("/{foreshadowing_id}")
async def delete_foreshadowing(
    foreshadowing_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """删除伏笔"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 查找伏笔
        foreshadowing = next(
            (f for f in wb.foreshadowing.foreshadowing if f.id == foreshadowing_id),
            None
        )
        
        if not foreshadowing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="伏笔不存在"
            )
        
        # 删除伏笔
        wb.foreshadowing.foreshadowing.remove(foreshadowing)
        
        # 保存
        wb.save_module("foreshadowing")
        
        logger.info(f"删除伏笔成功: {foreshadowing.title}")
        
        return ApiResponse(
            success=True,
            message="删除伏笔成功"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除伏笔失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== 提示管理 ====================

@router.post("/{foreshadowing_id}/hints")
async def add_hint(
    foreshadowing_id: str,
    project_path: str = Query(..., description="项目路径"),
    hint_data: HintAddRequest = ...,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """添加提示"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        foreshadowing = next(
            (f for f in wb.foreshadowing.foreshadowing if f.id == foreshadowing_id),
            None
        )
        
        if not foreshadowing:
            raise HTTPException(404, "伏笔不存在")
        
        # 添加提示
        hint = ForeshadowingHint(
            chapter=hint_data.chapter,
            content=hint_data.content
        )
        
        foreshadowing.hints.append(hint)
        foreshadowing.updated_at = datetime.now()
        
        wb.save_module("foreshadowing")
        
        return ApiResponse(success=True, message="添加提示成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"添加提示失败: {e}")
        raise HTTPException(500, str(e))


@router.get("/{foreshadowing_id}/hints")
async def get_hints(
    foreshadowing_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """获取提示列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        foreshadowing = next(
            (f for f in wb.foreshadowing.foreshadowing if f.id == foreshadowing_id),
            None
        )
        
        if not foreshadowing:
            raise HTTPException(404, "伏笔不存在")
        
        return ApiResponse(
            success=True,
            data={
                "hints": [h.dict() for h in foreshadowing.hints],
                "total": len(foreshadowing.hints)
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取提示列表失败: {e}")
        raise HTTPException(500, str(e))

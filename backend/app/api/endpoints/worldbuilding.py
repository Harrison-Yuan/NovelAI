"""
世界设定 API 端点（使用世界圣经）

管理小说的世界观设定，包括力量体系、地点等
"""

from typing import Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel

from app.api.deps import get_current_user, TokenUser
from app.core.entitlements import require_feature
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import (
    Worldbuilding,
    PowerSystem,
    Location,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request Models ====================

class PowerSystemCreateRequest(BaseModel):
    """创建力量体系请求"""
    name: str
    type: str
    description: str


class LocationCreateRequest(BaseModel):
    """创建地点请求"""
    name: str
    type: str  # city/country/continent/planet/dimension
    description: str
    parent: Optional[str] = None  # 父级地点


# ==================== API Endpoints ====================

@router.get("")
async def get_worldbuilding(
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("世界观与力量体系")),
):
    """获取世界设定"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        return ApiResponse(
            success=True,
            data=wb.worldbuilding.dict()
        )
    except Exception as e:
        logger.error(f"获取世界设定失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("")
async def update_worldbuilding(
    project_path: str = Query(..., description="项目路径"),
    worldbuilding_data: dict = ...,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("世界观与力量体系")),
):
    """更新世界设定（整体）"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 更新整个世界设定
        wb._worldbuilding = Worldbuilding(**worldbuilding_data)
        
        # 保存
        wb.save_module("worldbuilding")
        
        logger.info("更新世界设定成功")
        
        return ApiResponse(
            success=True,
            message="更新世界设定成功"
        )
    except HTTPException:
        # 陈旧副本那一次拒绝（409）原样回到作者面前：它要说的是"先刷新"，
        # 被下面那条揉成 500 就变成"服务器坏了，再试一次"——正好是会让人重复盖掉的那句话。
        raise
    except Exception as e:
        logger.error(f"更新世界设定失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== 力量体系 ====================

@router.get("/power-systems")
async def get_power_systems(
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("世界观与力量体系")),
):
    """获取力量体系列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        return ApiResponse(
            success=True,
            data={
                "power_systems": [ps.dict() for ps in wb.worldbuilding.power_systems],
                "total": len(wb.worldbuilding.power_systems)
            }
        )
    except Exception as e:
        logger.error(f"获取力量体系列表失败: {e}")
        raise HTTPException(500, str(e))


@router.post("/power-systems")
async def create_power_system(
    project_path: str = Query(..., description="项目路径"),
    power_system_data: PowerSystemCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("世界观与力量体系")),
):
    """创建力量体系"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        import uuid
        new_power_system = PowerSystem(
            id=f"ps_{uuid.uuid4().hex[:8]}",
            name=power_system_data.name,
            type=power_system_data.type,
            description=power_system_data.description,
            levels=[]
        )
        
        wb.worldbuilding.power_systems.append(new_power_system)
        wb.save_module("worldbuilding")
        
        return ApiResponse(success=True, data=new_power_system.dict())
    except HTTPException:
        # 与上面那条 PUT 同一件事：作者资产陈旧时 `save_module` 抛的 409 要说的是"先刷新"，
        # 被下面那条揉成 500 就成了"服务器坏了，再试一次"——而那正是会重复盖掉的动作。
        raise
    except Exception as e:
        logger.error(f"创建力量体系失败: {e}")
        raise HTTPException(500, str(e))


# ==================== 地点 ====================

@router.get("/locations")
async def get_locations(
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("世界观与力量体系")),
):
    """获取地点列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        return ApiResponse(
            success=True,
            data={
                "locations": [loc.dict() for loc in wb.worldbuilding.locations],
                "total": len(wb.worldbuilding.locations)
            }
        )
    except Exception as e:
        logger.error(f"获取地点列表失败: {e}")
        raise HTTPException(500, str(e))


@router.post("/locations")
async def create_location(
    project_path: str = Query(..., description="项目路径"),
    location_data: LocationCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("世界观与力量体系")),
):
    """创建地点"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        import uuid
        new_location = Location(
            id=f"loc_{uuid.uuid4().hex[:8]}",
            name=location_data.name,
            type=location_data.type,
            description=location_data.description,
            parent=location_data.parent
        )
        
        wb.worldbuilding.locations.append(new_location)
        wb.save_module("worldbuilding")
        
        return ApiResponse(success=True, data=new_location.dict())
    except HTTPException:
        # 同上一条：409（作者资产已被其他途径改掉）不许在这层被揉成 500。
        raise
    except Exception as e:
        logger.error(f"创建地点失败: {e}")
        raise HTTPException(500, str(e))

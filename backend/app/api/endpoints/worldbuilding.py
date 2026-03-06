"""
世界设定 API 端点（使用世界圣经）

管理小说的世界观设定，包括力量体系、地点、组织、概念等
"""

from typing import Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel
from datetime import datetime

from app.api.deps import get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import (
    Worldbuilding,
    PowerSystem,
    PowerLevel,
    Location,
    Organization,
    Concept,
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


class PowerLevelRequest(BaseModel):
    """力量等级请求"""
    name: str
    description: str


class LocationCreateRequest(BaseModel):
    """创建地点请求"""
    name: str
    type: str  # city/country/continent/planet/dimension
    description: str
    parent: Optional[str] = None  # 父级地点


class OrganizationCreateRequest(BaseModel):
    """创建组织请求"""
    name: str
    type: str  # government/guild/sect/company/family
    description: str
    leader: Optional[str] = None


class ConceptCreateRequest(BaseModel):
    """创建概念请求"""
    name: str
    category: str  # magic/technology/culture/law/custom
    description: str


# ==================== API Endpoints ====================

@router.get("")
async def get_worldbuilding(
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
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
    current_user: TokenUser = Depends(get_current_user)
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
    current_user: TokenUser = Depends(get_current_user)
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
    current_user: TokenUser = Depends(get_current_user)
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
    except Exception as e:
        logger.error(f"创建力量体系失败: {e}")
        raise HTTPException(500, str(e))


@router.post("/power-systems/{power_system_id}/levels")
async def add_power_level(
    power_system_id: str,
    project_path: str = Query(..., description="项目路径"),
    level_data: PowerLevelRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """添加力量等级"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        power_system = next(
            (ps for ps in wb.worldbuilding.power_systems if ps.id == power_system_id),
            None
        )
        
        if not power_system:
            raise HTTPException(404, "力量体系不存在")
        
        level = PowerLevel(
            name=level_data.name,
            description=level_data.description
        )
        
        power_system.levels.append(level)
        wb.save_module("worldbuilding")
        
        return ApiResponse(success=True, message="添加力量等级成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"添加力量等级失败: {e}")
        raise HTTPException(500, str(e))


# ==================== 地点 ====================

@router.get("/locations")
async def get_locations(
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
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
    current_user: TokenUser = Depends(get_current_user)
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
    except Exception as e:
        logger.error(f"创建地点失败: {e}")
        raise HTTPException(500, str(e))


# ==================== 组织 ====================

@router.get("/organizations")
async def get_organizations(
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取组织列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        return ApiResponse(
            success=True,
            data={
                "organizations": [org.dict() for org in wb.worldbuilding.organizations],
                "total": len(wb.worldbuilding.organizations)
            }
        )
    except Exception as e:
        logger.error(f"获取组织列表失败: {e}")
        raise HTTPException(500, str(e))


@router.post("/organizations")
async def create_organization(
    project_path: str = Query(..., description="项目路径"),
    organization_data: OrganizationCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建组织"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        import uuid
        new_organization = Organization(
            id=f"org_{uuid.uuid4().hex[:8]}",
            name=organization_data.name,
            type=organization_data.type,
            description=organization_data.description,
            leader=organization_data.leader
        )
        
        wb.worldbuilding.organizations.append(new_organization)
        wb.save_module("worldbuilding")
        
        return ApiResponse(success=True, data=new_organization.dict())
    except Exception as e:
        logger.error(f"创建组织失败: {e}")
        raise HTTPException(500, str(e))


# ==================== 概念 ====================

@router.get("/concepts")
async def get_concepts(
    project_path: str = Query(..., description="项目路径"),
    category: Optional[str] = Query(None, description="过滤分类"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取概念列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        concepts = wb.worldbuilding.concepts
        
        # 过滤分类
        if category:
            concepts = [c for c in concepts if c.category == category]
        
        return ApiResponse(
            success=True,
            data={
                "concepts": [c.dict() for c in concepts],
                "total": len(concepts)
            }
        )
    except Exception as e:
        logger.error(f"获取概念列表失败: {e}")
        raise HTTPException(500, str(e))


@router.post("/concepts")
async def create_concept(
    project_path: str = Query(..., description="项目路径"),
    concept_data: ConceptCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建概念"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        import uuid
        new_concept = Concept(
            id=f"concept_{uuid.uuid4().hex[:8]}",
            name=concept_data.name,
            category=concept_data.category,
            description=concept_data.description
        )
        
        wb.worldbuilding.concepts.append(new_concept)
        wb.save_module("worldbuilding")
        
        return ApiResponse(success=True, data=new_concept.dict())
    except Exception as e:
        logger.error(f"创建概念失败: {e}")
        raise HTTPException(500, str(e))

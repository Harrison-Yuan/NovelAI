"""
角色 API 端点（重构版 - 使用世界圣经）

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
    Character,
    BasicInfo,
    Personality,
    Background,
    CurrentState,
    DataSource,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request Models ====================

class CharacterCreateRequest(BaseModel):
    """创建角色请求"""
    name: str
    aliases: list[str] = []
    age: Optional[int] = None
    gender: Optional[str] = None
    occupation: Optional[str] = None
    personality_traits: list[str] = []
    personality_description: str = ""
    birthplace: Optional[str] = None
    family: Optional[str] = None
    education: Optional[str] = None


class CharacterUpdateRequest(BaseModel):
    """更新角色请求"""
    name: Optional[str] = None
    aliases: Optional[list[str]] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    occupation: Optional[str] = None
    personality_traits: Optional[list[str]] = None
    personality_description: Optional[str] = None
    birthplace: Optional[str] = None
    family: Optional[str] = None
    education: Optional[str] = None
    power_level: Optional[str] = None
    location: Optional[str] = None
    status: Optional[str] = None


# ==================== API Endpoints ====================

@router.get("")
async def get_characters(
    project_path: str = Query(..., description="项目路径"),
    source: Optional[str] = Query(None, description="过滤数据来源: user/l1_extracted/agent"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取角色列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        characters = wb.characters.characters
        
        # 过滤数据来源
        if source:
            characters = [c for c in characters if c.source.value == source]
        
        return ApiResponse(
            success=True,
            data={
                "characters": [c.dict() for c in characters],
                "total": len(characters)
            }
        )
    except Exception as e:
        logger.error(f"获取角色列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{character_id}")
async def get_character(
    character_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取角色详情"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        character = next(
            (c for c in wb.characters.characters if c.id == character_id),
            None
        )
        
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在"
            )
        
        return ApiResponse(
            success=True,
            data=character.dict()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取角色详情失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("")
async def create_character(
    project_path: str = Query(..., description="项目路径"),
    character_data: CharacterCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建角色"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 检查同名角色
        existing = next(
            (c for c in wb.characters.characters if c.name == character_data.name),
            None
        )
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"角色名称「{character_data.name}」已存在"
            )
        
        # 创建角色
        new_character = Character(
            id=f"char_{uuid.uuid4().hex[:8]}",
            name=character_data.name,
            aliases=character_data.aliases,
            basic_info=BasicInfo(
                age=character_data.age,
                gender=character_data.gender,
                occupation=character_data.occupation
            ),
            personality=Personality(
                traits=character_data.personality_traits,
                description=character_data.personality_description
            ),
            background=Background(
                birthplace=character_data.birthplace,
                family=character_data.family,
                education=character_data.education
            ),
            current_state=CurrentState(
                status="active"
            ),
            source=DataSource.USER,
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        
        # 添加到列表
        wb.characters.characters.append(new_character)
        
        # 保存
        wb.save_module("characters")
        
        logger.info(f"创建角色成功: {character_data.name}")
        
        return ApiResponse(
            success=True,
            message="创建角色成功",
            data=new_character.dict()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建角色失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("/{character_id}")
async def update_character(
    character_id: str,
    project_path: str = Query(..., description="项目路径"),
    character_data: CharacterUpdateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新角色"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 查找角色
        character = next(
            (c for c in wb.characters.characters if c.id == character_id),
            None
        )
        
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在"
            )
        
        # 更新字段
        if character_data.name is not None:
            character.name = character_data.name
        if character_data.aliases is not None:
            character.aliases = character_data.aliases
        if character_data.age is not None:
            character.basic_info.age = character_data.age
        if character_data.gender is not None:
            character.basic_info.gender = character_data.gender
        if character_data.occupation is not None:
            character.basic_info.occupation = character_data.occupation
        if character_data.personality_traits is not None:
            character.personality.traits = character_data.personality_traits
        if character_data.personality_description is not None:
            character.personality.description = character_data.personality_description
        if character_data.birthplace is not None:
            character.background.birthplace = character_data.birthplace
        if character_data.family is not None:
            character.background.family = character_data.family
        if character_data.education is not None:
            character.background.education = character_data.education
        if character_data.power_level is not None:
            character.current_state.power_level = character_data.power_level
        if character_data.location is not None:
            character.current_state.location = character_data.location
        if character_data.status is not None:
            character.current_state.status = character_data.status
        
        character.updated_at = datetime.now()
        
        # 保存
        wb.save_module("characters")
        
        logger.info(f"更新角色成功: {character.name}")
        
        return ApiResponse(
            success=True,
            message="更新角色成功",
            data=character.dict()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新角色失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.delete("/{character_id}")
async def delete_character(
    character_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除角色"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 查找角色
        character = next(
            (c for c in wb.characters.characters if c.id == character_id),
            None
        )
        
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在"
            )
        
        # 删除角色
        wb.characters.characters.remove(character)
        
        # 保存
        wb.save_module("characters")
        
        logger.info(f"删除角色成功: {character.name}")
        
        return ApiResponse(
            success=True,
            message="删除角色成功"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除角色失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

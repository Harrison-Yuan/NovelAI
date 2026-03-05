"""
世界圣经 API 端点

提供世界圣经的 CRUD 接口和同步接口
"""

from typing import Optional, List
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel

from app.api.deps import get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.services.world_bible import (
    WorldBibleManager,
    WorldBibleSyncService,
    Character,
    Conflict,
    Foreshadowing,
    DataSource,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request/Response Models ====================

class SyncRequest(BaseModel):
    """同步请求"""
    chapter_id: str
    l1_data: dict


class BatchSyncRequest(BaseModel):
    """批量同步请求"""
    chapters: List[dict]


class CharacterCreateRequest(BaseModel):
    """创建角色请求"""
    name: str
    aliases: List[str] = []
    age: Optional[int] = None
    gender: Optional[str] = None
    occupation: Optional[str] = None
    personality_traits: List[str] = []
    personality_description: str = ""


class CharacterUpdateRequest(BaseModel):
    """更新角色请求"""
    name: Optional[str] = None
    aliases: Optional[List[str]] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    occupation: Optional[str] = None
    personality_traits: Optional[List[str]] = None
    personality_description: Optional[str] = None


# ==================== 元数据 ====================

@router.get("/{project_path:path}/meta")
async def get_meta(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取世界圣经元数据"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        return ApiResponse(
            success=True,
            data=wb.meta.dict()
        )
    except Exception as e:
        logger.error(f"获取元数据失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== 大纲 ====================

@router.get("/{project_path:path}/outline")
async def get_outline(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取大纲"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        return ApiResponse(
            success=True,
            data=wb.outline.dict()
        )
    except Exception as e:
        logger.error(f"获取大纲失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("/{project_path:path}/outline")
async def update_outline(
    project_path: str,
    outline_data: dict,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新大纲"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 更新大纲数据
        from app.services.world_bible.models import Outline
        wb._outline = Outline(**outline_data)
        
        # 保存
        wb.save_module("outline")
        
        return ApiResponse(
            success=True,
            message="更新大纲成功"
        )
    except Exception as e:
        logger.error(f"更新大纲失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== 角色 ====================

@router.get("/{project_path:path}/characters")
async def get_characters(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user),
    source: Optional[str] = Query(None, description="过滤数据来源: user/l1_extracted/agent")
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


@router.get("/{project_path:path}/characters/{character_id}")
async def get_character(
    project_path: str,
    character_id: str,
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


@router.post("/{project_path:path}/characters")
async def create_character(
    project_path: str,
    character_data: CharacterCreateRequest,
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
        import uuid
        from datetime import datetime
        from app.services.world_bible.models import (
            BasicInfo, Personality, Background, CurrentState
        )
        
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
            background=Background(),
            current_state=CurrentState(),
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


@router.put("/{project_path:path}/characters/{character_id}")
async def update_character(
    project_path: str,
    character_id: str,
    character_data: CharacterUpdateRequest,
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
        from datetime import datetime
        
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


@router.delete("/{project_path:path}/characters/{character_id}")
async def delete_character(
    project_path: str,
    character_id: str,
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


# ==================== 矛盾 ====================

@router.get("/{project_path:path}/conflicts")
async def get_conflicts(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user),
    status_filter: Optional[str] = Query(None, description="过滤状态: ongoing/resolved")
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


# ==================== 伏笔 ====================

@router.get("/{project_path:path}/foreshadowing")
async def get_foreshadowing(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user),
    status_filter: Optional[str] = Query(None, description="过滤状态: active/resolved")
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
                "foreshadowing": [f.dict() for f in foreshadowing],
                "total": len(foreshadowing)
            }
        )
    except Exception as e:
        logger.error(f"获取伏笔列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== 设定 ====================

@router.get("/{project_path:path}/worldbuilding")
async def get_worldbuilding(
    project_path: str,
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


# ==================== 同步 ====================

@router.post("/{project_path:path}/sync")
async def sync_from_l1(
    project_path: str,
    sync_data: SyncRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """从 L1 同步数据"""
    try:
        sync_service = WorldBibleSyncService(Path(project_path))
        
        await sync_service.sync_from_l1(
            chapter_id=sync_data.chapter_id,
            l1_data=sync_data.l1_data
        )
        
        logger.info(f"同步成功: {sync_data.chapter_id}")
        
        return ApiResponse(
            success=True,
            message="同步成功"
        )
    except Exception as e:
        logger.error(f"同步失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("/{project_path:path}/sync-batch")
async def sync_batch(
    project_path: str,
    batch_data: BatchSyncRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """批量同步"""
    try:
        sync_service = WorldBibleSyncService(Path(project_path))
        
        await sync_service.sync_batch(batch_data.chapters)
        
        logger.info(f"批量同步成功: {len(batch_data.chapters)} 个章节")
        
        return ApiResponse(
            success=True,
            message=f"批量同步成功: {len(batch_data.chapters)} 个章节"
        )
    except Exception as e:
        logger.error(f"批量同步失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== 上下文 ====================

@router.get("/{project_path:path}/context")
async def get_context(
    project_path: str,
    max_chars: int = Query(8000, description="最大字符数"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取 Agent 上下文"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        context = wb.to_context(max_chars=max_chars)
        
        return ApiResponse(
            success=True,
            data={"context": context}
        )
    except Exception as e:
        logger.error(f"获取上下文失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

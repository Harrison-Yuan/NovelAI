"""
角色 API 端点（世界圣经版）

使用世界圣经文件存储（.novelai/world_bible/characters.json）。
"角色出现在哪些章节"来自条目的 origin_chapters（采纳 L1 候选时写入的出处），
不再另起一套提及扫描。
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel
from datetime import datetime
import uuid

from app.api.deps import get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import (
    Character,
    CharacterCategory,
    DataSource,
)
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request Models ====================

class CharacterCreateRequest(BaseModel):
    """创建角色请求"""
    name: str
    category_id: Optional[str] = None
    description: Optional[str] = None


# ==================== 工具函数 ====================

def _get_wb():
    """获取世界圣经实例（使用当前打开的项目）"""
    project_path = project_context.get_project_path()
    if not project_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="未打开项目"
        )
    return WorldBibleManager.get_instance(project_path)


def _char_to_list_item(char: Character) -> dict:
    """将 Character 转换为列表项格式（匹配 CharacterListItem）"""
    return {
        "id": char.id,
        "name": char.name,
        "category_id": char.category_id,
        "description": char.description,
        "personality": char.personality.description,
        "background": char.background.summary,
        "appearance": char.appearance,
        "other": char.other,
        "character_relationship": char.relationship,
        "character_status": char.current_state.status,
        "created_at": char.created_at.isoformat() if char.created_at else None,
        "updated_at": char.updated_at.isoformat() if char.updated_at else None,
    }


def _char_to_detail(char: Character) -> dict:
    """将 Character 转换为详情格式（匹配 CharacterDetail）"""
    return {
        "id": char.id,
        "name": char.name,
        "category_id": char.category_id,
        "description": char.description,
        "personality": char.personality.description,
        "background": char.background.summary,
        "appearance": char.appearance,
        "other": char.other,
        "relationship": char.relationship,
        "status": char.current_state.status,
        "created_at": char.created_at.isoformat() if char.created_at else None,
        "updated_at": char.updated_at.isoformat() if char.updated_at else None,
    }


# ==================== 分类接口 ====================

@router.get("/categories/list")
async def list_categories(
    current_user: TokenUser = Depends(get_current_user)
):
    """获取角色分类列表"""
    try:
        wb = _get_wb()
        cats = wb.characters.categories
        return ApiResponse(
            success=True,
            data=[
                {
                    "id": c.id,
                    "name": c.name,
                    "order": c.order,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                }
                for c in sorted(cats, key=lambda x: x.order)
            ]
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取分类列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/categories/create")
async def create_category(
    name: str = Query(...),
    order: Optional[int] = Query(None),
    current_user: TokenUser = Depends(get_current_user)
):
    """创建角色分类"""
    try:
        wb = _get_wb()
        cats = wb.characters.categories
        new_order = order if order is not None else (len(cats) + 1)
        cat = CharacterCategory(
            id=f"cat_{uuid.uuid4().hex[:8]}",
            name=name,
            order=new_order,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        cats.append(cat)
        wb.save_module("characters")
        return ApiResponse(
            success=True,
            message="创建分类成功",
            data={"id": cat.id, "name": cat.name, "order": cat.order}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/categories/{category_id}")
async def update_category(
    category_id: str,
    name: str = Query(...),
    current_user: TokenUser = Depends(get_current_user)
):
    """更新角色分类名称"""
    try:
        wb = _get_wb()
        cat = next((c for c in wb.characters.categories if c.id == category_id), None)
        if not cat:
            raise HTTPException(status_code=404, detail="分类不存在")
        cat.name = name
        cat.updated_at = datetime.now()
        wb.save_module("characters")
        return ApiResponse(success=True, message="更新分类成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/categories/{category_id}")
async def delete_category(
    category_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """删除角色分类"""
    try:
        wb = _get_wb()
        cat = next((c for c in wb.characters.categories if c.id == category_id), None)
        if not cat:
            raise HTTPException(status_code=404, detail="分类不存在")
        wb.characters.categories.remove(cat)
        wb.save_module("characters")
        return ApiResponse(success=True, message="删除分类成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 角色接口 ====================

@router.get("/list")
async def list_characters(
    current_user: TokenUser = Depends(get_current_user)
):
    """获取角色列表"""
    try:
        wb = _get_wb()
        chars = wb.characters.characters
        return ApiResponse(
            success=True,
            data={
                "items": [_char_to_list_item(c) for c in chars],
                "total": len(chars),
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取角色列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/create")
async def create_character(
    request: CharacterCreateRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建角色"""
    try:
        wb = _get_wb()

        char = Character(
            id=f"char_{uuid.uuid4().hex[:8]}",
            name=request.name,
            category_id=request.category_id,
            description=request.description,
            source=DataSource.USER,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        wb.characters.characters.append(char)
        wb.save_module("characters")

        logger.info(f"创建角色成功: {request.name}")
        return ApiResponse(
            success=True,
            message="创建角色成功",
            data={"id": char.id, "name": char.name}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建角色失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/{character_id}/field")
async def update_character_field(
    character_id: str,
    field: str = Query(...),
    value: str = Query(...),
    current_user: TokenUser = Depends(get_current_user)
):
    """更新角色单个字段（自动保存）"""
    try:
        wb = _get_wb()
        char = next((c for c in wb.characters.characters if c.id == character_id), None)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")

        # 字段映射：支持前端字段名和后端字段名
        if field == "name":
            char.name = value
        elif field == "description":
            char.description = value
        elif field == "personality":
            char.personality.description = value
        elif field == "background":
            char.background.summary = value
        elif field == "appearance":
            char.appearance = value
        elif field == "other":
            char.other = value
        elif field in ("relationship", "character_relationship"):
            char.relationship = value
        elif field in ("status", "character_status"):
            char.current_state.status = value
        else:
            logger.warning(f"未知字段: {field}")

        char.updated_at = datetime.now()
        wb.save_module("characters")

        return ApiResponse(success=True, message="保存成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新字段失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{character_id}/chapters")
async def get_character_chapters(
    character_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """角色出现的章节：直接读条目的 origin_chapters（采纳候选时写入的出处）。

    章节被删掉时按身份取不到就跳过，不编造条目。
    """
    try:
        wb = _get_wb()
        char = next((c for c in wb.characters.characters if c.id == character_id), None)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")

        from app.services.chapter.chapter_index import ChapterIndex

        index = ChapterIndex(project_context.get_project_path())
        items = []
        for chapter_no in sorted(char.origin_chapters):
            entry = index.by_no(chapter_no)
            if entry is None:
                continue
            items.append({"id": entry.chapter_id, "title": entry.title, "order": entry.order})

        return ApiResponse(success=True, data={"items": items, "total": len(items)})
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取角色提及章节失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{character_id}")
async def get_character(
    character_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取角色详情"""
    try:
        wb = _get_wb()
        char = next((c for c in wb.characters.characters if c.id == character_id), None)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")
        return ApiResponse(success=True, data=_char_to_detail(char))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取角色详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{character_id}")
async def delete_character(
    character_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """删除角色"""
    try:
        wb = _get_wb()
        char = next((c for c in wb.characters.characters if c.id == character_id), None)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")
        wb.characters.characters.remove(char)
        wb.save_module("characters")
        logger.info(f"删除角色成功: {char.name}")
        return ApiResponse(success=True, message="删除角色成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除角色失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

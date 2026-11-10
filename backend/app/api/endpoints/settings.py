"""
设定管理 API 端点

数据源：世界圣经（world_bible/worldbuilding.json）的 concepts —— 与前端
设定面板共用同一份数据（原 SQLite 概念库 WorldbuildingDB 已退役）。

这里只有设定 CRUD。以前还有一个 POST /worldbuilding/rebuild：把 L1 concepts
绕过用户直接 append 进设定库，与"候选 → 采纳"是两条并行的写入线，已删除
（见 app/api/endpoints/bible_candidates.py）。
"""

import uuid as uuid_lib
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.services.world_bible.manager import WorldBible
from app.services.world_bible.models import PROPOSED_EDIT_FIELD, Concept, proposal_to_api

logger = get_logger(__name__)

router = APIRouter()


# ==================== Pydantic Models ====================

class SettingCategoryCreate(BaseModel):
    name: str
    order: int = 1


class SettingCategoryUpdate(BaseModel):
    name: str


class SettingCreate(BaseModel):
    name: str
    category_id: str
    content: Optional[str] = ""


class SettingUpdate(BaseModel):
    name: Optional[str] = None
    content: Optional[str] = None


# ==================== 世界圣经数据源辅助 ====================

DEFAULT_CATEGORIES = ["世界观设定", "系统设定", "其他"]


def _get_wb() -> WorldBible:
    """获取当前项目的世界圣经（数据源：world_bible/worldbuilding.json）"""
    project_path = project_context.get_project_path()
    if not project_path:
        raise HTTPException(status_code=400, detail="没有打开的项目")
    return WorldBible(project_path)


def _short_uuid() -> str:
    """生成6位短UUID"""
    return uuid_lib.uuid4().hex[:6]


def _adoption_of(c: Concept) -> Optional[str]:
    """这一条设定的采纳态怎么递给前端（**这一个文件里只有一个写法**）。

    设定面板是本仓五格里唯一不走 `模型.dict()` 的那一格：列表与详情各在这里手写了一遍投影，
    所以这一格最容易"某一处漏了 adoption"。实测漏过：盘上写侧真是 `pending`
    （`POST /bible/entry/adoption` 200 落盘），而 `/api/settings/list` 只吐
    `{id, name, category_id}` ⇒ 面板画不出待批标记。封条见
    `tests/test_bible_read_projection.py`。

    `None` 原样说 `None`，不在这里替后端那条唯一判据（`models.is_adopted`）做"没记过＝待批"
    或"没记过＝已采纳"的翻译 —— 前端按三态自己说人话。
    """
    return c.adoption.value if c.adoption else None


def _proposal_of(c: Concept) -> Optional[dict]:
    """这一条上挂着的待采纳改法（v1.28）。与 `_adoption_of` 同一条理由：
    列表与详情都是**手写键清单**，少写一行就是"设定面板说不出哪条挂着改法"，
    而作者面那份形状只在 `models.proposal_to_api` 有一个家，这里不自己拼。
    """
    return proposal_to_api(c)


def _concept_to_dict(c: Concept) -> dict:
    """Concept → dict（前端设定面板的字段）"""
    return {
        "id": c.id,
        "name": c.name,
        "category": c.category,
        "description": c.description,
        "importance": c.importance,
        "source_chapters": c.origin_chapters,
        "adoption": _adoption_of(c),
        # 与上面那条同一个道理：这一格是手写的投影，不补就等于"设定面板说不出哪条
        # 挂着待采纳的改法"，而序列化只有 `models.proposal_to_api` 一个家（v1.28）。
        PROPOSED_EDIT_FIELD: proposal_to_api(c),
    }


def _find_concept(wb: WorldBible, setting_id: str) -> Optional[Concept]:
    """按 id 或 name 查找概念"""
    for c in wb.worldbuilding.concepts:
        if c.id == setting_id or c.name == setting_id:
            return c
    return None


# ==================== 设定分类 API ====================

@router.get("/setting-categories")
async def get_setting_categories():
    """获取设定分类列表（从世界圣经 concepts 的 category 派生）"""
    try:
        wb = _get_wb()
        categories = list(dict.fromkeys(c.category for c in wb.worldbuilding.concepts if c.category))
        if not categories:
            categories = DEFAULT_CATEGORIES

        result = [
            {"id": cat, "name": cat, "order": i + 1}
            for i, cat in enumerate(categories)
        ]

        return {"success": True, "message": "获取成功", "data": result}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取设定分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/setting-categories")
async def create_setting_category(category: SettingCategoryCreate):
    """创建设定分类（分类为概念属性字符串，创建时由概念归属，此处返回成功）"""
    return {
        "success": True,
        "message": "分类创建成功",
        "data": {"id": category.name, "name": category.name, "order": category.order}
    }


@router.put("/setting-categories/{category_id}")
async def update_setting_category(category_id: str, category: SettingCategoryUpdate):
    """更新设定分类名称（把该分类下所有概念的 category 改为新名）"""
    try:
        wb = _get_wb()
        changed = False
        for c in wb.worldbuilding.concepts:
            if c.category == category_id:
                c.category = category.name
                changed = True
        if changed:
            wb.save_module("worldbuilding")

        return {"success": True, "message": "分类更新成功", "data": {"id": category.name, "name": category.name}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新设定分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/setting-categories/{category_id}")
async def delete_setting_category(category_id: str):
    """删除设定分类（分类下有概念时拒绝）"""
    try:
        wb = _get_wb()
        count = sum(1 for c in wb.worldbuilding.concepts if c.category == category_id)
        if count:
            raise HTTPException(status_code=400, detail=f"该分类下还有 {count} 个设定")
        return {"success": True, "message": "分类删除成功", "data": None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除设定分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 设定 CRUD API ====================

@router.get("/settings/list")
async def get_settings():
    """获取设定列表"""
    try:
        wb = _get_wb()
        items = [
            {
                "id": c.id,
                "name": c.name,
                "category_id": c.category,
                "adoption": _adoption_of(c),
                PROPOSED_EDIT_FIELD: _proposal_of(c),
            }
            for c in wb.worldbuilding.concepts
        ]
        return {"success": True, "message": "获取成功", "data": {"items": items, "total": len(items)}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取设定列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/settings/{setting_id}")
async def get_setting(setting_id: str):
    """获取设定详情（按 id 或 name 查询）"""
    try:
        wb = _get_wb()
        concept = _find_concept(wb, setting_id)
        if not concept:
            raise HTTPException(status_code=404, detail="设定不存在")
        d = _concept_to_dict(concept)
        return {
            "success": True,
            "message": "获取成功",
            "data": {
                "id": d["id"],
                "name": d["name"],
                "category_id": d["category"],
                "content": d["description"],
                "source_chapters": d["source_chapters"],
                "importance": d["importance"],
                "adoption": d["adoption"],
                PROPOSED_EDIT_FIELD: d[PROPOSED_EDIT_FIELD],
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/settings")
async def create_setting(setting: SettingCreate):
    """创建设定"""
    try:
        wb = _get_wb()
        concept = Concept(
            id=_short_uuid(),
            name=setting.name,
            category=setting.category_id or "其他",
            description=setting.content or "",
        )
        wb.worldbuilding.concepts.append(concept)
        wb.save_module("worldbuilding")

        return {"success": True, "message": "创建成功",
                "data": {"id": concept.id, "name": concept.name, "category_id": concept.category, "content": concept.description}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/settings/{setting_id}")
async def update_setting_field(setting_id: str, update_data: dict):
    """更新设定字段（content / name / category_id）"""
    try:
        wb = _get_wb()
        concept = _find_concept(wb, setting_id)
        if not concept:
            raise HTTPException(status_code=404, detail="设定不存在")

        if "content" in update_data:
            concept.description = update_data["content"]
        if "name" in update_data and update_data["name"]:
            concept.name = update_data["name"]
        if "category_id" in update_data:
            concept.category = update_data["category_id"]

        wb.save_module("worldbuilding")

        return {"success": True, "message": "更新成功",
                "data": {"id": concept.id, "name": concept.name, "category_id": concept.category, "content": concept.description}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/settings/{setting_id}")
async def delete_setting(setting_id: str):
    """删除设定"""
    try:
        wb = _get_wb()
        concept = _find_concept(wb, setting_id)
        if not concept:
            raise HTTPException(status_code=404, detail="设定不存在")

        wb.worldbuilding.concepts.remove(concept)
        wb.save_module("worldbuilding")

        return {"success": True, "message": "删除成功", "data": None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

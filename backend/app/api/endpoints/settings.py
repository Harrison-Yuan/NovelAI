"""
设定管理 API 端点

数据源：世界圣经（world_bible/worldbuilding.json）的 concepts —— 与前端
世界圣经面板共用同一份数据（方案A收敛：原 SQLite 概念库 WorldbuildingDB 退役）。

包含：设定 CRUD + 世界观 rebuild 功能
"""

import uuid as uuid_lib
from typing import Optional, Dict

from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.services.world_bible.manager import WorldBible
from app.services.world_bible.models import Concept
from app.services.worldbuilding.md_generator import generate_worldbuilding_markdown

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


# ==================== 状态跟踪 ====================

_rebuild_status: Dict[str, Dict] = {}

def _set_rebuild_status(project_path, status: str, message: str):
    from datetime import datetime
    _rebuild_status[str(project_path)] = {
        "status": status,
        "message": message,
        "updated_at": datetime.now().isoformat()
    }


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


def _concept_to_dict(c: Concept) -> dict:
    """Concept → dict（兼容原 SQLite concepts 字段）"""
    props = c.properties or {}
    return {
        "id": c.id,
        "name": c.name,
        "category": c.category,
        "description": c.description,
        "importance": props.get("importance", 5),
        "source_chapters": props.get("source_chapters", []),
    }


def _regenerate_md(wb: WorldBible) -> None:
    """从世界圣经 concepts 重新生成 worldbuilding.md"""
    dicts = [_concept_to_dict(c) for c in wb.worldbuilding.concepts]
    generate_worldbuilding_markdown(dicts, wb.project_path)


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
            _regenerate_md(wb)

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
                "category_id": c.category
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
                "importance": d["importance"]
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
            properties={"importance": 5},
        )
        wb.worldbuilding.concepts.append(concept)
        wb.save_module("worldbuilding")
        _regenerate_md(wb)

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
        _regenerate_md(wb)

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
        _regenerate_md(wb)

        return {"success": True, "message": "删除成功", "data": None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 世界观重建 API ====================

@router.post("/worldbuilding/rebuild")
async def rebuild_worldbuilding(background_tasks: BackgroundTasks):
    """重建世界观设定（从L1聚合并LLM整合，合并进世界圣经 concepts），后台执行"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")

    project_path = project_context.get_project_path()
    _set_rebuild_status(project_path, "running", "正在重建世界观设定...")

    def do_rebuild():
        import asyncio
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                from app.services.worldbuilding.llm_integrator import rebuild_worldbuilding as rebuild
                result = loop.run_until_complete(rebuild(project_path))
                _set_rebuild_status(project_path, "completed", f"重建完成，共 {result} 个concepts")
            finally:
                loop.close()
        except Exception as e:
            logger.error(f"重建失败: {e}", exc_info=True)
            _set_rebuild_status(project_path, "failed", f"重建失败: {str(e)}")

    background_tasks.add_task(do_rebuild)
    return {"success": True, "message": "重建任务已启动", "status_url": "/api/worldbuilding/status"}


@router.get("/worldbuilding/status")
async def get_rebuild_status():
    """获取重建状态"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")

    project_path = str(project_context.get_project_path())
    status = _rebuild_status.get(project_path, {"status": "idle", "message": "未开始重建"})
    return {"success": True, **status}


@router.get("/worldbuilding/markdown")
async def get_markdown():
    """获取MD视图内容（供Agent查询）"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")

    try:
        from app.services.worldbuilding.md_generator import get_worldbuilding_markdown
        content = get_worldbuilding_markdown()
        if not content:
            return {"success": True, "content": "# 世界观规则设定\n\n> 暂无数据，请先执行rebuild"}
        return {"success": True, "content": content}
    except Exception as e:
        logger.error(f"获取MD失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

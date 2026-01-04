"""
设定管理 API 端点

本地项目架构 - 使用项目目录SQLite
包含：设定CRUD + 世界观rebuild功能
"""

from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from typing import Optional, Dict
from pydantic import BaseModel

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.services.worldbuilding.db import WorldbuildingDB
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


# ==================== 设定分类 API ====================

@router.get("/setting-categories")
async def get_setting_categories():
    """获取设定分类列表"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        categories = db.get_categories()
        
        if not categories:
            categories = ["世界观设定", "系统设定", "其他"]
        
        result = [
            {"id": cat, "name": cat, "order": i + 1}
            for i, cat in enumerate(categories)
        ]
        
        return {"success": True, "message": "获取成功", "data": result}
    except Exception as e:
        logger.error(f"获取设定分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/setting-categories")
async def create_setting_category(category: SettingCategoryCreate):
    """创建设定分类"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    return {
        "success": True, 
        "message": "分类创建成功", 
        "data": {"id": category.name, "name": category.name, "order": category.order}
    }


@router.put("/setting-categories/{category_id}")
async def update_setting_category(category_id: str, category: SettingCategoryUpdate):
    """更新设定分类名称"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        concepts = db.get_by_category(category_id)
        for concept in concepts:
            db.update_concept(concept['name'], {'category': category.name})
        
        all_concepts = db.get_all()
        generate_worldbuilding_markdown(all_concepts)
        
        return {"success": True, "message": "分类更新成功", "data": {"id": category.name, "name": category.name}}
    except Exception as e:
        logger.error(f"更新设定分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/setting-categories/{category_id}")
async def delete_setting_category(category_id: str):
    """删除设定分类"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        concepts = db.get_by_category(category_id)
        if concepts:
            raise HTTPException(status_code=400, detail=f"该分类下还有 {len(concepts)} 个设定")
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
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        concepts = db.get_all()
        
        # 列表返回id, name, category_id, parent_name
        items = [
            {
                "id": c.get('uuid', c['name']),
                "name": c['name'],
                "category_id": c.get('category', '其他'),
                "parent_name": c.get('parent_name')
            }
            for c in concepts
        ]
        
        return {"success": True, "message": "获取成功", "data": {"items": items, "total": len(items)}}
    except Exception as e:
        logger.error(f"获取设定列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/settings/{setting_id}")
async def get_setting(setting_id: str):
    """获取设定详情（通过uuid查询）"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        # 先按uuid查，找不到再按name查（兼容旧数据）
        concept = db.get_by_uuid(setting_id)
        if not concept:
            concept = db.get_by_name(setting_id)
        
        if not concept:
            raise HTTPException(status_code=404, detail="设定不存在")
        
        return {
            "success": True,
            "message": "获取成功",
            "data": {
                "id": concept.get('uuid', concept['name']),
                "name": concept['name'],
                "category_id": concept.get('category', '其他'),
                "parent_name": concept.get('parent_name'),
                "content": concept.get('description', ''),
                "source_chapters": concept.get('source_chapters', []),
                "importance": concept.get('importance', 5)
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取设定详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/settings")
async def create_setting(setting: SettingCreate):
    """创建设定"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        concept_id = db.add_concept({'name': setting.name, 'category': setting.category_id, 'description': setting.content or '', 'importance': 5})
        
        all_concepts = db.get_all()
        generate_worldbuilding_markdown(all_concepts)
        
        return {"success": True, "message": "创建成功", "data": {"id": str(concept_id), "name": setting.name, "category_id": setting.category_id, "content": setting.content}}
    except Exception as e:
        logger.error(f"创建设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/settings/{setting_id}")
async def update_setting_field(setting_id: str, update_data: dict):
    """更新设定字段"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        updates = {}
        if 'content' in update_data:
            updates['description'] = update_data['content']
        
        if updates:
            success = db.update_concept(setting_id, updates)
            if not success:
                raise HTTPException(status_code=404, detail="设定不存在")
            all_concepts = db.get_all()
            generate_worldbuilding_markdown(all_concepts)
        
        concept = db.get_by_name(setting_id)
        return {"success": True, "message": "更新成功", "data": {"id": str(concept.get('id', setting_id)), "name": concept['name'], "category_id": concept.get('category', '其他'), "content": concept.get('description', '')} if concept else None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/settings/{setting_id}")
async def delete_setting(setting_id: str):
    """删除设定"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        success = db.delete_concept(setting_id)
        if not success:
            raise HTTPException(status_code=404, detail="设定不存在")
        
        all_concepts = db.get_all()
        generate_worldbuilding_markdown(all_concepts)
        
        return {"success": True, "message": "删除成功", "data": None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 世界观重建 API ====================

@router.post("/worldbuilding/rebuild")
async def rebuild_worldbuilding(background_tasks: BackgroundTasks):
    """重建世界观设定（从L1聚合并LLM整合），后台执行"""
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


# ==================== 设定 API ====================

@router.get("/settings/list")
async def get_settings(work_id: str = Query(...)):
    """获取设定列表"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        concepts = db.get_all()
        
        # 转换为前端期望的格式
        items = [
            {
                "id": str(c.get('id', c['name'])),
                "name": c['name'],
                "category_id": c.get('category', '其他'),
                "content": c.get('description', '')
            }
            for c in concepts
        ]
        
        return {
            "success": True,
            "message": "获取成功",
            "data": {"items": items, "total": len(items)}
        }
    except Exception as e:
        logger.error(f"获取设定列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/settings/{setting_id}")
async def get_setting(setting_id: str):
    """获取设定详情"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        # 尝试用name查询
        concept = db.get_by_name(setting_id)
        
        if not concept:
            raise HTTPException(status_code=404, detail="设定不存在")
        
        return {
            "success": True,
            "message": "获取成功",
            "data": {
                "id": str(concept.get('id', concept['name'])),
                "name": concept['name'],
                "category_id": concept.get('category', '其他'),
                "content": concept.get('description', '')
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取设定详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/settings")
async def create_setting(setting: SettingCreate):
    """创建设定"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        concept_id = db.add_concept({
            'name': setting.name,
            'category': setting.category_id,
            'description': setting.content or '',
            'importance': 5
        })
        
        # 重新生成MD
        all_concepts = db.get_all()
        generate_worldbuilding_markdown(all_concepts)
        
        return {
            "success": True,
            "message": "创建成功",
            "data": {
                "id": str(concept_id),
                "name": setting.name,
                "category_id": setting.category_id,
                "content": setting.content
            }
        }
    except Exception as e:
        logger.error(f"创建设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/settings/{setting_id}")
async def update_setting_field(setting_id: str, update_data: dict):
    """更新设定字段"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        
        # 转换字段名
        updates = {}
        if 'name' in update_data:
            # name更新需要删除旧记录创建新记录（因为name是唯一键）
            pass  # 暂不支持修改name
        if 'content' in update_data:
            updates['description'] = update_data['content']
        
        if updates:
            success = db.update_concept(setting_id, updates)
            if not success:
                raise HTTPException(status_code=404, detail="设定不存在")
            
            # 重新生成MD
            all_concepts = db.get_all()
            generate_worldbuilding_markdown(all_concepts)
        
        concept = db.get_by_name(setting_id)
        return {
            "success": True,
            "message": "更新成功",
            "data": {
                "id": str(concept.get('id', setting_id)),
                "name": concept['name'],
                "category_id": concept.get('category', '其他'),
                "content": concept.get('description', '')
            } if concept else None
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/settings/{setting_id}")
async def delete_setting(setting_id: str):
    """删除设定"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        success = db.delete_concept(setting_id)
        
        if not success:
            raise HTTPException(status_code=404, detail="设定不存在")
        
        # 重新生成MD
        all_concepts = db.get_all()
        generate_worldbuilding_markdown(all_concepts)
        
        return {"success": True, "message": "删除成功", "data": None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

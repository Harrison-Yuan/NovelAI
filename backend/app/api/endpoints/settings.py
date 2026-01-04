"""
设定管理 API 端点

重构为本地项目架构，使用项目目录下的SQLite而非远程数据库
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Optional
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
    work_id: str
    order: int = 1


class SettingCategoryUpdate(BaseModel):
    name: str


class SettingCreate(BaseModel):
    name: str
    work_id: str
    category_id: str
    content: Optional[str] = ""


class SettingUpdate(BaseModel):
    name: Optional[str] = None
    content: Optional[str] = None


# ==================== 设定分类 API ====================

@router.get("/setting-categories")
async def get_setting_categories(work_id: str = Query(...)):
    """获取设定分类列表"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        categories = db.get_categories()
        
        # 如果没有分类，创建默认分类
        if not categories:
            categories = ["世界观设定", "系统设定", "其他"]
        
        # 转换为前端期望的格式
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
    """创建设定分类（本地架构中，分类在创建设定时自动创建）"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    # 本地架构中，分类是概念的category字段，不需要单独创建
    return {
        "success": True, 
        "message": "分类创建成功", 
        "data": {
            "id": category.name,
            "name": category.name,
            "order": category.order
        }
    }


@router.put("/setting-categories/{category_id}")
async def update_setting_category(category_id: str, category: SettingCategoryUpdate):
    """更新设定分类名称"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        db = WorldbuildingDB()
        # 更新所有该分类下的概念
        concepts = db.get_by_category(category_id)
        for concept in concepts:
            db.update_concept(concept['name'], {'category': category.name})
        
        # 重新生成MD
        all_concepts = db.get_all()
        generate_worldbuilding_markdown(all_concepts)
        
        return {
            "success": True,
            "message": "分类更新成功",
            "data": {"id": category.name, "name": category.name}
        }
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
        # 检查是否有设定在该分类下
        concepts = db.get_by_category(category_id)
        if concepts:
            raise HTTPException(status_code=400, detail=f"该分类下还有 {len(concepts)} 个设定")
        
        return {"success": True, "message": "分类删除成功", "data": None}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除设定分类失败: {e}")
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

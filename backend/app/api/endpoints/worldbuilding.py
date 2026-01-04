"""
世界观规则设定API

提供CRUD操作和rebuild功能
"""

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context

logger = get_logger(__name__)


router = APIRouter(tags=["worldbuilding"])


# ==================== Pydantic Models ====================

class ConceptCreate(BaseModel):
    """创建concept请求"""
    name: str = Field(..., description="名称")
    category: str = Field(..., description="分类")
    description: str = Field("", description="描述")
    importance: int = Field(5, ge=1, le=10, description="重要性")
    parent_name: Optional[str] = Field(None, description="父级名称")
    source_chapters: List[int] = Field(default_factory=list, description="来源章节")


class ConceptUpdate(BaseModel):
    """更新concept请求"""
    description: Optional[str] = None
    importance: Optional[int] = Field(None, ge=1, le=10)
    parent_name: Optional[str] = None
    category: Optional[str] = None
    source_chapters: Optional[List[int]] = None


class WorldbuildingResponse(BaseModel):
    """完整世界观响应"""
    success: bool
    total: int
    categories: List[str]
    concepts: List[Dict[str, Any]]


# ==================== API Endpoints ====================

@router.get("", response_model=WorldbuildingResponse)
async def get_worldbuilding():
    """获取完整世界观设定"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        from app.services.worldbuilding.db import WorldbuildingDB
        
        db = WorldbuildingDB()
        concepts = db.get_all()
        categories = db.get_categories()
        
        return {
            "success": True,
            "total": len(concepts),
            "categories": categories,
            "concepts": concepts
        }
    except Exception as e:
        logger.error(f"获取世界观设定失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/category/{category}")
async def get_by_category(category: str):
    """按分类获取"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        from app.services.worldbuilding.db import WorldbuildingDB
        
        db = WorldbuildingDB()
        concepts = db.get_by_category(category)
        
        return {
            "success": True,
            "category": category,
            "total": len(concepts),
            "concepts": concepts
        }
    except Exception as e:
        logger.error(f"按分类获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/concept/{name}")
async def get_concept(name: str):
    """获取单个concept"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        from app.services.worldbuilding.db import WorldbuildingDB
        
        db = WorldbuildingDB()
        concept = db.get_by_name(name)
        
        if not concept:
            raise HTTPException(status_code=404, detail=f"未找到: {name}")
        
        return {"success": True, "concept": concept}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取concept失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/concept")
async def create_concept(data: ConceptCreate):
    """创建concept"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        from app.services.worldbuilding.db import WorldbuildingDB
        from app.services.worldbuilding.md_generator import generate_worldbuilding_markdown
        
        db = WorldbuildingDB()
        concept_id = db.add_concept(data.model_dump())
        
        # 重新生成MD视图
        all_concepts = db.get_all()
        generate_worldbuilding_markdown(all_concepts)
        
        return {"success": True, "id": concept_id, "message": f"已创建: {data.name}"}
    except Exception as e:
        logger.error(f"创建concept失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/concept/{name}")
async def update_concept(name: str, data: ConceptUpdate):
    """更新concept"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        from app.services.worldbuilding.db import WorldbuildingDB
        from app.services.worldbuilding.md_generator import generate_worldbuilding_markdown
        
        db = WorldbuildingDB()
        updates = {k: v for k, v in data.model_dump().items() if v is not None}
        
        if not updates:
            return {"success": True, "message": "没有需要更新的内容"}
        
        success = db.update_concept(name, updates)
        
        if not success:
            raise HTTPException(status_code=404, detail=f"未找到: {name}")
        
        # 重新生成MD视图
        all_concepts = db.get_all()
        generate_worldbuilding_markdown(all_concepts)
        
        return {"success": True, "message": f"已更新: {name}"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新concept失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/concept/{name}")
async def delete_concept(name: str):
    """删除concept"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        from app.services.worldbuilding.db import WorldbuildingDB
        from app.services.worldbuilding.md_generator import generate_worldbuilding_markdown
        
        db = WorldbuildingDB()
        success = db.delete_concept(name)
        
        if not success:
            raise HTTPException(status_code=404, detail=f"未找到: {name}")
        
        # 重新生成MD视图
        all_concepts = db.get_all()
        generate_worldbuilding_markdown(all_concepts)
        
        return {"success": True, "message": f"已删除: {name}"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除concept失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rebuild")
async def rebuild_worldbuilding(background_tasks: BackgroundTasks):
    """
    重建世界观设定（从L1聚合并LLM整合）
    
    后台执行，不阻塞请求。可通过 GET /status 查询进度。
    """
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    project_path = project_context.get_project_path()
    
    # 使用全局状态跟踪
    _set_rebuild_status(project_path, "running", "正在重建世界观设定...")
    
    def do_rebuild():
        """后台同步执行（BackgroundTasks需要同步函数）"""
        import asyncio
        try:
            # 创建新的事件循环执行异步操作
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
    
    return {
        "success": True, 
        "message": "重建任务已启动",
        "status_url": "/api/worldbuilding/status"
    }


# ==================== 状态跟踪 ====================

_rebuild_status: Dict[str, Dict] = {}

def _set_rebuild_status(project_path, status: str, message: str):
    """设置重建状态"""
    from datetime import datetime
    _rebuild_status[str(project_path)] = {
        "status": status,  # running / completed / failed
        "message": message,
        "updated_at": datetime.now().isoformat()
    }

@router.get("/status")
async def get_rebuild_status():
    """获取重建状态"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    project_path = str(project_context.get_project_path())
    status = _rebuild_status.get(project_path, {
        "status": "idle",
        "message": "未开始重建"
    })
    
    return {"success": True, **status}


@router.get("/markdown")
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
"""
大纲API端点

提供大纲的CRUD操作和填充触发
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from pathlib import Path

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.services.outline.outline_store import OutlineStore
from app.services.outline.outline_builder import OutlineBuilder
from app.services.summary.l1_index_store import L1IndexStore

logger = get_logger(__name__)

router = APIRouter(prefix="/outline", tags=["大纲管理"])


@router.get("")
async def get_outline():
    """获取当前项目的大纲"""
    project_path = project_context.get_project_path()
    if not project_path:
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    store = OutlineStore(project_path)
    outline = store.load()
    
    if not outline:
        return {"exists": False, "outline": None}
    
    return {"exists": True, "outline": outline.model_dump()}


@router.post("/fill-from-l1")
async def fill_outline_from_l1():
    """
    从L1数据填充大纲
    
    触发逻辑：读取所有L1数据，填充到大纲结构
    """
    project_path = project_context.get_project_path()
    if not project_path:
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    try:
        # 1. 读取所有L1数据
        l1_store = L1IndexStore(project_path)
        l1_list = l1_store.load_all_l1()
        
        if not l1_list:
            raise HTTPException(status_code=404, detail="没有L1数据，请先进行章节提取")
        
        logger.info(f"📋 开始填充大纲，L1数据: {len(l1_list)} 章")
        
        # 2. 获取项目ID（从项目路径生成）
        project_id = Path(project_path).name
        
        # 3. 填充大纲
        builder = OutlineBuilder(project_path)
        outline = builder.build_from_l1_list(
            l1_data_list=l1_list,
            project_id=project_id,
            title=""
        )
        
        # 4. 返回结果
        return {
            "success": True,
            "message": f"大纲填充完成: {len(outline.entities)} 实体, {len(outline.relations)} 关系",
            "stats": {
                "entities": len(outline.entities),
                "relations": len(outline.relations),
                "timeline_volumes": len(outline.timeline),
                "active_hooks": len(outline.plot_hooks.active),
                "resolved_hooks": len(outline.plot_hooks.resolved)
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 大纲填充失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("")
async def delete_outline():
    """删除大纲"""
    project_path = project_context.get_project_path()
    if not project_path:
        raise HTTPException(status_code=400, detail="没有打开的项目")
    
    store = OutlineStore(project_path)
    success = store.delete()
    
    return {"success": success}

"""
世界观规则设定API

只保留rebuild和status接口，CRUD由settings.py处理
"""

from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import Dict

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context

logger = get_logger(__name__)

router = APIRouter(tags=["worldbuilding"])


# ==================== 状态跟踪 ====================

_rebuild_status: Dict[str, Dict] = {}

def _set_rebuild_status(project_path, status: str, message: str):
    """设置重建状态"""
    from datetime import datetime
    _rebuild_status[str(project_path)] = {
        "status": status,
        "message": message,
        "updated_at": datetime.now().isoformat()
    }


# ==================== API Endpoints ====================

@router.post("/rebuild")
async def rebuild_worldbuilding(background_tasks: BackgroundTasks):
    """
    重建世界观设定（从L1聚合并LLM整合）
    
    后台执行，不阻塞请求。可通过 GET /status 查询进度。
    """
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
    
    return {
        "success": True, 
        "message": "重建任务已启动",
        "status_url": "/api/worldbuilding/status"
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
"""
全局索引 API 端点

提供全局索引构建、查询、进度监控等功能
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Depends
from typing import Dict, Optional
from pydantic import BaseModel

from app.core.logging_config import get_logger
from app.services.summary.global_index_builder import GlobalIndexBuilder
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.l2_arc_store import L2ArcStore
from app.services.summary.l3_global_store import L3GlobalStore
from app.services.chapter_service import get_chapters_by_work_id

logger = get_logger(__name__)

router = APIRouter(prefix="/global-index", tags=["global-index"])


# 全局进度跟踪
_build_progress = {}


class BuildIndexRequest(BaseModel):
    """构建索引请求"""
    work_id: str
    arc_size: int = 10  # 每个剧情弧包含的章节数
    max_concurrency: int = 50  # 最大并发数


class IndexProgressResponse(BaseModel):
    """索引进度响应"""
    work_id: str
    status: str  # building/completed/failed/not_started
    progress: Optional[Dict] = None
    error: Optional[str] = None


class IndexStatsResponse(BaseModel):
    """索引统计响应"""
    work_id: str
    l1_count: int
    l2_count: int
    l3_exists: bool
    last_updated: Optional[str] = None


@router.post("/build", response_model=Dict)
async def build_global_index(
    request: BuildIndexRequest,
    background_tasks: BackgroundTasks
):
    """
    触发全局索引构建
    
    - 在后台异步构建
    - 立即返回，不阻塞
    - 可通过 /progress 查询进度
    """
    work_id = request.work_id
    
    # 检查是否已在构建中
    if work_id in _build_progress and _build_progress[work_id]["status"] == "building":
        raise HTTPException(
            status_code=400,
            detail=f"索引正在构建中，请稍后再试"
        )
    
    # 初始化进度
    _build_progress[work_id] = {
        "status": "building",
        "progress": {
            "phase": "initializing",
            "current": 0,
            "total": 0
        },
        "error": None
    }
    
    # 添加后台任务
    background_tasks.add_task(
        _build_index_task,
        work_id,
        request.arc_size,
        request.max_concurrency
    )
    
    logger.info(f"🚀 触发全局索引构建: work_id={work_id}")
    
    return {
        "message": "索引构建已启动",
        "work_id": work_id,
        "status": "building"
    }


@router.get("/progress/{work_id}", response_model=IndexProgressResponse)
async def get_build_progress(work_id: str):
    """查询索引构建进度"""
    
    if work_id not in _build_progress:
        # 检查是否已完成
        l1_store = L1IndexStore(work_id)
        if l1_store.get_indexed_count() > 0:
            return IndexProgressResponse(
                work_id=work_id,
                status="completed",
                progress=None
            )
        else:
            return IndexProgressResponse(
                work_id=work_id,
                status="not_started",
                progress=None
            )
    
    progress_data = _build_progress[work_id]
    
    return IndexProgressResponse(
        work_id=work_id,
        status=progress_data["status"],
        progress=progress_data.get("progress"),
        error=progress_data.get("error")
    )


@router.get("/stats/{work_id}", response_model=IndexStatsResponse)
async def get_index_stats(work_id: str):
    """获取索引统计信息"""
    
    l1_store = L1IndexStore(work_id)
    l2_store = L2ArcStore(work_id)
    l3_store = L3GlobalStore(work_id)
    
    l3_data = l3_store.get_l3()
    
    return IndexStatsResponse(
        work_id=work_id,
        l1_count=l1_store.get_indexed_count(),
        l2_count=l2_store.get_indexed_count(),
        l3_exists=l3_store.exists(),
        last_updated=l3_data["updated_at"] if l3_data else None
    )


@router.get("/l1/{work_id}/{chapter_id}")
async def get_l1_data(work_id: str, chapter_id: str):
    """获取 L1 章节索引数据"""
    
    l1_store = L1IndexStore(work_id)
    l1_data = l1_store.get_l1(chapter_id)
    
    if not l1_data:
        raise HTTPException(status_code=404, detail="章节索引不存在")
    
    return l1_data


@router.get("/l2/{work_id}/{arc_id}")
async def get_l2_data(work_id: str, arc_id: str):
    """获取 L2 剧情弧数据"""
    
    l2_store = L2ArcStore(work_id)
    l2_data = l2_store.get_l2(arc_id)
    
    if not l2_data:
        raise HTTPException(status_code=404, detail="剧情弧不存在")
    
    return l2_data


@router.get("/l3/{work_id}")
async def get_l3_data(work_id: str):
    """获取 L3 全局大纲数据"""
    
    l3_store = L3GlobalStore(work_id)
    l3_data = l3_store.get_l3()
    
    if not l3_data:
        raise HTTPException(status_code=404, detail="全局大纲不存在")
    
    return l3_data


@router.delete("/rebuild/{work_id}")
async def rebuild_index(
    work_id: str,
    background_tasks: BackgroundTasks,
    arc_size: int = 10,
    max_concurrency: int = 50
):
    """
    重建全局索引
    
    - 清除现有索引
    - 重新构建
    """
    logger.info(f"🔄 重建全局索引: work_id={work_id}")
    
    # TODO: 清除现有索引数据
    
    # 触发构建
    return await build_global_index(
        BuildIndexRequest(
            work_id=work_id,
            arc_size=arc_size,
            max_concurrency=max_concurrency
        ),
        background_tasks
    )


# ==================== 后台任务 ====================

async def _build_index_task(
    work_id: str,
    arc_size: int,
    max_concurrency: int
):
    """后台索引构建任务"""
    
    try:
        logger.info(f"📖 开始后台索引构建: work_id={work_id}")
        
        # 更新进度
        _build_progress[work_id]["progress"] = {
            "phase": "loading_chapters",
            "current": 0,
            "total": 0
        }
        
        # 1. 加载章节
        chapters = await get_chapters_by_work_id(work_id)
        
        if not chapters:
            raise ValueError(f"没有找到章节: work_id={work_id}")
        
        total_chapters = len(chapters)
        
        # 更新进度
        _build_progress[work_id]["progress"] = {
            "phase": "building_l1",
            "current": 0,
            "total": total_chapters
        }
        
        # 2. 构建索引
        builder = GlobalIndexBuilder(work_id, max_concurrency)
        
        # TODO: 添加进度回调
        stats = await builder.build_complete_index(
            chapters=chapters,
            arc_size=arc_size
        )
        
        # 3. 完成
        _build_progress[work_id] = {
            "status": "completed",
            "progress": {
                "phase": "completed",
                "current": total_chapters,
                "total": total_chapters
            },
            "stats": stats,
            "error": None
        }
        
        logger.info(f"✅ 后台索引构建完成: work_id={work_id}")
        
    except Exception as e:
        logger.error(f"❌ 后台索引构建失败: work_id={work_id}, 错误: {e}", exc_info=True)
        
        _build_progress[work_id] = {
            "status": "failed",
            "progress": None,
            "error": str(e)
        }

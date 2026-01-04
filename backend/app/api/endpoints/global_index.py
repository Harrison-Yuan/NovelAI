"""
全局索引 API 端点

提供全局索引构建、查询、进度监控等功能
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from typing import Dict, Optional, List
from pydantic import BaseModel
from pathlib import Path
import json
import asyncio
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig
from app.services.summary.global_index_builder import GlobalIndexBuilder
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.l2_arc_store import L2ArcStore
from app.services.summary.l3_global_store import L3GlobalStore

logger = get_logger(__name__)

router = APIRouter(prefix="/global-index", tags=["global-index"])


# 全局进度跟踪
_build_progress = {}


class BuildIndexRequest(BaseModel):
    """构建索引请求"""
    arc_size: int = 10  # 每个剧情弧包含的章节数
    max_concurrency: int = 10  # 最大并发数（降低以避免API连接断开）


class IndexProgressResponse(BaseModel):
    """索引进度响应"""
    work_id: str
    status: str  # building/completed/failed/not_started
    progress: Optional[Dict] = None
    error: Optional[str] = None


class IndexStatsResponse(BaseModel):
    """索引统计响应"""
    work_id: str
    total_chapters: int  # 总章节数
    l1_count: int  # 已索引章节数
    l2_count: int  # 已提取的剧情弧数
    l2_total: int  # 应该有的剧情弧总数 🔥 新增
    l2_progress: float  # L2 提取进度（0.0-1.0） 🔥 新增
    l3_exists: bool
    last_updated: Optional[str] = None


def _get_work_id_from_project(project_path: Path) -> str:
    """从项目配置文件读取 work_id"""
    try:
        config_file = StorageConfig.get_project_config_path(project_path)
        if config_file.exists():
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get("work_id", "unknown")
    except Exception as e:
        logger.warning(f"读取项目配置失败: {e}")
    return "unknown"


def _validate_project_path(project_path: str) -> Path:
    """验证项目路径"""
    path = Path(project_path)
    
    # 检查路径是否存在
    if not path.exists():
        raise HTTPException(
            status_code=400,
            detail=f"项目路径不存在: {project_path}"
        )
    
    # 检查是否是有效的项目（包含 .novelai 目录）
    novelai_dir = path / ".novelai"
    if not novelai_dir.exists():
        raise HTTPException(
            status_code=400,
            detail=f"无效的项目路径（缺少 .novelai 目录）: {project_path}"
        )
    
    return path


@router.post("/build", response_model=Dict)
async def build_global_index(
    request: BuildIndexRequest,
    project_path: str = Query(..., description="项目根目录路径")
):
    """
    触发全局索引构建
    
    - 在后台异步构建
    - 立即返回，不阻塞
    - 可通过 /progress 查询进度
    """
    try:
        # 验证项目路径
        path = _validate_project_path(project_path)
        work_id = _get_work_id_from_project(path)
        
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
                "total": 0,
                "tokens_used": 0  # 🔥 累计tokens消耗
            },
            "error": None
        }
        
        # 触发后台任务（真正异步）
        asyncio.create_task(
            _build_index_task(
                project_path=project_path,
                arc_size=request.arc_size,
                max_concurrency=request.max_concurrency
            )
        )
        
        logger.info(f"🚀 触发全局索引构建: work_id={work_id}, path={project_path}")
        
        return {
            "message": "索引构建已启动",
            "work_id": work_id,
            "status": "building"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"触发索引构建失败: {e}")
        raise HTTPException(
            status_code=400,
            detail=f"项目初始化失败: {str(e)}"
        )


@router.get("/progress", response_model=IndexProgressResponse)
async def get_build_progress(project_path: str = Query(..., description="项目根目录路径")):
    """查询索引构建进度"""
    try:
        # 验证项目路径
        path = _validate_project_path(project_path)
        work_id = _get_work_id_from_project(path)
        
        if work_id not in _build_progress:
            # 检查是否已完成
            try:
                l1_store = L1IndexStore(path)
                if l1_store.get_indexed_count() > 0:
                    return IndexProgressResponse(
                        work_id=work_id,
                        status="completed",
                        progress=None
                    )
            except:
                pass
            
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
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"获取索引进度失败: {e}")
        return IndexProgressResponse(
            work_id="unknown",
            status="not_started",
            progress=None
        )


@router.get("/stats", response_model=IndexStatsResponse)
async def get_index_stats(project_path: str = Query(..., description="项目根目录路径")):
    """获取索引统计信息"""
    try:
        # 验证项目路径
        path = _validate_project_path(project_path)
        
        # 统计总章节数
        chapters_dir = path / "chapters"
        total_chapters = 0
        if chapters_dir.exists():
            total_chapters = len(list(chapters_dir.glob("chapter_*.md")))
        
        # 初始化存储类（传递字符串而不是 Path 对象）
        l1_store = L1IndexStore(str(path))
        l2_store = L2ArcStore(str(path))
        l3_store = L3GlobalStore(str(path))
        
        # 获取 work_id
        work_id = _get_work_id_from_project(path)
        
        l3_data = l3_store.get_l3()
        
        # 🔥 计算 L2 统计信息
        arc_size = 10  # 默认 10 章/弧
        l2_total = (total_chapters + arc_size - 1) // arc_size if total_chapters > 0 else 0
        l2_count = l2_store.get_indexed_count()
        l2_progress = l2_count / l2_total if l2_total > 0 else 0.0
        
        logger.info(
            f"📊 索引统计: 总章节={total_chapters}, "
            f"L1={l1_store.get_indexed_count()}/{total_chapters}, "
            f"L2={l2_count}/{l2_total} ({l2_progress*100:.1f}%)"
        )
        
        return IndexStatsResponse(
            work_id=work_id,
            total_chapters=total_chapters,
            l1_count=l1_store.get_indexed_count(),
            l2_count=l2_count,
            l2_total=l2_total,  # 🔥 新增
            l2_progress=l2_progress,  # 🔥 新增
            l3_exists=l3_store.exists(),
            last_updated=l3_data["updated_at"] if l3_data else None
        )
    except HTTPException:
        raise
    except Exception as e:
        # 其他错误，返回空数据
        logger.warning(f"获取索引统计失败: {e}")
        return IndexStatsResponse(
            work_id="unknown",
            total_chapters=0,
            l1_count=0,
            l2_count=0,
            l2_total=0,  # 🔥 新增
            l2_progress=0.0,  # 🔥 新增
            l3_exists=False,
            last_updated=None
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
    arc_size: int = 10,
    max_concurrency: int = 10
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


@router.post("/resume")
async def resume_index_build():
    """
    从中断处继续索引构建
    
    - 读取进度文件
    - 继续未完成的索引
    """
    from app.services.project.project_context import project_context
    
    # 检查项目是否打开
    if not project_context.is_project_open():
        raise HTTPException(
            status_code=400,
            detail="项目未打开，请先打开一个项目"
        )
    
    # 获取 work_id
    work_id = project_context.get_work_id()
    if not work_id:
        raise HTTPException(
            status_code=400,
            detail="无法获取项目 ID"
        )
    
    # 检查进度文件
    progress = project_context.load_index_progress()
    
    if not progress:
        raise HTTPException(
            status_code=404,
            detail="没有找到未完成的索引"
        )
    
    if progress.get("status") != "building":
        raise HTTPException(
            status_code=400,
            detail=f"索引状态为 {progress.get('status')}，无需续传"
        )
    
    # 检查是否已在构建中
    if work_id in _build_progress and _build_progress[work_id]["status"] == "building":
        raise HTTPException(
            status_code=400,
            detail=f"索引正在构建中，请稍后再试"
        )
    
    # 初始化进度
    _build_progress[work_id] = {
        "status": "building",
        "progress": progress.get("progress"),
        "error": None
    }
    
    # 触发续传任务（真正异步）
    asyncio.create_task(
        _resume_index_task(progress)
    )
    
    logger.info(f"🔄 触发索引续传: work_id={work_id}")
    
    return {
        "message": "索引续传已启动",
        "work_id": work_id,
        "resumed_from": progress.get("progress", {}).get("l1", {}).get("indexed_chapters", 0)
    }


# ==================== 后台任务 ====================

async def _build_index_task(
    project_path: str,
    arc_size: int,
    max_concurrency: int
):
    """后台索引构建任务"""
    
    work_id = "unknown"  # 初始化，防止 except 块中未定义
    
    try:
        # 使用项目路径而不是 project_context
        path = Path(project_path)
        work_id = _get_work_id_from_project(path)
        
        logger.info(f"📖 开始后台索引构建: work_id={work_id}, path={project_path}")
        
        # 更新进度
        _build_progress[work_id]["progress"] = {
            "phase": "loading_chapters",
            "current": 0,
            "total": 0
        }
        
        # 1. 从本地文件系统加载章节
        chapters_dir = path / "chapters"
        if not chapters_dir.exists():
            raise ValueError(f"章节目录不存在: {chapters_dir}")
        
        logger.info(f"📂 章节目录: {chapters_dir}")
        
        # 读取所有章节文件
        chapters = []
        for chapter_file in sorted(chapters_dir.glob("chapter_*.md")):
            try:
                with open(chapter_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 解析文件名: chapter_001_标题.md
                filename = chapter_file.stem
                parts = filename.split('_', 2)
                if len(parts) >= 2:
                    order = int(parts[1])
                    title = parts[2] if len(parts) > 2 else f"第{order}章"
                    
                    chapters.append({
                        "id": filename,
                        "title": title,
                        "content": content,
                        "order": order
                    })
            except Exception as e:
                logger.warning(f"读取章节文件失败: {chapter_file}, 错误: {e}")
                continue
        
        if not chapters:
            raise ValueError(f"没有找到章节文件。章节目录: {chapters_dir}")
        
        # 按顺序排序
        chapters.sort(key=lambda x: x["order"])
        
        total_chapters = len(chapters)
        logger.info(f"📚 加载了 {total_chapters} 个章节")
        
        # 更新进度
        _build_progress[work_id]["progress"] = {
            "phase": "building_l1",
            "current": 0,
            "total": total_chapters
        }
        
        # 2. 构建索引
        builder = GlobalIndexBuilder(path, max_concurrency)
        
        # 进度回调函数：更新 _build_progress（🔥 支持 tokens）
        def update_progress(current: int, total: int, phase: str, tokens_used: int = 0):
            current_tokens = _build_progress[work_id].get("progress", {}).get("tokens_used", 0)
            _build_progress[work_id]["progress"] = {
                "phase": phase,
                "current": current,
                "total": total,
                "tokens_used": current_tokens + tokens_used  # 🔥 累计tokens
            }
        
        stats = await builder.build_complete_index(
            chapters=chapters,
            arc_size=arc_size,
            progress_callback=update_progress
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


async def _resume_index_task(progress: Dict):
    """后台索引续传任务"""
    
    try:
        # 从 project_context 获取当前项目信息
        from app.services.project.project_context import project_context
        
        # 检查项目是否打开
        if not project_context.is_project_open():
            raise ValueError(f"项目未打开，无法加载章节。请确保项目已打开。")
        
        # 获取 work_id
        work_id = project_context.get_work_id()
        if not work_id:
            raise ValueError(f"无法获取项目 ID")
        
        logger.info(f"📖 开始索引续传: work_id={work_id}")
        
        # 更新进度
        _build_progress[work_id]["progress"] = {
            "phase": "loading_chapters",
            "current": 0,
            "total": 0
        }
        
        # 1. 从本地文件系统加载章节
        chapters_dir = project_context.get_chapters_dir()
        if not chapters_dir or not chapters_dir.exists():
            raise ValueError(f"章节目录不存在: {chapters_dir}")
        
        logger.info(f"📂 章节目录: {chapters_dir}")
        
        # 读取所有章节文件
        chapters = []
        for chapter_file in sorted(chapters_dir.glob("chapter_*.md")):
            try:
                with open(chapter_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 解析文件名: chapter_001_标题.md
                filename = chapter_file.stem
                parts = filename.split('_', 2)
                if len(parts) >= 2:
                    order = int(parts[1])
                    title = parts[2] if len(parts) > 2 else f"第{order}章"
                    
                    chapters.append({
                        "id": filename,
                        "title": title,
                        "content": content,
                        "order": order
                    })
            except Exception as e:
                logger.warning(f"读取章节文件失败: {chapter_file}, 错误: {e}")
                continue
        
        if not chapters:
            raise ValueError(f"没有找到章节: work_id={work_id}")
        
        # 按顺序排序
        chapters.sort(key=lambda x: x["order"])
        
        total_chapters = len(chapters)
        indexed_count = progress.get("progress", {}).get("l1", {}).get("indexed_chapters", 0)
        
        logger.info(f"📚 加载了 {total_chapters} 个章节，已索引 {indexed_count} 章")
        
        # 更新进度
        _build_progress[work_id]["progress"] = {
            "phase": "resuming_l1",
            "current": indexed_count,
            "total": total_chapters
        }
        
        # 2. 构建索引（启用续传）
        builder = GlobalIndexBuilder(path, progress.get("config", {}).get("max_concurrency", 50))
        
        stats = await builder.build_complete_index(
            chapters=chapters,
            arc_size=progress.get("config", {}).get("arc_size", 10),
            resume=True  # 启用续传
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
        
        logger.info(f"✅ 索引续传完成: work_id={work_id}")
        
    except Exception as e:
        logger.error(f"❌ 索引续传失败: work_id={work_id}, 错误: {e}", exc_info=True)
        
        _build_progress[work_id] = {
            "status": "failed",
            "progress": None,
            "error": str(e)
        }

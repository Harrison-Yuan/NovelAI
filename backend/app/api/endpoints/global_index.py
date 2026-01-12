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
# 🔥 旧存储类已弃用，使用新的LnRecursiveBuilder
# from app.services.summary.l2_arc_store import L2ArcStore
# from app.services.summary.l3_global_store import L3GlobalStore

logger = get_logger(__name__)

router = APIRouter(prefix="/global-index", tags=["global-index"])


# 全局进度跟踪
_build_progress = {}


class BuildIndexRequest(BaseModel):
    """构建索引请求"""
    arc_size: int = 10  # 每个剧情弧包含的章节数
    max_concurrency: int = 50  # 最大并发数（自适应控制会动态调整）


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
    # 🔥 新增：各层级详细进度
    layers: Optional[Dict] = None  # 各层详情: {L1: {total, indexed, pending}, L2: {...}, ...}
    top_layer: Optional[str] = None  # 顶层名称（如 L3）
    is_complete: bool = False  # 是否全部提取完成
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
    """获取索引统计信息（含各层级进度）"""
    try:
        # 验证项目路径
        path = _validate_project_path(project_path)
        
        # 统计总章节数
        chapters_dir = path / "chapters"
        total_chapters = 0
        if chapters_dir.exists():
            total_chapters = len(list(chapters_dir.glob("chapter_*.md")))
        
        # 初始化存储类
        l1_store = L1IndexStore(str(path))
        
        # 获取 work_id
        work_id = _get_work_id_from_project(path)
        
        # 获取 L1 进度
        l1_count = l1_store.get_indexed_count()
        
        # 🔥 计算各层级进度（10:1 比例）
        layers = _calculate_layer_progress(path, total_chapters, l1_count)
        
        # 确定顶层和是否完成
        top_layer = None
        is_complete = False
        
        if layers:
            # 找到最高层
            layer_nums = [int(k[1:]) for k in layers.keys() if k.startswith("L") and k[1:].isdigit()]
            if layer_nums:
                max_layer = max(layer_nums)
                top_layer = f"L{max_layer}"
                
                # 检查是否全部完成（顶层已存在且只有1个单元）
                top_layer_info = layers.get(top_layer, {})
                if top_layer_info.get("indexed", 0) >= 1 and top_layer_info.get("total", 0) == 1:
                    is_complete = True
        
        # 获取最后更新时间
        last_updated = None
        ln_summary_file = StorageConfig.get_ln_index_dir(path) / "layers_summary.json"
        if ln_summary_file.exists():
            try:
                with open(ln_summary_file, 'r', encoding='utf-8') as f:
                    summary = json.load(f)
                    last_updated = summary.get("generated_at")
            except:
                pass
        
        logger.info(f"📊 索引统计: 总章节={total_chapters}, L1={l1_count}/{total_chapters}, 顶层={top_layer}, 完成={is_complete}")
        
        return IndexStatsResponse(
            work_id=work_id,
            total_chapters=total_chapters,
            l1_count=l1_count,
            layers=layers,
            top_layer=top_layer,
            is_complete=is_complete,
            last_updated=last_updated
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
            layers=None,
            top_layer=None,
            is_complete=False,
            last_updated=None
        )


def _calculate_layer_progress(project_path: Path, total_chapters: int, l1_indexed: int) -> Dict:
    """
    计算各层级的进度（10:1 比例）
    
    规则：
    - L1: 每章1个，总数=总章节数
    - L2: 每10个L1聚合为1个L2
    - L3: 每10个L2聚合为1个L3
    - 依次类推直到只剩1个
    """
    import math
    
    layers = {}
    batch_size = 10
    
    # L1 层
    l1_total = total_chapters
    layers["L1"] = {
        "total": l1_total,
        "indexed": l1_indexed,
        "pending": l1_total - l1_indexed,
        "progress": round(l1_indexed / l1_total * 100, 1) if l1_total > 0 else 0
    }
    
    # 读取已存储的 Ln 层级信息
    ln_index_dir = StorageConfig.get_ln_index_dir(project_path)
    
    # 计算后续层级
    prev_total = l1_indexed  # 已索引的 L1 数量作为 L2 计算基础
    layer_num = 2
    
    while prev_total > 1:
        layer_name = f"L{layer_num}"
        expected_total = math.ceil(prev_total / batch_size)
        
        # 检查已存储的该层数量
        layer_dir = ln_index_dir / layer_name
        indexed_count = 0
        if layer_dir.exists():
            indexed_count = len(list(layer_dir.glob("*.json")))
        
        layers[layer_name] = {
            "total": expected_total,
            "indexed": indexed_count,
            "pending": expected_total - indexed_count,
            "progress": round(indexed_count / expected_total * 100, 1) if expected_total > 0 else 0
        }
        
        # 为下一层准备
        prev_total = expected_total
        layer_num += 1
    
    return layers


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
    """获取 L2 剧情弧数据 - 已弃用"""
    raise HTTPException(status_code=410, detail="此API已弃用，请使用新的Ln动态层级API")


@router.get("/l3/{work_id}")
async def get_l3_data(work_id: str):
    """获取 L3 全局大纲数据 - 已弃用"""
    raise HTTPException(status_code=410, detail="此API已弃用，请使用新的Ln动态层级API")


@router.post("/rebuild-kuzu")
async def rebuild_kuzu(project_path: str = Query(..., description="项目根目录路径")):
    """
    基于现有 L1/L2 数据重建 KuzuDB 并生成 relations.json
    
    用途：迁移 KuzuDB 后重建图数据（不需要重新提取 L1/L2）
    """
    try:
        path = _validate_project_path(project_path)
        
        # 后台执行
        import asyncio
        asyncio.create_task(_rebuild_kuzu_task(project_path))
        
        return {
            "message": "KuzuDB 重建已启动",
            "project_path": project_path
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rebuild-state")
async def rebuild_state(project_path: str = Query(..., description="项目根目录路径")):
    """
    基于现有 L1 数据重建 state.json
    
    用途：修复 state.json 为空的问题（不需要重新提取 L1）
    """
    try:
        path = _validate_project_path(project_path)
        
        # 后台执行
        import asyncio
        asyncio.create_task(_rebuild_state_task(project_path))
        
        return {
            "message": "State 重建已启动",
            "project_path": project_path
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/vectorize-world-bible")
async def vectorize_world_bible(project_path: str = Query(..., description="项目根目录路径")):
    """
    向量化 World Bible 数据
    
    用途：将 entities/relations/hooks/concepts 等数据向量化，用于续写时的语义检索
    """
    try:
        path = _validate_project_path(project_path)
        
        from app.services.world_bible.vectorizer import WorldBibleVectorizer
        
        vectorizer = WorldBibleVectorizer(path)
        count = await vectorizer.vectorize_all()
        
        return {
            "message": f"向量化完成: {count} 个文档",
            "project_path": project_path,
            "document_count": count
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/search-world-bible")
async def search_world_bible_api(
    project_path: str = Query(..., description="项目根目录路径"),
    query: str = Query(..., description="搜索查询"),
    top_k: int = Query(default=10, description="返回数量")
):
    """
    语义搜索 World Bible
    
    用途：测试向量化后的语义检索效果
    """
    try:
        path = _validate_project_path(project_path)
        
        from app.services.world_bible.vectorizer import WorldBibleVectorizer
        
        vectorizer = WorldBibleVectorizer(path)
        results = await vectorizer.search(query, top_k)
        
        return {
            "query": query,
            "results": results,
            "count": len(results)
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/rebuild/{work_id}")
async def rebuild_index(
    work_id: str,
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


async def _rebuild_kuzu_task(project_path: str):
    """
    后台任务：基于现有 L1/L2 数据重建 KuzuDB
    """
    import json
    
    try:
        path = Path(project_path)
        logger.info(f"🔄 开始重建 KuzuDB: {path}")
        
        # 1. 直接创建 KuzuDB 客户端（不依赖 project_context）
        from app.services.knowledge_graph.kuzu_client import KuzuGraphClient
        from app.services.summary.l1_index_store import L1IndexStore
        
        kuzu_path = StorageConfig.get_kuzu_graph_dir(path)
        logger.info(f"📂 KuzuDB 路径: {kuzu_path}")
        
        kuzu_client = KuzuGraphClient(str(kuzu_path))
        await kuzu_client.initialize()
        
        # 2. 从 L1 写入节点
        l1_store = L1IndexStore(path)
        l1_list = l1_store.get_all_l1()
        
        logger.info(f"📚 加载 {len(l1_list)} 个 L1 单元")
        
        event_count = 0
        person_count = 0
        persons_seen = set()
        
        for l1 in l1_list:
            metadata = l1.get("metadata", {})
            chapter_id = metadata.get("chapter_id", "")
            chapter_order = metadata.get("chapter_num", 0)
            
            tree_data = l1.get("tree_data", {})
            graph_data = l1.get("graph_data", {})
            events = graph_data.get("events", tree_data.get("events", []))
            
            for idx, event in enumerate(events):
                event_id = event.get("id", f"evt_{chapter_id}_{idx+1:02d}")
                entities = event.get("entities", {})
                participants = entities.get("persons", event.get("participants", []))
                
                try:
                    await kuzu_client.create_event(
                        event_id=event_id,
                        summary=event.get("summary", ""),
                        chapter_id=chapter_id,
                        location_text=entities.get("location", ""),
                        chronological_order=chapter_order * 100 + idx,
                        temporal_order=idx + 1,
                        importance=event.get("importance", 5),
                        tags=entities.get("items", []),
                        conflict_type=event.get("type", "")
                    )
                    event_count += 1
                except:
                    pass
                
                for person_name in participants:
                    if person_name not in persons_seen:
                        try:
                            await kuzu_client.merge_person(
                                name=person_name,
                                gender="未知",
                                description="",
                                chapter_id=chapter_id
                            )
                            persons_seen.add(person_name)
                            person_count += 1
                        except:
                            pass
                    
                    try:
                        await kuzu_client.add_event_participant(
                            event_id=event_id,
                            person_name=person_name,
                            role="参与者"
                        )
                    except:
                        pass
        
        logger.info(f"✅ L1 节点写入完成: {event_count} 事件, {person_count} 人物")
        
        # 3. 从 L2 写入关系
        ln_dir = StorageConfig.get_ln_index_dir(path)
        l2_dir = ln_dir / "L2"
        
        relationship_count = 0
        if l2_dir.exists():
            for l2_file in sorted(l2_dir.glob("*.json")):
                with open(l2_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                relationships = data.get("graph_data", {}).get("relationships", [])
                
                for rel in relationships:
                    source = rel.get("source", "")
                    target = rel.get("target", "")
                    rel_type = rel.get("relation_type", "互动")
                    
                    if source and target:
                        try:
                            await kuzu_client.merge_person(name=source, gender="未知", description="")
                            await kuzu_client.merge_person(name=target, gender="未知", description="")
                            await kuzu_client.add_person_relationship(
                                source_name=source,
                                target_name=target,
                                relation_type=rel_type,
                                strength=5
                            )
                            relationship_count += 1
                        except:
                            pass
        
        logger.info(f"✅ L2 关系写入完成: {relationship_count} 条")
        
        # 4. 导出到 relations.json
        try:
            results = await kuzu_client.execute_query("""
                MATCH (a:Person)-[r:Interact]->(b:Person)
                RETURN a.name AS source, b.name AS target, r.type AS type
            """)
            
            from app.services.world_bible import WorldBibleStore
            from app.services.world_bible.models import Relations, Relation
            
            store = WorldBibleStore(str(path))
            wb = store.load()
            
            if wb:
                wb.relations = Relations(edges=[
                    Relation(
                        source=row.get("source", ""),
                        target=row.get("target", ""),
                        type=row.get("type", "互动"),
                        frequency=1,
                        sentiment=0.0
                    ) for row in results
                ])
                store.save(wb)
                logger.info(f"✅ 导出 {len(results)} 条关系到 relations.json")
        except Exception as e:
            logger.warning(f"⚠️ 导出 relations.json 失败: {e}")
        
        logger.info(f"🎉 KuzuDB 重建完成!")
        
    except Exception as e:
        logger.error(f"❌ KuzuDB 重建失败: {e}", exc_info=True)


async def _rebuild_state_task(project_path: str):
    """
    后台任务：基于现有 L1 数据重建 state.json
    """
    try:
        path = Path(project_path)
        logger.info(f"🔄 开始重建 State: {path}")
        
        from app.services.summary.l1_index_store import L1IndexStore
        from app.services.world_bible.sync_service import WorldBibleSyncService
        
        l1_store = L1IndexStore(path)
        l1_list = l1_store.get_all_l1()
        
        if not l1_list:
            logger.warning("❌ 没有 L1 数据")
            return
        
        logger.info(f"📚 加载 {len(l1_list)} 个 L1 单元")
        
        # 按章节号排序，确保顺序正确
        l1_list.sort(key=lambda x: x.get("metadata", {}).get("chapter_num", 0))
        
        wb_sync = WorldBibleSyncService(path)
        state_changes_count = 0
        
        for l1 in l1_list:
            metadata = l1.get("metadata", {})
            chapter_num = metadata.get("chapter_num", 0)
            
            # 调用状态更新
            if wb_sync.update_state_from_latest_chapter(l1, chapter_num):
                # 统计状态变更数
                graph_data = l1.get("graph_data", {})
                edges = graph_data.get("edges", [])
                changes = len([e for e in edges if e.get("label") == "CHANGES_STATE"])
                state_changes_count += changes
        
        logger.info(f"✅ State 重建完成: {state_changes_count} 个状态变更")
        
    except Exception as e:
        logger.error(f"❌ State 重建失败: {e}", exc_info=True)

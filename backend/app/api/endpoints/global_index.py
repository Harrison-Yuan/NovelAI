"""
全局索引 API 端点

提供全局索引构建、查询、进度监控等功能
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Dict, List, Optional
from pydantic import BaseModel
from pathlib import Path
import json
import asyncio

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

# 🔥 取消信号：{work_id: asyncio.Event}
# 用户调用 /cancel 时设置，构建线程在每轮检查
_cancel_events: Dict[str, asyncio.Event] = {}


class _CancelledException(Exception):
    """索引构建被用户取消"""
    pass


def _is_cancelled(work_id: str) -> bool:
    """检查是否有取消请求"""
    event = _cancel_events.get(work_id)
    return event is not None and event.is_set()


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
    - 可通过 /cancel 停止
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
        
        # 初始化取消信号
        _cancel_events[work_id] = asyncio.Event()
        
        # 初始化进度
        _build_progress[work_id] = {
            "status": "building",
            "progress": {
                "phase": "initializing",
                "current": 0,
                "total": 0,
                "tokens_used": 0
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


@router.post("/cancel", response_model=Dict)
async def cancel_global_index(project_path: str = Query(...)):
    """
    取消正在进行的全局索引构建
    
    已完成的章节索引保留，不再新增提取内容。
    可通过 /build 重新启动，自动跳过已完成的章节。
    """
    path = _validate_project_path(project_path)
    work_id = _get_work_id_from_project(path)

    # 检查是否有进行中的构建
    if work_id not in _build_progress:
        return {"message": "没有正在进行的索引构建", "work_id": work_id, "status": "noop"}
    
    current = _build_progress[work_id]
    if current["status"] != "building":
        return {"message": f"当前状态: {current['status']}，无需取消", "work_id": work_id, "status": "noop"}

    # 设置取消信号（build task 会在下一轮检查时自行停止并更新状态）
    event = _cancel_events.get(work_id)
    if event:
        event.set()
        logger.info(f"🛑 请求取消索引构建: work_id={work_id}")

    return {
        "message": "索引构建取消请求已发送，已完成的内容已保留",
        "work_id": work_id,
        "status": "cancelling",
        "progress": current.get("progress"),
    }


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


class IndexCoverageResponse(BaseModel):
    """L1 索引覆盖度响应（只给作者看得懂、用得上的字段）"""
    total: int  # 章节总数
    indexed: int  # 索引可用（与正文一致）的章节数
    stale: int  # 其中因正文改写而过时的数量（已计入 pending）
    pending: List[Dict] = []  # 缺口清单：[{chapter_id, order, title, reason}]


@router.get("/coverage", response_model=IndexCoverageResponse)
async def get_index_coverage(
    project_path: str = Query(..., description="项目根目录路径"),
):
    """
    L1 索引覆盖度（侧栏"待索引 N"徽标与缺口清单的数据源）

    与 /stats 的分工：/stats 面向构建过程（分层进度、tokens、是否完成），
    本接口面向"还缺几章"这一个事实。判定口径统一到 l1_coverage，
    不再各处按"文件存在即已索引"各算一套。
    """
    from app.services.summary.l1_coverage import compute_l1_coverage

    path = _validate_project_path(project_path)
    try:
        cov = compute_l1_coverage(path)
    except Exception as e:
        logger.warning(f"获取索引覆盖度失败: {e}")
        return IndexCoverageResponse(total=0, indexed=0, stale=0, pending=[])

    return IndexCoverageResponse(
        total=cov.total,
        indexed=cov.indexed,
        stale=cov.stale_count,
        pending=cov.pending,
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
        
        # 2. 构建索引前检查取消
        if _is_cancelled(work_id):
            logger.info(f"🛑 索引构建已取消（加载阶段）: work_id={work_id}")
            _build_progress[work_id] = {
                "status": "cancelled",
                "progress": {"phase": "cancelled", "current": 0, "total": total_chapters},
                "error": None
            }
            return

        builder = GlobalIndexBuilder(path, max_concurrency)
        
        # 进度回调函数：更新 _build_progress + 检查取消
        def update_progress(current: int, total: int, phase: str, tokens_used: int = 0):
            # 🔥 取消检查：每轮回调都检查取消信号
            if _is_cancelled(work_id):
                raise _CancelledException(f"用户取消索引构建")
            current_tokens = _build_progress[work_id].get("progress", {}).get("tokens_used", 0)
            _build_progress[work_id]["progress"] = {
                "phase": phase,
                "current": current,
                "total": total,
                "tokens_used": current_tokens + tokens_used
            }
        
        stats = await builder.build_complete_index(
            chapters=chapters,
            arc_size=arc_size,
            progress_callback=update_progress
        )

        # 🔥 构建完成后再次检查取消
        if _is_cancelled(work_id):
            raise _CancelledException(f"用户取消索引构建")
        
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
        
    except _CancelledException:
        logger.info(f"🛑 索引构建已取消: work_id={work_id}")
        _build_progress[work_id] = {
            "status": "cancelled",
            "progress": _build_progress.get(work_id, {}).get("progress"),
            "error": None
        }
    except Exception as e:
        logger.error(f"❌ 后台索引构建失败: work_id={work_id}, 错误: {e}", exc_info=True)
        
        _build_progress[work_id] = {
            "status": "failed",
            "progress": None,
            "error": str(e)
        }



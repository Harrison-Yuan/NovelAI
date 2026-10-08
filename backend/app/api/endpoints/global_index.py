"""
全局索引 API 端点

提供全局索引构建、查询、进度监控等功能。

⚠️ 构建的执行状态（进度/取消/单飞调度）**不在这里**——它在
`app/services/summary/understanding.py`（T3）：导入、打开、保存、删章都要触发
"对账一轮理解"，状态若留在端点模块，其他调用方就得反向 import 端点（层序倒置）。
本模块只是把同一份状态隔着 HTTP 答复出去。
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Dict, List, Optional
from pydantic import BaseModel
from pathlib import Path
import json

from app.core.logging_config import get_logger
from app.services.project.project_manager import ProjectManager
from app.services.summary import understanding
from app.services.summary.storage_config import StorageConfig
from app.services.summary.l1_index_store import L1IndexStore
# 🔥 旧存储类已弃用，使用新的LnRecursiveBuilder
# from app.services.summary.l2_arc_store import L2ArcStore
# from app.services.summary.l3_global_store import L3GlobalStore

logger = get_logger(__name__)

router = APIRouter(prefix="/global-index", tags=["global-index"])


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


def _validate_project_path(project_path: str) -> Path:
    """验证项目路径

    "是不是一个作品"只允许有一处判据（ProjectManager.is_novelai_project =
    能不能读到 project.json）。这里以前自己判断 `.novelai` 目录是否存在，
    于是"有个空 .novelai 但不是作品"的目录会被放行，直到索引构建中途才失败。
    """
    path = Path(project_path)

    # 检查路径是否存在
    if not path.exists():
        raise HTTPException(
            status_code=400,
            detail=f"项目路径不存在: {project_path}"
        )

    if not ProjectManager.is_novelai_project(path):
        raise HTTPException(
            status_code=400,
            detail=f"无效的项目路径（缺少 {StorageConfig.get_project_config_path(path)}）: {project_path}"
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

        work_id = understanding.start_build(
            path,
            arc_size=request.arc_size,
            max_concurrency=request.max_concurrency,
        )

        logger.info(f"🚀 触发全局索引构建: work_id={work_id}, path={project_path}")

        return {
            "message": "索引构建已启动",
            "work_id": work_id,
            "status": "building"
        }
    except understanding.AlreadyBuilding:
        raise HTTPException(
            status_code=400,
            detail=f"索引正在构建中，请稍后再试"
        )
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
    result = understanding.cancel_build(path)
    work_id = result["work_id"]
    current = result.get("current")

    if result["result"] == "noop":
        if current is None:
            return {"message": "没有正在进行的索引构建", "work_id": work_id, "status": "noop"}
        return {
            "message": f"当前状态: {current.get('status')}，无需取消",
            "work_id": work_id,
            "status": "noop",
        }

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
        work_id = ProjectManager.get_work_id(path)
        
        if work_id not in understanding.build_progress:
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
        
        progress_data = understanding.build_progress[work_id]
        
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
        
        # 统计总章节数：问索引，不要自己 glob 目录 ——
        # glob("chapter_*.md") 会把"名字像章节但认不出编号"的文件算进来（它统计的是文件数），
        # 于是侧栏显示的章数比列表、检索、L1 看到的多一章，覆盖率也跟着失真。
        from app.novel_services import chapter_utils

        total_chapters = chapter_utils.total_chapters(path)
        
        # 初始化存储类
        l1_store = L1IndexStore(str(path))
        
        # 获取 work_id
        work_id = ProjectManager.get_work_id(path)
        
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
    # §6.5 T5（F6）：树这一层的尺子。此前 /coverage 只答"几章没摘要"，
    # "全书骨架齐不齐"没有 API 可问——作者侧栏与闸门于是各猜各的。
    tree_expected: int = 0  # 期望的 Ln 单元数
    tree_fresh: int = 0  # 盘上指纹相符的单元数
    complete: bool = False  # L1 与树都齐（闸门放行与徽标消隐同一个判据）


@router.get("/coverage", response_model=IndexCoverageResponse)
async def get_index_coverage(
    project_path: str = Query(..., description="项目根目录路径"),
):
    """
    理解覆盖度（侧栏"待索引 N"徽标与缺口清单的数据源）

    与 /stats 的分工：/stats 面向构建过程（分层进度、tokens、是否完成），
    本接口面向"还缺几章 + 骨架齐没齐"这一个事实。判定口径统一到
    l1_coverage + ln_coverage（合成于 understanding.get_coverage），
    不再各处按"文件存在即已索引"各算一套。
    """
    from app.services.summary import understanding
    from app.services.summary.l1_coverage import compute_l1_coverage

    path = _validate_project_path(project_path)
    try:
        cov = compute_l1_coverage(path)
        full = understanding.get_coverage(path)
    except Exception as e:
        logger.warning(f"获取索引覆盖度失败: {e}")
        return IndexCoverageResponse(total=0, indexed=0, stale=0, pending=[])

    return IndexCoverageResponse(
        total=cov.total,
        indexed=cov.indexed,
        stale=cov.stale_count,
        pending=cov.pending,
        tree_expected=full.tree_expected,
        tree_fresh=full.tree_fresh,
        complete=full.complete,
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



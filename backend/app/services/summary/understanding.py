"""理解构建调度器（§6.5 T3：导入即建理解）—— 索引构建的执行状态从端点层搬进服务层

单一入口 `ensure_understanding`：把一棵书的 L1 喂满（Phase 1 增量对账早已存在），
再把 Ln 树对账补齐（T2 已存在）。"构建"在稳态下就是纯读——所以调度得勤也不心疼，
贵的只有差集。

为什么状态搬到这里：想"排一轮理解"的入口早就不止侧栏按钮——导入、打开、逐章保存、
删章都要调它。进度与取消留在 `endpoints/global_index.py` 就意味着 project 端点
反向 import 端点模块（层序倒置）。这里成为唯一真源后，端点只是把它隔着 HTTP 答复出去。

调度的三个形状：
· **防抖**：连续保存合并成一轮（默认 20s）。L1 的逐章刷新仍由 `schedule_auto_update`
  即时做（快、每章一次）；贵的是树，树等写完再对账。
· **单飞 + 脏标**：有一轮在跑时只标 dirty，跑完自动补一轮——运行期间的写入不许被
  "正在构建"吞掉。人工入口（/build 按钮）语义不同：已在构建就直接拒，人要明确答案。
· **没有事件循环就不调度**：脚本/回放环境用显式命令重建，桌面服务永远有循环。
· **凭据跟着"排"而不是跟着"跑"**：推理网关需要当次运行的用户凭据，而这一轮真正起跑时
  早已离开排它的那次请求（防抖 20 秒、脏标补跑）。所以入队时把凭据快照按 work_id 记下，
  起跑时重绑进新执行段；快照为空就让它空着失败，**不**留进程级兜底凭据。
  快照只在内存里——`build_progress` 会被端点原样发给前端，不进它。
"""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Set

from app.core.gateway import credential_segment, current_credential
from app.core.logging_config import get_logger
from app.services.project.project_manager import ProjectManager

logger = get_logger(__name__)

# 树对账的合并窗口：一章写完到触发全树对账之间等多久。
# 20s 的取向：作者连续改几章时只算一轮；单章改完最多等 20s 树就跟上。
DEFAULT_DEBOUNCE_S = 20.0

# —— 执行状态（唯一真源）。端点与 SSE 都从这里读，不再各存一份 ——
# {work_id: {"status", "progress", "error"}}，status: building/completed/cancelled/failed
build_progress: Dict[str, Dict] = {}
_cancel_events: Dict[str, asyncio.Event] = {}
_debounce_handles: Dict[str, asyncio.TimerHandle] = {}
_running: Set[str] = set()
_dirty: Set[str] = set()
# {work_id: 排这轮时捕获的凭据快照}。**只在内存里**，不进 `build_progress`（那个会被端点
# 原样发给前端，也会落进日志）。防抖窗口内后一次调用覆盖前一次——与"取消旧 handle 重排"同语义。
_credentials: Dict[str, str] = {}

DEFAULT_ARC_SIZE = 10
DEFAULT_MAX_CONCURRENCY = 50


class AlreadyBuilding(RuntimeError):
    """已有一轮在跑（只用于人工入口；自动调度走脏标补跑，不抛）"""


class BuildCancelled(Exception):
    """索引构建被用户取消"""


def is_cancelled(work_id: str) -> bool:
    event = _cancel_events.get(work_id)
    return event is not None and event.is_set()


def _resolve_work_id(path: Path) -> str:
    try:
        work_id = ProjectManager.get_work_id(path)
    except Exception:  # noqa: BLE001 —— 读不出身份就用路径当键，调度不许抛
        work_id = ""
    return work_id or str(path)


# ==================== 一轮构建 ====================

async def run_build(
    project_path: Path,
    *,
    work_id: Optional[str] = None,
    arc_size: int = DEFAULT_ARC_SIZE,
    max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
) -> None:
    """一轮 = 读章节清单 → 喂满 L1（增量）→ 对账 Ln 树。全程更新 build_progress。

    原样继承 `_build_index_task`（global_index.py 旧实现）的三件旧德性：
    加载走 `l1_coverage.list_chapter_files` 唯一口径、取消在每个进度回调处检查、
    完成/取消/失败都落到同一个进度结构——端点的 /progress 与 SSE 不需要改形状。
    """
    path = Path(project_path)
    work_id = work_id or _resolve_work_id(path)
    _cancel_events[work_id] = asyncio.Event()
    build_progress[work_id] = {
        "status": "building",
        "progress": {"phase": "loading_chapters", "current": 0, "total": 0, "tokens_used": 0},
        "error": None,
    }

    try:
        from app.services.summary.global_index_builder import GlobalIndexBuilder
        from app.services.summary.l1_coverage import list_chapter_files

        chapters = []
        for ch in list_chapter_files(path):
            try:
                chapters.append(
                    {
                        "id": ch["id"],
                        "title": ch["title"],
                        "content": ch["path"].read_text(encoding="utf-8"),
                        "order": ch["order"],
                    }
                )
            except Exception as e:  # noqa: BLE001
                logger.warning(f"读取章节文件失败: {ch['path']}, 错误: {e}")
                continue

        if not chapters:
            raise ValueError(f"没有找到章节文件。章节目录: {path / 'chapters'}")

        total_chapters = len(chapters)
        build_progress[work_id]["progress"] = {
            "phase": "building_l1", "current": 0, "total": total_chapters, "tokens_used": 0,
        }

        if is_cancelled(work_id):
            raise BuildCancelled("索引构建已取消（加载阶段）")

        builder = GlobalIndexBuilder(path, max_concurrency)

        def update_progress(current: int, total: int, phase: str, tokens_used: int = 0):
            if is_cancelled(work_id):
                raise BuildCancelled("用户取消索引构建")
            current_tokens = build_progress[work_id].get("progress", {}).get("tokens_used", 0)
            build_progress[work_id]["progress"] = {
                "phase": phase,
                "current": current,
                "total": total,
                "tokens_used": current_tokens + tokens_used,
            }

        stats = await builder.build_complete_index(
            chapters=chapters,
            arc_size=arc_size,
            progress_callback=update_progress,
        )

        if is_cancelled(work_id):
            raise BuildCancelled("用户取消索引构建")

        build_progress[work_id] = {
            "status": "completed",
            "progress": {
                "phase": "completed", "current": total_chapters, "total": total_chapters,
            },
            "stats": stats,
            "error": None,
        }
        logger.info(f"✅ 理解构建完成: work_id={work_id}")
    except BuildCancelled:
        logger.info(f"🛑 理解构建已取消: work_id={work_id}")
        build_progress[work_id] = {
            "status": "cancelled",
            "progress": build_progress.get(work_id, {}).get("progress"),
            "error": None,
        }
    except Exception as e:  # noqa: BLE001
        logger.error(f"❌ 理解构建失败: work_id={work_id}, 错误: {e}", exc_info=True)
        build_progress[work_id] = {"status": "failed", "progress": None, "error": str(e)}


# ==================== 调度入口 ====================

def ensure_understanding(
    project_path: Path | str,
    *,
    reason: str = "",
    delay_s: Optional[float] = None,
) -> None:
    """排一轮"把理解对账齐"。同一作品在防抖窗口内的多次调用合并成一轮。

    调用方不许为它等待，也不许因为"正在跑"丢掉这次调用——正在跑就标脏，
    跑完自动补一轮（运行期间的写入正是最需要跟上的那批）。
    """
    delay = DEFAULT_DEBOUNCE_S if delay_s is None else delay_s
    path = Path(project_path)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.debug(f"无运行中的事件循环，跳过理解调度（{reason or '未注明来由'}）: {path}")
        return

    work_id = _resolve_work_id(path)
    # 入队时捕获凭据：防抖窗口内后一次调用覆盖前一次（旧 handle 被取消、按新一次重排），
    # 所以"这一轮以谁的身份跑"= 最后一个把活儿排进来的那一次执行段。
    _credentials[work_id] = current_credential()
    handle = _debounce_handles.pop(work_id, None)
    if handle is not None:
        handle.cancel()

    if delay <= 0:
        _schedule(work_id, path)
        return

    def _fire():
        _debounce_handles.pop(work_id, None)
        _schedule(work_id, path)

    _debounce_handles[work_id] = loop.call_later(delay, _fire)


def start_build(
    project_path: Path | str,
    *,
    arc_size: int = DEFAULT_ARC_SIZE,
    max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
) -> str:
    """人工入口（侧栏"构建索引"）：立即起，已在构建就抛 AlreadyBuilding 让端点报 400。"""
    path = Path(project_path)
    work_id = _resolve_work_id(path)
    if build_progress.get(work_id, {}).get("status") == "building":
        raise AlreadyBuilding(work_id)
    build_progress[work_id] = {
        "status": "building",
        "progress": {"phase": "initializing", "current": 0, "total": 0, "tokens_used": 0},
        "error": None,
    }
    _credentials[work_id] = current_credential()  # 人工入口同样"入队捕获"，与自动调度同一个形状
    _spawn(work_id, path, arc_size, max_concurrency)
    return work_id


def cancel_build(project_path: Path | str) -> Dict:
    """请求取消。返回 {"result": "cancelling"|"noop", "work_id", "current"}。"""
    path = Path(project_path)
    work_id = _resolve_work_id(path)
    current = build_progress.get(work_id)
    if not current or current.get("status") != "building":
        return {"result": "noop", "work_id": work_id, "current": current}
    event = _cancel_events.get(work_id)
    if event:
        event.set()
    logger.info(f"🛑 请求取消理解构建: work_id={work_id}")
    return {"result": "cancelling", "work_id": work_id, "current": current}


# ==================== 覆盖度（§6.5 T5：闸门的尺子） ====================


@dataclass(frozen=True)
class Coverage:
    """一部作品"理解到哪了"的一次快照：L1 尺子 + 树尺子，同一时刻读盘。

    闸门与 index_coverage 段都从这里取数——"已理解 x/y"只许有一个产地，
    作者看到的和模型被告知的必须是同一个数（l1_coverage 文件头那 5 套口径的教训）。
    """

    chapters_total: int
    chapters_understood: int      # L1 与正文一致（l1_coverage 口径）
    tree_expected: int            # Ln 层期望的单元数（plan 算出来的）
    tree_fresh: int               # 盘上指纹相符的单元数（reconcile 口径）

    @property
    def complete(self) -> bool:
        if self.chapters_total == 0:
            return True  # 新书没有"缺前情"可言
        return (
            self.chapters_understood == self.chapters_total
            and self.tree_fresh == self.tree_expected
        )

    def author_line(self) -> str:
        """给作者看的那一行。

        不是阻断弹窗、也不出选择题：作者提交了请求就是选了"现在写"，
        闸门要拦的是"没说过一句就静默硬写"。轮次里唯一新增的是这一行播报，
        取消仍走原有的停止键（§1 设计原则：不添操作负担）。
        措辞诚实的前提是调用方随即排一轮对账（run_gate 接线在通知之前）。
        """
        if self.chapters_understood < self.chapters_total:
            return (
                f"⏳ 已理解 {self.chapters_understood}/{self.chapters_total} 章："
                f"其余 {self.chapters_total - self.chapters_understood} 章的摘要还没建好，"
                "本轮续写可能缺最近剧情——后台正在补齐，写完值得复查一次衔接。"
            )
        return (
            f"⏳ {self.chapters_total} 章的摘要都在，全书骨架还差 "
            f"{self.tree_expected - self.tree_fresh} 个聚合单元——"
            "本轮可能缺全书视角，后台正在对账，写完值得复查一次衔接。"
        )


def get_coverage(project_path: Path | str) -> Coverage:
    """读盘算出覆盖度快照。纯读，不排任务、不写任何东西。"""
    path = Path(project_path)
    from app.services.summary.l1_coverage import compute_l1_coverage, list_chapter_files
    from app.services.summary.l1_index_store import L1IndexStore
    from app.services.summary.ln_coverage import compute_tree_coverage

    l1_cov = compute_l1_coverage(path)
    tree_expected = tree_fresh = 0
    if l1_cov.total > 0:
        store = L1IndexStore(path)
        l1_units = []
        for ch in list_chapter_files(path):
            unit = store.get_l1(ch["id"])
            if unit:
                l1_units.append(unit)
        tc = compute_tree_coverage(path, l1_units)
        tree_expected, tree_fresh = tc.expected, tc.fresh

    return Coverage(
        chapters_total=l1_cov.total,
        chapters_understood=l1_cov.indexed,
        tree_expected=tree_expected,
        tree_fresh=tree_fresh,
    )


# ==================== 内部：单飞 + 脏标 ====================

def _schedule(work_id: str, path: Path) -> None:
    if work_id in _running:
        _dirty.add(work_id)
        return
    _spawn(work_id, path, DEFAULT_ARC_SIZE, DEFAULT_MAX_CONCURRENCY)


def _spawn(work_id: str, path: Path, arc_size: int, max_concurrency: int) -> None:
    async def _guarded():
        _running.add(work_id)
        # 执行时重绑。起这一轮的时刻早就不在当初那次请求里了——它来自 20 秒的防抖定时器，
        # 或者来自"构建期间又有写入"的脏标补跑。凭据按 work_id 记在 `_credentials`，
        # 排的时候捕获、跑的时候取，空就空着（由出网点响亮拒绝，这里不兜底）。
        credential = _credentials.get(work_id, "")
        try:
            with credential_segment(credential):
                await run_build(
                    path, work_id=work_id, arc_size=arc_size, max_concurrency=max_concurrency
                )
        finally:
            _running.discard(work_id)
            if work_id in _dirty:
                _dirty.discard(work_id)
                logger.info(f"♻️ 构建期间有新写入，自动补一轮: work_id={work_id}")
                _schedule(work_id, path)

    asyncio.create_task(_guarded())

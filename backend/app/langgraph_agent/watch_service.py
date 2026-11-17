"""ProjectWatcher — 项目目录实时扫描（对齐 DeepSeek Harness skill-filesystem 的轮询兜底）

能力：
- 后台线程轮询项目关键目录（章节正文 / tracking / 世界观），
  检测到增删改 → 变化摘要经 **EventBus 广播 `fs/observed`**（可插拔，第三方可挂监听器）
- 默认消费者（注册于 EventBus）：
  · 章节变化 → story_state.schedule_auto_update（刷新那一章的 L1；账本/图谱是投影，跟着对）
  · 全部变化 → notices.append_notice（注入 agent 下一轮上下文）

零外部依赖：采用轮询而非 watchfiles（chokidar 等价物需安装，且网络受限环境不可用），
与 harness 的 watchFile 轮询兜底机制同构；轮询间隔 2s，扫描 ~1500 文件 <50ms。
"""
from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging_config import get_logger
from app.events.bus import get_event_bus

logger = get_logger(__name__)

# fs/observed 事件名（对齐 harness packages/fs 的 fs/observed）
EVENT_FS_OBSERVED = "fs/observed"

# 轮询间隔（秒）
POLL_INTERVAL = 2.0

# 监听根（相对项目根）：章节正文 / 追踪 / 世界观
# 曾经还有一条 `.novelai/state/story_state.json`：账本改成 L1 的投影之后盘上
# 没有这份文件了，留着它只是让每轮 `_snapshot` 白做一次 exists() 判断
_WATCH_ROOTS: List[Tuple[str, str]] = [
    ("chapters", "dir"),
    (".novelai/tracking", "dir"),
    (".novelai/world_bible", "dir"),
]

# 忽略的文件（内部索引/二进制，变化无感知价值）。
# kuzu* 是已退役图库的遗留物：老作品的目录里还躺着它，watcher 不该为二进制改动刷屏
_IGNORED = {"worldbuilding.db", "kuzu", "kuzu.wal", ".history"}


class ProjectWatcher:
    """项目目录轮询 watcher（线程内检测，主事件循环分发）"""

    def __init__(self, project_path: Path, loop: asyncio.AbstractEventLoop):
        self._project = Path(project_path)
        self._loop = loop
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._snapshot: Dict[str, Tuple[int, int]] = {}
        self._listeners_registered = False

    # ── 生命周期 ──

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._ensure_listeners()
        self._snapshot = self._take_snapshot()
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="novel-watcher"
        )
        self._thread.start()
        logger.info(f"👀 项目监听已启动: {self._project.name}")

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None
        logger.info("👀 项目监听已停止")

    # ── 内部：监听器注册（幂等） ──

    def _ensure_listeners(self) -> None:
        if self._listeners_registered:
            return
        bus = get_event_bus()
        bus.on(EVENT_FS_OBSERVED, _on_fs_observed_bookkeep, mode="emit", order=10)
        bus.on(EVENT_FS_OBSERVED, _on_fs_observed_notice, mode="emit", order=20)
        self._listeners_registered = True

    # ── 内部：轮询扫描 ──

    def _run(self) -> None:
        while not self._stop.is_set():
            time.sleep(POLL_INTERVAL)
            try:
                new_snapshot = self._take_snapshot()
                changes = self._diff(self._snapshot, new_snapshot)
                if changes:
                    self._snapshot = new_snapshot
                    self._dispatch(changes)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"👀 监听扫描异常: {e}")

    def _take_snapshot(self) -> Dict[str, Tuple[int, int]]:
        snap: Dict[str, Tuple[int, int]] = {}
        for rel, kind in _WATCH_ROOTS:
            root = self._project / rel
            if kind == "file":
                self._snapshot_file(snap, root)
            elif root.is_dir():
                for child in root.rglob("*"):
                    if not child.is_file():
                        continue
                    if _is_ignored(child):
                        continue
                    self._snapshot_file(snap, child)
        return snap

    def _snapshot_file(self, snap: Dict[str, Tuple[int, int]], path: Path) -> None:
        try:
            st = path.stat()
            snap[path.relative_to(self._project).as_posix()] = (st.st_mtime_ns, st.st_size)
        except OSError:
            pass

    @staticmethod
    def _diff(
        old: Dict[str, Tuple[int, int]], new: Dict[str, Tuple[int, int]]
    ) -> List[Dict[str, Any]]:
        changes: List[Dict[str, Any]] = []
        for rel, sig in new.items():
            if rel not in old:
                changes.append({"op": "added", "path": rel})
            elif old[rel] != sig:
                changes.append({"op": "modified", "path": rel})
        for rel in old:
            if rel not in new:
                changes.append({"op": "deleted", "path": rel})
        return changes

    def _dispatch(self, changes: List[Dict[str, Any]]) -> None:
        """后台线程 → 主事件循环分发（fire-and-forget）"""
        try:
            asyncio.run_coroutine_threadsafe(self._async_dispatch(changes), self._loop)
        except RuntimeError:
            pass  # 主循环已关闭

    async def _async_dispatch(self, changes: List[Dict[str, Any]]) -> None:
        try:
            await get_event_bus().emit(
                EVENT_FS_OBSERVED, project=str(self._project), changes=changes
            )
        except Exception as e:  # noqa: BLE001
            logger.warning(f"👀 变化分发失败: {e}")


# ═══════════════════════════════════════════════════════════════
# 全局单例（同一时间只监听一个项目）
# ═══════════════════════════════════════════════════════════════

_watcher: Optional[ProjectWatcher] = None


def ensure_watcher(project_path: Optional[Path], loop) -> None:
    """项目打开时启动监听（幂等；无事件循环时跳过——降级为无感知）"""
    global _watcher
    if not project_path:
        return
    path = Path(project_path)
    if _watcher is not None:
        if _watcher._project == path and _watcher._thread and _watcher._thread.is_alive():
            return
        _watcher.stop()
        _watcher = None
    _watcher = ProjectWatcher(path, loop)
    _watcher.start()


def stop_watcher() -> None:
    """项目关闭时停止监听"""
    global _watcher
    if _watcher is not None:
        _watcher.stop()
        _watcher = None


def is_watching() -> bool:
    return _watcher is not None and _watcher._thread is not None and _watcher._thread.is_alive()


# ═══════════════════════════════════════════════════════════════
# fs/observed 默认消费者（对齐 harness：默认行为 + 可插拔扩展）
# ═══════════════════════════════════════════════════════════════


async def _on_fs_observed_bookkeep(project: str, changes: list) -> None:
    """章节变化 → 刷新那一章的 L1（复用既有 schedule_auto_update 链路）"""
    from app.services.chapter.chapter_identity import chapter_no_from_path

    for c in changes:
        rel = c.get("path", "")
        chapter_no = chapter_no_from_path(rel)
        if chapter_no is None:
            continue
        if c.get("op") == "deleted":
            continue
        try:
            content = (Path(project) / rel).read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            continue
        try:
            from app.novel_services.data.story_state import schedule_auto_update

            schedule_auto_update(Path(project), chapter_no, content)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"⚠️ 章节索引刷新调度失败: {e}")


async def _on_fs_observed_notice(project: str, changes: list) -> None:
    """全部变化 → 追加 notice（注入 agent 下一轮上下文）"""
    from app.langgraph_agent.notices import append_notice

    project_path = Path(project)
    for c in changes:
        append_notice(project_path, c.get("op", "modified"), c.get("path", ""))


def _is_ignored(path: Path) -> bool:
    for part in path.parts:
        if part in _IGNORED:
            return True
    return False

"""
AutoDream 风格后台记忆整合器

参考 ClaudeCode autoDream.ts（10分钟轮询 + 24h/5sessions 门控），
适配 NovelAI 创作节奏：2小时间隔 + 3个快照门控。

门控顺序（ClaudeCode 同款）：
  时间检查（minHours）→ 快照数检查（minSnapshots）→ 获取整合锁

整合分 3 阶段（LLM 完成）：
  Orient → Gather → Consolidate & Prune
"""

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Optional

from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# ---- 整合触发条件（可通过环境变量覆盖） ----
MIN_HOURS_BETWEEN_CONSOLIDATIONS = float(os.getenv("MEMORY_MIN_HOURS", "2"))
MIN_NEW_SNAPSHOTS = int(os.getenv("MEMORY_MIN_SNAPSHOTS", "3"))

# ---- 整合锁文件配置 ----
LOCK_STALE_SECONDS = 3600   # 1 小时后视为死锁


def _get_lock_path(project_path: Optional[Path]) -> Optional[Path]:
    if project_path is None:
        p = project_context.get_project_path()
        if not p:
            return None
        project_path = Path(p)
    return project_path / ".novelai" / "agent" / "memory_lock"


def _try_acquire_lock(lock_path: Path) -> bool:
    """尝试获取整合锁（PID 写入，防止并发和死锁）"""
    pid = os.getpid()
    now = time.time()

    # 检查已有锁
    if lock_path.exists():
        try:
            data = json.loads(lock_path.read_text())
            held_pid = data.get("pid")
            held_ts = data.get("timestamp", 0)

            # 检查是否死锁（进程已死或超过 1 小时）
            is_process_alive = False
            try:
                os.kill(held_pid, 0)
                is_process_alive = True
            except (ProcessLookupError, PermissionError):
                pass

            if is_process_alive and now - held_ts < LOCK_STALE_SECONDS:
                logger.debug(f"⏳ 整合锁被 PID={held_pid} 持有，跳过")
                return False
            # 死锁：覆盖
            logger.warning(f"⚠️ 检测到过期整合锁（PID={held_pid}），强制覆盖")
        except Exception:
            pass

    # 写锁
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_text(
            json.dumps({"pid": pid, "timestamp": now}),
            encoding="utf-8",
        )
        return True
    except Exception as e:
        logger.warning(f"⚠️ 写整合锁失败: {e}")
        return False


def _release_lock(lock_path: Path) -> None:
    try:
        lock_path.unlink(missing_ok=True)
    except Exception:
        pass


def _get_last_consolidation_time(lock_path: Path) -> float:
    """返回上次整合完成的时间戳（使用 memory.md 的 mtime）"""
    memory_md = lock_path.parent / "memory.md"
    if memory_md.exists():
        return memory_md.stat().st_mtime
    return 0.0


async def try_consolidate(project_path: Optional[Path] = None) -> bool:
    """尝试触发记忆整合（后台任务，失败不影响主流程）

    Returns:
        True = 触发并完成整合，False = 未触发或失败
    """
    if project_path is None:
        p = project_context.get_project_path()
        if not p:
            return False
        project_path = Path(p)

    lock_path = _get_lock_path(project_path)

    try:
        # ---- 门控 1：时间检查 ----
        last_consolidation = _get_last_consolidation_time(lock_path)
        hours_since = (time.time() - last_consolidation) / 3600
        if hours_since < MIN_HOURS_BETWEEN_CONSOLIDATIONS:
            logger.debug(
                f"⏰ 距上次整合仅 {hours_since:.1f}h < {MIN_HOURS_BETWEEN_CONSOLIDATIONS}h，跳过"
            )
            return False

        # ---- 门控 2：快照数检查 ----
        from app.services.agent_memory.session_recorder import count_new_snapshots_since
        new_snapshots = count_new_snapshots_since(last_consolidation, project_path)
        if new_snapshots < MIN_NEW_SNAPSHOTS:
            logger.debug(
                f"📸 新增快照 {new_snapshots} < {MIN_NEW_SNAPSHOTS}，跳过整合"
            )
            return False

        # ---- 门控 3：获取锁 ----
        if not _try_acquire_lock(lock_path):
            return False

        logger.info(
            f"🧠 开始记忆整合: {new_snapshots} 个新快照，"
            f"距上次整合 {hours_since:.1f}h"
        )

        try:
            await _run_consolidation(project_path)
            logger.info("✅ 记忆整合完成")
            return True
        finally:
            _release_lock(lock_path)

    except Exception as e:
        logger.error(f"❌ 记忆整合失败: {e}", exc_info=True)
        return False


async def _run_consolidation(project_path: Path) -> None:
    """执行 3 阶段整合（调用 LLM）"""
    from app.services.agent_memory.memory_store import read_memory, write_memory, invalidate_cache
    from app.services.agent_memory.session_recorder import list_recent_snapshots
    from app.llm.factory import get_llm_provider
    from app.llm.base import Message

    # ---- 阶段 1：Orient — 读取当前记忆 ----
    current_memory = read_memory(project_path)

    # ---- 阶段 2：Gather — 读取最近快照 ----
    snapshots = list_recent_snapshots(n=10, project_path=project_path)
    if not snapshots:
        logger.info("📸 没有快照可整合")
        return

    # 格式化快照为可读摘要
    snapshot_text = _format_snapshots(snapshots)

    # ---- 阶段 3：Consolidate & Prune — LLM 整合 ----
    prompt = _build_consolidation_prompt(current_memory, snapshot_text)

    llm = get_llm_provider("deepseek")
    messages = [
        Message(role="system", content=_CONSOLIDATION_SYSTEM_PROMPT),
        Message(role="user", content=prompt),
    ]

    try:
        response = await llm.chat(messages, temperature=0.3, max_tokens=2000)
        new_memory = response.content.strip()

        # 验证输出（必须包含标题标志）
        if "# 创作记忆" not in new_memory:
            # LLM 输出格式不对，追加里程碑而不是替换
            logger.warning("⚠️ LLM 输出格式异常，仅追加里程碑")
            new_memory = _append_milestone_to_memory(current_memory, snapshots)

        write_memory(new_memory, project_path)
        invalidate_cache(project_path)

    except Exception as e:
        logger.error(f"❌ LLM 整合失败: {e}")
        # 降级：直接追加里程碑
        fallback = _append_milestone_to_memory(current_memory, snapshots)
        write_memory(fallback, project_path)
        invalidate_cache(project_path)


def _format_snapshots(snapshots: list) -> str:
    """将快照列表格式化为 LLM 可读文本"""
    lines = []
    for s in snapshots:
        lines.append(f"### 会话 {s.get('timestamp', '?')[:10]}")
        lines.append(f"- 用户指令: {s.get('user_input_preview', '?')}")
        lines.append(f"- 执行 Workers: {s.get('worker_counts', {})}")
        score = s.get('ghostwriter_score_summary')
        if score:
            lines.append(f"- Ghostwriter 评分: {score}")
        tasks = s.get('tasks_completed', [])
        if tasks:
            lines.append(f"- 完成任务: {'; '.join(tasks[:3])}")
        lines.append("")
    return "\n".join(lines)


def _append_milestone_to_memory(current_memory: str, snapshots: list) -> str:
    """降级方案：直接在里程碑区块追加条目"""
    from datetime import datetime
    date_str = datetime.now().strftime("%Y-%m-%d")

    tasks = []
    for s in snapshots[-3:]:
        for t in s.get("tasks_completed", []):
            tasks.append(t)

    if not tasks:
        return current_memory

    milestone_entry = f"- [{date_str}] 完成会话：{'; '.join(tasks[:5])}"

    if "## 进度里程碑" in current_memory:
        return current_memory.replace(
            "（暂无记录）\n\n## 重要决策记录",
            f"{milestone_entry}\n\n## 重要决策记录",
            1,
        ).replace(
            "## 进度里程碑\n",
            f"## 进度里程碑\n{milestone_entry}\n",
            1,
        )

    return current_memory + f"\n\n{milestone_entry}"


_CONSOLIDATION_SYSTEM_PROMPT = """\
你是一个小说创作助手的记忆管理器。你的任务是分析最近的会话快照，
更新并精简 memory.md 中的创作记忆。

输出要求：
1. 严格保留原 memory.md 的三区块结构（写作偏好 / 进度里程碑 / 重要决策记录）
2. 合并新发现的规律，删除过时或重复的条目
3. 每个区块最多保留 5 条记录
4. 输出完整的 memory.md 内容（以 `# 创作记忆` 开头）
5. 语言简洁，每条记录不超过 30 字
"""


def _build_consolidation_prompt(current_memory: str, snapshot_text: str) -> str:
    return f"""\
## 当前记忆状态

{current_memory}

## 最新会话快照

{snapshot_text}

请根据以上信息，更新 memory.md 内容。直接输出更新后的完整 markdown 文本。
"""

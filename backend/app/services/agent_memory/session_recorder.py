"""
会话快照记录器

会话结束时提取关键信号，写入 {project_path}/.novelai/agent/sessions/{session_id}_snapshot.json

提取的信号：
- 执行的 Worker 序列（顺序 + 次数）
- Ghostwriter 评分趋势（初始→最终）
- 用户修改次数（subagent_results 中有多少次 Ghostwriter 任务）
- 完成的任务描述（subagent_results summary 拼接）
- token 消耗统计
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _get_snapshot_dir(project_path: Optional[Path] = None) -> Optional[Path]:
    """获取 session snapshot 目录"""
    if project_path is None:
        p = project_context.get_project_path()
        if not p:
            return None
        project_path = Path(p)

    snapshot_dir = project_path / ".novelai" / "agent" / "sessions"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    return snapshot_dir


def record_session_snapshot(
    session_id: str,
    state: Dict[str, Any],
    token_stats: Optional[Dict[str, Any]] = None,
    project_path: Optional[Path] = None,
) -> bool:
    """提取会话关键信号并写入 snapshot JSON

    Args:
        session_id: 会话 ID
        state: 主图最终 AgentState（state["core"] 的完整 dict）
        token_stats: token 统计数据（可选）
        project_path: 项目路径（默认从 project_context 获取）

    Returns:
        True = 成功写入
    """
    snapshot_dir = _get_snapshot_dir(project_path)
    if snapshot_dir is None:
        return False

    try:
        core = state.get("core", {}) if isinstance(state, dict) else {}
        subagent_results: List[Dict] = core.get("subagent_results", [])

        # ---- 提取 Worker 序列 ----
        worker_sequence = [r.get("worker", "?") for r in subagent_results]
        worker_counts: Dict[str, int] = {}
        for w in worker_sequence:
            worker_counts[w] = worker_counts.get(w, 0) + 1

        # ---- Ghostwriter 评分趋势 ----
        gw_scores: List[int] = []
        for r in subagent_results:
            if r.get("worker") == "Ghostwriter" and r.get("success"):
                result_val = r.get("result", {})
                if isinstance(result_val, dict):
                    score = result_val.get("score")
                    if score is not None:
                        gw_scores.append(int(score))

        score_trend = gw_scores if gw_scores else None
        score_summary = (
            f"{gw_scores[0]}→{gw_scores[-1]}"
            if len(gw_scores) >= 2
            else str(gw_scores[0]) if gw_scores else None
        )

        # ---- 完成的任务描述（取各 worker 的 summary 前 200 字） ----
        task_summaries = []
        seen_workers = set()
        for r in subagent_results:
            worker = r.get("worker", "?")
            if worker not in seen_workers and r.get("success"):
                summary = r.get("summary", "")
                if summary:
                    task_summaries.append(f"[{worker}] {summary[:200]}")
                    seen_workers.add(worker)

        # ---- 用户输入 ----
        user_input = core.get("user_input", "")[:100]

        snapshot = {
            "session_id": session_id,
            "timestamp": datetime.now().isoformat(),
            "user_input_preview": user_input,
            "worker_sequence": worker_sequence,
            "worker_counts": worker_counts,
            "ghostwriter_score_trend": score_trend,
            "ghostwriter_score_summary": score_summary,
            "tasks_completed": task_summaries,
            "subagent_count": len(subagent_results),
            "success_count": sum(1 for r in subagent_results if r.get("success")),
            "token_stats": token_stats or {},
        }

        snapshot_path = snapshot_dir / f"{session_id}_snapshot.json"
        snapshot_path.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        logger.info(
            f"📸 会话快照已记录: {session_id} | "
            f"workers={worker_counts} | score={score_summary}"
        )
        return True

    except Exception as e:
        logger.warning(f"⚠️ 记录会话快照失败: {e}")
        return False


def list_recent_snapshots(
    n: int = 10,
    project_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """按时间倒序返回最近 n 个 snapshot（用于整合器读取）"""
    snapshot_dir = _get_snapshot_dir(project_path)
    if snapshot_dir is None:
        return []

    try:
        files = sorted(
            snapshot_dir.glob("*_snapshot.json"),
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )[:n]

        snapshots = []
        for f in files:
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                snapshots.append(data)
            except Exception:
                pass

        return snapshots
    except Exception as e:
        logger.warning(f"⚠️ 读取快照列表失败: {e}")
        return []


def count_new_snapshots_since(
    since_timestamp: float,
    project_path: Optional[Path] = None,
) -> int:
    """统计 since_timestamp 之后新增的 snapshot 数量（用于整合触发条件）"""
    snapshot_dir = _get_snapshot_dir(project_path)
    if snapshot_dir is None:
        return 0

    try:
        return sum(
            1
            for f in snapshot_dir.glob("*_snapshot.json")
            if f.stat().st_mtime > since_timestamp
        )
    except Exception:
        return 0


# ==================== L1 会话记忆读取 ====================

def get_recent_session_context(
    n: int = 3,
    max_chars: int = 400,
    project_path: Optional[Path] = None,
    exclude_session_id: Optional[str] = None,
) -> str:
    """读取最近 n 次会话摘要，注入 System Prompt

    从 snapshot JSON 中提取 user_input_preview 和 task_summaries，
    构建简洁的最近会话回顾。

    🔥 同会话的对话历史已由 conversation_history 消息链承载（LLM 可见原始消息），
    快照摘要只服务跨会话记忆。因此排除当前会话自身的快照，
    避免截断的「最近创作记录」误导 LLM 对当前对话的理解。

    Args:
        n: 读取最近几次会话
        max_chars: 最大输出字符数
        project_path: 项目路径
        exclude_session_id: 排除的会话ID（当前会话，避免自引用截断摘要）

    Returns:
        格式化会话回顾文本，无历史时返回空字符串
    """
    # 多取 1 个用于补偿排除当前会话后的数量
    snapshots = list_recent_snapshots(n=n + 1, project_path=project_path)
    if not snapshots:
        return ""

    # 排除当前会话自身的快照
    if exclude_session_id:
        snapshots = [s for s in snapshots if s.get("session_id") != exclude_session_id]
    snapshots = snapshots[:n]
    if not snapshots:
        return ""

    lines = ["## 📝 最近创作记录"]
    total = 0

    for snap in snapshots:
        # 提取时间（只取日期部分）
        ts = snap.get("timestamp", "")
        date_str = ts[:10] if len(ts) >= 10 else ts

        # 用户输入摘要
        user_preview = snap.get("user_input_preview", "")
        if user_preview:
            entry = f"- {date_str}: {user_preview}"
            # 任务摘要（放宽截断，保留更多回答内容，避免历史残缺）
            tasks = snap.get("tasks_completed", [])
            if tasks:
                first_task = tasks[0] if tasks else ""
                if first_task:
                    entry += f" → {first_task[:150]}"

            if total + len(entry) > max_chars:
                lines.append(f"...（共 {len(snapshots)} 次会话，仅展示最近部分）")
                break

            lines.append(entry)
            total += len(entry)

    if len(lines) == 1:
        return ""

    return "\n".join(lines)


def get_latest_session_snapshot(
    project_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """获取最近一次会话快照（用于下一次会话初始化）"""
    snapshots = list_recent_snapshots(n=1, project_path=project_path)
    return snapshots[0] if snapshots else None

"""外部环境变化通知（对齐 DeepSeek Harness 的 file-change notice）

WatchService 检测到项目文件变化后，把变化摘要追加到
`.novelai/agent/notices.jsonl`（append-only，项目级，不污染会话事件流）。

agent 下一轮构建动态上下文时，读取「未消费」的 notices 注入
「📌 外部环境变化」区块，然后推进消费游标
（`.novelai/agent/notices_cursor.json`），避免重复注入。

设计原则：
- 事件溯源：notices.jsonl 是 append-only 事实源，游标只记录"已看到哪"
- 无状态消费：read_unconsumed_notices 是纯函数（读取 + 过滤）
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)

_NOTICES_DIR = Path(".novelai") / "agent"
_NOTICES_FILE = "notices.jsonl"
_CURSOR_FILE = "notices_cursor.json"

# 单次注入的最大条数（防止一次注入过多刷屏）
MAX_INJECT = 10


def _notices_path(project_path: Path) -> Path:
    return Path(project_path) / _NOTICES_DIR / _NOTICES_FILE


def _cursor_path(project_path: Path) -> Path:
    return Path(project_path) / _NOTICES_DIR / _CURSOR_FILE


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


# ═══════════════════════════════════════════════════════════════
# 写入（WatchService 唯一入口）
# ═══════════════════════════════════════════════════════════════


def append_notice(
    project_path: Path,
    op: str,
    relpath: str,
    summary: str = "",
) -> Optional[int]:
    """追加一条变化通知（返回 seq；失败返回 None）

    Args:
        project_path: 项目根路径
        op:           added / modified / deleted
        relpath:      相对项目根的文件路径
        summary:      摘要（如章节标题、文件大小等）
    """
    try:
        path = _notices_path(project_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        seq = _last_seq(path) + 1
        record = {
            "seq": seq,
            "ts": _now_iso(),
            "op": op,
            "path": relpath,
            "summary": summary[:200],
        }
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return seq
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ 追加变化通知失败: {e}")
        return None


# ═══════════════════════════════════════════════════════════════
# 消费（agent_node 每轮注入前调用）
# ═══════════════════════════════════════════════════════════════


def read_unconsumed_notices(project_path: Path, limit: int = MAX_INJECT) -> List[Dict[str, Any]]:
    """读取未消费的通知（游标之后，最多 limit 条，按时间序）"""
    cursor = _read_cursor(project_path)
    records: List[Dict[str, Any]] = []
    try:
        path = _notices_path(project_path)
        if not path.exists():
            return []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if int(r.get("seq", 0)) > cursor:
                    records.append(r)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"读取变化通知失败: {e}")
        return []
    return records[-limit:]  # 保留最新的 limit 条


def mark_consumed(project_path: Path, seq: int) -> None:
    """推进消费游标（seq：已注入的最后一条通知序号）"""
    try:
        path = _cursor_path(project_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"seq": int(seq)}, f)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"推进通知游标失败: {e}")


def render_notices(records: List[Dict[str, Any]]) -> str:
    """把通知渲染为注入文本（📌 外部环境变化区块）"""
    if not records:
        return ""
    lines = []
    for r in records:
        ts = str(r.get("ts", ""))[:16].replace("T", " ")
        op = r.get("op", "")
        path = r.get("path", "")
        summary = r.get("summary", "")
        line = f"- [{ts}] {op}: {path}"
        if summary:
            line += f"（{summary}）"
        lines.append(line)
    return "## 📌 外部环境变化\n" + "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# 内部辅助
# ═══════════════════════════════════════════════════════════════


def _last_seq(path: Path) -> int:
    """读取文件最后一条的 seq（空文件返回 0）"""
    if not path.exists() or path.stat().st_size == 0:
        return 0
    try:
        with open(path, "rb") as f:
            f.seek(max(0, path.stat().st_size - 4096))
            tail = f.read().decode("utf-8", errors="ignore").strip()
        lines = [ln for ln in tail.splitlines() if ln.strip()]
        if not lines:
            return 0
        try:
            return int(json.loads(lines[-1]).get("seq", 0))
        except (json.JSONDecodeError, ValueError):
            return 0
    except Exception:  # noqa: BLE001
        return 0


def _read_cursor(project_path: Path) -> int:
    try:
        path = _cursor_path(project_path)
        if not path.exists():
            return 0
        with open(path, "r", encoding="utf-8") as f:
            return int(json.load(f).get("seq", 0))
    except Exception:  # noqa: BLE001
        return 0

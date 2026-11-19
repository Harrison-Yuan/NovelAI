"""外部环境变化通知（对齐 DeepSeek Harness 的 file-change notice）

WatchService 检测到项目文件变化后，把变化摘要追加到
`.novelai/agent/notices.jsonl`（append-only，项目级，不污染会话事件流）。
另有一个生产者：审阅相关的端点（作者拒绝改动）。它记的**不是文件变化**，
而是"作者刚刚表了一个态" —— 那件事不落在任何文件上，没有第二条路能送进模型的上下文。

agent 下一轮构建动态上下文时，读取「未消费」的 notices 注入
「📌 外部环境变化」区块，然后推进**自己那份**消费游标
（`.novelai/agent/notices_cursor.json`），避免重复注入。

设计原则：
- 事件溯源：notices.jsonl 是 append-only 事实源，游标只记录"已看到哪"
- 无状态消费：read_unconsumed_notices 是纯函数（读取 + 过滤）
- **游标按消费者分份**：同一项目可以有多个消费者（对话循环、后台任务、
  将来的子运行）。共用一份游标时，谁先读谁就替所有人"看过"了 —— 另一个
  消费者永远拿不到这条通知，而它恰是最需要知道外部改过什么的那个。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)

_NOTICES_DIR = Path(".novelai") / "agent"
_NOTICES_FILE = "notices.jsonl"
_CURSOR_FILE = "notices_cursor.json"

# 默认消费者：对话主循环。游标文件曾经只有一个全局 seq，那份值归它。
DEFAULT_CONSUMER = "agent"

# 单次注入的最大条数（防止一次注入过多刷屏）
MAX_INJECT = 10

# 游标是 read-modify-write（要多份共存就必须先读再合并），同进程内先互斥
_cursor_io_lock = threading.Lock()


def _notices_path(project_path: Path) -> Path:
    return Path(project_path) / _NOTICES_DIR / _NOTICES_FILE


def _cursor_path(project_path: Path) -> Path:
    return Path(project_path) / _NOTICES_DIR / _CURSOR_FILE


def _now_iso() -> str:
    """**带偏移**的本机现在（走 `app/core.clock` 那个唯一产地）。

    原先这里是 `datetime.now().isoformat()` —— naive 本地，落进文件后"是哪个钟读出来的"
    就永久说不清了，也正是它与 `tracking/*.md` 那两个 UTC 值凑成三个口径的原因之一。
    ⚠️ **旧记录不改**：它们是 naive 本地，`render_notices` 截前 16 字之后与新的带偏移记录
    显示成同一个墙上时钟，所以两种混在一起读不出矛盾。**只往前走**。
    """
    from app.core.clock import now

    return now().isoformat(timespec="milliseconds")


# ═══════════════════════════════════════════════════════════════
# 写入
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
        op:           added / modified / deleted（文件变化，来自 WatchService），
                      以及 rejected（作者拒绝了 AI 提的改动，来自审阅相关的三个端点）。
                      后一类不是文件变化 —— 正因为它**不落在任何文件上**，
                      除了这条通知之外没有第二条路能让模型知道。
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


def read_unconsumed_notices(
    project_path: Path,
    limit: int = MAX_INJECT,
    consumer: str = DEFAULT_CONSUMER,
) -> List[Dict[str, Any]]:
    """读取该消费者尚未消费的通知（自己游标之后，最多 limit 条，按时间序）"""
    cursor = _read_cursor(project_path, consumer)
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


def mark_consumed(project_path: Path, seq: int, consumer: str = DEFAULT_CONSUMER) -> None:
    """推进该消费者自己的游标（seq：它已注入的最后一条通知序号）

    只动自己那一份，别的人照旧看得见。
    """
    try:
        with _cursor_io_lock:
            path = _cursor_path(project_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            data = _read_cursor_file(path)
            cursors = data.get("consumers")
            if not isinstance(cursors, dict):
                cursors = {}
            # 单调前进：并发下后到的旧 seq 不得把游标倒回去（倒回 = 重复注入）
            prev = _cursor_of(data, consumer, cursors)
            cursors[consumer] = max(prev, int(seq))
            tmp = path.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"consumers": cursors}, f, ensure_ascii=False)
            tmp.replace(path)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"推进通知游标失败: {e}")


def render_notices(records: List[Dict[str, Any]]) -> str:
    """把通知渲染为注入文本（📌 外部环境变化区块）

    标题里就说明白这些 `[时刻]` 是哪个钟：这一整块进的是动态上下文，与「## 本轮时刻」
    同轮出现，读者必须能把它和那个钟对上号。改前这里什么都不说，于是同一份请求里
    摆着 naive 本地（这块）与 UTC（`tracking/*.md`）两种口径、只有一份带标注。
    """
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
    return "## 📌 外部环境变化（下列时刻均为作者本机时钟）\n" + "\n".join(lines)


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


def _read_cursor_file(path: Path) -> Dict[str, Any]:
    """读游标文件原样（不存在 / 读坏 → 空字典）"""
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _cursor_of(
    data: Dict[str, Any], consumer: str, cursors: Optional[Dict[str, Any]] = None
) -> int:
    """取某个消费者的游标位置。

    旧格式（整份文件只有一个全局 seq）按默认消费者认账。那是"全项目只有一个
    消费者"时代留下的位置，直接判 0 会让升级后第一件事就是把历史通知当成
    "从没看过"再注入一遍。
    """
    if cursors is None:
        cursors = data.get("consumers")
    if isinstance(cursors, dict) and consumer in cursors:
        try:
            return int(cursors[consumer])
        except (TypeError, ValueError):
            return 0
    if consumer == DEFAULT_CONSUMER and "consumers" not in data:
        try:
            return int(data.get("seq", 0))
        except (TypeError, ValueError):
            return 0
    return 0


def _read_cursor(project_path: Path, consumer: str = DEFAULT_CONSUMER) -> int:
    return _cursor_of(_read_cursor_file(_cursor_path(project_path)), consumer)

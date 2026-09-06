"""notice 车道测试（docs/transcript-projection.md §6.3 / P3 / P8）

系统提示以前挤在正文通道里：`push_content(不带 round)`，于是
- 前端按 round 排序，无轮的它们被顶到整条链最前（看到的顺序与发生顺序相反）；
- `❌ 处理失败` 与模型正文同形，作者分不清哪句是 Agent 说的。

现在它是一等事件 + 独立 SSE 类型。本文件验三件事：
1. push_notice 一次调用同时完成"落进事件流"和"推给前端"（漏一件就是 P12 那种
   "实时看得见、刷新就没了"）；
2. 轮次坐标由事件流盖章，不靠调用方转述；
3. agent_node 里不再存在 roundless 且正文非空的 push_content（防止那 15 处被补回来）。
"""
import ast
import asyncio
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, '.')

from app.langgraph_agent.event_log import (
    EventType, SessionEventLog, set_current_event_log,
)
from app.langgraph_agent.sse import initialize_sse_queue, reset_sse_queue
from app.langgraph_agent.sse.service import get_sse_queue, push_error, push_notice

_AGENT_NODE = Path(__file__).resolve().parents[1] / "app/langgraph_agent/nodes/agent_node.py"


def _parse_frame(frame: str):
    """把一帧 SSE 文本拆成 (event 行, data 字典)"""
    etype, data = None, None
    for line in frame.strip().split("\n"):
        if line.startswith("event: "):
            etype = line[7:].strip()
        elif line.startswith("data: "):
            data = json.loads(line[6:])
    return etype, data


def test_push_notice_lands_in_both_places_at_once():
    """一次 push_notice 必须同时产生：事件流里的一条 notice + 前端的一帧"""
    async def run_once():
        with tempfile.TemporaryDirectory() as tmp:
            log = SessionEventLog(Path(tmp) / "events" / "s.jsonl", "s")
            set_current_event_log(log)
            initialize_sse_queue()
            try:
                await push_notice("⏳ 剩余 3 轮工具调用", kind="limit")
                frames = []
                q = get_sse_queue()
                while not q.empty():
                    frames.append(q.get_nowait())
            finally:
                reset_sse_queue()
                set_current_event_log(None)
            return log.read_all(), frames

    events, frames = asyncio.run(run_once())

    notices = [e for e in events if e["type"] == EventType.NOTICE]
    assert len(notices) == 1
    assert notices[0]["data"]["kind"] == "limit"
    assert "剩余 3 轮" in notices[0]["data"]["text"]

    etype, data = _parse_frame(frames[0])
    assert etype == "notice", "SSE 的事件名必须是 notice，不能再是 content"
    assert data["type"] == "notice"
    assert data["kind"] == "limit"


def test_notice_turn_coordinate_is_self_stamped():
    """轮次坐标由事件流盖章：调用方不传 turn/step，也不可能传错"""
    async def run_once():
        with tempfile.TemporaryDirectory() as tmp:
            log = SessionEventLog(Path(tmp) / "events" / "s2.jsonl", "s2")
            set_current_event_log(log)
            initialize_sse_queue()
            try:
                log.record_turn_start("续写")
                log.set_round(4)
                await push_notice("📉 已压缩历史后重试本轮", kind="info")
            finally:
                reset_sse_queue()
                set_current_event_log(None)
            return log.read_all()

    events = asyncio.run(run_once())
    data = [e["data"] for e in events if e["type"] == EventType.NOTICE][0]
    assert data["turn"] == 1
    assert data["step"] == 4


def test_push_error_no_longer_masquerades_as_content():
    """P8：错误必须走 notice(kind=error)，不能再长得像正文"""
    async def run_once():
        set_current_event_log(None)   # 无事件流时也必须能出流（落盘失败不阻断提示）
        initialize_sse_queue()
        try:
            await push_error("执行失败: boom", session_id="x")
            frame = get_sse_queue().get_nowait()
        finally:
            reset_sse_queue()
        return frame

    etype, data = _parse_frame(asyncio.run(run_once()))
    assert etype == "notice"
    assert data["kind"] == "failure"
    assert data["type"] != "content", "错误伪装成正文时，前端没有任何办法区分它"


def test_agent_node_has_no_roundless_content_push():
    """结构性防线：P3 的那 15 处不许被"补回来"。

    扫源码而不是数行数：只要还有一处 `push_content(正文非空)` 不带 round，
    它就又会以系统提示的身份挤进正文通道，并在前端按 round 排序时跑到最前面。
    """
    tree = ast.parse(_AGENT_NODE.read_text(encoding="utf-8"))
    offenders = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call)
                and getattr(node.func, "id", "") == "push_content"):
            continue
        kwargs = {k.arg for k in node.keywords}
        if "round" in kwargs:
            continue
        # 只有"真的往正文通道里放了话"才算违规（纯 actions 推送正文为空）
        first = node.args[0] if node.args else None
        if first is None:
            continue
        if isinstance(first, ast.Constant) and first.value == "":
            continue
        offenders.append(node.lineno)
    assert not offenders, (
        f"agent_node.py 这些行用正文通道推系统话术（P3）：{offenders}；"
        "该走 push_notice"
    )


if __name__ == "__main__":
    for fn in (
        test_push_notice_lands_in_both_places_at_once,
        test_notice_turn_coordinate_is_self_stamped,
        test_push_error_no_longer_masquerades_as_content,
        test_agent_node_has_no_roundless_content_push,
    ):
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 notice 车道测试全部通过！")

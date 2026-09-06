"""notice 车道测试（docs/transcript-projection.md §6.3 / P3 / P8）

系统提示以前挤在正文通道里：`push_content(不带轮次)`，于是
- 前端按轮次排序，无轮的它们被顶到整条链最前（看到的顺序与发生顺序相反）；
- `❌ 处理失败` 与模型正文同形，作者分不清哪句是 Agent 说的。

现在它是一等事件 + 独立 SSE 类型。本文件验四件事：
1. push_notice 一次调用同时完成"落进事件流"和"推给前端"（漏一件就是 P12 那种
   "实时看得见、刷新就没了"）；
2. 轮次坐标由事件流盖章，不靠调用方转述；
3. 错误不再长得像正文；
4. 签名与源码两道封条：没有任何一层能替事件流说"现在是第几轮"。
"""
import ast
import asyncio
import inspect
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, '.')

from app.langgraph_agent.event_log import (
    EventType, SessionEventLog, open_session_event_log, set_current_event_log,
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


def test_push_helpers_refuse_caller_supplied_coordinates():
    """结构性防线一：`push_*` 的签名里**没有**轮次坐标这个形参。

    以前坐标是 `push_content(..., round=round_num + 1)` 一路带进来的，于是同一个数
    有了两个来源（调用方一个、事件流一个）和两套名字（协议里叫 round、事件流里叫
    step）—— P2 的"前端 `?? 0` / 后端 `or 1`"就是这么长出来的：两边都没错，
    因为没有权威。签名里删掉这个形参，比在 review 里叮嘱"记得传对"可靠。
    """
    from app.langgraph_agent.sse import service

    for fn in (service.push_content, service.push_thought, service.push_notice):
        params = set(inspect.signature(fn).parameters)
        banned = {"round", "step", "turn"} & params
        assert not banned, f"{fn.__name__} 又能接受调用方转述的坐标了：{banned}"


def test_agent_node_does_not_transcribe_coordinates():
    """结构性防线二：agent_node 里没有任何一处 push_* 在传轮次坐标。

    扫源码而不是看行为：漏传坐标的表现是"某一格排错位置"，测试很容易写成
    恰好对得上的那种；而源码里出现这个参数名，就说明有人在替事件流说话。
    """
    tree = ast.parse(_AGENT_NODE.read_text(encoding="utf-8"))
    offenders = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call)
                and getattr(node.func, "id", "").startswith("push_")):
            continue
        for kw in node.keywords:
            if kw.arg in ("round", "step", "turn"):
                offenders.append((node.func.id, kw.arg, node.lineno))
    assert not offenders, (
        f"这些调用点在转述轮次坐标（应由事件流盖章）：{offenders}"
    )


def test_preview_frames_carry_the_event_stream_coordinates(tmp_path):
    """预览帧的 (turn, step) 来自事件流那一份盖章，不是调用方给的。

    这是 P2 的正解：以前前端拿 `round ?? 0`、后端保存时 `or 1`，同一个字段
    两套缺省值，于是刷新前后的思维链结构不同。现在坐标只有一个产地
    （`set_round` / `record_turn_start`），预览与事实带的是同一个数，
    前端才能用同一个键把"逐字看到的那格"换成"落盘的那格"。
    """
    from app.langgraph_agent.sse.service import push_content, push_thought

    async def go():
        log = open_session_event_log(tmp_path, "coords")
        set_current_event_log(log)
        initialize_sse_queue()
        try:
            log.record_turn_start("续写第5章")
            log.set_round(3)
            await push_content("正文预览")
            await push_thought("推理预览")
            frames = []
            q = get_sse_queue()
            while not q.empty():
                frames.append(q.get_nowait())
        finally:
            reset_sse_queue()
            set_current_event_log(None)
        return frames

    frames = asyncio.run(go())
    by_type = dict(_parse_frame(f) for f in frames)
    assert by_type["content"]["turn"] == 1
    assert by_type["content"]["step"] == 3
    assert by_type["thought"]["turn"] == 1
    assert by_type["thought"]["step"] == 3, "预览与事实不在同一个坐标上，前端就对不上"


def test_agent_node_no_longer_ships_tool_lists():
    """`called_tools` 不许回来：它是 tool/call + tool/result 的第五种表示。

    那份清单只有名字、4 个入参键和前 100 字（P6/P7），而且必须有人记得推。
    投影的 ToolNode 带得比它多，且由落地点自动出流。
    """
    tree = ast.parse(_AGENT_NODE.read_text(encoding="utf-8"))
    assert "called_tools" not in ast.dump(tree), (
        "agent_node 里又出现了 called_tools —— 请走投影（ToolNode），别替事件流转述"
    )


if __name__ == "__main__":
    for fn in (
        test_push_notice_lands_in_both_places_at_once,
        test_notice_turn_coordinate_is_self_stamped,
        test_push_error_no_longer_masquerades_as_content,
        test_push_helpers_refuse_caller_supplied_coordinates,
        test_agent_node_does_not_transcribe_coordinates,
    ):
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 notice 车道测试全部通过！")

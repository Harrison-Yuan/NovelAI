"""notice 车道测试（docs/transcript-projection.md §6.3 / P3 / P8）

系统提示以前挤在正文通道里：`push_content(不带轮次)`，于是
- 前端按轮次排序，无轮的它们被顶到整条链最前（看到的顺序与发生顺序相反）；
- `❌ 处理失败` 与模型正文同形，作者分不清哪句是 Agent 说的。

它现在只有一条路：`notice` 事件进事实源 → 投影折成 NoticeNode → 跟着 patch 出流。
本文件验四件事：
1. 一次 push_notice 只产生**一种**上线形态（投影补丁里的一格），既不重复也不遗漏；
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
from app.langgraph_agent.sse import (
    set_sse_queue, install_projection_sink,
)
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


def _drain():
    frames = []
    q = get_sse_queue()
    while q is not None and not q.empty():
        frames.append(q.get_nowait())
    return frames


def _bind_queue() -> asyncio.Queue:
    """给这"一次运行"绑一份出流队列（生产里这一步是 AgentRunContext 干的）"""
    q: asyncio.Queue = asyncio.Queue()
    set_sse_queue(q)
    return q


def _notice_nodes(frames):
    """从 process 帧里取出 NoticeNode（notice 车道唯一的上线形态）。"""
    out = []
    for f in frames:
        etype, data = _parse_frame(f)
        if etype != "process":
            continue
        out += [n for n in data["patch"]["nodes"] if n.get("node_type") == "notice"]
    return out


def test_push_notice_lands_once_in_the_stream_and_once_on_the_wire():
    """一次 push_notice：事件流里一条 notice，前端一帧投影补丁，各一次。

    曾经这里是"落盘 + 再手动 `_push` 一个 notice 帧"。那条帧删掉之后，
    出流改由挂在落地点之后的投影负责 —— 于是同一条话**不可能**有两种上线形态。
    两种形态时前端必须挑一种画，而"挑哪种画"就是第二份折叠（本次重构的靶子）。
    """
    async def run_once():
        with tempfile.TemporaryDirectory() as tmp:
            log = SessionEventLog(Path(tmp) / "events" / "s.jsonl", "s")
            set_current_event_log(log)
            _bind_queue()
            detach = install_projection_sink(log, "s")
            try:
                await push_notice("⏳ 剩余 3 轮工具调用", kind="limit")
                frames = _drain()
            finally:
                detach()
                set_sse_queue(None)
                set_current_event_log(None)
            return log.read_all(), frames

    events, frames = asyncio.run(run_once())

    notices = [e for e in events if e["type"] == EventType.NOTICE]
    assert len(notices) == 1
    assert notices[0]["data"]["kind"] == "limit"
    assert "剩余 3 轮" in notices[0]["data"]["text"]

    assert len(frames) == 1, f"notice 只该出流一次，实际 {len(frames)} 帧：{frames}"
    etype, data = _parse_frame(frames[0])
    assert etype == "process", "notice 不能再有自己的帧类型 —— 它是投影里的一格"
    nodes = _notice_nodes(frames)
    assert len(nodes) == 1
    assert nodes[0]["kind"] == "limit"
    assert "剩余 3 轮" in nodes[0]["text"]


def test_notice_without_an_event_stream_reaches_nobody_and_says_so():
    """没有事实源就没有投影，也就没有出流 —— 但这必须是**响的**失败。

    旧实现里这种情况会照样把帧推给前端（于是"实时看得见、刷新就没了"= P12）。
    现在它不落盘就不出流，代价是必须留一条 warning，否则提示静默消失更难查。
    """
    seen = []

    async def run_once():
        set_current_event_log(None)
        _bind_queue()
        try:
            await push_notice("没人接收的提示", kind="info")
            return _drain()
        finally:
            set_sse_queue(None)

    import app.langgraph_agent.sse.service as svc
    real = svc.logger

    class _Recorder:
        def warning(self, msg, *a, **k):
            seen.append(str(msg))

        def __getattr__(self, name):
            return getattr(real, name)

    svc.logger = _Recorder()
    try:
        frames = asyncio.run(run_once())
    finally:
        svc.logger = real
    assert frames == [], "无事件流时不该有帧：那正是 P12 的来源"
    assert seen and "没人接收的提示" in seen[0], "丢了话必须说，不能静默"


def test_notice_frame_type_is_gone():
    """封条：`notice` 这个 SSE 帧类型不许回来（它有第二份上线形态）。"""
    from typing import get_args

    from app.langgraph_agent.sse.schema import EventType, SSEEventBuilder, SSEEvent

    assert not hasattr(SSEEventBuilder, "notice"), (
        "notice 帧已并入投影：再推一种形态，前端就得决定画哪一种"
    )
    assert "notice" not in get_args(EventType), "EventType 里又出现了 notice"
    assert "kind" not in SSEEvent.model_fields, "notice 的主题字段只能活在 NoticeNode 里"
    assert "stats" not in SSEEvent.model_fields, "记账跟着 assistant/message 走 patch.metadata"


def test_notice_turn_coordinate_is_self_stamped():
    """轮次坐标由事件流盖章：调用方不传 turn/step，也不可能传错"""
    async def run_once():
        with tempfile.TemporaryDirectory() as tmp:
            log = SessionEventLog(Path(tmp) / "events" / "s2.jsonl", "s2")
            set_current_event_log(log)
            _bind_queue()
            try:
                log.record_turn_start("续写")
                log.set_round(4)
                await push_notice("📉 已压缩历史后重试本轮", kind="info")
            finally:
                set_sse_queue(None)
                set_current_event_log(None)
            return log.read_all()

    events = asyncio.run(run_once())
    data = [e["data"] for e in events if e["type"] == EventType.NOTICE][0]
    assert data["turn"] == 1
    assert data["step"] == 4


def test_push_error_goes_through_the_notice_lane_not_content():
    """P8：错误与系统提示同一条车道 —— 投影里的 NoticeNode(kind=failure)，不是正文。"""
    async def run_once():
        with tempfile.TemporaryDirectory() as tmp:
            log = SessionEventLog(Path(tmp) / "events" / "s3.jsonl", "s3")
            set_current_event_log(log)
            _bind_queue()
            detach = install_projection_sink(log, "s3")
            try:
                await push_error("执行失败: boom")
                frames = _drain()
            finally:
                detach()
                set_sse_queue(None)
                set_current_event_log(None)
            return frames

    frames = asyncio.run(run_once())
    assert [t for t, _ in map(_parse_frame, frames)] == ["process"], (
        f"错误只该以投影节点的形式出流：{frames}"
    )
    nodes = _notice_nodes(frames)
    assert len(nodes) == 1
    assert nodes[0]["kind"] == "failure"
    assert "boom" in nodes[0]["text"]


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
        _bind_queue()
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
            set_sse_queue(None)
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


def test_an_overlong_notice_shouts_instead_of_looking_short(tmp_path):
    """notice 超阈值：当场喊，而不是安静裁成一句"看起来本来就这么短"的话。

    与 `record_attempt` 的分别写在 `record_notice` 的 docstring 里（那边申报进
    事件、由 UI 画"（已截断）"；这边只喊日志）。这条测试钉的是**不许两种都不做**：
    原先 `_clip` 一声不响，作者看到半句话还以为是全部（P11 那个病灶的小号版本）。
    """
    import app.langgraph_agent.event_log as el

    log = open_session_event_log(tmp_path, "long_notice")
    long_text = "戒" * (500 + 137)

    seen = []
    real = el.logger

    class _Recorder:
        def warning(self, msg, *a, **k):
            seen.append(str(msg))

        def __getattr__(self, name):
            return getattr(real, name)

    el.logger = _Recorder()
    try:
        log.record_notice("info", long_text)
    finally:
        el.logger = real

    data = log.read_all()[-1]["data"]
    assert len(data["text"]) < len(long_text), "超阈值仍然要裁（不裁就是把 jsonl 当正文仓库）"
    assert "中间省略" in data["text"], "裁过 must 留下标记：`_clip` 保留头尾 + 省略段"
    assert seen and "notice 超过" in seen[0], "裁了必须说，不能静默"


if __name__ == "__main__":
    for fn in (
        test_push_notice_lands_once_in_the_stream_and_once_on_the_wire,
        test_notice_without_an_event_stream_reaches_nobody_and_says_so,
        test_notice_frame_type_is_gone,
        test_notice_turn_coordinate_is_self_stamped,
        test_push_error_goes_through_the_notice_lane_not_content,
        test_push_helpers_refuse_caller_supplied_coordinates,
        test_agent_node_does_not_transcribe_coordinates,
        test_agent_node_no_longer_ships_tool_lists,
        test_an_overlong_notice_shouts_instead_of_looking_short,
    ):
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 notice 车道测试全部通过！")

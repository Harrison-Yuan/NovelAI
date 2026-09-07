"""一次对话轮是一个临界区。

事件流 append-only，只存在一个"先后"。两个并发请求各自往里追加，交错出来的
顺序就是错的，且事后无法修正（修正 = 改写已落盘的事件，违反 R1）。

锁本身早就有（`api/locks.SessionLockManager`），但只挂在 DELETE 与 fork 上；
最该串行化的写入路径 —— POST /chat —— 反而裸奔。这组测试钉住三件事：
锁确实覆盖了整轮、异常与提前断开都不能漏锁、用户消息的写入点在锁之内。
"""
import asyncio
import sys

import pytest

import app.api.endpoints.ws_agent as wa
from app.api.locks import session_lock_manager


class _StubRuntime:
    """产出若干条 SSE 文本，取代真 runtime（本文件测的是锁，不是循环）

    每条之间必须真的让出事件循环 —— 否则并发两轮根本不会交错，
    "没有锁也一样"，那条顺序断言就成了空断言。
    """

    def __init__(self, messages):
        self._messages = messages

    async def run(self, user_input, session_id, context_data, user_id):
        for msg in self._messages:
            await asyncio.sleep(0)
            yield msg
        await asyncio.sleep(0)
        # 🔥 助手消息由"运行内部"写 —— 真实实现里它是 agent_node（答案的产生者）。
        # 桩必须照做这一笔，否则本文件的断言就退化成"锁只管住了 user 那一下"，
        # 而这恰好是重构后最容易漏锁的半段：临界区的右端点从传输层移进了业务层。
        wa.project_context.save_chat_message(
            session_id, {"role": "assistant", "content": "正文"}
        )


def _patch_env(monkeypatch, runtime):
    """把生成器外部的三样东西换掉：runtime、对话落库、模型层"""
    import app.langgraph_agent.runtime as rt

    monkeypatch.setattr(rt, "get_runtime", lambda: runtime)
    written = []
    monkeypatch.setattr(
        wa.project_context, "save_chat_message",
        lambda sid, msg: written.append((sid, msg["role"])),
    )
    return written


SSE_CONTENT = 'event: content\ndata: {"content": "正文", "round": 1}\n\n'


def _drain_all(gen):
    async def go():
        return [m async for m in gen]
    return asyncio.run(go())


def test_lock_released_after_generator_completes(monkeypatch):
    """正常收尾必须放锁，否则同一会话的第二条消息永远排队"""
    _patch_env(monkeypatch, _StubRuntime([SSE_CONTENT]))

    _drain_all(wa.sse_event_generator(
        user_input="第一条", user_id="1", session_id="sess_lock_1",
        context_data={}, db=None,
    ))

    async def check():
        lock = await session_lock_manager.get_lock("sess_lock_1")
        assert not lock.locked(), "生成器结束后锁仍被持有"
    asyncio.run(check())


def test_lock_released_when_consumer_abandons_stream(monkeypatch):
    """客户端中途断开（生成器被 aclose）同样不能漏锁

    漏锁的后果不是报错而是**下一次对话永久无响应**：前端看到的是一个再也不
    吐字的 SSE 连接，日志里一个字都没有。真实断开就发生在外层生成器停在
    `yield` 的那一刻，所以这里取到一条就 aclose。
    """
    runtime = _StubRuntime([SSE_CONTENT, SSE_CONTENT])
    _patch_env(monkeypatch, runtime)

    async def abandon():
        gen = wa.sse_event_generator(
            user_input="断开的请求", user_id="1", session_id="sess_lock_2",
            context_data={}, db=None,
        )
        agen = gen.__aiter__()
        await agen.__anext__()   # 拿到第一条就撒手
        await gen.aclose()       # 模拟连接断开

    asyncio.run(asyncio.wait_for(abandon(), timeout=10))

    async def check():
        lock = await session_lock_manager.get_lock("sess_lock_2")
        assert not lock.locked(), "消费者断开后锁泄漏"
    asyncio.run(check())


def test_same_session_turns_do_not_interleave(monkeypatch):
    """同一会话两个并发请求：各自的「写 user → 跑 → 写 assistant」不得交错"""
    written = _patch_env(monkeypatch, _StubRuntime([SSE_CONTENT]))

    async def two_turns():
        first = wa.sse_event_generator(
            user_input="A", user_id="1", session_id="sess_seq", context_data={}, db=None
        )
        second = wa.sse_event_generator(
            user_input="B", user_id="1", session_id="sess_seq", context_data={}, db=None
        )
        # 同时开流：第二个必须等第一个把 assistant 写完才开始写自己的 user
        await asyncio.gather(_collect(first), _collect(second))

    async def _collect(gen):
        async for _ in gen:
            pass

    asyncio.run(asyncio.wait_for(two_turns(), timeout=10))

    roles = [r for _sid, r in written]
    assert roles == ["user", "assistant", "user", "assistant"], (
        f"事件流写入顺序被交错: {roles}"
    )


# ═══════════════════════ notices 游标按消费者分份 ═══════════════════════


def test_notices_cursor_is_per_consumer(tmp_path):
    """一个消费者推进游标，不得替别人"看过"

    共用一份游标时，谁先读谁就替所有人消费掉了 —— 另一个消费者永远收不到这条
    通知，而它可能恰是最需要知道外部改过什么的那个（例如并行工作的子运行）。
    """
    from app.langgraph_agent import notices

    for i in range(3):
        notices.append_notice(tmp_path, op="modified", relpath=f"c{i}.md")

    got_a = notices.read_unconsumed_notices(tmp_path, consumer="agent")
    assert len(got_a) == 3
    notices.mark_consumed(tmp_path, got_a[-1]["seq"], consumer="agent")

    # agent 看过 ≠ 别人看过
    assert len(notices.read_unconsumed_notices(tmp_path, consumer="subrun")) == 3, (
        "另一个消费者的通知被 agent 的消费动作吞掉了"
    )
    assert notices.read_unconsumed_notices(tmp_path, consumer="agent") == []


def test_legacy_single_seq_cursor_belongs_to_default_consumer(tmp_path):
    """老格式（整份文件只有一个全局 seq）按默认消费者认账

    直接判 0 的后果是：升级后第一件事就是把历史通知当成"从没看过"再注入一遍。
    """
    from app.langgraph_agent import notices

    notices.append_notice(tmp_path, op="added", relpath="old.md")
    cursor = notices._cursor_path(tmp_path)
    cursor.parent.mkdir(parents=True, exist_ok=True)
    cursor.write_text('{"seq": 1}', encoding="utf-8")

    assert notices._read_cursor(tmp_path, notices.DEFAULT_CONSUMER) == 1
    assert notices._read_cursor(tmp_path, "someone_else") == 0


# ═══════════════════ 一轮的收尾：结束帧与那本账 ═══════════════════


def _frame_events(frames):
    out = []
    for f in frames:
        for line in f.strip().split("\n"):
            if line.startswith("event: "):
                out.append(line[7:].strip())
    return out


def test_exactly_one_done_frame_per_turn(monkeypatch):
    """一轮在 SSE 上**只**出现一个 `done`。

    结束帧有过两个产地：`runtime.run()` 收尾时 `push_done()` 进队列，传输层
    （本文件的生成器）自己再发一帧。前者落在"消费循环已经 break"之后 ——
    队列再无读者，那帧安静地消失，所以真正的 bug 不是"前端收到两次"，而是
    **有一个看起来会发 DONE 的地方其实一句都没发**：读代码的人（和未来的
    第二个消费者）会以为结束信号产自运行侧。
    现在结束只有一个产地：这条 HTTP 流关掉的那一刻。
    """
    _patch_env(monkeypatch, _StubRuntime([SSE_CONTENT, SSE_CONTENT]))

    frames = _drain_all(wa.sse_event_generator(
        user_input="收尾", user_id="1", session_id="sess_done_one",
        context_data={}, db=None,
    ))
    assert _frame_events(frames).count("done") == 1, f"结束帧数不对：{_frame_events(frames)}"


def test_runtime_does_not_emit_its_own_done():
    """封条：运行侧不许再往队列里塞 DONE（它那时已经没有读者了）。

    上一条测的是"上线只有一帧"，这一条钉的是"别把第二个产地写回来" ——
    它写回来的时候不会让上一条变红（那帧根本到不了前端），只会让下一次
    接第二个消费者的人少一帧。这种"现在不坏、以后必坏"只能靠形状拦住。

    判据取"模块里没有这个名字"而不是"源码里没有这串字"：runtime 的注释里
    要留着 `push_done` 讲清楚为什么不再有它，而那不影响事实 ——
    要重新发帧就必须把符号重新 import 进来。
    """
    import app.langgraph_agent.runtime as rt

    assert not hasattr(rt, "push_done"), (
        "runtime 又 import 了 push_done：它的消费循环在 agent_task 完成时就 break，"
        "那帧进的是再无读者的队列。结束属于传输层。"
    )
    assert hasattr(rt, "push_error"), "错误帧仍由运行侧补（它在 break 之前推，有人读）"


def test_token_accounting_is_reclaimed_after_the_turn(monkeypatch):
    """开的那本账必须在同一轮的 `finally` 里关掉。

    `start_session` 往**进程级单例**的 dict 里放一个条目，而 `end_session`
    生产零调用（子运行有 `settle_child_session` 会 pop 自己那条，父会话没人管）
    —— 后果不是算错账，是每聊一轮就永久多一条记录：一个长命的后端进程单调吃内存。
    """
    from app.llm.token_tracker import get_token_tracker

    _patch_env(monkeypatch, _StubRuntime([SSE_CONTENT]))

    _drain_all(wa.sse_event_generator(
        user_input="算账", user_id="1", session_id="sess_token_reclaim",
        context_data={}, db=None,
    ))

    assert "sess_token_reclaim" not in get_token_tracker()._sessions, (
        "那一轮的 token 账没被回收"
    )


class _RecordingRuntime(_StubRuntime):
    """记录本轮真正用出去的 session_id（发号的正确性要看这个值本身）"""

    def __init__(self, messages):
        super().__init__(messages)
        self.seen = []

    async def run(self, user_input, session_id, context_data, user_id):
        self.seen.append(session_id)
        async for msg in super().run(user_input, session_id, context_data, user_id):
            yield msg


class _FakeRequest:
    def __init__(self, body):
        self._body = body

    async def json(self):
        return self._body


class _FakeUser:
    id = "000000"


async def _collect(resp):
    return [m async for m in resp.body_iterator]


def _done_frame_session_id(frames):
    """从 `event: done` 那帧里取回 session_id —— 前端采纳新会话号靠的就是它。"""
    import json
    for frame in frames:
        lines = [ln.strip() for ln in frame.strip().split("\n")]
        if "event: done" not in lines:
            continue
        for ln in lines:
            if ln.startswith("data: "):
                return json.loads(ln[6:]).get("session_id")
    return None


def test_a_brand_new_session_gets_its_number_from_the_server(monkeypatch):
    """没带号 = 后端发号，并且**把发出来的号随流带回去**。

    这条是"新会话必 404"那个 bug 的化身。旧形状是前端自己
    `session-${Date.now()}` 造号，造完立刻去 `GET /transcript` —— 那个号在磁盘上
    还不存在，必然 404；而两个窗口同毫秒造出同一个号时，两条对话会写进同一个
    事件文件（更坏，因为一声不响）。
    现在号由 `/chat` 发（`event_log.new_session_id` 是全仓唯一的产地），
    前端从帧里采纳 —— 所以这里必须验两件事：号是后端起的，且它回得来。
    """
    from fastapi import HTTPException

    from app.langgraph_agent.event_log import is_valid_session_id

    runtime = _RecordingRuntime([SSE_CONTENT])
    written = _patch_env(monkeypatch, runtime)

    resp = asyncio.run(wa.chat_with_agent(
        _FakeRequest({"message": "第一条", "context": {}}), _FakeUser(), None,
    ))
    frames = asyncio.run(_collect(resp))

    assert len(runtime.seen) == 1, f"本轮应当跑一次：{runtime.seen}"
    minted = runtime.seen[0]
    assert minted and is_valid_session_id(minted), f"后端发的号不合法：{minted!r}"
    assert _done_frame_session_id(frames) == minted, (
        "DONE 帧没带上后端发的那个号 —— 前端就没有办法采纳它，"
        "要么它继续自己造号（回到 404），要么第二轮开成另一条会话"
    )
    # 落库与运行用的是同一个号：号错了半格，事件文件就会分成两条
    assert {sid for sid, _role in written} == {minted}

    # 已经有条会话时，前端把号带回来续用 —— 后端不许另起一个
    runtime2 = _RecordingRuntime([SSE_CONTENT])
    _patch_env(monkeypatch, runtime2)
    asyncio.run(_collect(asyncio.run(wa.chat_with_agent(
        _FakeRequest({"message": "第二条", "session_id": minted, "context": {}}),
        _FakeUser(), None,
    ))))
    assert runtime2.seen == [minted], "续用时后端又换了一个号：第二条消息开进了新文件"

    with pytest.raises(HTTPException) as ei:
        asyncio.run(wa.chat_with_agent(
            _FakeRequest({"message": "x", "session_id": "../../etc/passwd"}),
            _FakeUser(), None,
        ))
    assert ei.value.status_code == 400, "客户端给的号必须过白名单，它是文件名"


def test_transcript_of_an_unknown_session_is_404_and_not_empty_200(monkeypatch, tmp_path):
    """`/transcript` 对不存在的会话仍然报 404 —— 这条不许为了修 404 而放宽。

    修法是把"还没有会话"表达成 `null`（前端不再凭空造号），不是把端点改成
    "查不到就折一份空的给你"：后者会把打错的号、删掉的会话、从没写过的号
    全画成"这是一条干净的对话"，而"没有过程"与"没有这条会话"是两件事。
    """
    from fastapi import HTTPException

    import app.api.endpoints.ws_agent_sessions as ws
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: str(tmp_path))

    with pytest.raises(HTTPException) as ei:
        asyncio.run(ws.get_session_transcript("sess_never_written", _FakeUser()))
    assert ei.value.status_code == 404, (
        "不存在的会话被折成了「空投影」：前端再也分不出「这条没内容」与「没这条会话」"
    )


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))

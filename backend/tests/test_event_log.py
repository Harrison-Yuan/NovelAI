"""SessionEventLog 事件流测试

验证 P-任务1 会话事件流（append-only 唯一事实源）：
1. 生命周期事件：turn/start → user/message → llm/request/response → tool/call/result → assistant/message → turn/end
2. append-only 落盘 JSONL（每行一条 JSON，按序读取）
3. 派生视图：conversation / conversation_history / token_stats / tool_calls / session_meta / trajectory
4. contextvars 任务隔离（未注册时返回 None）
5. 客户端层 / 工具层下沉链路（与旧 trajectory_recorder 同模式，已统一到事件流）
6. 派发时刻埋点：tool/call 先于工具本体、失败出口也成对、并发靠 call_id 配对、
   轮次坐标自持、崩溃修复闭合每一条未配对 call
   （规格见 docs/transcript-projection.md §6.2 / §10.3-10.4）
"""
import sys
import json
import asyncio
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, '.')

from app.langgraph_agent.event_log import (
    SessionEventLog, EventType, open_session_event_log,
    set_current_event_log, get_current_event_log,
)
from app.llm.base import Message as LLMMessage


def _make_response(content: str = "第3章已续写", with_tool_calls: bool = True):
    tool_calls = None
    if with_tool_calls:
        tool_calls = [
            SimpleNamespace(name="write_file", arguments={"file_path": "chapters/chapter_003.md", "content": "..."}),
            SimpleNamespace(name="task_done", arguments={"summary": "完成"}),
        ]
    return SimpleNamespace(
        content=content,
        reasoning_content="先读取大纲，再续写",
        finish_reason="tool_calls",
        prompt_tokens=100,
        completion_tokens=50,
        cache_hit_tokens=60,
        cache_miss_tokens=40,
        tool_calls=tool_calls,
    )


def test_full_lifecycle_events():
    """完整生命周期：事件按序追加，JSONL 落盘可读"""
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_001.jsonl", "sess_001")

        log.record_turn_start("续写第3章", model="deepseek-v4")
        log.record_chat_message("user", "续写第3章")
        log.record_llm_request(
            [{"role": "system", "content": "你是创作 Agent"},
             LLMMessage(role="user", content="续写第3章")],
            [{"type": "function", "function": {"name": "read_file"}}],
            model="deepseek-v4",
        )
        log.record_llm_response(_make_response())
        log.record_tool_call("write_file", {"file_path": "chapters/chapter_003.md", "content": "..."})
        log.record_tool_result("write_file", success=True, result="✅ 已写入 3500 字", duration_ms=120.5)
        log.record_chat_message("assistant", "第3章已续写")
        log.record_turn_end(status="completed", final_output="第3章已续写")

        # 落盘 JSONL：每行一条，按序
        events = log.read_all()
        types = [e["type"] for e in events]
        assert types == [
            EventType.TURN_START,
            EventType.USER_MESSAGE,
            EventType.LLM_REQUEST,
            EventType.LLM_RESPONSE,
            EventType.TOOL_CALL,
            EventType.TOOL_RESULT,
            EventType.ASSISTANT_MESSAGE,
            EventType.TURN_END,
        ]
        # seq 单调递增
        seqs = [e["seq"] for e in events]
        assert seqs == list(range(1, len(seqs) + 1))
        # LLM 响应含 usage
        resp = events[3]["data"]
        assert resp["usage"]["prompt_tokens"] == 100
        assert resp["tool_calls"][0]["name"] == "write_file"


def test_derived_conversation_history():
    """派生视图：conversation_history 只含 user/assistant 消息（按序）"""
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_h.jsonl", "sess_h")
        log.record_turn_start("你好")
        log.record_chat_message("user", "你好")
        log.record_llm_request([{"role": "user", "content": "你好"}])
        log.record_llm_response(_make_response("我是助手", with_tool_calls=False))
        log.record_chat_message("assistant", "我是助手")
        log.record_turn_end(status="completed")

        history = log.conversation_history()
        assert history == [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "我是助手"},
        ]


def test_conversation_keeps_metadata_and_nothing_else():
    """派生视图：`assistant/message` 只带 metadata，过程副块再无入口。

    `logs` / `reasoning_steps` 是过去从 `**extra` 漏进来的两份过程副本 ——
    它们与 `tool/*`、`notice`、`assistant/attempt` 描述同一件事，形态更差。
    签名收窄后这里断言的是"**传了就进不去**"，而不是"传了会红"：
    收窄的理由是关掉副本，不是给调用方添编译期负担。
    """
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_f.jsonl", "sess_f")
        log.record_chat_message("user", "续写第3章")
        log.record_chat_message(
            "assistant",
            "第3章已续写",
            metadata={"tokens": 500, "cache_hit_rate": 0.8},
        )

        messages = log.conversation()
        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "续写第3章"
        assert messages[1]["role"] == "assistant"
        assert messages[1]["metadata"]["tokens"] == 500
        # 时间戳只有一个来源：事件封套的 ts。调用方再传一份就是第二个时钟。
        assert messages[1]["timestamp"]

        with pytest.raises(TypeError):
            log.record_chat_message("assistant", "x", logs=[{"a": 1}])
        with pytest.raises(TypeError):
            log.record_chat_message(
                "assistant", "x", reasoning_steps=[{"round": 1, "thought": "..."}]
            )


def test_session_meta_derives_title_and_counts():
    """派生视图：session_meta 从事件流计算 title/时间/消息数"""
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_m.jsonl", "sess_m")
        # 第一条 user 消息前无标题 → 空
        log.record_chat_message("user", "帮我续写第3章，主角要复仇")
        # 生成标题（模拟 project_context 行为）
        log.record_session_title("帮我续写第3章，主角要...")
        log.record_chat_message("assistant", "已完成")

        meta = log.session_meta()
        assert meta["session_id"] == "sess_m"
        assert meta["title"] == "帮我续写第3章，主角要..."
        assert meta["created_at"]  # 首条事件时间
        assert meta["updated_at"]
        assert meta["message_count"] == 2


def test_trajectory_derived_from_events():
    """派生视图：trajectory 从事件流重建（对齐旧 TrajectoryRecorder 结构）"""
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_traj.jsonl", "sess_traj")
        log.record_turn_start("续写第3章", model="deepseek-v4")
        log.record_llm_request([{"role": "user", "content": "续写第3章"}])
        log.record_llm_response(_make_response("让我先看大纲"))
        log.record_tool_call("read_file", {"file_path": "chapters/chapter_003.md"})
        log.record_tool_result("read_file", success=True, result="✅ 读取成功", duration_ms=10.0)
        log.record_turn_end(status="completed", final_output="第3章已续写")

        traj = log.trajectory()
        assert traj["session_id"] == "sess_traj"
        assert traj["task"] == "续写第3章"
        assert traj["model"] == "deepseek-v4"
        assert traj["success"] is True
        assert traj["final_result"] == "第3章已续写"
        # LLM 交互配对
        assert len(traj["llm_interactions"]) == 1
        assert traj["llm_interactions"][0]["response"]["usage"]["prompt_tokens"] == 100
        # 工具步骤配对
        assert len(traj["agent_steps"]) == 1
        assert traj["agent_steps"][0]["tool_calls"][0]["name"] == "read_file"
        assert traj["agent_steps"][0]["tool_results"][0]["success"] is True
        assert traj["tool_call_count"] == 1


def test_derived_token_stats_and_tool_calls():
    """派生视图：token 统计累加 + 工具调用记录"""
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_t.jsonl", "sess_t")
        log.record_llm_response(_make_response())
        log.record_llm_response(_make_response())
        log.record_tool_call("read_file", {"file_path": "x.md"})
        log.record_tool_call("write_file", {"file_path": "y.md"})

        stats = log.token_stats()
        assert stats["prompt_tokens"] == 200
        assert stats["completion_tokens"] == 100
        assert stats["cache_hit_tokens"] == 120
        assert stats["total_tokens"] == 300

        calls = log.tool_calls()
        assert [c["name"] for c in calls] == ["read_file", "write_file"]


def test_contextvar_isolation():
    """contextvars 任务隔离：未注册时返回 None"""
    set_current_event_log(None)
    assert get_current_event_log() is None


def test_client_layer_recording():
    """客户端层下沉链路：注册 event_log 后，LLM 统一后处理（_finalize_response）自动记录"""
    from app.llm.deepseek import DeepSeekProvider

    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_c.jsonl", "sess_c")
        set_current_event_log(log)
        provider = DeepSeekProvider(api_key="test-key", model="deepseek-v4-flash")
        try:
            # 统一后处理管道：净化 + token 记账 + 事件流埋点
            provider._finalize_response(
                messages=[{"role": "user", "content": "hi"}],
                content="hi",
                finish_reason="stop",
                tools=[],
                prompt_tokens=10,
                completion_tokens=5,
            )
        finally:
            set_current_event_log(None)

        events = log.read_all()
        types = [e["type"] for e in events]
        assert types == [EventType.LLM_REQUEST, EventType.LLM_RESPONSE]
        # 响应含 token 用量
        assert events[1]["data"]["usage"]["prompt_tokens"] == 10


def test_tool_layer_recording():
    """工具层下沉链路：registry.execute 自动记录 tool/call + tool/result"""
    from app.tools.base import Tool, ok
    from app.tools.registry import get_tool_registry, reset_tool_registry

    reset_tool_registry()
    registry = get_tool_registry()

    async def _fn(text: str = ""):
        return ok(data={"text": text}, message="执行 evt_demo")

    registry.register(Tool(name="evt_demo", description="事件流演示工具", function=_fn))

    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_tool.jsonl", "sess_tool")
        set_current_event_log(log)
        try:
            result = asyncio.run(registry.execute("evt_demo", {"text": "hi"}))
            assert result.success
        finally:
            set_current_event_log(None)
            reset_tool_registry()

        events = log.read_all()
        types = [e["type"] for e in events]
        assert types == [EventType.TOOL_CALL, EventType.TOOL_RESULT]
        assert events[1]["data"]["success"] is True
        assert "duration_ms" in events[1]["data"]


# ═══════════════════════════════════════════════════════════
# 派发时刻埋点 + call_id 配对（docs/transcript-projection.md §6.2 / §10.3-10.4）
# ═══════════════════════════════════════════════════════════

def _tool_layer(tmp: str, name: str):
    """干净注册表 + 指向临时文件的事件流（调用方负责 finally 里的 _tool_layer_off）"""
    from app.tools.registry import get_tool_registry, reset_tool_registry

    reset_tool_registry()
    log = SessionEventLog(Path(tmp) / "events" / f"{name}.jsonl", name)
    set_current_event_log(log)
    return get_tool_registry(), log


def _tool_layer_off():
    from app.tools.loop_guard import set_current_guard
    from app.tools.registry import reset_tool_registry

    set_current_event_log(None)
    set_current_guard(None)
    reset_tool_registry()


def test_tool_call_recorded_before_body_runs():
    """tool/call 必须记在工具本体**之前**（P5）。

    running / lost 两个状态全靠"有 call 无配对 result"派生。反过来，若 call 是
    等结果出来才补记的：① 卡死的工具在事实源里零痕迹；② 同一次调用在日志里
    留下两条事件（一条派发、一条完成），正是要消灭的"过程被记两次"。
    把 registry.execute 里的 _record_call 移回 await 之后，这条必红。
    """
    import asyncio
    from app.tools.base import Tool, ok

    with tempfile.TemporaryDirectory() as tmp:
        seen = {}
        registry, log = _tool_layer(tmp, "sess_dispatch")
        try:
            async def _fn():
                seen["at_body_entry"] = [e["type"] for e in log.read_all()]
                return ok(message="done")

            registry.register(Tool(name="peek_tool", description="探针", function=_fn))
            asyncio.run(registry.execute("peek_tool", {}))
        finally:
            _tool_layer_off()

    assert seen["at_body_entry"] == [EventType.TOOL_CALL]


def test_every_non_executing_exit_still_records_pair():
    """五个「工具本体根本没跑」的出口，每个都必须留下 call + result 一对。

    不存在 / 参数非法 / 重复拦截 / 被策略拒绝 / 本体抛异常 —— 旧实现只在跑完之后
    埋点，这五条路径整条零事件，于是"这一轮到底调了几次工具"从事实源里答不出来，
    而车道覆盖率（done 节点数 == tool/result 数）也就无从校验。
    """
    import asyncio
    from app.tools.base import (
        Tool, ToolParameter, ParameterType, ToolCategory, RiskLevel, ok, fail, ErrorCode,
    )
    from app.tools.loop_guard import LoopGuardState, set_current_guard

    def _assert_pair(events, label):
        types = [e["type"] for e in events]
        assert types == [EventType.TOOL_CALL, EventType.TOOL_RESULT], label
        data = events[1]["data"]
        assert data["success"] is False, label
        assert data["error_code"], f"{label}: 失败必须带错误码，不能只留文案"

    with tempfile.TemporaryDirectory() as tmp:
        # 1) 工具不存在
        registry, log = _tool_layer(tmp, "x_missing")
        try:
            asyncio.run(registry.execute("no_such_tool", {}))
            _assert_pair(log.read_all(), "工具不存在")
        finally:
            _tool_layer_off()

        # 2) 参数校验失败（缺必填）
        registry, log = _tool_layer(tmp, "x_args")
        try:
            async def _need(name: str = ""):
                return ok(message=name)

            registry.register(Tool(
                name="need_arg", description="探针", function=_need,
                category=ToolCategory.MUTATE, risk_level=RiskLevel.MEDIUM,
                parameters=[ToolParameter(
                    name="name", type=ParameterType.STRING, description="必填",
                    required=True,
                )],
            ))
            asyncio.run(registry.execute("need_arg", {}))
            _assert_pair(log.read_all(), "参数非法")
        finally:
            _tool_layer_off()

        # 3) 重复调用拦截（第 3 次被闸掉，前两次正常）
        registry, log = _tool_layer(tmp, "x_dup")
        try:
            set_current_guard(LoopGuardState())

            async def _write_once():
                return ok(message="written")

            registry.register(Tool(
                name="dup_tool", description="探针", function=_write_once,
                category=ToolCategory.MUTATE, risk_level=RiskLevel.MEDIUM,
            ))
            for _ in range(2):
                asyncio.run(registry.execute("dup_tool", {}))
            before = len(log.read_all())
            asyncio.run(registry.execute("dup_tool", {}))
            _assert_pair(log.read_all()[before:], "重复拦截")
        finally:
            _tool_layer_off()

        # 4) pre-execute 策略拒绝（审批 / 白名单都走这条）
        registry, log = _tool_layer(tmp, "x_policy")
        try:
            async def _risky():
                return ok(message="ran")

            registry.register(Tool(name="policy_tool", description="探针", function=_risky))

            async def _block(name, params, ctx):
                return fail("策略拦截：禁止调用", ErrorCode.PERMISSION_DENIED)

            registry.add_pre_execute_hook(_block)
            asyncio.run(registry.execute("policy_tool", {}))
            _assert_pair(log.read_all(), "策略拒绝")
        finally:
            _tool_layer_off()

        # 5) 本体抛异常
        registry, log = _tool_layer(tmp, "x_raise")
        try:
            async def _boom():
                raise RuntimeError("工具内部炸了")

            registry.register(Tool(name="boom_tool", description="探针", function=_boom))
            asyncio.run(registry.execute("boom_tool", {}))
            _assert_pair(log.read_all(), "本体异常")
        finally:
            _tool_layer_off()


def test_concurrent_tools_pair_by_call_id():
    """并发真测：同轮 3 个不同耗时工具，call/result 必须按 call_id 配成正确三对。

    这是 asyncio.gather 的真实形态 —— 三条 call 连着进流（派发顺序），三条 result
    按**完成**顺序回来（最快的先回）。于是两份事件在文件里交叠，按下标配对会把
    "快的结果"配到"慢的调用"上。去掉 call_id 这条链路，此测试必红。
    """
    import asyncio
    from app.tools.base import Tool, ok

    async def _make(name, delay):
        async def _fn():
            await asyncio.sleep(delay)
            return ok(message=f"{name}-结果", data={"who": name})

        return Tool(name=name, description="探针", function=_fn)

    with tempfile.TemporaryDirectory() as tmp:
        registry, log = _tool_layer(tmp, "sess_conc")
        try:
            for nm, d in (("t_slow", 0.09), ("t_mid", 0.06), ("t_fast", 0.01)):
                registry.register(asyncio.run(_make(nm, d)))

            async def _go():
                # 派发顺序：slow → mid → fast；完成顺序正好相反
                return await asyncio.gather(*[
                    registry.execute(nm, {}, call_id=cid)
                    for nm, cid in (
                        ("t_slow", "call_1"), ("t_mid", "call_2"), ("t_fast", "call_3"),
                    )
                ])
            results = asyncio.run(_go())

            events = log.read_all()
        finally:
            _tool_layer_off()

    calls = [e["data"] for e in events if e["type"] == EventType.TOOL_CALL]
    got = [e["data"] for e in events if e["type"] == EventType.TOOL_RESULT]

    assert [c["name"] for c in calls] == ["t_slow", "t_mid", "t_fast"]
    # 交叠确实发生（不是"三条 call 三条 result 各成一段"，那样按下标配也能对）
    assert [g["name"] for g in got] == ["t_fast", "t_mid", "t_slow"]
    assert len(results) == 3 and all(r.success for r in results)

    by_id = {c["call_id"]: c for c in calls}
    assert len(by_id) == 3, "call_id 必须各不相同，否则配对无从谈起"
    for g in got:
        assert g["call_id"] in by_id
        assert by_id[g["call_id"]]["name"] == g["name"], (
            f"{g['call_id']}: 结果配到了别的调用上"
        )


def test_tool_events_carry_turn_and_round():
    """轮次坐标由事件流自己盖：turn = 第几个用户轮，step = 当前工具轮。

    这两个数不从调用点穿参数带下来（那是第二套真相），所以重新打开文件后续接
    正确与否，全在这里验 —— 不续接的话第 2 个用户轮的工具全落在 turn 1。
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "events" / "sess_round.jsonl"
        log = SessionEventLog(path, "sess_round")
        log.record_turn_start("续写第3章")
        log.set_round(1)
        log.record_tool_call("read_file", {"file_path": "a.md"}, call_id="c1")
        log.record_tool_result("read_file", True, result="ok", call_id="c1")
        log.set_round(2)
        log.record_tool_call("write_file", {"file_path": "b.md"}, call_id="c2")
        log.record_turn_end(status="completed")

        # 重新打开（真实运行里每个用户轮都会新建一个 SessionEventLog）
        reopened = SessionEventLog(path, "sess_round")
        assert reopened.current_turn == 1, "turn 必须从文件里续接，而不是从 0 开始"
        reopened.record_turn_start("再改一处")
        reopened.set_round(1)
        reopened.record_tool_call("read_file", {"file_path": "c.md"}, call_id="c3")

        coords = [
            (e["data"].get("turn"), e["data"].get("step"), e["data"].get("call_id"))
            for e in reopened.read_all() if e["type"] == EventType.TOOL_CALL
        ]
        assert coords == [(1, 1, "c1"), (1, 2, "c2"), (2, 1, "c3")]


def test_repair_closes_every_unpaired_call():
    """崩溃修复给**每条**未配对 call 补 closer，并标记 synthesized。

    派发时埋点之后，"三条 call 只回来两条"是并发下的正常形态。旧实现用
    `pending_tool: Optional[str]` 只记最后一条，另两条会永远停在"执行中"。
    合成的那条必须与真实失败可区分 —— 投影据此画 lost 而不是 failed。
    """
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "novel"
        log = open_session_event_log(project, "sess_crash")
        log.record_turn_start("续写")
        for nm, cid in (("read_file", "c1"), ("grep", "c2"), ("write_file", "c3")):
            log.record_tool_call(nm, {"pattern": "x"}, call_id=cid)
        # c2 正常回来了；c1 / c3 停在"已派发无结果"
        log.record_tool_result("grep", True, result="3 处匹配", call_id="c2")

        reopened = open_session_event_log(project, "sess_crash")
        events = reopened.read_all()
        closers = [
            e["data"] for e in events
            if e["type"] == EventType.TOOL_RESULT and e["data"].get("synthesized")
        ]
        assert sorted(c["call_id"] for c in closers) == ["c1", "c3"]
        assert {c["name"] for c in closers} == {"read_file", "write_file"}
        assert all(c["success"] is False for c in closers)
        # 真实结果不能被误标
        real = [
            e["data"] for e in events
            if e["type"] == EventType.TOOL_RESULT and e["data"].get("call_id") == "c2"
        ][0]
        assert real.get("synthesized") is False

        # 幂等：修完再开一次不应继续追加
        again = open_session_event_log(project, "sess_crash").read_all()
        assert len(again) == len(events)


def test_attempt_declares_its_own_truncation():
    """过程正文超阈值时必须申报截了多少 —— 投影不能把裁过的东西画成全文。

    这一条同时钉住"不设闸"的反面：thinking 模式下单轮 reasoning 可达数万字符，
    没有闸门就是每轮膨胀几十 KB；有了闸门但不申报，就是作者看到半句话还以为是全部。
    """
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_att.jsonl", "sess_att")
        log.record_turn_start("续写")
        log.set_round(2)
        log.record_attempt(text="甲" * 9000, reasoning="短")
        events = log.read_all()
        history = log.conversation_history()
    data = events[-1]["data"]

    assert data["text_truncated"] is True
    assert data["total_text_chars"] == 9000
    assert len(data["text"]) < 9000
    assert data["reasoning_truncated"] is False
    assert data["turn"] == 1 and data["step"] == 2
    # 事件类型不是 assistant/message：过程正文绝不能进跨轮上下文（conversation 只认那两种）
    assert events[-1]["type"] == EventType.ASSISTANT_ATTEMPT
    assert history == [], "attempt 混进模型上下文就等于把每轮碎语喂回模型"


def test_append_does_not_lose_old_events():
    """append-only：重复写入不覆盖旧事件"""

    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_a.jsonl", "sess_a")
        log.record_chat_message("user", "第一条")
        log.record_chat_message("user", "第二条")
        log.record_chat_message("user", "第三条")

        assert len(log.read_all()) == 3
        history = log.conversation_history()
        assert [h["content"] for h in history] == ["第一条", "第二条", "第三条"]


def test_open_session_event_log_creates_dir():
    """open_session_event_log：按项目路径创建 events 目录"""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "novel"
        log = open_session_event_log(project, "sess_x")
        assert log.path.parent.exists()
        assert log.path.name == "sess_x.jsonl"
        assert "events" in str(log.path)


if __name__ == "__main__":
    tests = [
        test_full_lifecycle_events,
        test_derived_conversation_history,
        test_conversation_keeps_metadata_and_nothing_else,
        test_session_meta_derives_title_and_counts,
        test_trajectory_derived_from_events,
        test_derived_token_stats_and_tool_calls,
        test_contextvar_isolation,
        test_client_layer_recording,
        test_tool_layer_recording,
        test_tool_call_recorded_before_body_runs,
        test_every_non_executing_exit_still_records_pair,
        test_concurrent_tools_pair_by_call_id,
        test_tool_events_carry_turn_and_round,
        test_repair_closes_every_unpaired_call,
        test_attempt_declares_its_own_truncation,
        test_append_does_not_lose_old_events,
        test_open_session_event_log_creates_dir,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 事件流测试全部通过！")

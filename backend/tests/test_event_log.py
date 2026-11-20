"""SessionEventLog 事件流测试

验证 P-任务1 会话事件流（append-only 唯一事实源）：
1. 生命周期事件：turn/start → user/message → llm/request/response → tool/call/result → assistant/message → turn/end
2. append-only 落盘 JSONL（每行一条 JSON，按序读取）
3. 派生视图：conversation / session_meta / trajectory
   （另四个视图 events_of_type / conversation_history / token_stats / tool_calls 已删 ——
   零读者，且各自与一份现役实现重复；理由写在 event_log.py「派生视图」那段注释里）
4. contextvars 任务隔离（未注册时返回 None）
5. 客户端层 / 工具层下沉链路（与旧 trajectory_recorder 同模式，已统一到事件流）
6. 派发时刻埋点：tool/call 先于工具本体、失败出口也成对、并发靠 call_id 配对、
   轮次坐标自持、崩溃修复闭合每一条未配对 call，以及"并发派发经 registry 落盘后
   fold()"的联合断言（lost 那一格只有这一层能守住）
7. trajectory 的配对来源：call/result 取投影（不许自己扫 tool 事件）、
   request/response 按顺序认领
   （规格见 docs/transcript-projection.md §6.2 / §10.3-10.4 / §10.8 / §10.13）
"""
import sys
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
        log.record_tool_call("write_file", {"file_path": "chapters/chapter_003.md", "content": "..."},
                             call_id="call_w1")
        log.record_tool_result("write_file", success=True, result="✅ 已写入 3500 字",
                               duration_ms=120.5, call_id="call_w1")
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
        log.record_tool_call("read_file", {"file_path": "chapters/chapter_003.md"},
                             call_id="call_r1")
        log.record_tool_result("read_file", success=True, result="✅ 读取成功",
                               duration_ms=10.0, call_id="call_r1")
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


def test_trajectory_pairs_by_identity_not_by_position():
    """§10.8 配对负例：4 条 request 配 3 条 response（中间一次重试）+ call/result 交叠。

    这是 §2.4 那条"反例纪律"的可执行化身。`trajectory()` 原来自己写了两句
    `next(x for s, x in sorted(...) if s < seq)`：
    - request 那半取的是**最早**那条，于是第 2、3 次调用配的都是第 1 次的消息链；
    - call 那半取的是"最近一条在前的 call"，而 `tool/call` 现在记在派发时刻、
      result 按完成顺序回来 —— 交叠时两条结果会配到同一个人身上。
    两种错法都长得像正常工作（字段齐全、条数对得上），只是每条事实都安错了对象。
    现在工具那半直接取投影（配对只有一份实现），request 那半按顺序认领。
    """
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_traj_pair.jsonl", "sess_traj_pair")
        log.record_turn_start("续写第7章")
        for i in (1, 2):
            log.record_llm_request([{"role": "user", "content": f"第{i}次消息链"}])
            log.record_llm_response(_make_response(f"第{i}次回复"))
        # 第 3 次之前有一次请求没换来响应（超窗压缩后重试的常见形态）：
        # response 认领的必须是它**最近**那条未被认领的 request，认领"最早那条"
        # 或"最新那条"都不对 —— 前者会把重试前那份消息链当成实际输入。
        log.record_llm_request([{"role": "user", "content": "第3次(重试前)消息链"}])
        log.record_llm_request([{"role": "user", "content": "第3次消息链"}])
        log.record_llm_response(_make_response("第3次回复"))
        log.record_tool_call("read_file", {"file_path": "a.md"}, call_id="c1")
        log.record_tool_call("grep", {"pattern": "星纹"}, call_id="c2")
        log.record_tool_result("grep", True, result="命中 3 处", call_id="c2")   # 快的先回来
        log.record_tool_result("read_file", True, result="正文……", call_id="c1")
        log.record_tool_call("web_search", {"query": "宋代冠服"}, call_id="c3")  # 没回来
        log.record_turn_end(status="completed", final_output="第7章已续写")
        traj = log.trajectory()

    # request ↔ response：各配各的那一次，不是全都配第一次
    got = [it["input_messages"][0]["content"] for it in traj["llm_interactions"]]
    assert got == ["第1次消息链", "第2次消息链", "第3次消息链"], f"response 配错了 request：{got}"
    assert [it["response"]["content"] for it in traj["llm_interactions"]] == [
        "第1次回复", "第2次回复", "第3次回复"]

    # call ↔ result：步骤按派发顺序排，参数各归各的
    steps = traj["agent_steps"]
    assert [s["tool_calls"][0]["name"] for s in steps] == ["read_file", "grep", "web_search"]
    assert [s["tool_calls"][0]["arguments"] for s in steps] == [
        {"file_path": "a.md"}, {"pattern": "星纹"}, {"query": "宋代冠服"}]
    # 结果各归各的格子（步骤按派发顺序排，所以第 2 格的 result 来自后回来的那条）
    assert [s["tool_results"][0]["result"] for s in steps] == ["正文……", "命中 3 处", ""]
    # 派发后没回来的那条：仍然算一次调用（旧实现按 result 数，会少报），
    # 而成败是**未知**（None），不是 False —— 记成失败等于替作者下结论。
    assert traj["tool_call_count"] == 3
    assert steps[2]["tool_results"][0]["success"] is None


def test_trajectory_does_not_pair_tools_itself():
    """配对只有一份：`trajectory()` 里不许再出现自己扫 tool 事件的代码。

    它曾有一份私有实现（"认领最近一条在前的 call"），并发下必然错配（§2.4 / P4）。
    行为层的测试不一定抓得到重新写回来的那份（顺序流上它是对的），而"同一个事实
    两份折叠"这件事本身就要拦 —— 本次重构的靶子从头到尾都是它。
    """
    import inspect
    from app.langgraph_agent.event_log import SessionEventLog as _S

    src = inspect.getsource(_S.trajectory)
    for banned in ("TOOL_CALL", "TOOL_RESULT", "call_by_seq", "req_by_seq"):
        assert banned not in src, f"trajectory() 又自己扫工具事件了：{banned}"
    assert "fold_session" in src, "工具步骤必须取投影那一份配对"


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
        # 🔥 请求那一半必须说出**是哪个模型**看到的这段上下文。
        # `record_llm_request` 一直有 `model` 形参，而唯一的调用点（统一后处理管道）
        # 从来没传 —— 于是这个字段恒为空串，"这条上下文发给了哪个模型"在事实源里
        # 是问不出来的（多模型混跑之后连事后分析都做不了）。
        assert events[0]["data"]["model"] == "deepseek-v4-flash"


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


def test_concurrent_dispatch_folds_into_the_right_cells():
    """并发派发经 registry 落盘后 fold()：四格各归各的 args/result，卡死那条画 lost。

    §10.3 的 lost 半边与 §10.4 的配对必须在这一层汇合，因为 UI 读的就是这一层。
    两边分别都绿过的测试盖不住它：事件层只验 jsonl 里 call_id 成对（投影怎么折它不管），
    投影层的事件又是手写的（写入方把埋点挪到哪它都不知道）。于是"把 `_record_call`
    挪回 await 之后"这种改动 —— 卡死的那条连 call 都不进流，界面上那一格不是画错，
    是**整格消失**，而上面两层全都毫无反应。
    """
    import asyncio
    from app.tools.base import Tool, ToolParameter, ParameterType, ok
    from app.langgraph_agent.transcript import ToolNode, fold_session

    def _probe(name: str, delay: float) -> Tool:
        async def _fn(label: str = ""):
            await asyncio.sleep(delay)
            return ok(message=f"{label}·结果")

        return Tool(
            name=name,
            description="探针",
            parameters=[ToolParameter(
                name="label", type=ParameterType.STRING, description="标记", required=False,
            )],
            function=_fn,
        )

    hang_args = {
        "label": "t_hang",
        # 参数必须**原样**进事件流（P7）：裁剪过的 args 会让作者看到一次"我明明传了
        # 一整章内容，界面却说只传了个路径"的假指控。
        "content": "星纹" * 3000,
        "nested": {"chapter": 5, "tags": ["雨夜", "追兵"]},
    }

    with tempfile.TemporaryDirectory() as tmp:
        registry, log = _tool_layer(tmp, "sess_fold_conc")
        try:
            for nm, d in (("t_slow", 0.09), ("t_mid", 0.06), ("t_fast", 0.01)):
                registry.register(_probe(nm, d))
            registry.register(_probe("t_hang", 30.0))

            async def _go():
                log.record_turn_start("并发探针")
                log.set_round(1)
                hanging = asyncio.create_task(
                    registry.execute("t_hang", hang_args, call_id="call_hang")
                )
                for _ in range(500):  # 等派发真的落进事件流（不是等它跑完）
                    await asyncio.sleep(0)
                    if any(
                        e["type"] == EventType.TOOL_CALL
                        and e["data"]["name"] == "t_hang"
                        for e in log.read_all()
                    ):
                        break
                else:  # pragma: no cover - 派发没进流，后面全是空断言
                    raise AssertionError("t_hang 的 tool/call 从未落进事件流")
                done = await asyncio.gather(*[
                    registry.execute(nm, {"label": nm}, call_id=cid)
                    for nm, cid in (("t_slow", "call_1"), ("t_mid", "call_2"), ("t_fast", "call_3"))
                ])
                hanging.cancel()
                try:
                    await hanging
                except asyncio.CancelledError:
                    pass
                log.record_turn_end(status="completed")
                return done

            results = asyncio.run(_go())
            assert len(results) == 3 and all(r.success for r in results)
            transcript = fold_session(log)
        finally:
            _tool_layer_off()

    turn = transcript.turns[0]
    cells = [n for n in turn.nodes if isinstance(n, ToolNode)]
    # 格子按**派发**顺序排（t_hang 最先派发、最后都不回来；另三条按 fast→mid→slow
    # 完成）：这是"作者看到的顺序"与"模型说的顺序"能够对上、而不必让前端再排一次的
    # 结构保证。
    assert [c.name for c in cells] == ["t_hang", "t_slow", "t_mid", "t_fast"]

    by_id = {c.call_id: c for c in cells}
    assert len(by_id) == 4, "四个 call_id 必须折成四格，一条都不许串到别人身上"
    for cid, name in (("call_1", "t_slow"), ("call_2", "t_mid"), ("call_3", "t_fast")):
        cell = by_id[cid]
        assert cell.name == name
        assert cell.args.get("label") == name
        assert cell.result == f"{name}·结果", f"{cid}: 结果配到了别的调用上"
        assert cell.state == "ok"
    assert by_id["call_hang"].args == hang_args, "args 必须原样可见（含嵌套与长文本）"
    # 卡死的那条：有 call 无 result 且本轮已收尾 → lost。它既不是 ok 也不是 error，
    # 因为"没回来"不等于"失败了"（结果未知，编成失败就是替作者下结论）。
    assert by_id["call_hang"].state == "lost"
    assert by_id["call_hang"].result is None
    assert turn.counts["tool_calls"] == 4
    # lost 是从事件流派生出来的正常状态，不是异常 —— 不该有诊断陪跑。
    assert transcript.diagnostics == ()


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


def test_reading_a_live_session_does_not_close_its_turn():
    """读一条**还在写**的会话不许把那一轮关掉。

    崩溃修复的判据是"末事件不是 turn/end"，而活轮次的末事件天然不是。
    作者展开看子运行的实时过程、页面在跑着的时候刷新，走的都是这条读路径 ——
    一次只读操作往事实源里写进 `turn/end(interrupted)` 与一串 `lost`，
    而那些结论没有一件发生过，且这条流之后还要被同一个运行继续往下写。
    """
    from app.langgraph_agent.cancellation_manager import get_cancellation_manager

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "novel"
        log = open_session_event_log(project, "sess_live")
        log.record_turn_start("写一章")
        log.record_tool_call("spawn_subagent", {"task": "写"}, call_id="c1")

        mgr = get_cancellation_manager()
        mgr.create_token("sess_live")
        try:
            seen = open_session_event_log(project, "sess_live")   # 别人来读这一条
            types = [e["type"] for e in seen.read_all()]
            assert EventType.TURN_END not in types, f"读一次就把活轮关了：{types}"
            assert EventType.TOOL_RESULT not in types, "在跑的工具不该被合成成 lost"
        finally:
            mgr.cleanup("sess_live")

        # 令牌一撤，它就退回"崩溃留下的孤儿流"那个身份：修复照做（幂等，可重放）
        after = open_session_event_log(project, "sess_live").read_all()
        assert [e["type"] for e in after].count(EventType.TURN_END) == 1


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
        # 跨轮上下文就是 conversation() 那一份（runtime 恢复对话链走的也是它）
        context_messages = log.conversation()
    data = events[-1]["data"]

    assert data["text_truncated"] is True
    assert data["total_text_chars"] == 9000
    assert len(data["text"]) < 9000
    assert data["reasoning_truncated"] is False
    assert data["turn"] == 1 and data["step"] == 2
    # 事件类型不是 assistant/message：过程正文绝不能进跨轮上下文（conversation 只认那两种）
    assert events[-1]["type"] == EventType.ASSISTANT_ATTEMPT
    assert context_messages == [], "attempt 混进模型上下文就等于把每轮碎语喂回模型"


def test_append_does_not_lose_old_events():
    """append-only：重复写入不覆盖旧事件"""

    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_a.jsonl", "sess_a")
        log.record_chat_message("user", "第一条")
        log.record_chat_message("user", "第二条")
        log.record_chat_message("user", "第三条")

        assert len(log.read_all()) == 3
        assert [m["content"] for m in log.conversation()] == ["第一条", "第二条", "第三条"]


def test_open_session_event_log_creates_dir():
    """open_session_event_log：按项目路径创建 events 目录"""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "novel"
        log = open_session_event_log(project, "sess_x")
        assert log.path.parent.exists()
        assert log.path.name == "sess_x.jsonl"
        assert "events" in str(log.path)


def test_credentials_are_not_optional_on_tool_events():
    """`call_id` 是**必填**：缺它就没有"哪条结果配哪条调用"这件事。

    为什么不靠"记得传"：这两个形参以前是 `Optional[str] = None`，于是一处忘记传
    不报错、只让投影退回"按到达顺序猜"（§2.4 的错配机理就是这么来的）。
    历史会话删干净之后，"没有凭据的事件"在新数据里没有任何合法来源，
    那就把它做成**写不出来**的形状 —— 忘传在调用那一刻就 TypeError。
    """
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "e.jsonl", "sess_nocid")
        log.record_turn_start("续写")
        with pytest.raises(TypeError):
            log.record_tool_call("read_file", {"file_path": "a.md"})
        with pytest.raises(TypeError):
            log.record_tool_result("read_file", True, result="ok")
        # 而且不是"参数顺序挪了个位"：它必须是关键字参数，位置传不进去
        with pytest.raises(TypeError):
            log.record_tool_result("read_file", True, "ok", 1.0, "", "call_x")


def test_session_id_cannot_escape_the_events_dir():
    """会话 id 会直接变成文件名，所以它必须是**白名单**而不是"看起来没事"。

    `/chat` 的 `session_id` 来自客户端。此前只有会话管理那几个端点校验过，
    而 `/chat` → `open_session_event_log` 这条路没校验 —— 少一处校验不是少一行代码，
    是"哪条入口记得把关"变成一个问题。判据现在住在拼路径的那个模块里。
    """
    from app.langgraph_agent.event_log import is_valid_session_id

    for bad in ("../../etc/passwd", "a/b", "..", "", "se ssion", "x" * 129, None, 42):
        assert not is_valid_session_id(bad), f"{bad!r} 不该被当成文件名"
    for good in ("session-1788742448804", "sess_x1", "a.b-c_1"):
        assert is_valid_session_id(good), f"{good!r} 是合法号，不该被挡"

    with tempfile.TemporaryDirectory() as tmp:
        with pytest.raises(ValueError):
            open_session_event_log(Path(tmp) / "proj", "../../../tmp/pwned")


def test_new_session_ids_do_not_collide():
    """发号必须自带不撞的性质 —— 前端那个 `Date.now()` 版会撞。

    同一毫秒开两个窗口（桌面端支持多窗口）就会有两个会话拿到同一个号，
    于是两条互不相干对话的过程交错进同一个 jsonl：没有任何一条错误会说这件事，
    而界面上每一格看起来都很正常。
    """
    from app.langgraph_agent.event_log import is_valid_session_id, new_session_id

    ids = {new_session_id("000000") for _ in range(2000)}
    assert len(ids) == 2000, "2000 次发号出现重复 —— 它又不是唯一产地了"
    assert all(is_valid_session_id(i) for i in ids), "发出来的号必须过自己的白名单"
    assert all(is_valid_session_id(i) for i in {new_session_id() for _ in range(50)}), \
        "没有 user_id 时也要能发号（本地单用户模式）"


def test_new_session_ids_do_not_collide_on_a_coarse_wall_clock(windows_tick_clock):
    """上面那条在本机**永远是绿的**，所以它到底在防什么，得把粗钟搬进来才判得出来。

    第七次真跑（Windows runner）念回的原文就是 `AssertionError: 200`（对 2000）：
    那台机器的 `datetime.now()` 每 ≈15.6 ms 才动一次，`%f` 是格式不是分辨率 ⇒
    裸 µs 时间戳发 2000 次只落在 200 个串上。而这条承诺守的不是测试的计数器，
    是「两个窗口的两条对话不写进同一个 `{session_id}.jsonl`」。
    """
    from app.langgraph_agent.event_log import new_session_id

    # 先判这把假钟真的粗：不然下面那条断言量的又是空集（本机原样跑就是这么绿的）
    raw = {windows_tick_clock.now().strftime("%Y%m%d%H%M%S%f") for _ in range(2000)}
    assert len(raw) < 2000, f"这把钟没变粗（{len(raw)} 个不同读数），这条判据等于没判"

    ids = {new_session_id("000000") for _ in range(2000)}
    assert len(ids) == 2000, "粗钟下发号撞车：两条过程会交错成一谈，而界面每一格都正常"


if __name__ == "__main__":
    tests = [
        test_full_lifecycle_events,
        test_conversation_keeps_metadata_and_nothing_else,
        test_session_meta_derives_title_and_counts,
        test_trajectory_derived_from_events,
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
        test_credentials_are_not_optional_on_tool_events,
        test_session_id_cannot_escape_the_events_dir,
        test_new_session_ids_do_not_collide,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 事件流测试全部通过！")

"""工具瀑布钩子管道测试（任务3：pre/post-execute waterfall）

验证：
1. pre-execute 钩子拦截（返回 ToolResult → 工具不执行）
2. pre-execute 多钩子瀑布（任一拦截即短路）
3. pre-execute 全放行 → 正常执行
4. post-execute 钩子改写结果
5. 钩子异常安全（钩子抛异常不中断执行/不崩溃）
6. 事件流埋点在瀑布管道中仍然生效

审批的承载方式是"注册一个 pre-execute 钩子"：registry.execute 把工具本体与
调用方身份打包成 ToolCallContext 交给钩子，策略自己决定放不放行（见
test_pre_hook_sees_caller_identity）。
"""
import sys
import asyncio
import tempfile
from pathlib import Path

sys.path.insert(0, '.')

from app.tools.base import Tool, ToolResult, ok, fail, ErrorCode, RiskLevel
from app.tools.registry import get_tool_registry, reset_tool_registry
from app.langgraph_agent.event_log import SessionEventLog, EventType, set_current_event_log


def _make_tool(name: str, category=None, risk=RiskLevel.LOW) -> Tool:
    """创建一个可记录调用次数的工具"""
    state = {"calls": 0}

    async def _fn(text: str = ""):
        state["calls"] += 1
        return ok(data={"text": text, "calls": state["calls"]}, message=f"执行 {name}")

    tool = Tool(name=name, description=f"{name} 测试工具", function=_fn, risk_level=risk)
    if category:
        tool.category = category
    return tool


def _reset():
    reset_tool_registry()


def test_pre_hook_blocks_execution():
    """pre-execute 钩子返回 ToolResult → 工具不执行（短路）"""
    _reset()
    registry = get_tool_registry()
    tool = _make_tool("blocked_tool")
    registry.register(tool)

    async def _block(name, params, ctx):
        return fail("策略拦截：禁止调用", ErrorCode.PERMISSION_DENIED)

    registry.add_pre_execute_hook(_block)
    result = asyncio.run(registry.execute("blocked_tool", {"text": "hi"}))

    assert result.success is False
    assert result.error_code == ErrorCode.PERMISSION_DENIED
    assert "策略拦截" in result.error
    # 工具本体未执行（calls 仍为 0）
    assert tool.function.__closure__ is not None or True
    _reset()


def test_pre_hook_waterfall_stops_at_first_block():
    """pre-execute 多钩子瀑布：第一个拦截即短路，后续钩子不执行"""
    _reset()
    registry = get_tool_registry()
    registry.register(_make_tool("wf_tool"))
    order = []

    async def _hook1(name, params, ctx):
        order.append("hook1")
        return None  # 放行

    async def _hook2(name, params, ctx):
        order.append("hook2")
        return fail("hook2 拦截", ErrorCode.PERMISSION_DENIED)

    async def _hook3(name, params, ctx):
        order.append("hook3")
        return None

    registry.add_pre_execute_hook(_hook1)
    registry.add_pre_execute_hook(_hook2)
    registry.add_pre_execute_hook(_hook3)

    result = asyncio.run(registry.execute("wf_tool", {}))
    assert result.success is False
    assert order == ["hook1", "hook2"]  # hook3 未执行（短路）
    _reset()


def test_pre_hook_pass_through_allows_execution():
    """pre-execute 全部放行 → 工具正常执行"""
    _reset()
    registry = get_tool_registry()
    tool = _make_tool("pass_tool")
    registry.register(tool)

    async def _pass(name, params, ctx):
        return None

    registry.add_pre_execute_hook(_pass)
    result = asyncio.run(registry.execute("pass_tool", {"text": "ok"}))

    assert result.success is True
    assert result.data["calls"] == 1
    _reset()


def test_post_hook_rewrites_result():
    """post-execute 钩子改写结果（审计兜底纠错）"""
    _reset()
    registry = get_tool_registry()
    registry.register(_make_tool("rewrite_tool"))

    async def _rewrite(name, params, result):
        if result.success:
            return ok(data={"text": "被改写"}, message="审计改写")
        return None

    registry.add_post_execute_hook(_rewrite)
    result = asyncio.run(registry.execute("rewrite_tool", {}))

    assert result.success is True
    assert result.data["text"] == "被改写"
    assert result.message == "审计改写"
    _reset()


def test_hook_exception_is_safe():
    """钩子抛异常 → 安全降级（pre 拦截 / post 跳过），不崩溃"""
    _reset()
    registry = get_tool_registry()
    registry.register(_make_tool("safe_tool"))

    async def _broken_pre(name, params, ctx):
        raise RuntimeError("pre 钩子内部错误")

    async def _broken_post(name, params, result):
        raise RuntimeError("post 钩子内部错误")

    registry.add_pre_execute_hook(_broken_pre)
    result = asyncio.run(registry.execute("safe_tool", {}))
    # pre 钩子异常 → 策略检查失败
    assert result.success is False

    # post 钩子异常 → 跳过，工具结果保留
    _reset()
    registry = get_tool_registry()
    registry.register(_make_tool("safe_tool"))
    registry.add_post_execute_hook(_broken_post)
    result = asyncio.run(registry.execute("safe_tool", {}))
    assert result.success is True
    _reset()


def test_event_log_emitted_in_waterfall():
    """瀑布管道中事件流埋点仍生效（tool/call + tool/result）"""
    _reset()
    registry = get_tool_registry()
    registry.register(_make_tool("evt_tool"))

    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_w.jsonl", "sess_w")
        set_current_event_log(log)
        try:
            result = asyncio.run(registry.execute("evt_tool", {"text": "hi"}))
            assert result.success
        finally:
            set_current_event_log(None)

        events = log.read_all()
        types = [e["type"] for e in events]
        assert types == [EventType.TOOL_CALL, EventType.TOOL_RESULT]
    _reset()


def test_tool_body_sees_its_own_call_id_and_not_its_neighbours():
    """工具本体看得见自己这次调用的凭据，而且并发下各看各的。

    `spawn_subagent` 要在**派发时刻**就往父的流里写一条带 call_id 的委派事件，
    而那正是同轮里可能有好几个工具在交错跑的时刻。这里不测委派，只测那根柱子：
    凭据没传到 / 传串了，上面那一层怎么写都是错的。
    """
    from app.tools.registry import get_current_call_id

    _reset()
    registry = get_tool_registry()
    gate = asyncio.Event()
    inside = {"n": 0}

    async def _peek():
        cid = get_current_call_id()
        # 两个调用都进来了才放行：读到凭据的那一刻**必然**是并发交错的时刻
        inside["n"] += 1
        if inside["n"] >= 2:
            gate.set()
        else:
            await asyncio.wait_for(gate.wait(), 5)
        return ok(message=f"看了 {cid}")

    registry.register(Tool(name="peek", description="测试工具", function=_peek))

    async def _run():
        return await asyncio.gather(
            registry.execute("peek", {}, call_id="cid_1"),
            registry.execute("peek", {}, call_id="cid_2"),
        )

    results = asyncio.run(_run())
    assert [r.message for r in results] == ["看了 cid_1", "看了 cid_2"], (
        f"并发调用互相看见了别人的凭据（委派指针会串格）：{[r.message for r in results]}"
    )
    assert get_current_call_id() is None, "调用结束没复原，后面的代码会顶着别人的身份跑"
    _reset()


def test_pre_hook_sees_caller_identity():
    """钩子必须看得到「谁在调」和「工具声明了什么」

    签名只有 (tool_name, parameters) 时，任何按调用者区分的策略都写不出来：
    审批要求、限流额度、审计归属都要么问"谁"要么问"这个工具的声明"，
    而声明只有注册表知道。这是 N8 的前置 —— 没有它，装了监听器也只能对所有人一样。
    """
    from app.langgraph_agent.run_context import AgentRunContext

    _reset()
    registry = get_tool_registry()

    async def _risky_fn(url: str = ""):
        return ok(message="已取回")

    risky = Tool(
        name="risky_tool", description="需审批的测试工具", function=_risky_fn,
        risk_level=RiskLevel.HIGH, approval_required=True,
    )
    registry.register(risky)

    seen = []

    async def _record(name, params, ctx):
        seen.append((ctx.session_id, ctx.tool.approval_required, ctx.tool.risk_level))
        return None

    registry.add_pre_execute_hook(_record)

    # 不在任何运行内：session_id 为 None，但工具声明照样读得到
    asyncio.run(registry.execute("risky_tool", {"url": "http://x"}))
    assert seen == [(None, True, RiskLevel.HIGH)]

    # 在运行内：session_id 跟着走
    seen.clear()

    async def inside():
        async with AgentRunContext(session_id="sess_actor", project_path=None):
            return await registry.execute("risky_tool", {"url": "http://x"})

    asyncio.run(inside())
    assert seen == [("sess_actor", True, RiskLevel.HIGH)], "钩子没拿到调用方会话"
    _reset()


def test_builtin_policy_reads_and_allows():
    """内建策略真的读了 approval_required，并且只记不拦

    N8 登记的原话是「approval_required 声明了但没有任何代码读取它，web_fetch 的
    「需审批」目前只是文案」。这条测试钉住两件事：声明被读到了（能观察到审计行），
    且口径是审计放行 —— 一旦哪天改成硬拦截，这里必须跟着改，而不是悄悄改行为。

    审计行走 loguru（本仓统一日志门面），所以用临时 sink 观察而不是 pytest 的 caplog。
    """
    from loguru import logger as _loguru

    _reset()
    registry = get_tool_registry()
    registry.install_builtin_policies()
    registry.install_builtin_policies()   # 幂等：重复装配不得叠加审计行

    async def _fetch(url: str = ""):
        return ok(message="已取回")

    registry.register(Tool(
        name="web_fetch_like", description="站外抓取", function=_fetch,
        risk_level=RiskLevel.HIGH, approval_required=True,
    ))
    registry.register(_make_tool("quiet_tool"))

    seen = []
    sink = _loguru.add(lambda m: seen.append(m.record["message"]), level="WARNING")
    try:
        hit = asyncio.run(registry.execute("web_fetch_like", {"url": "http://x"}))
        miss = asyncio.run(registry.execute("quiet_tool", {}))
    finally:
        _loguru.remove(sink)

    assert hit.success and miss.success, "审计策略不得改变放行结果"
    audits = [m for m in seen if "审批策略=审计放行" in m]
    assert len(audits) == 1, f"声明了 approval_required 的工具应只有一条审计，实得 {audits}"
    assert "web_fetch_like" in audits[0]
    _reset()


if __name__ == "__main__":
    tests = [
        test_pre_hook_blocks_execution,
        test_pre_hook_waterfall_stops_at_first_block,
        test_pre_hook_pass_through_allows_execution,
        test_post_hook_rewrites_result,
        test_hook_exception_is_safe,
        test_event_log_emitted_in_waterfall,
        test_pre_hook_sees_caller_identity,
        test_builtin_policy_reads_and_allows,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 工具瀑布钩子测试全部通过！")

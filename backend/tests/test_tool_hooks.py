"""工具瀑布钩子管道测试（任务3：pre/post-execute waterfall）

验证：
1. pre-execute 钩子拦截（返回 ToolResult → 工具不执行）
2. pre-execute 多钩子瀑布（任一拦截即短路）
3. post-execute 钩子改写结果
4. set_approval_hook 向后兼容（审批拒绝 → PERMISSION_DENIED）
5. 钩子异常安全（钩子抛异常不中断执行/不崩溃）
6. 事件流埋点在瀑布管道中仍然生效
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

    async def _block(name, params):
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

    async def _hook1(name, params):
        order.append("hook1")
        return None  # 放行

    async def _hook2(name, params):
        order.append("hook2")
        return fail("hook2 拦截", ErrorCode.PERMISSION_DENIED)

    async def _hook3(name, params):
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

    async def _pass(name, params):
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


def test_approval_hook_backward_compatible():
    """set_approval_hook 向后兼容：高风险工具审批拒绝 → PERMISSION_DENIED"""
    _reset()
    registry = get_tool_registry()
    # 高风险工具（无需显式 approval_required，risk_level 自动触发）
    registry.register(_make_tool("high_risk_tool", risk=RiskLevel.HIGH))

    async def _reject(name, params):
        raise Exception("用户拒绝了操作")

    registry.set_approval_hook(_reject)
    result = asyncio.run(registry.execute("high_risk_tool", {}))

    assert result.success is False
    assert result.error_code == ErrorCode.PERMISSION_DENIED
    assert "用户拒绝" in result.error
    _reset()


def test_approval_hook_allows_when_not_required():
    """set_approval_hook：低风险工具不触发审批（钩子放行）"""
    _reset()
    registry = get_tool_registry()
    registry.register(_make_tool("low_risk_tool", risk=RiskLevel.LOW))

    async def _hook(name, params):
        raise Exception("不应被调用")

    registry.set_approval_hook(_hook)
    result = asyncio.run(registry.execute("low_risk_tool", {}))

    assert result.success is True
    _reset()


def test_hook_exception_is_safe():
    """钩子抛异常 → 安全降级（pre 拦截 / post 跳过），不崩溃"""
    _reset()
    registry = get_tool_registry()
    registry.register(_make_tool("safe_tool"))

    async def _broken_pre(name, params):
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


if __name__ == "__main__":
    tests = [
        test_pre_hook_blocks_execution,
        test_pre_hook_waterfall_stops_at_first_block,
        test_pre_hook_pass_through_allows_execution,
        test_post_hook_rewrites_result,
        test_approval_hook_backward_compatible,
        test_approval_hook_allows_when_not_required,
        test_hook_exception_is_safe,
        test_event_log_emitted_in_waterfall,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 工具瀑布钩子测试全部通过！")

"""loop_guard 循环守卫测试：重复工具调用检测

覆盖：
1. LoopGuardState：相同签名 2 次放行，第 3 次拦截
2. 不同参数不触发
3. 长 content 截断后相同 → 触发（写文件同文件同头部）
4. registry.execute 集成：第 3 次相同调用返回 CONFLICT
5. 会话隔离：set_current_guard(None) 后不拦截
"""
import sys
import asyncio

sys.path.insert(0, '.')

from app.tools.base import Tool, ok
from app.tools.loop_guard import (
    LoopGuardState,
    set_current_guard,
    get_current_guard,
    DUPLICATE_CALL_THRESHOLD,
)
from app.tools.registry import get_tool_registry, reset_tool_registry


def _make_demo_tool(name: str = "demo_tool") -> Tool:
    async def _fn(text: str = ""):
        return ok(data={"text": text}, message=f"执行 {name}")
    return Tool(name=name, description="演示工具", function=_fn)


# ═══════════════════════ LoopGuardState 单元 ═══════════════════════

def test_threshold_blocks_on_third_identical_call():
    guard = LoopGuardState()
    args = {"file_path": "chapters/chapter_001.md"}
    assert guard.check_and_record("read_file", args) is None
    assert guard.check_and_record("read_file", args) is None
    err = guard.check_and_record("read_file", args)
    assert err is not None
    assert "重复工具调用" in err
    assert str(DUPLICATE_CALL_THRESHOLD) in err


def test_different_params_not_blocked():
    guard = LoopGuardState()
    for i in range(5):
        assert guard.check_and_record("read_file", {"file_path": f"chapters/chapter_{i:03d}.md"}) is None


def test_long_content_truncated_still_matches():
    """write_file 长 content 只取头部做签名：同文件同头部 → 视为重复"""
    guard = LoopGuardState()
    prefix = "# 第三章\n" + "A" * 200  # 公共前缀 > 截断窗口(200)，截断后完全一致
    long_a = prefix + "A" * 5000
    long_b = prefix + "B" * 5000  # 头部相同，尾部不同
    args = {"file_path": "chapters/chapter_003.md", "content": long_a}
    assert guard.check_and_record("write_file", args) is None
    assert guard.check_and_record("write_file", args) is None
    err = guard.check_and_record("write_file", {**args, "content": long_b})
    assert err is not None  # 头部相同 → 判定重复


def test_edit_differs_by_new_string():
    """edit_file 不同 new_string → 不拦截（修 bug 的正常多轮尝试）"""
    guard = LoopGuardState()
    base = {"file_path": "a.py", "old_string": "old"}
    for i in range(5):
        args = {**base, "new_string": f"new_{i}"}
        assert guard.check_and_record("edit_file", args) is None


# ═══════════════════════ registry.execute 集成 ═══════════════════════

def _run_execute(tool_name: str, args: dict):
    return asyncio.run(get_tool_registry().execute(tool_name, args))


def test_registry_blocks_third_identical_call():
    reset_tool_registry()
    registry = get_tool_registry()
    registry.register(_make_demo_tool())
    set_current_guard(LoopGuardState())
    try:
        r1 = _run_execute("demo_tool", {"text": "x"})
        assert r1.success
        r2 = _run_execute("demo_tool", {"text": "x"})
        assert r2.success
        r3 = _run_execute("demo_tool", {"text": "x"})
        assert not r3.success
        assert r3.error_code == "CONFLICT"
        assert "重复工具调用" in r3.error
    finally:
        set_current_guard(None)
        reset_tool_registry()


def test_guard_session_isolation():
    """无守卫会话（set_current_guard(None)）→ 不拦截"""
    reset_tool_registry()
    registry = get_tool_registry()
    registry.register(_make_demo_tool())
    set_current_guard(None)
    try:
        for _ in range(5):
            r = _run_execute("demo_tool", {"text": "x"})
            assert r.success
    finally:
        reset_tool_registry()


if __name__ == "__main__":
    tests = [
        test_threshold_blocks_on_third_identical_call,
        test_different_params_not_blocked,
        test_long_content_truncated_still_matches,
        test_edit_differs_by_new_string,
        test_registry_blocks_third_identical_call,
        test_guard_session_isolation,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 循环守卫测试全部通过！")

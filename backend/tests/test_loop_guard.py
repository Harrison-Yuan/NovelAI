"""loop_guard 循环守卫测试：重复工具调用检测

覆盖：
1. LoopGuardState：相同签名 2 次放行，第 3 次拦截
2. 不同参数不触发
3. 长 content 只要有一个字节不同就是不同签名（同前缀不同尾 **不算** 重复）；
   一字不差的长 content 才算重复
4. registry.execute 集成：**有副作用的**工具第 3 次相同调用返回 CONFLICT
5. registry.execute 集成：**只读工具永不拦截**（index_status() 这类零参数工具
   签名恒定，按旧判会在同一会话第 3 次起永久不可用）
6. 会话隔离：set_current_guard(None) 后不拦截
"""
import sys
import asyncio

sys.path.insert(0, '.')

from app.tools.base import Tool, ok, ToolCategory, RiskLevel
from app.tools.loop_guard import (
    LoopGuardState,
    repeats_are_harmless,
    set_current_guard,
    DUPLICATE_CALL_THRESHOLD,
)
from app.tools.registry import get_tool_registry, reset_tool_registry


def _make_demo_tool(name: str = "demo_tool", **kwargs) -> Tool:
    async def _fn(text: str = ""):
        return ok(data={"text": text}, message=f"执行 {name}")
    return Tool(name=name, description="演示工具", function=_fn, **kwargs)


# 会写东西的工具：重复调用可能把同一个改动应用两次，必须守
_MUTATING = dict(category=ToolCategory.MUTATE, risk_level=RiskLevel.MEDIUM)
# 只读且零参数：形状与 index_status() 一致
_READONLY_NO_ARGS = dict(category=ToolCategory.INSPECT, risk_level=RiskLevel.LOW)


# ═══════════════════════ LoopGuardState 单元 ═══════════════════════

def test_threshold_blocks_on_third_identical_call():
    guard = LoopGuardState()
    args = {"file_path": "chapters/chapter_001.md", "old_string": "甲", "new_string": "乙"}
    assert guard.check_and_record("edit_file", args) is None
    assert guard.check_and_record("edit_file", args) is None
    err = guard.check_and_record("edit_file", args)
    assert err is not None
    assert "重复工具调用" in err
    assert str(DUPLICATE_CALL_THRESHOLD) in err


def test_different_params_not_blocked():
    guard = LoopGuardState()
    for i in range(5):
        assert guard.check_and_record("edit_file", {"file_path": f"chapters/chapter_{i:03d}.md"}) is None


def test_identical_long_content_is_still_blocked():
    """一字不差的长 content 重复 3 次仍要拦 —— 摘要是为了区分，不是为了放松。"""
    guard = LoopGuardState()
    args = {"file_path": "chapters/chapter_003.md", "content": "# 第三章\n" + "A" * 5200}
    assert guard.check_and_record("write_file", args) is None
    assert guard.check_and_record("write_file", args) is None
    err = guard.check_and_record("write_file", args)
    assert err is not None and "重复工具调用" in err


def test_same_prefix_different_tail_is_not_a_repeat():
    """分段写同一章：每段都是全量覆盖，头部自然一样，差别全在尾部。

    旧实现只取头部 200 字做签名，这三次会塌成一个签名并在第 3 次被判循环。
    """
    guard = LoopGuardState()
    prefix = "# 第三章\n" + "A" * 200  # 公共前缀远超截断窗口
    for tail in ("A" * 5000, "B" * 5000, "C" * 5000):
        args = {"file_path": "chapters/chapter_003.md", "content": prefix + tail}
        assert guard.check_and_record("write_file", args) is None, "同前缀不同尾被误判成重复"


def test_parallel_delegations_sharing_a_template_are_not_repeats():
    """spawn_subagent 的招牌用法：一轮并行发多个同模板的委派。

    工具说明正写着"同一轮里可以并行发出多个（例如同时产出三个角色视角的稿）"。
    这类 task 的形状天然是一段共用的简报（背景/文风/禁改的东西）+ 末尾一句"这次写谁的视角"，
    于是前 200 字完全重合是常态。而它是 RUN+HIGH、不豁免重复检测 —— 签名一旦折叠，
    第三个视角就永远派不出去，且报错说的是"疑似陷入循环"。
    """
    from app.tools.atomic.subagent_tools import spawn_subagent_tool

    assert not repeats_are_harmless(spawn_subagent_tool), "前提：它确实受这道闸管"

    brief = (
        "《长夜无疆》第4章的平行视角稿。背景：季杳在旧矿镇把烧了三天的裴照送到余土医那里，"
        "裴照自报户籍总局第七档案室副室长，两人约定去夜集找瘸子。要求：沿用第1-3章已登记的语言风格，"
        "不引入新角色、不改动已登记的事实、不剧透联盟真相；产出 2200 字左右，"
        "结尾留一个章末钩子；不要用章末总结体，也不要出现前面几章已经用过的那句关于矿道的比喻；"
        "叙述节奏按 refs/rhythm_control.json 的波浪式推进来处理，"
        "具体分寸先 read_file 那份规则文件再落笔；交付时说明改了哪些位置、"
        "动了哪几段，以及你认为最需要作者复核的一处。本次写作视角："
    )
    assert len(brief) > 200, "简报必须长过旧的截断窗口，否则复现不出签名折叠"

    guard = LoopGuardState()
    tasks = [f"{brief}{who}" for who in ("季杳", "裴照", "余土医")]
    assert {t[:200] for t in tasks} == {tasks[0][:200]}, "前提没成立：这三份的前 200 字并不相同"

    for task in tasks:
        assert guard.check_and_record("spawn_subagent", {"task": task}) is None, (
            "同前缀不同尾的三份委派被当成重复调用拦掉了 —— 工具说明推荐的用法直接不可用"
        )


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


def _make_read_tool(name: str = "index_status"):
    """零参数的只读工具 —— 形状与 index_status() 完全一致：签名恒定。"""
    async def _fn():
        return ok(data={"indexed": 3}, message=f"执行 {name}")
    return Tool(name=name, description="演示只读工具", function=_fn, **_READONLY_NO_ARGS)


def test_registry_blocks_third_identical_mutable_call():
    reset_tool_registry()
    registry = get_tool_registry()
    registry.register(_make_demo_tool(**_MUTATING))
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


def test_read_tool_survives_repeated_identical_calls():
    """本文件的主案：零参数只读工具按旧判据从第 3 次起永久不可用。

    index_status() 的说明正写着"跨章分析前先确认覆盖度"，而 extract_chapter_l1
    补完索引之后必须再查一次才算确认得起来 —— 重查是它的正常用法。
    """
    reset_tool_registry()
    registry = get_tool_registry()
    registry.register(_make_read_tool())
    set_current_guard(LoopGuardState())
    try:
        for i in range(20):
            res = _run_execute("index_status", {})
            assert res.success, f"第 {i + 1} 次只读调用被拦了"
    finally:
        set_current_guard(None)
        reset_tool_registry()


def test_read_tool_with_identical_args_is_not_blocked():
    """deslop_chapter(chapter_id)：按报告改完再拿同样参数复验，是唯一的正确闭环。"""
    reset_tool_registry()
    registry = get_tool_registry()
    registry.register(
        _make_demo_tool(
            "deslop_chapter",
            category=ToolCategory.READ,
            risk_level=RiskLevel.LOW,
        )
    )
    set_current_guard(LoopGuardState())
    try:
        for i in range(6):
            res = _run_execute("deslop_chapter", {"text": "chapter_00001"})
            assert res.success, f"第 {i + 1} 次复验被拦了"
    finally:
        set_current_guard(None)
        reset_tool_registry()


def test_repeats_are_harmless_needs_both_signals():
    """判据是 category 与 risk_level **两条同时**说无害，缺一条就留在守卫里。"""
    harmless = _make_demo_tool("a", category=ToolCategory.READ, risk_level=RiskLevel.LOW)
    assert repeats_are_harmless(harmless)

    risky_read = _make_demo_tool(
        "b", category=ToolCategory.READ, risk_level=RiskLevel.HIGH
    )
    assert not repeats_are_harmless(risky_read), "标了高风险的读工具照样要守"

    mutating = _make_demo_tool("c", **_MUTATING)
    assert not repeats_are_harmless(mutating)


def test_the_real_index_status_tool_is_exempted():
    """直接拿生产工具定义验一遍：它的 category/risk 必须真的落在豁免侧。

    只用夹具工具测，挡不住"哪天有人给 index_status 加了个 risk_level"这种改动。
    """
    from app.tools.knowledge.index_status_tool import index_status_tool

    assert index_status_tool.parameters == [], "它必须仍是零参数，否则本用例失去意义"
    assert repeats_are_harmless(index_status_tool)


def test_guard_session_isolation():
    """无守卫会话（set_current_guard(None)）→ 不拦截"""
    reset_tool_registry()
    registry = get_tool_registry()
    registry.register(_make_demo_tool(**_MUTATING))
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
        test_identical_long_content_is_still_blocked,
        test_same_prefix_different_tail_is_not_a_repeat,
        test_parallel_delegations_sharing_a_template_are_not_repeats,
        test_edit_differs_by_new_string,
        test_registry_blocks_third_identical_mutable_call,
        test_read_tool_survives_repeated_identical_calls,
        test_read_tool_with_identical_args_is_not_blocked,
        test_repeats_are_harmless_needs_both_signals,
        test_the_real_index_status_tool_is_exempted,
        test_guard_session_isolation,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 循环守卫测试全部通过！")

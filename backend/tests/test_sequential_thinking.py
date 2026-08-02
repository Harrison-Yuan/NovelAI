"""sequential_thinking 顺序思考工具测试

覆盖：
1. 正常记录 + 会话内步数累计
2. total_thoughts 自动上调（当前序号超预估）
3. 校验失败（thought_number < 1）
4. 修订与分支
5. 会话隔离（contextvars）
"""
import sys
import asyncio

sys.path.insert(0, '.')

from app.tools.atomic.sequential_thinking_tool import _thinking_fn, _thinking_ctx


def test_normal_recording_and_cumulation():
    """正常记录 + 会话内步数累计"""
    async def _run():
        r1 = await _thinking_fn(thought="先定主线", thought_number=1, next_thought_needed=True)
        r2 = await _thinking_fn(thought="再设计冲突", thought_number=2, next_thought_needed=True, total_thoughts=3)
        r3 = await _thinking_fn(thought="冲突收束", thought_number=3, next_thought_needed=False, total_thoughts=3)
        return r1, r2, r3

    r1, r2, r3 = asyncio.run(_run())
    assert r1.success and r1.data["thought_history_length"] == 1
    assert r2.success and r2.data["thought_history_length"] == 2
    assert r3.success and r3.data["thought_history_length"] == 3
    assert r3.data["next_thought_needed"] is False


def test_total_thoughts_auto_adjust():
    """当前序号超过预估 → total_thoughts 自动上调"""
    async def _run():
        return await _thinking_fn(thought="低估了", thought_number=5, total_thoughts=3,
                                  next_thought_needed=True)

    r = asyncio.run(_run())
    assert r.success
    assert r.data["total_thoughts"] == 5


def test_invalid_thought_number():
    async def _run():
        return await _thinking_fn(thought="x", thought_number=0, next_thought_needed=True)

    r = asyncio.run(_run())
    assert not r.success
    assert "thought_number" in r.error


def test_revision_and_branch():
    """修订 + 分支记录"""
    async def _run():
        await _thinking_fn(thought="主线1", thought_number=1, next_thought_needed=True)
        await _thinking_fn(thought="分支探索", thought_number=2, next_thought_needed=True,
                           branch_from_thought=1, branch_id="b1")
        r3 = await _thinking_fn(thought="修订主线1", thought_number=3, next_thought_needed=False,
                                is_revision=True, revises_thought=1)
        return r3

    r = asyncio.run(_run())
    assert r.success
    assert r.data["branches"] == ["b1"]
    assert r.data["thought_history_length"] == 3


def test_task_isolation():
    """会话隔离：asyncio.run 的新事件循环不共享思考状态"""
    async def _one():
        return await _thinking_fn(thought="独立任务", thought_number=1, next_thought_needed=False)

    r1 = asyncio.run(_one())
    r2 = asyncio.run(_one())
    # 每次独立运行都是新 context → 历史从 1 开始
    assert r1.data["thought_history_length"] == 1
    assert r2.data["thought_history_length"] == 1


if __name__ == "__main__":
    tests = [
        test_normal_recording_and_cumulation,
        test_total_thoughts_auto_adjust,
        test_invalid_thought_number,
        test_revision_and_branch,
        test_task_isolation,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 顺序思考测试全部通过！")

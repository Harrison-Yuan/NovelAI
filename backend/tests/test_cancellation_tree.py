"""取消是一棵树：父停则后代全停，子停不牵连父。

一次运行派生子运行之后，"取消"不再是"掐掉一个 task"：
- 父的连接断了、子还在一轮轮生成 —— 钱照烧、作品目录照写，而且界面上再也没有
  任何入口能取消它。
- 反过来，取消某个子运行绝不能把父一起带走：父还要收这份结果。
"""
import asyncio

from app.langgraph_agent.cancellation_manager import CancellationManager


async def _idle_forever():
    await asyncio.sleep(30)


def _mk_tasks(mgr, session_id, n):
    tasks = [asyncio.ensure_future(_idle_forever()) for _ in range(n)]
    for t in tasks:
        mgr.register_task(session_id, t)
    return tasks


def test_parent_cancel_reaches_every_descendant():
    """祖 → 父 → 子：取消祖父，三代全部收到信号并停手"""
    async def run():
        mgr = CancellationManager()
        mgr.create_token("root")
        mgr.create_token("parent", parent_session_id="root")
        mgr.create_token("child", parent_session_id="parent")

        roots = _mk_tasks(mgr, "root", 1)
        parents = _mk_tasks(mgr, "parent", 1)
        childs = _mk_tasks(mgr, "child", 1)

        mgr.cancel("root", reason="用户取消")
        await asyncio.sleep(0)

        assert mgr.is_cancelled("root")
        assert mgr.is_cancelled("parent"), "子运行未收到级联取消"
        assert mgr.is_cancelled("child"), "孙运行未收到级联取消"
        assert all(t.cancelled() or t.done() for t in roots + parents + childs)
        for t in roots + parents + childs:
            t.cancel()
    asyncio.run(run())


def test_child_cancel_does_not_touch_parent():
    """取消子运行不牵连父：父还要拿这份结果继续干活"""
    async def run():
        mgr = CancellationManager()
        mgr.create_token("parent")
        mgr.create_token("child", parent_session_id="parent")
        pt = _mk_tasks(mgr, "parent", 1)
        ct = _mk_tasks(mgr, "child", 1)

        mgr.cancel("child")
        await asyncio.sleep(0)

        assert mgr.is_cancelled("child")
        assert not mgr.is_cancelled("parent"), "取消子运行把父一起带走了"
        assert not pt[0].cancelled()
        for t in pt + ct:
            t.cancel()
    asyncio.run(run())


def test_one_session_may_hold_several_tasks():
    """一个会话挂多个 Task 时，此前登记表按 session_id 单槽，第二个顶掉第一个

    主循环之外还有它派生出去的子运行 / 后台记账任务，被顶掉的那个就失去了
    传输层取消 —— 应用层 Event 置了，task 却没人 cancel，httpx 流继续跑完。
    """
    async def run():
        mgr = CancellationManager()
        mgr.create_token("s1")
        tasks = _mk_tasks(mgr, "s1", 3)

        mgr.cancel("s1")
        await asyncio.sleep(0)

        assert all(t.cancelled() for t in tasks), "只有一个 Task 被取消"
    asyncio.run(run())


def test_cleanup_detaches_edge_so_cancel_no_longer_cascades():
    """子运行结束后摘掉血缘边：父后续取消不应再打到一个已注销的会话上"""
    async def run():
        mgr = CancellationManager()
        mgr.create_token("parent")
        mgr.create_token("child", parent_session_id="parent")
        mgr.cleanup("child")

        assert mgr.descendants("parent") == [], "血缘边没摘掉"
        mgr.cancel("parent")
        await asyncio.sleep(0)
        # 子的令牌已随 cleanup 消失，这里只要求不抛错、父正常取消
        assert mgr.is_cancelled("parent")
    asyncio.run(run())


def test_depth_two_lineage_is_walked_from_metadata():
    """后代走的是 children 索引，不是"取消时向上找父亲" —— 深度不限"""
    async def run():
        mgr = CancellationManager()
        mgr.create_token("s0")
        for i in range(1, 5):
            mgr.create_token(f"s{i}", parent_session_id=f"s{i - 1}")
        assert mgr.descendants("s0") and len(mgr.descendants("s0")) == 4
        mgr.cancel("s0")
        await asyncio.sleep(0)
        for i in range(1, 5):
            assert mgr.is_cancelled(f"s{i}"), f"第 {i} 层后代漏取消"
    asyncio.run(run())


def test_register_task_prunes_finished_tasks():
    """Task 结束后自行摘除，登记表不随会话生命周期无限增长"""
    async def run():
        mgr = CancellationManager()
        mgr.create_token("s1")
        done = asyncio.ensure_future(asyncio.sleep(0))
        mgr.register_task("s1", done)
        await done
        await asyncio.sleep(0)
        assert mgr._running_tasks.get("s1") in (None, set())
    asyncio.run(run())


if __name__ == "__main__":
    for fn in [
        test_parent_cancel_reaches_every_descendant,
        test_child_cancel_does_not_touch_parent,
        test_one_session_may_hold_several_tasks,
        test_cleanup_detaches_edge_so_cancel_no_longer_cascades,
        test_depth_two_lineage_is_walked_from_metadata,
        test_register_task_prunes_finished_tasks,
    ]:
        fn()
        print(f"✅ {fn.__name__}")

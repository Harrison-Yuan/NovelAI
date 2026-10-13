"""AgentRunContext 统一会话上下文测试

验证：
1. 进入绑定全部 contextvar（event_log / loop_guard / token / sse_queue / compactor）
2. 退出恢复到进入前的绑定（无泄漏），异常路径同样恢复
3. get_run_context 单一访问点
4. agent_node 在 RunContext 内复用（不自建）、独立调用时自建两种模式
5. 事件流 / token 记账 / SSE 推送经 contextvar 落到本 run 上下文
6. 嵌套运行：内层退出不得清空外层的绑定
7. 压缩池跟着运行走（不是全进程一份）
8. 作品路径以 RunContext 为准，不跟"界面上开着哪本书"走
9. 对话落库（写侧）同样跟着运行走；运行声明"无作品"时不许落到界面上开着的书
"""
import sys
import asyncio
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, '.')

from app.langgraph_agent.run_context import AgentRunContext, get_run_context
from app.langgraph_agent.event_log import get_current_event_log, set_current_event_log
from app.tools.loop_guard import get_current_guard, set_current_guard
from app.langgraph_agent.sse.service import get_sse_queue
from app.llm.token_tracker import get_current_session, set_current_session, clear_current_session


def _assert_all_bound():
    assert get_run_context() is not None
    assert get_current_event_log() is not None
    assert get_current_guard() is not None
    assert get_sse_queue() is not None
    assert get_current_session() == "sess_ctx"


def _assert_all_released():
    assert get_run_context() is None
    assert get_current_event_log() is None
    assert get_current_guard() is None
    assert get_sse_queue() is None
    assert get_current_session() is None


class _NoNetworkLLM:
    """主角是 RunContext 的生命周期，不是模型输出——所以这里绝不真发请求。

    过去没 stub：它靠开发机 `.env` 里的厂商 key 真的往厂商接口发了一次请求（测试随机器变绿）。
    桌面端只剩网关这一个出口之后，同一条测试改成在构造 Provider 时抛"缺 AINOVEL_GATEWAY_URL"。
    两种形态是同一个病：**测试把开发机的配置当成自己的前提**。
    """

    def __init__(self):
        # 属性声明与真 Provider 一致，agent_node 读它们时不必为这个桩开后门
        self.supports_tools = False
        self.supports_streaming = True

    async def stream_chat_with_tools(self, messages=None, tools=None, **kwargs):
        raise RuntimeError("stub：这条测试不许真发模型请求")
        yield  # pragma: no cover —— 使本函数成为 async generator

    async def chat(self, *args, **kwargs):
        return SimpleNamespace(content="")


def test_enter_binds_all_exit_releases_all():
    """进入绑定全部 contextvar，退出统一清理"""
    async def run_once():
        async with AgentRunContext(session_id="sess_ctx", project_path=Path(tempfile.mkdtemp())):
            _assert_all_bound()
        _assert_all_released()

    asyncio.run(run_once())


def test_exception_path_still_releases():
    """异常路径：async with 保证 __aexit__ 执行，contextvar 全部清理"""
    async def run_with_error():
        try:
            async with AgentRunContext(session_id="sess_ctx"):
                _assert_all_bound()
                raise ValueError("boom")
        except ValueError:
            pass
        _assert_all_released()

    asyncio.run(run_with_error())


def test_get_run_context_single_access_point():
    """get_run_context 单一访问点：组件一致性（同实例）"""
    async def run_once():
        async with AgentRunContext(session_id="sess_ctx") as ctx:
            assert get_run_context() is ctx
            # 组件经由 contextvar 与 ctx 属性一致
            assert get_current_event_log() is ctx.event_log
            assert get_current_guard() is ctx.loop_guard
            assert get_sse_queue() is ctx.sse_queue

    asyncio.run(run_once())


def test_nested_context_isolated():
    """嵌套/并发：不同 RunContext 不串扰（contextvar 任务隔离）"""
    async def run_session(sid: str):
        async with AgentRunContext(session_id=sid):
            assert get_current_session() == sid
            return get_current_event_log().session_id

    async def main():
        return await asyncio.gather(run_session("A"), run_session("B"))

    sa, sb = asyncio.run(main())
    assert sa == "A" and sb == "B"


def test_event_log_recorded_via_context():
    """事件流经 contextvar 自动写入本 run 事件流（agent 内埋点链路）"""
    async def run_once():
        tmp = Path(tempfile.mkdtemp())
        async with AgentRunContext(session_id="sess_evt", project_path=tmp) as ctx:
            # 模拟 agent_node / LLM 层经 contextvar 埋点
            get_current_event_log().record_turn_start("续写")
            get_current_event_log().record_chat_message("assistant", "完成")
        # 退出后事件流文件已落盘
        events = ctx.event_log.read_all()
        types = [e["type"] for e in events]
        assert "turn/start" in types
        assert "assistant/message" in types

    asyncio.run(run_once())


def test_agent_node_uses_runtime_context(monkeypatch):
    """agent_node 在 RunContext 内复用（不自建、不重复清理）"""
    import tempfile
    import importlib
    from app.langgraph_agent.state import create_initial_state
    from app.langgraph_agent.state import NovelContext

    # nodes/__init__ 里 `from .agent_node import agent_node` 把包属性重绑成了函数，
    # 拿不到模块就没法 stub 掉 `get_llm_provider`（走 sys.modules 才能拿到模块本身）
    an = importlib.import_module("app.langgraph_agent.nodes.agent_node")
    monkeypatch.setattr(an, "get_llm_provider", lambda model: _NoNetworkLLM())

    tmp = Path(tempfile.mkdtemp())
    # 模拟 runtime 路径：外部已建 RunContext，agent_node 内复用
    async def run_once():
        async with AgentRunContext(session_id="sess_an", project_path=tmp) as ctx:
            state = create_initial_state(
                user_input="hi", user_id="u", session_id="sess_an",
                context=NovelContext(user_id="u"),
            )
            result = await an.agent_node(state, None)
            assert result is not None
            # agent_node 结束后 contextvar 仍被 RunContext 持有（未提前清理）
            assert get_run_context() is ctx
            assert get_current_event_log() is not None
        # RunContext 退出后才清理
        _assert_all_released()

    asyncio.run(run_once())


def test_nested_run_context_restores_outer_bindings():
    """内层运行退出后，外层的绑定必须还在（同一条协程链上嵌套）

    退出时一律置 None 是实现不了的：内层的退出把外层的 event_log / sse_queue
    一起清空，外层后续轮次读到 None —— 事件既不落事实源也不报错，
    push_content 只 warn 一句就丢掉。恢复外层绑定是"一次运行可以派生子运行"
    的地基，也是这里唯一不可让的约束。
    """
    async def run_once():
        outer = AgentRunContext(session_id="outer", project_path=None)
        async with outer:
            outer_events, outer_queue = (
                get_current_event_log(), get_sse_queue(),
            )
            inner = AgentRunContext(session_id="inner", project_path=None)
            async with inner:
                assert get_current_session() == "inner"
                assert get_sse_queue() is not outer_queue

            assert get_run_context() is outer, "内层退出后没把外层上下文还回来"
            assert get_current_session() == "outer"
            assert get_current_event_log() is outer_events, "外层事件流被内层退出清空"
            assert get_sse_queue() is outer_queue, "外层 SSE 队列被内层退出清空"

    asyncio.run(run_once())


def test_compactor_state_is_per_run_context():
    """压缩池跟着运行走，不再是全进程一份

    L1 滑出缓冲 / L2 压缩池 / 交接计数是"这一次运行"的私有账本。挂在模块级
    意味着并发运行的两个 turn 互相把对方的缓冲清掉 —— 一方的上下文被另一方压缩。
    """
    from app.langgraph_agent.message_compactor import (
        CompactorState,
        get_compactor_state,
        current_compactor_state,
        set_current_compactor_state,
    )

    async def run_once():
        # 先放一份"运行之外"的池当哨兵，退出后必须原样回到它 —— 否则断言在
        # 单跑时会因为"本来就是 None"而变成空断言。
        outside = CompactorState()
        set_current_compactor_state(outside)

        async with AgentRunContext(session_id="c1", project_path=None):
            assert get_compactor_state() is not outside, "运行没开自己的池"
            outer_state = get_compactor_state()
            outer_state.compressed_state = "外层已蒸馏的内容"
            outer_state.eviction_buffer.append(("t1", "r1"))

            async with AgentRunContext(session_id="c2", project_path=None):
                inner_state = get_compactor_state()
                assert inner_state is not outer_state, "内外层共用了一份压缩池"
                inner_state.compressed_state = "内层的内容"

            assert get_compactor_state() is outer_state, "内层退出没归还外层的池"
            assert outer_state.compressed_state == "外层已蒸馏的内容"
            assert outer_state.eviction_buffer == [("t1", "r1")], "外层缓冲被内层清掉"

        assert current_compactor_state() is outside, "退出后没恢复到进入前的绑定"
        set_current_compactor_state(None)

    asyncio.run(run_once())


def test_project_path_follows_the_run_not_the_opened_work(monkeypatch):
    """运行中的作品路径以 RunContext 为准

    全局单例表示的是"界面上开着哪本书"。用户在一次长任务跑的过程中切换到另一本
    书，运行中的 agent 若现读全局，下一步就会往新书里写旧书的章节。
    """
    from app.langgraph_agent.run_context import current_project_path
    from app.services.project import project_context as pc

    where = Path(tempfile.mkdtemp())
    monkeypatch.setattr(pc.project_context, "get_project_path", lambda: where)
    assert current_project_path() == where, "不在运行内时应回落到当前打开的作品"

    mine = Path(tempfile.mkdtemp())
    async def run_once():
        async with AgentRunContext(session_id="p1", project_path=mine):
            assert current_project_path() == mine, "运行内仍读到全局切换后的作品"
            async with AgentRunContext(session_id="p2", project_path=None):
                assert current_project_path() is None, "内层未声明路径却继承了外层"
            assert current_project_path() == mine

    asyncio.run(run_once())


def test_chat_events_land_in_the_running_work(monkeypatch):
    """对话落库（R1 唯一事实源的写入路径）跟着运行走，不跟界面上开着的书走

    这条是上一条的镜像：current_project_path() 管的是"读"，而 save_chat_message
    是"写"。事件流 append-only，写进错的书就再也拿不回来 —— 改等于改写已落盘的事件。
    并行产多角色时，子运行的 user/assistant 消息若落在父作品目录里，两份血缘一起坏。
    """
    from app.services.project.project_context import project_context

    opened = Path(tempfile.mkdtemp())     # 界面上开着的书
    running = Path(tempfile.mkdtemp())    # 本次运行实际在写的书

    # 模拟"界面开着 opened，但这次运行在 running 上"
    monkeypatch.setattr(project_context, "_current_project_path", opened)

    async def run_once():
        async with AgentRunContext(session_id="child-1", project_path=running):
            project_context.save_chat_message("child-1", {"role": "user", "content": "写第三卷"})

    asyncio.run(run_once())

    assert (running / ".novelai" / "agent" / "events" / "child-1.jsonl").exists(), (
        "对话没落在运行的作品里")
    assert not (opened / ".novelai" / "agent" / "events" / "child-1.jsonl").exists(), (
        "对话泄漏到了界面上开着的作品里")


def test_run_without_a_work_does_not_write_into_the_opened_one(monkeypatch):
    """运行显式声明"不属于任何作品"时，不许把对话塞进界面上开着的那本书"""
    from app.services.project.project_context import project_context

    opened = Path(tempfile.mkdtemp())
    monkeypatch.setattr(project_context, "_current_project_path", opened)

    async def run_once():
        async with AgentRunContext(session_id="orphan", project_path=None):
            project_context.save_chat_message("orphan", {"role": "user", "content": "hi"})

    asyncio.run(run_once())

    assert not (opened / ".novelai" / "agent" / "events" / "orphan.jsonl").exists(), (
        "无作品的运行把对话写进了界面上开着的书")


if __name__ == "__main__":
    tests = [
        test_enter_binds_all_exit_releases_all,
        test_exception_path_still_releases,
        test_get_run_context_single_access_point,
        test_nested_context_isolated,
        test_event_log_recorded_via_context,
        test_agent_node_uses_runtime_context,
        test_nested_run_context_restores_outer_bindings,
        test_compactor_state_is_per_run_context,
        test_project_path_follows_the_run_not_the_opened_work,
        test_chat_events_land_in_the_running_work,
        test_run_without_a_work_does_not_write_into_the_opened_one,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 RunContext 测试全部通过！")

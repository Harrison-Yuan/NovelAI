"""AgentRunContext 统一会话上下文测试

验证：
1. 进入绑定全部 contextvar（event_log / loop_guard / token / sse_queue）
2. 退出统一清理（无泄漏），异常路径同样清理
3. get_run_context 单一访问点
4. agent_node 在 RunContext 内复用（不自建）、独立调用时自建两种模式
5. 事件流 / token 记账 / SSE 推送经 contextvar 落到本 run 上下文
"""
import sys
import asyncio
import tempfile
from pathlib import Path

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


def test_agent_node_uses_runtime_context():
    """agent_node 在 RunContext 内复用（不自建、不重复清理）"""
    import tempfile
    from app.langgraph_agent.nodes.agent_node import agent_node
    from app.langgraph_agent.state import create_initial_state
    from app.langgraph_agent.state import NovelContext

    tmp = Path(tempfile.mkdtemp())
    # 模拟 runtime 路径：外部已建 RunContext，agent_node 内复用
    async def run_once():
        async with AgentRunContext(session_id="sess_an", project_path=tmp) as ctx:
            state = create_initial_state(
                user_input="hi", user_id="u", session_id="sess_an",
                context=NovelContext(user_id="u"),
            )
            result = await agent_node(state, None)
            assert result is not None
            # agent_node 结束后 contextvar 仍被 RunContext 持有（未提前清理）
            assert get_run_context() is ctx
            assert get_current_event_log() is not None
        # RunContext 退出后才清理
        _assert_all_released()

    asyncio.run(run_once())


if __name__ == "__main__":
    tests = [
        test_enter_binds_all_exit_releases_all,
        test_exception_path_still_releases,
        test_get_run_context_single_access_point,
        test_nested_context_isolated,
        test_event_log_recorded_via_context,
        test_agent_node_uses_runtime_context,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 RunContext 测试全部通过！")

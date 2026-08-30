"""SessionEventLog 事件流测试

验证 P-任务1 会话事件流（append-only 唯一事实源）：
1. 生命周期事件：turn/start → user/message → llm/request/response → tool/call/result → assistant/message → turn/end
2. append-only 落盘 JSONL（每行一条 JSON，按序读取）
3. 派生视图：conversation / conversation_history / token_stats / tool_calls / session_meta / trajectory
4. contextvars 任务隔离（未注册时返回 None）
5. 客户端层 / 工具层下沉链路（与旧 trajectory_recorder 同模式，已统一到事件流）
"""
import sys
import json
import asyncio
import tempfile
from pathlib import Path
from types import SimpleNamespace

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


def test_conversation_keeps_structured_fields():
    """派生视图：conversation 保留完整结构化字段（metadata/logs/timestamp）"""
    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_f.jsonl", "sess_f")
        log.record_chat_message("user", "续写第3章")
        log.record_chat_message(
            "assistant",
            "第3章已续写",
            metadata={"tokens": 500, "cache_hit_rate": 0.8},
            logs=[{"log_type": "thought", "content": "先读大纲"}],
            timestamp="2026-08-15T10:00:00",
        )

        messages = log.conversation()
        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "续写第3章"
        assert messages[1]["role"] == "assistant"
        assert messages[1]["metadata"]["tokens"] == 500
        assert messages[1]["logs"][0]["log_type"] == "thought"
        assert messages[1]["timestamp"] == "2026-08-15T10:00:00"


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
        test_conversation_keeps_structured_fields,
        test_session_meta_derives_title_and_counts,
        test_trajectory_derived_from_events,
        test_derived_token_stats_and_tool_calls,
        test_contextvar_isolation,
        test_client_layer_recording,
        test_tool_layer_recording,
        test_append_does_not_lose_old_events,
        test_open_session_event_log_creates_dir,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 事件流测试全部通过！")

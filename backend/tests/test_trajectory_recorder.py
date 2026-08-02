"""TrajectoryRecorder 轨迹落盘集成测试

验证 P1-1 轨迹落盘的正确性与实际生效：
1. 完整生命周期：start → record_llm_interaction → record_agent_step → finalize
2. 落盘 JSON 结构完整（LLM 交互含输入消息/响应/工具调用，Agent 步骤含工具执行）
3. 长内容裁剪（_clip 头尾保留）
4. 兼容 dict 与 LLMMessage 两种消息类型
"""
import sys
import json
import asyncio
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, '.')

from app.langgraph_agent.trajectory_recorder import (
    TrajectoryRecorder, _clip, set_current_recorder, get_current_recorder,
)
from app.llm.base import Message as LLMMessage


def _make_response(content: str = "已完成章节续写", with_tool_calls: bool = True):
    """构造一个模拟 LLM 响应（测试文件允许使用 stub）"""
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


def test_full_lifecycle_writes_json():
    """完整生命周期：start → 记录 → finalize，落盘 JSON 结构完整"""
    with tempfile.TemporaryDirectory() as tmp:
        recorder = TrajectoryRecorder(Path(tmp))

        # 1. start
        recorder.start_recording("sess_001", "续写第3章", model="deepseek-v4", provider="deepseek")
        assert recorder._path is not None
        assert recorder._path.exists(), "start 后应立即落盘初始结构"

        # 2. 记录 LLM 交互（dict + LLMMessage 混合消息）
        messages = [
            {"role": "system", "content": "你是创作 Agent"},
            LLMMessage(role="user", content="续写第3章"),
            {"role": "assistant", "content": "让我看看大纲",
             "tool_calls": [{"id": "c1", "type": "function",
                             "function": {"name": "read_file", "arguments": "{}"}}]},
        ]
        tools = [
            {"type": "function", "function": {"name": "read_file", "description": "读文件", "parameters": {}}},
            {"type": "function", "function": {"name": "write_file", "description": "写文件", "parameters": {}}},
        ]
        recorder.record_llm_interaction(messages, _make_response(), tools, round_num=1)

        # 3. 记录 Agent 步骤
        recorder.record_agent_step(
            "executing",
            tool_calls=[{"name": "write_file", "arguments": {"file_path": "chapters/chapter_003.md"}}],
            tool_results=[{"name": "write_file", "success": True, "result": "✅ 已写入 3500 字"}],
        )

        # 4. finalize
        recorder.finalize_recording(success=True, final_result="第3章已续写完成", tool_call_count=3)

        # ── 校验落盘 JSON ──
        data = json.loads(recorder._path.read_text(encoding="utf-8"))
        assert data["session_id"] == "sess_001"
        assert data["model"] == "deepseek-v4"
        assert data["success"] is True
        assert data["final_result"] == "第3章已续写完成"
        assert data["tool_call_count"] == 3
        assert data["start_time"] is not None
        assert data["end_time"] is not None

        # LLM 交互记录
        assert len(data["llm_interactions"]) == 1
        inter = data["llm_interactions"][0]
        assert inter["round"] == 1
        assert len(inter["input_messages"]) == 3
        # dict 消息
        assert inter["input_messages"][0]["role"] == "system"
        # LLMMessage 消息
        assert inter["input_messages"][1]["role"] == "user"
        # tool_calls 消息被保留
        assert inter["input_messages"][2]["tool_calls"][0]["name"] == "read_file"
        # 响应完整（含 reasoning + usage + tool_calls）
        resp = inter["response"]
        assert resp["content"] == "已完成章节续写"
        assert "先读取大纲" in resp["reasoning_content"]
        assert resp["usage"]["prompt_tokens"] == 100
        assert resp["usage"]["cache_hit_tokens"] == 60
        assert [tc["name"] for tc in resp["tool_calls"]] == ["write_file", "task_done"]
        # tools_available
        assert inter["tools_available"] == ["read_file", "write_file"]

        # Agent 步骤记录
        assert len(data["agent_steps"]) == 1
        step = data["agent_steps"][0]
        assert step["step_number"] == 1
        assert step["state"] == "executing"
        assert step["tool_calls"][0]["name"] == "write_file"
        assert step["tool_results"][0]["success"] is True


def test_clip_keeps_head_and_tail():
    """长内容裁剪：保留头尾 + 中间省略标记"""
    text = "A" * 1000
    clipped = _clip(text, limit=200)
    assert len(clipped) <= 200 + 40  # 头尾 + 省略标记开销
    assert "中间省略" in clipped
    assert clipped.startswith("A" * 100)
    assert clipped.endswith("A" * 100)
    # 短内容不裁剪
    assert _clip("短文本") == "短文本"


def test_no_tool_calls_response():
    """纯文本响应（无 tool_calls）时 tool_calls 为 None"""
    with tempfile.TemporaryDirectory() as tmp:
        recorder = TrajectoryRecorder(Path(tmp))
        recorder.start_recording("sess_002", "测试")
        recorder.record_llm_interaction([{"role": "user", "content": "hi"}],
                                        _make_response(with_tool_calls=False), [])
        recorder.finalize_recording(success=True, final_result="ok", tool_call_count=0)

        data = json.loads(recorder._path.read_text(encoding="utf-8"))
        assert data["llm_interactions"][0]["response"]["tool_calls"] is None


def test_registry_execute_writes_trajectory_step():
    """下沉验证：registry.execute 在注册 recorder 后自动记录工具步骤（含耗时）

    对齐 trae-agent：工具执行统一在工具系统层埋点，不依赖 agent 循环。
    """
    from app.tools.base import Tool, ok
    from app.tools.registry import get_tool_registry, reset_tool_registry

    reset_tool_registry()
    registry = get_tool_registry()

    async def _fn(text: str = ""):
        return ok(data={"text": text}, message="执行 traj_demo")

    registry.register(Tool(name="traj_demo", description="轨迹演示工具", function=_fn))

    with tempfile.TemporaryDirectory() as tmp:
        recorder = TrajectoryRecorder(Path(tmp))
        recorder.start_recording("sess_t", "轨迹下沉测试")
        set_current_recorder(recorder)
        try:
            result = asyncio.run(registry.execute("traj_demo", {"text": "hi"}))
            assert result.success
        finally:
            set_current_recorder(None)
            reset_tool_registry()
        recorder.finalize_recording(success=True, final_result="ok", tool_call_count=1)

        data = json.loads(recorder._path.read_text(encoding="utf-8"))
        assert len(data["agent_steps"]) == 1
        step = data["agent_steps"][0]
        assert step["step_number"] == 1
        assert step["state"] == "calling_tool"
        assert step["tool_calls"][0]["name"] == "traj_demo"
        assert step["tool_results"][0]["success"] is True
        assert "duration_ms" in step["tool_results"][0]


def test_current_recorder_task_isolation():
    """contextvars 任务隔离：未注册时 get_current_recorder 返回 None"""
    set_current_recorder(None)
    assert get_current_recorder() is None


def test_client_layer_recording():
    """客户端层下沉链路：注册 recorder 后，LLM 客户端辅助函数自动记录交互

    对齐 trae-agent：LLM 交互记录在客户端层（deepseek._record_llm_interaction），
    不依赖 agent 循环埋点。
    """
    from app.llm.deepseek import _record_llm_interaction

    with tempfile.TemporaryDirectory() as tmp:
        recorder = TrajectoryRecorder(Path(tmp))
        recorder.start_recording("sess_c", "客户端层记录测试")
        set_current_recorder(recorder)
        try:
            _record_llm_interaction(
                [{"role": "user", "content": "hi"}],
                _make_response(with_tool_calls=False),
                [],
            )
        finally:
            set_current_recorder(None)
        recorder.finalize_recording(success=True, final_result="ok", tool_call_count=0)

        data = json.loads(recorder._path.read_text(encoding="utf-8"))
        assert len(data["llm_interactions"]) == 1
        inter = data["llm_interactions"][0]
        assert inter["round"] is None  # 客户端层无轮次上下文
        assert inter["input_messages"][0]["role"] == "user"


if __name__ == "__main__":
    tests = [
        test_full_lifecycle_writes_json,
        test_clip_keeps_head_and_tail,
        test_no_tool_calls_response,
        test_registry_execute_writes_trajectory_step,
        test_current_recorder_task_isolation,
        test_client_layer_recording,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 轨迹落盘测试全部通过！")

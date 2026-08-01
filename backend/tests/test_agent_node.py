"""Agent 核心逻辑单元测试：消息净化 / 工具 Schema / 上下文压缩器

覆盖 trae-agent 实践中最易回归的核心逻辑：
1. _is_substantive：过渡性噪声过滤
2. _build_conversation_history：工具轮中间消息剥离 + 摘要替代
3. _tools_to_openai_schema：注册表即事实源（不再硬编码白名单）
4. _get_tool_schemas：签名缓存随注册表变化自动重建
5. message_compactor：轮次识别与 token 估算
"""
import sys
sys.path.insert(0, '.')

from app.tools.base import Tool, ok
from app.tools.registry import get_tool_registry, reset_tool_registry
from app.langgraph_agent.nodes.agent_node import (
    _is_substantive,
    _build_conversation_history,
    _tools_to_openai_schema,
    _get_tool_schemas,
    _TOOL_SCHEMA_CACHE,
)
from app.langgraph_agent.message_compactor import _find_rounds, estimate_messages_tokens


def _make_demo_tool(name: str, description: str = "演示工具") -> Tool:
    async def _fn(text: str = ""):
        return ok(data={"text": text}, message=f"执行 {name}")
    return Tool(name=name, description=description, function=_fn)


def _reset_schema_cache():
    _TOOL_SCHEMA_CACHE["signature"] = None
    _TOOL_SCHEMA_CACHE["schemas"] = []


# ═══════════════════════ 1. 消息净化 ═══════════════════════

def test_is_substantive_filters_noise():
    # 过渡性噪声 → False
    assert not _is_substantive("好的")
    assert not _is_substantive("让我看看")
    assert not _is_substantive("根据你的要求，我来处理")
    # 实质内容 → True
    assert _is_substantive("已读取第12章，角色A正在调查事件B")
    assert _is_substantive("本章冲突设计：主角与反派正面交锋")


def test_build_history_strips_tool_round():
    this_turn = [
        {"role": "assistant", "content": "让我先看看大纲",
         "tool_calls": [{"id": "c1", "type": "function",
                         "function": {"name": "read_file", "arguments": "{}"}}]},
        {"role": "tool", "content": "读取成功：大纲共5章", "tool_call_id": "c1"},
        {"role": "assistant", "content": "已根据大纲续写第3章，冲突升级为正面交锋。"},
    ]
    tool_calls_log = [{"name": "read_file", "summary": "已读取大纲"}]
    history = _build_conversation_history(
        [], "续写第3章", this_turn, tool_calls_log=tool_calls_log
    )

    # 用户输入保留在首位
    assert history[0] == {"role": "user", "content": "续写第3章"}
    # 工具轮中间消息（tool_calls / tool 结果）不进历史
    assert not any(m.get("role") == "tool" for m in history)
    assert not any("tool_calls" in m for m in history)
    # 实质回答保留
    assert any(m.get("role") == "assistant" and "续写第3章" in m.get("content", "")
               for m in history)
    # 工具执行摘要保留（"本轮做了什么"）
    assert any(m.get("role") == "assistant" and m.get("content", "").startswith("⚙️ 工具 read_file")
               for m in history)


# ═══════════════════════ 2. 工具 Schema ═══════════════════════

def test_tool_schema_registry_is_source_of_truth():
    reset_tool_registry()
    registry = get_tool_registry()
    registry.register(_make_demo_tool("demo_read"))
    registry.register(_make_demo_tool("demo_write"))

    schemas = _tools_to_openai_schema()
    names = {s["function"]["name"] for s in schemas}
    # 注册表即事实源：只暴露已注册工具，无硬编码白名单
    assert names == {"demo_read", "demo_write"}
    for s in schemas:
        assert s["type"] == "function"
        assert "parameters" in s["function"]

    reset_tool_registry()
    _reset_schema_cache()


def test_tool_schema_cache_invalidates_on_change():
    reset_tool_registry()
    _reset_schema_cache()
    registry = get_tool_registry()
    registry.register(_make_demo_tool("cache_demo", "v1 描述"))

    s1 = _get_tool_schemas()
    assert len(s1) == 1
    # 注册表未变化 → 缓存命中（同一实例）
    assert _get_tool_schemas() is s1

    # 新增工具 → 签名失效 → 重建
    registry.register(_make_demo_tool("cache_demo2"))
    s2 = _get_tool_schemas()
    assert {s["function"]["name"] for s in s2} == {"cache_demo", "cache_demo2"}

    # 工具描述变化 → 签名失效 → 重建
    registry._tools["cache_demo"].description = "v2 描述"
    s3 = _get_tool_schemas()
    demo = next(s for s in s3 if s["function"]["name"] == "cache_demo")
    assert demo["function"]["description"] == "v2 描述"

    reset_tool_registry()
    _reset_schema_cache()


# ═══════════════════════ 3. 上下文压缩器 ═══════════════════════

def test_find_rounds_identifies_tool_rounds():
    messages = [
        {"role": "system", "content": "系统提示"},
        {"role": "user", "content": "续写"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]},
        {"role": "tool", "content": "结果1", "tool_call_id": "c1"},
        {"role": "assistant", "content": "回答"},
    ]
    rounds = _find_rounds(messages)
    assert len(rounds) == 1
    start, end = rounds[0]
    assert (start, end) == (2, 4)


def test_estimate_messages_tokens_nonzero():
    msgs = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "我很好，谢谢"},
    ]
    assert estimate_messages_tokens(msgs) > 0


if __name__ == "__main__":
    tests = [
        test_is_substantive_filters_noise,
        test_build_history_strips_tool_round,
        test_tool_schema_registry_is_source_of_truth,
        test_tool_schema_cache_invalidates_on_change,
        test_find_rounds_identifies_tool_rounds,
        test_estimate_messages_tokens_nonzero,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 Agent 核心逻辑测试全部通过！")

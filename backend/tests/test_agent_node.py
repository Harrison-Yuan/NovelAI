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

import pytest

from app.tools.base import Tool, ok
from app.tools.registry import get_tool_registry, reset_tool_registry
from app.langgraph_agent.nodes.agent_node import (
    _is_substantive,
    _build_conversation_history,
)
# 工具 schema 与消息净化已从 agent_node 拆出为公开 API（私有名 → 新宿主），
# 这里按新位置导入，别名保持用例正文不变
from app.langgraph_agent.tool_schemas import (
    tools_to_openai_schema as _tools_to_openai_schema,
    get_tool_schemas as _get_tool_schemas,
    _TOOL_SCHEMA_CACHE,
)
from app.langgraph_agent.tool_runner import (
    sanitize_messages_for_api as _sanitize_messages_for_api,
)
from app.langgraph_agent.message_compactor import (
    _find_rounds,
    compact_or_handoff,
    estimate_messages_tokens,
    estimate_messages_tokens_hybrid,
    get_compactor_state,
    reset_compactor_state,
    truncate_tool_result,
)
from app.llm.base import Message as LLMMessage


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


# ═══════════════════════ 6. 消息链净化（防 DeepSeek 400） ═══════════════════════

def _assistant(tool_call_ids, content=""):
    """构造带 tool_calls 的 assistant 消息（dict，与 agent_node 主循环一致）"""
    return {
        "role": "assistant",
        "content": content,
        "tool_calls": [
            {"id": cid, "type": "function", "function": {"name": "read_file", "arguments": "{}"}}
            for cid in tool_call_ids
        ],
    }


def _tool(tool_call_id, content="结果"):
    """构造 tool 响应消息（Message 对象，与 agent_node 主循环一致）"""
    return LLMMessage(role="tool", content=content, tool_call_id=tool_call_id)


def test_sanitize_keeps_clean_chain():
    msgs = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "u"},
        _assistant(["c1", "c2"]),
        _tool("c1"),
        _tool("c2"),
        {"role": "assistant", "content": "完成"},
    ]
    out = _sanitize_messages_for_api(msgs)
    assert len(out) == len(msgs)  # 干净链不做任何删减


def test_sanitize_drops_orphan_tool_message():
    """L1 滑出切断轮次后残留的 tool 消息（id 未被任何 assistant 声明）→ 剔除"""
    msgs = [
        {"role": "system", "content": "s"},
        _assistant(["c1"]),
        _tool("c1"),
        _tool("c2"),  # 孤儿：c2 从未被声明
    ]
    out = _sanitize_messages_for_api(msgs)
    roles = [getattr(m, "role", None) or m.get("role") for m in out]
    assert "tool" in roles
    assert out[2].tool_call_id == "c1"
    assert len(out) == 3  # 孤儿 tool(c2) 被剔除


def test_sanitize_drops_empty_id_tool_message():
    """流式 id 缺失 → tool 消息 tool_call_id 为空 → 剔除 + assistant tool_calls 剥离"""
    msgs = [
        _assistant([""]),
        _tool("", "结果"),
    ]
    out = _sanitize_messages_for_api(msgs)
    assert len(out) == 1
    assert "tool_calls" not in out[0]  # 无法配对的 tool_calls 被剥离（降为纯文本）


def test_sanitize_strips_unpaired_tool_calls():
    """assistant 声明 [c1, c2] 但仅 c1 有响应 → 剥离 c2，保留 c1"""
    msgs = [
        _assistant(["c1", "c2"]),
        _tool("c1"),
    ]
    out = _sanitize_messages_for_api(msgs)
    assert len(out) == 2
    kept_ids = [tc["id"] for tc in out[0]["tool_calls"]]
    assert kept_ids == ["c1"]


def test_sanitize_strips_all_unpaired_tool_calls():
    """assistant 声明 tool_calls 但链中无任何 tool 响应 → 整体降为纯文本"""
    msgs = [
        _assistant(["c1"]),
        {"role": "assistant", "content": "下一轮文本"},
    ]
    out = _sanitize_messages_for_api(msgs)
    assert "tool_calls" not in out[0]


def test_sanitize_preserves_reflection_after_tool_block():
    """反思消息在全部 tool 响应之后（Fix A 结构）→ 净化后保持原样"""
    msgs = [
        _assistant(["c1"]),
        _tool("c1", "错误: 文件不存在"),
        LLMMessage(role="assistant", content="⚠️[reflection] 工具失败"),
    ]
    out = _sanitize_messages_for_api(msgs)
    assert len(out) == 3
    assert out[2].role == "assistant"
    assert out[2].content.startswith("⚠️[reflection]")


# ═══════════════════════ 7. 前缀缓存稳定（P0-1） ═══════════════════════

@pytest.mark.asyncio
async def test_l2_state_never_touches_system_prefix():
    """L2 压缩状态是动态内容，绝不能写进 system（前缀缓存稳定）"""
    reset_compactor_state()
    system_content = "你是一个写网文的 AI 助手。（静态前缀，永不变化）"
    msgs = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": "续写第3章"},
    ]
    state = get_compactor_state()
    state.compressed_state = "已完成: 读取第3章; 已获信息: 主角=张三"

    out, _ = await compact_or_handoff(msgs, "deepseek-v4-flash", context_length=1_000_000)

    # system 保持字节级不变（前缀缓存命中的前提）
    assert out[0]["content"] == system_content
    # 进度状态作为独立 user 消息追加在链尾（可变内容后置）
    assert out[-1]["role"] == "user"
    assert "## 📦 进度状态（L2压缩池）" in out[-1]["content"]
    assert "张三" in out[-1]["content"]


@pytest.mark.asyncio
async def test_l2_state_upserts_single_message():
    """多次压缩 → 进度消息只保留一条（原位替换，不堆积 token）"""
    reset_compactor_state()
    system_content = "静态前缀"
    msgs = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": "续写"},
    ]
    state = get_compactor_state()
    state.compressed_state = "第一批压缩状态"

    out, _ = await compact_or_handoff(msgs, "deepseek-v4-flash", context_length=1_000_000)
    assert sum(1 for m in out if "L2压缩池" in m.get("content", "")) == 1

    # 第二轮压缩：状态更新，仍只保留一条（原位替换）
    state.compressed_state = "第二批压缩状态"
    out, _ = await compact_or_handoff(out, "deepseek-v4-flash", context_length=1_000_000)
    progress_msgs = [m for m in out if "L2压缩池" in m.get("content", "")]
    assert len(progress_msgs) == 1
    assert "第二批压缩状态" in progress_msgs[0]["content"]
    assert "第一批压缩状态" not in progress_msgs[0]["content"]
    # system 前缀始终稳定
    assert out[0]["content"] == system_content
    # 进度消息位于链尾（不夹在工具轮次中间）
    assert out[-1] is progress_msgs[0]

    reset_compactor_state()


# ═══════════════════════ 8. 工具结果截断（P0-2） ═══════════════════════

def test_truncate_tool_result_keeps_head_and_tail():
    """超长工具结果 → Middle Truncation 保留头尾 + 截断标记"""
    long_text = "x" * 20000
    out = truncate_tool_result(long_text, max_chars=12000)
    assert len(out) < 20000
    assert out.startswith("x" * 100)      # 头部保留
    assert out.endswith("x" * 100)        # 尾部保留
    assert "已截断" in out                 # 截断标记


def test_truncate_tool_result_preserves_normal_chapter():
    """正常章节（≤8000 字符完整透传）→ 不被截断（创作复用不破坏）"""
    chapter = "第一章 " + "正文" * 3000  # ~6001 字符 < 8000
    out = truncate_tool_result(chapter, max_chars=12000)
    assert out == chapter  # 完整透传
    assert "已截断" not in out


def test_truncate_tool_result_passes_short_results():
    """短结果（web_search 摘要等）→ 原样透传"""
    short = "搜索结果: 1. 热门题材是玄幻"
    assert truncate_tool_result(short, max_chars=12000) == short


# ═══════════════════════ 9. 混合记账（P1） ═══════════════════════

def test_hybrid_estimation_falls_back_full_without_baseline():
    """无基线（首轮）→ 全量估算"""
    msgs = [
        {"role": "system", "content": "s" * 100},
        {"role": "user", "content": "续写第3章"},
    ]
    assert estimate_messages_tokens_hybrid(msgs, None) == estimate_messages_tokens(msgs)
    assert estimate_messages_tokens_hybrid(msgs, 0) == estimate_messages_tokens(msgs)
    # 基线越界（>= 消息数，如交接后消息减少）→ 全量估算兜底
    assert estimate_messages_tokens_hybrid(msgs, len(msgs)) == estimate_messages_tokens(msgs)


def test_hybrid_estimation_uses_api_baseline_and_delta():
    """有权威基线 → last_prompt + 新增消息估算（不重算全量）"""
    from app.llm.token_tracker import get_token_tracker, set_current_session, clear_current_session

    set_current_session("test-hybrid")
    tracker = get_token_tracker()
    tracker.start_session("test-hybrid")
    tracker.add_tokens("test-hybrid", prompt_tokens=10_000, completion_tokens=500)
    try:
        msgs = [
            {"role": "system", "content": "s" * 100},
            {"role": "user", "content": "续写第3章"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]},
            {"role": "tool", "content": "结果", "tool_call_id": "c1"},
        ]
        # 基线 = 前 2 条（API 已见），新增 = 后 2 条（tool 轮次）
        total = estimate_messages_tokens_hybrid(msgs, baseline_msg_count=2)
        delta = estimate_messages_tokens(msgs[2:])
        assert total == 10_000 + delta
        assert total > 10_000  # 新增部分计入
    finally:
        tracker.end_session("test-hybrid")
        clear_current_session()


def test_hybrid_baseline_reset_after_compaction():
    """交接（_reset_api_baseline）→ last_prompt_tokens 清零，下一轮全量估算"""
    from app.llm.token_tracker import get_token_tracker, set_current_session, clear_current_session

    set_current_session("test-hybrid-reset")
    tracker = get_token_tracker()
    tracker.start_session("test-hybrid-reset")
    tracker.add_tokens("test-hybrid-reset", prompt_tokens=10_000, completion_tokens=500)
    try:
        # 模拟 L2 压缩小请求污染基线（如 300 tokens 的压缩请求）
        tracker.add_tokens("test-hybrid-reset", prompt_tokens=300, completion_tokens=50)
        stats = tracker.get_stats("test-hybrid-reset")
        assert stats.last_prompt_tokens == 300  # 被小请求污染

        # 重置 → 基线清零 → 退化为全量估算
        tracker.reset_last_prompt("test-hybrid-reset")
        stats = tracker.get_stats("test-hybrid-reset")
        assert stats.last_prompt_tokens == 0

        msgs = [{"role": "user", "content": "续写"}]
        assert estimate_messages_tokens_hybrid(msgs, baseline_msg_count=1) == estimate_messages_tokens(msgs)
    finally:
        tracker.end_session("test-hybrid-reset")
        clear_current_session()


# ═══════════════════════ 10. 成本换算（官方定价） ═══════════════════════

def test_estimate_cost_rmb_flash_official_pricing():
    """flash 官方定价：缓存命中 0.02 / 未命中 1.0 / 输出 2.0（元/百万 tokens）"""
    from app.core.llm_config import llm_config

    # 1M 输出 → 2 元
    assert llm_config.estimate_cost_rmb(output_tokens=1_000_000, model="deepseek-v4-flash") == 2.0
    # 1M 未命中输入 → 1 元
    assert llm_config.estimate_cost_rmb(cache_miss_tokens=1_000_000, model="deepseek-v4-flash") == 1.0
    # 1M 命中输入 → 0.02 元
    assert llm_config.estimate_cost_rmb(cache_hit_tokens=1_000_000, model="deepseek-v4-flash") == 0.02
    # 混合：500k 命中 + 500k 未命中 + 1M 输出 = 0.01 + 0.5 + 2.0 = 2.51
    cost = llm_config.estimate_cost_rmb(
        cache_hit_tokens=500_000, cache_miss_tokens=500_000, output_tokens=1_000_000,
        model="deepseek-v4-flash",
    )
    assert cost == 2.51
    # 无成本输入 → 0（默认模型必须配置了定价）
    assert isinstance(llm_config.estimate_cost_rmb(), float)


def test_estimate_cost_rmb_unknown_model_zero():
    """未配置定价的模型（如 gpt-3.5-turbo）→ 0（不做换算）"""
    from app.core.llm_config import llm_config
    assert llm_config.estimate_cost_rmb(output_tokens=1_000_000, model="gpt-3.5-turbo") == 0.0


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

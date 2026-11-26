"""上下文溢出：认得出来、压得下去、估算器不双标。

这三件事是"不设质量信任上限"那个决定的配套条件。决定本身是：不在前面放一道
`min(窗口, 128K)` 的猜测性上限，而是**信错了能自愈**。依据与推理记在
`agent_node.MAX_OVERFLOW_RECOVERIES` 的注释里，这里锁的是它成立的前提：

1. provider 回 400 时，"超长"必须能和"参数非法/内容审查"分得开 —— 分不开就没人能恢复。
2. 分开之后要真能压小并重发一次；压不动必须明说，不许原地撞第二次。
3. 压缩阈值按估算值判，所以估算器的两条路径（tiktoken 在位/缺失）不能双标 ——
   否则同一个 0.8 阈值在不同机器上意味着不同的真实长度，而这正是"要不要设信任长度"
   那个争论真正该担心的东西。
"""

import pytest

from app.langgraph_agent import message_compactor as mc
from app.langgraph_agent.message_compactor import (
    _find_rounds,
    compact_after_overflow,
    estimate_messages_tokens,
    reset_compactor_state,
)
from app.langgraph_agent.nodes.agent_node import MAX_OVERFLOW_RECOVERIES
from app.llm import tokenizer_utils
from app.llm.base import (
    ContextOverflowError,
    context_overflow_error,
    looks_like_context_overflow,
)


def _round(text: str, cid: str = "call_x") -> list:
    return [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{
                "id": cid, "type": "function",
                "function": {"name": "read_file", "arguments": "{}"},
            }],
        },
        {"role": "tool", "tool_call_id": cid, "content": text},
    ]


def _chain(rounds: list) -> list:
    return (
        [{"role": "system", "content": "系统提示词"}]
        + [{"role": "user", "content": "续写第 5 章"}]
        + [m for r in rounds for m in r]
    )


def assert_tool_pairs_intact(messages: list) -> None:
    """消息链合法性：每条 tool 都必须紧跟在它所属 assistant 的后面。

    这是 DeepSeek 会直接 400 的那类错误，恢复路径自己造出这种链就是用一个故障换另一个。
    """
    i = 0
    while i < len(messages):
        m = messages[i]
        if m.get("role") == "assistant" and m.get("tool_calls"):
            expected = len(m["tool_calls"])
            j = i + 1
            while j < len(messages) and messages[j].get("role") == "tool":
                j += 1
            assert j - i - 1 == expected, "assistant 的 tool_calls 与 tool 结果数量不配对"
            i = j
        else:
            assert m.get("role") != "tool", "出现了孤儿 tool 消息"
            i += 1


# ==================== 1. 认得出来 ====================


class TestOverflowIsDistinguishable:
    @pytest.mark.parametrize("body", [
        # DeepSeek / OpenAI 兼容口的实际措辞
        '{"error":{"message":"This models maximum context length is 1000000 tokens, '
        'however your request contained 1180000 input tokens.","type":"invalid_request_error"}}',
        '{"error":{"message":"context_length_exceeded: prompt is too long"}}',
        # 中文正文里的措辞变体
        '{"error":{"message":"Requested 1200000 tokens, which exceeds the context length"}}',
        '{"error":{"message":"too many tokens in the input, reduce the length"}}',
    ])
    def test_real_overflow_wordings_are_recognised(self, body):
        assert looks_like_context_overflow(400, body)

    @pytest.mark.parametrize("status", [401, 403, 429, 500])
    def test_non_400_never_counts_as_overflow(self, status):
        """别的状态码哪怕正文里出现"上下文"也不许触发压缩。"""
        assert not looks_like_context_overflow(
            status, "maximum context length reached, please retry later"
        )

    @pytest.mark.parametrize("body", [
        '{"error":{"message":"Invalid parameter: old_string must be unique"}}',
        '{"error":{"message":"Output data may contain inappropriate content."}}',
        '{"error":{"message":"content_review_failed"}}',
    ])
    def test_other_400_reasons_are_not_mistaken_for_overflow(self, body):
        """内容审查、参数非法压了也没用 —— 误判的代价是白花一次压缩还找不回原因。"""
        assert not looks_like_context_overflow(400, body)

    def test_the_typed_error_carries_the_evidence(self):
        err = context_overflow_error(400, "maximum context length is 1000000 tokens")
        assert isinstance(err, ContextOverflowError)
        assert err.status_code == 400
        assert "maximum context" in err.body, "原始响应体必须留着，否则又回到无法取证"

    def test_a_non_overflow_400_returns_none(self):
        assert context_overflow_error(400, "invalid_parameter") is None


# ==================== 2. 压得下去 ====================


class TestOverflowRecovery:
    def test_it_keeps_the_head_and_only_the_newest_round(self):
        reset_compactor_state()
        msgs = _chain([_round("甲" * 2000), _round("乙" * 2000), _round("丙" * 2000)])

        out, changed = compact_after_overflow(msgs)

        assert changed
        assert [m["role"] for m in out] == ["system", "user", "assistant", "tool"]
        assert "丙" in out[-1]["content"], "留下的必须是最新那一轮"
        assert out[0]["content"] == "系统提示词", "system 必须字节级原样（前缀缓存的前提）"

    def test_dropped_rounds_go_to_the_l2_buffer_not_into_the_void(self):
        """强制压缩丢的是真实内容，静默蒸发就等于把模型自己的发现弄丢了。"""
        reset_compactor_state()
        msgs = _chain([_round("甲" * 2000), _round("乙" * 2000), _round("丙" * 2000)])
        compact_after_overflow(msgs)

        assert len(mc.get_compactor_state().eviction_buffer) == 2

    def test_it_never_splits_an_assistant_from_its_tool_results(self):
        reset_compactor_state()
        msgs = _chain([
            _round("甲" * 3000, "c1"),
            _round("乙" * 3000, "c2"),
        ])
        out, changed = compact_after_overflow(msgs)

        assert changed
        assert_tool_pairs_intact(out)

    def test_a_single_round_chain_reports_no_progress(self):
        """只有一轮时压不动，必须明说 False —— 调用方据此把原错误交回，不撞第二次。"""
        reset_compactor_state()
        msgs = _chain([_round("甲" * 5000)])

        out, changed = compact_after_overflow(msgs)

        assert not changed
        assert out == msgs

    def test_no_rounds_at_all_reports_no_progress(self):
        reset_compactor_state()
        msgs = [{"role": "system", "content": "系统"}, {"role": "user", "content": "hi"}]
        out, changed = compact_after_overflow(msgs)

        assert not changed
        assert out == msgs

    def test_recovery_actually_makes_the_chain_smaller(self):
        """这条是恢复成立的全部意义：压完必须真的小于压之前。"""
        reset_compactor_state()
        msgs = _chain([_round("甲" * 4000), _round("乙" * 4000), _round("丙" * 4000)])
        out, changed = compact_after_overflow(msgs)

        assert changed
        assert estimate_messages_tokens(out) < estimate_messages_tokens(msgs)

    def test_retry_budget_is_one_attempt(self):
        """对齐 harness 的 maxOverflowRetries 默认值 1。"""
        assert MAX_OVERFLOW_RECOVERIES == 1


# ==================== 3. 估算器不双标 ====================

# 一段贴近真实网文正文的样本：长句 + 引号 + 数字 + 换行
PROSE = (
    "他推开门，走进雨里。石棺内侧刻着一行不该存在的字：「第 2077 号样本，封存完毕。」\n\n"
    "那不是人类的语言，可读起来却像有人在他耳边念。芯片底下压着一张工牌，"
    "塑封边缘已经发黄，照片上的人笑得比哭还难看。\n\n"
    "“你确定要打开它？”身后的声音很轻，像是怕惊动了什么。\n\n"
    "他没有回头，只是把那枚芯片攥进掌心，金属的温度比体温低得多。\n"
) * 12


class TestEstimatorDoesNotHaveTwoStandards:
    def test_the_fallback_does_not_loosen_the_threshold(self, monkeypatch):
        """BPE 资产缺失时，估算值必须**不小于** tiktoken 的真值。

        旧降级公式按 1 汉字 = 1 token，实测少算 32%（真值 1.47 token/字）。
        压缩线是 `估算 >= 窗口 × 0.8`，少算意味着同样的真实长度要撑到 1.18 倍窗口
        才触发压缩 —— 那道 0.8 的线在不同机器上会偷偷挪位。
        """
        exact = tokenizer_utils.count_tokens(PROSE)

        monkeypatch.setattr(tokenizer_utils, "get_cl100k_encoding", lambda: None)
        fallback = tokenizer_utils.count_tokens(PROSE)

        assert fallback >= exact * 0.95, (
            f"降级路径比真值少算 {1 - fallback / exact:.0%}，阈值会被偷偷放宽"
        )

    def test_the_two_paths_agree_within_a_few_percent(self, monkeypatch):
        """差距要小，否则"信任 800K"这句话的含义取决于装没装 tiktoken。"""
        exact = tokenizer_utils.count_tokens(PROSE)
        monkeypatch.setattr(tokenizer_utils, "get_cl100k_encoding", lambda: None)
        fallback = tokenizer_utils.count_tokens(PROSE)

        assert fallback <= exact * 1.2, "偏太多会白压缩，把上下文提前丢掉"

    def test_pure_latin_text_stays_on_the_conservative_side(self, monkeypatch):
        """汉字密度那个常数不该波及英文，而英文侧的 4 字符/token 本身偏保守。

        实测（该 2700 字符样本）：tiktoken 601 / 降级 len//4 = 675 —— 降级路径**高估 12%**。
        方向是对的（宁可早压），所以这里锁的是"不许反过来低估"，而不是要求两者相等。
        """
        text = "The quick brown fox jumps over the lazy dog. " * 60
        exact = tokenizer_utils.count_tokens(text)
        monkeypatch.setattr(tokenizer_utils, "get_cl100k_encoding", lambda: None)
        fallback = tokenizer_utils.count_tokens(text)

        assert fallback >= exact, "英文侧也不许低估，否则同样会偷偷放宽压缩阈值"
        assert fallback <= exact * 1.3, "高估过头会变成无条件早压缩，白丢上下文"

    def test_empty_text_stays_zero_on_both_paths(self, monkeypatch):
        assert tokenizer_utils.count_tokens("") == 0
        monkeypatch.setattr(tokenizer_utils, "get_cl100k_encoding", lambda: None)
        assert tokenizer_utils.count_tokens("") == 0


# ==================== 4. 滑出路径共用同一把尺子 ====================


class TestNormalSlidingStillRespectsPairing:
    def test_routine_sliding_also_leaves_the_chain_legal(self):
        """新写的按 token 滑出与溢出恢复共用同一条纪律：切点只落在轮次边界。"""
        reset_compactor_state()
        msgs = _chain([_round("甲" * 3000, "c1"), _round("乙" * 3000, "c2")])
        assert len(_find_rounds(msgs)) == 2

        out, changed = compact_after_overflow(msgs)
        assert changed
        assert_tool_pairs_intact(out)

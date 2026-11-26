"""轮次 / 成本 / 压缩阈值 —— 对齐 harness 之后这几根闸该长成什么样。

三条判据各管一件事，混在一起就是原来那副样子（20 轮帽 + 按原始 token 的 500K 熔断
+ 50% 就开始滑出 + "85% 且 ≥15 轮"这种实际从不落下的交接条件）：

  轴A 上下文压力 = 单次请求占窗口比例 → 只驱动压缩与交接，永不停机
  轴B 累计花费   = 换算成人民币       → 只驱动收尾指令
  轴C 步数       = 纯安全网           → 只兜真出故障的循环

其中成本轴是这次最实质的纠正：旧口径 `prompt_tokens + completion_tokens` 把**缓存
命中**按未命中的 50 倍计价，于是最先被封杀的恰恰是最便宜的那种活动。
"""

import asyncio

import pytest

from app.core.llm_config import llm_config
from app.langgraph_agent import message_compactor as mc
from app.langgraph_agent.message_compactor import (
    _find_rounds,
    _tail_start,
    compact_or_handoff,
    estimate_messages_tokens,
    L1_RETAIN_TOKEN_RATIO,
    L1_TOKEN_RATIO,
)
from app.langgraph_agent.nodes.agent_node import (
    COST_BUDGET_RMB,
    COST_WARN_RATIO,
    MAX_TOOL_ROUNDS,
)
from app.llm.token_tracker import SessionTokenStats

MODEL = "deepseek-v4-flash"
# 该模型的三档官方单价（元/百万 tokens）
PRICE_HIT, PRICE_MISS, PRICE_OUT = 0.02, 1.0, 2.0


def _round(text: str) -> list:
    """一轮完整的工具交互：assistant 发 tool_calls + 对应的 tool 结果。"""
    return [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{
                "id": "call_x",
                "type": "function",
                "function": {"name": "read_file", "arguments": "{}"},
            }],
        },
        {"role": "tool", "tool_call_id": "call_x", "content": text},
    ]


def _chain(rounds: list) -> list:
    return [{"role": "system", "content": "系统"}, {"role": "user", "content": "续写"}] + [
        m for r in rounds for m in r
    ]


class TestCostIsMeasuredInMoney:
    def test_the_three_price_tiers_are_applied_separately(self):
        stats = SessionTokenStats()
        stats.add(
            prompt_tokens=1_000_000,
            completion_tokens=0,
            cache_hit=1_000_000,
            cache_miss=0,
        )
        assert stats.cost_rmb(MODEL) == round(1_000_000 * PRICE_HIT / 1_000_000, 4) == 0.02

    def test_a_cached_heavy_session_stays_far_below_the_cap(self):
        """本文件的主案。

        一次 20 轮的重活，每轮 150K 上下文、其中 80% 命中缓存 —— 旧口径下累计
        prompt+completion ≈ 3,060,000 token，会在 500,000 那道帽上**第 4 轮**就被掐掉，
        而此时真实花费不到一毛钱。按钱判之后它连一半都没用到。
        """
        stats = SessionTokenStats()
        for _ in range(20):
            stats.add(
                prompt_tokens=150_000,
                completion_tokens=3_000,
                cache_hit=120_000,
                cache_miss=30_000,
                reasoning_tokens=1_000,
            )
        raw_total = stats.total_tokens

        assert raw_total > 500_000, "用例前提：旧口径的帽一定会被这种正常任务撞穿"
        assert stats.cost_rmb(MODEL) < COST_BUDGET_RMB * COST_WARN_RATIO, (
            "同样的活儿按钱判连软提醒都不该触发"
        )

    def test_a_runaway_uncached_loop_is_still_caught(self):
        """反过来也得成立：反复重打未命中前缀的失控循环，钱要真的涨上去。

        与上一个用例合起来才是这条改动的全部含义 —— 同样 20 轮、同样烧掉几百万
        token，命中缓存的那条路不该被拦，未命中的那条路必须被拦。旧口径分不开它们。
        """
        stats = SessionTokenStats()
        for _ in range(16):
            stats.add(prompt_tokens=200_000, completion_tokens=2_000, cache_miss=200_000)
        assert stats.cost_rmb(MODEL) >= COST_BUDGET_RMB

    def test_unpriced_model_costs_nothing_and_the_cap_still_exists_by_rounds(self):
        """没有定价信息的模型换算出 0：成本闸形同不存在，此时只剩轮次安全网。

        这不是漏洞被掩盖，是**已知边界**：不能拿一个估不准的价格去熔断用户的任务。
        用的是表里真存在但没配价的 `gpt-3.5-turbo`——"没价"和"这个名字不存在"是两件事，
        后者见下一条。
        """
        stats = SessionTokenStats()
        stats.add(prompt_tokens=9_000_000, completion_tokens=1_000, cache_miss=9_000_000)
        assert stats.cost_rmb("gpt-3.5-turbo") == 0.0
        assert MAX_TOOL_ROUNDS > 0, "轮次安全网是唯一的兜底，不能一起摘掉"

    def test_an_unknown_model_name_does_not_switch_the_cost_gate_off(self):
        """表里没有的名字过去换算出 0 —— 一个拼错的别名会把成本闸**静默关掉**。

        钱的事不许"估不准就当免费"：这里连"在给谁记账"都不知道。
        """
        stats = SessionTokenStats()
        stats.add(prompt_tokens=9_000_000, completion_tokens=1_000, cache_miss=9_000_000)
        with pytest.raises(ValueError, match="不支持的模型"):
            stats.cost_rmb("no-such-model")


class TestRoundCapIsOnlyASafetyNet:
    def test_cap_is_far_above_any_normal_creative_task(self):
        """20 轮不叫安全网，叫常态出口：读三章旧文再动笔的正常流程就装不下。"""
        assert MAX_TOOL_ROUNDS >= 60

    def test_cost_budget_is_advisory_sized(self):
        assert COST_WARN_RATIO < 1.0
        assert COST_BUDGET_RMB > 0


class TestRetainBudgetIsTokensNotRounds:
    def test_everything_that_fits_is_kept_whole(self):
        rounds = [_round("甲" * 20), _round("乙" * 20), _round("丙" * 20)]
        msgs = _chain(rounds)
        found = _find_rounds(msgs)
        assert len(found) == 3
        # 预算给到能装下全部 → 起点就是第一轮，什么都不滑
        assert _tail_start(msgs, found, estimate_messages_tokens(msgs)) == found[0][0]

    def test_only_the_newest_round_survives_a_tight_budget(self):
        rounds = [_round("甲" * 400), _round("乙" * 400), _round("丙" * 400)]
        msgs = _chain(rounds)
        found = _find_rounds(msgs)
        last_tokens = estimate_messages_tokens(msgs[found[-1][0]:])
        assert _tail_start(msgs, found, last_tokens) == found[-1][0]

    def test_an_oversized_single_round_is_still_kept(self):
        """装不下也不能滑空：一轮内部劈开就会造出孤儿 tool 消息（DeepSeek 直接 400）。"""
        rounds = [_round("甲" * 4000), _round("乙" * 10)]
        msgs = _chain(rounds)
        found = _find_rounds(msgs)
        assert _tail_start(msgs, found, 1) == found[-1][0]

    def test_same_round_count_can_land_on_different_cuts(self):
        """这条才是改造真正买到的东西：同样"三轮"，预算占用可以差几十倍。

        旧的"保留最近 4 轮"对这两种情况给出同一个答案，而它们需要的答案相反。
        """
        budget = 600
        short = [_round("甲" * 30) for _ in range(6)]
        long = [_round("乙" * 900) for _ in range(2)]

        msgs_short = _chain(short)
        msgs_long = _chain(long)
        cut_short = _tail_start(msgs_short, _find_rounds(msgs_short), budget)
        cut_long = _tail_start(msgs_long, _find_rounds(msgs_long), budget)

        assert cut_short == _find_rounds(msgs_short)[0][0], "六个短轮全留得下"
        assert cut_long == _find_rounds(msgs_long)[-1][0], "两个长轮只能留最新的"

    def test_cut_always_lands_on_a_round_boundary(self):
        rounds = [_round("甲" * 200) for _ in range(5)]
        msgs = _chain(rounds)
        found = _find_rounds(msgs)
        cut = _tail_start(msgs, found, 500)
        assert cut in [start for start, _ in found], "切点不许落在 assistant 与它的 tool 结果之间"


class TestPressureThresholds:
    def test_sliding_waits_for_eighty_percent_not_fifty(self):
        """0.5 等于把一百万窗口当五十万用，还没接近上限就开始丢逐字细节。"""
        assert L1_TOKEN_RATIO == 0.8

    def test_retain_budget_is_strictly_below_the_trigger(self):
        """harness 在 load 期就校验 retainRatio < thresholdRatio，这里同一条纪律。"""
        assert 0 < L1_RETAIN_TOKEN_RATIO < L1_TOKEN_RATIO

    def test_no_sliding_below_the_trigger(self):
        """压力 60% 时整条消息链必须原样透传 —— 一个字都不许动。"""
        mc.reset_compactor_state()
        rounds = [_round("甲" * 500) for _ in range(3)]
        msgs = _chain(rounds)
        total = estimate_messages_tokens(msgs)
        # 让 total 落在窗口的 60%：介于旧的 50% 与新阈值之间
        window = int(total / 0.6)

        out, handoff = asyncio.run(
            compact_or_handoff(msgs, MODEL, context_length=window)
        )
        assert not handoff
        assert len(out) == len(msgs), "60% 压力下旧实现会滑出，新实现不该动"
        assert mc.get_compactor_state().eviction_buffer == []

    def test_handoff_fires_on_pressure_alone(self):
        """旧的"且轮数 ≥ 15"在 20 轮帽下几乎不可能成立 —— 那道闸其实从不落下。"""
        mc.reset_compactor_state()
        captured = {}

        async def fake_handoff(messages, compressed_state, user_input):
            captured["rounds"] = len(_find_rounds(messages))
            return "已完成: 读了三章; 下一步: 写第四章"

        original = mc._generate_handoff
        mc._generate_handoff = fake_handoff
        try:
            rounds = [_round("甲" * 500) for _ in range(2)]
            msgs = _chain(rounds)
            total = estimate_messages_tokens(msgs)
            window = int(total / 0.9)  # 压力 90% > 85%，而轮数只有 2

            out, handoff = asyncio.run(
                compact_or_handoff(msgs, MODEL, context_length=window)
            )
            assert handoff, "只凭压力就该交接"
            assert captured["rounds"] == 2
            assert any("Agent交接协议" in str(m.get("content", "")) for m in out)
        finally:
            mc._generate_handoff = original

    def test_llm_config_prices_match_the_budget_comment(self):
        """常量注释里写着"命中 0.02 / 未命中 1.0 / 输出 2.0"，价格一改注释就成谎话。"""
        pricing = llm_config.get_pricing(MODEL)
        assert pricing["cache_hit_input"] == PRICE_HIT
        assert pricing["input"] == PRICE_MISS
        assert pricing["output"] == PRICE_OUT

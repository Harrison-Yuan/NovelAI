"""
上下文预算监控器 - 两层 Compact 架构 + 熔断机制

借鉴 ClaudeCode 的 compact 系统设计（claurst/spec/06_services_context_state.md），
实现适配 NovelAI 小说创作场景的上下文压缩策略。

ClaudeCode 原始架构：
  Layer 1 - MicroCompact：轻量清除工具结果内容（零 API 调用）
  Layer 2 - AutoCompact：全量 LLM 摘要（token 超 90% 触发）
  熔断机制：连续压缩失败 N 次 → force prune

NovelAI 适配：
  Layer 1 - MicroCompact：清空旧的 lore_scratchpad（保留 draft/outline/polisher）
  Layer 2 - AutoCompact：LLM 摘要压缩 subagent_results 历史
  熔断机制：compact_failures >= 3 → 强制清空 lore/architect scratchpad
"""

from typing import Tuple
from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.smart_context_loader import estimate_tokens
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 配置常量 ====================

# 两个阈值（参考 ClaudeCode autoCompact 的 90%，我们更保守：micro 在 60%，auto 在 80%）
MICRO_COMPACT_THRESHOLD = 0.60   # 60% → 触发 MicroCompact（清旧 scratchpad）
AUTO_COMPACT_THRESHOLD  = 0.80   # 80% → 触发 AutoCompact（LLM 摘要 results）

# Agent 整体 context window（Supervisor system_prompt + scratchpads + results + L0-L3 context）
# DeepSeek V3 = 64K，Claude 3.5 = 200K；取 32K 作为 Supervisor 上下文预留空间的保守估算
MAX_SUPERVISOR_TOKEN_BUDGET = 32_000

# 熔断阈值（与 ClaudeCode 的 3 次一致）
CIRCUIT_BREAKER_MAX_FAILURES = 3

# MicroCompact 保留字段（核心创作内容，不清空）
PROTECTED_SCRATCHPADS = {"draft_scratchpad", "outline_scratchpad", "polisher_scratchpad"}

# 摘要后保留的最近 results 条数
RESULTS_KEEP_RECENT = 3


# ==================== Token 估算 ====================

def _estimate_supervisor_tokens(state: AgentState) -> int:
    """估算 Supervisor 当前会用到的 token 数

    覆盖范围：
     - L0/L1/L2/L3 分层上下文（用固定估算，实际加载前无法精确）
     - 各类 scratchpad 内容
     - subagent_results 历史
     - supervisor_history 决策历史

    注意：这是预算感知估算，不要求精确，只需在 60%~80% 阈值处正确判断。
    """
    core = state.get("core", {})

    # 固定开销估算（L0 规则 ~1800t，L1 领域知识 ~600t，其他 prompt 框架 ~500t）
    fixed_overhead = 2900

    # Scratchpad 动态内容
    scratchpad_keys = [
        "lore_scratchpad", "draft_scratchpad", "outline_scratchpad",
        "polisher_scratchpad", "architect_scratchpad",
    ]
    scratchpad_tokens = sum(
        estimate_tokens(core.get(k, "")) for k in scratchpad_keys
    )

    # subagent_results 历史（摘要格式）
    results = core.get("subagent_results", [])
    results_text = " ".join(
        str(r.get("summary", "")) for r in results
    )
    results_tokens = estimate_tokens(results_text)

    # supervisor_history（决策历史）
    history = core.get("supervisor_history", [])
    history_text = " ".join(
        f"{h.get('worker','')} {h.get('reasoning','')}" for h in history
    )
    history_tokens = estimate_tokens(history_text)

    total = fixed_overhead + scratchpad_tokens + results_tokens + history_tokens
    logger.debug(
        f"📊 Token 估算: fixed={fixed_overhead}, scratchpads={scratchpad_tokens}, "
        f"results={results_tokens}, history={history_tokens}, total={total}"
    )
    return total


# ==================== Layer 1: MicroCompact ====================

def _micro_compact(state: AgentState) -> AgentState:
    """MicroCompact：轻量清空旧 scratchpad，零 API 调用

    策略（参考 ClaudeCode microCompact 的 TIME_BASED_MC_CLEARED_MESSAGE）：
    - 清空 lore_scratchpad（查询缓存，可随时重查）
    - 清空 architect_scratchpad（大纲已写入 outline_scratchpad）
    - 保留 draft/outline/polisher（核心创作内容，不可丢）
    - 截断 subagent_results，只保留最近 RESULTS_KEEP_RECENT 条
    """
    core = state.get("core", {})

    freed_tokens = 0

    # 清空 lore + architect scratchpad
    for key in ["lore_scratchpad", "architect_scratchpad"]:
        old_val = core.get(key, "")
        if old_val:
            freed_tokens += estimate_tokens(old_val)

    # 截断 subagent_results
    results = core.get("subagent_results", [])
    old_results_tokens = estimate_tokens(str(results))
    if len(results) > RESULTS_KEEP_RECENT:
        results = results[-RESULTS_KEEP_RECENT:]
        freed_tokens += old_results_tokens - estimate_tokens(str(results))

    logger.info(
        f"🗜️ MicroCompact 执行：清空 lore/architect scratchpad，"
        f"results 截断到最近 {RESULTS_KEEP_RECENT} 条，释放约 {freed_tokens} tokens"
    )

    return update_core(
        state,
        lore_scratchpad="[已清空，可重新查询]",
        architect_scratchpad="",
        subagent_results=results,
    )


# ==================== Layer 2: AutoCompact ====================

async def _auto_compact(state: AgentState) -> AgentState:
    """AutoCompact：LLM 压缩 subagent_results 历史

    使用现有 context_compressor.py 的增量压缩能力，将 results 历史
    压缩为结构化摘要，写入 supervisor_history 末尾的 meta 摘要中。

    参考 ClaudeCode compact.ts 的 NO_TOOLS_PREAMBLE：
    压缩过程中不能调用任何工具（纯文本输入输出）。
    """
    from app.langgraph_agent.context_compressor import get_context_compressor
    from app.langgraph_agent.state import update_core

    core = state.get("core", {})

    results = core.get("subagent_results", [])
    if not results:
        return state

    # 构建要压缩的文本
    results_text = []
    for r in results:
        worker = r.get("worker", "Unknown")
        success = "✅" if r.get("success") else "❌"
        summary = str(r.get("summary", r.get("result", "")))[:300]
        results_text.append(f"[{worker}] {success} {summary}")

    messages_to_compress = [
        {"role": "assistant", "content": "\n".join(results_text)}
    ]

    existing_summary = core.get("results_compact_summary", "")

    try:
        compressor = get_context_compressor()
        new_summary = await compressor.compress_messages(
            messages_to_compress,
            existing_summary
        )

        freed = estimate_tokens("\n".join(results_text)) - estimate_tokens(new_summary)
        logger.info(
            f"🗜️ AutoCompact 执行：摘要 {len(results)} 条 results，"
            f"约释放 {freed} tokens"
        )

        # 保留最近 RESULTS_KEEP_RECENT 条，其余用摘要替代
        recent_results = results[-RESULTS_KEEP_RECENT:] if len(results) > RESULTS_KEEP_RECENT else results

        return update_core(
            state,
            results_compact_summary=new_summary,
            subagent_results=recent_results,
        )

    except Exception as e:
        logger.error(f"❌ AutoCompact LLM 压缩失败: {e}")
        raise


# ==================== Layer 0: Force Prune（熔断兜底）====================

def _force_prune(state: AgentState) -> AgentState:
    """熔断兜底：强制清空所有非关键内容

    触发条件：compact_failures >= CIRCUIT_BREAKER_MAX_FAILURES
    保留：draft_scratchpad、outline_scratchpad（最关键的创作成果）
    """
    core = state.get("core", {})

    draft = core.get("draft_scratchpad", "")
    outline = core.get("outline_scratchpad", "")
    polisher = core.get("polisher_scratchpad", "")

    logger.warning(
        f"🔥 熔断触发（compact_failures={core.get('compact_failures', 0)}）："
        f"强制清空所有非关键 scratchpad"
    )

    return update_core(
        state,
        lore_scratchpad="[熔断清空]",
        architect_scratchpad="",
        results_compact_summary="",
        subagent_results=[],
        supervisor_history=core.get("supervisor_history", [])[-3:],  # 只保留最近 3 条决策
        # 保留核心创作内容
        draft_scratchpad=draft,
        outline_scratchpad=outline,
        polisher_scratchpad=polisher,
        # 重置熔断计数
        compact_failures=0,
    )


# ==================== 主入口 ====================

class ContextBudgetMonitor:
    """上下文预算监控器

    在 supervisor_node 主逻辑之前调用，自动触发两层 compact 机制。

    使用方式：
        monitor = get_context_budget_monitor()
        state, compacted = await monitor.check_and_compact(state)
    """

    async def check_and_compact(
        self,
        state: AgentState
    ) -> Tuple[AgentState, bool]:
        """检查 token 预算，按需触发压缩

        Returns:
            (新 state, 是否执行了压缩)
        """
        core = state.get("core", {})
        compact_failures = core.get("compact_failures", 0)

        # 1. 估算当前 token 用量
        used_tokens = _estimate_supervisor_tokens(state)
        usage_ratio = used_tokens / MAX_SUPERVISOR_TOKEN_BUDGET
        logger.debug(
            f"📊 Context budget: {used_tokens}/{MAX_SUPERVISOR_TOKEN_BUDGET} tokens"
            f" ({usage_ratio:.1%})"
        )

        # 2. 如果在预算内，直接返回
        if usage_ratio < MICRO_COMPACT_THRESHOLD:
            return state, False

        # 3. 熔断检查
        if compact_failures >= CIRCUIT_BREAKER_MAX_FAILURES:
            logger.warning(
                f"🔥 Circuit Breaker 触发：连续 {compact_failures} 次压缩失败"
            )
            return _force_prune(state), True

        # 4. Layer 1: MicroCompact（60%~80% 区间）
        if usage_ratio < AUTO_COMPACT_THRESHOLD:
            logger.info(
                f"🗜️ MicroCompact 触发：usage={usage_ratio:.1%} "
                f"> threshold={MICRO_COMPACT_THRESHOLD:.0%}"
            )
            new_state = _micro_compact(state)

            # 验证压缩是否有效
            new_tokens = _estimate_supervisor_tokens(new_state)
            new_ratio = new_tokens / MAX_SUPERVISOR_TOKEN_BUDGET
            logger.info(f"   压缩后: {new_tokens} tokens ({new_ratio:.1%})")

            return new_state, True

        # 5. Layer 2: AutoCompact（>80%）
        logger.info(
            f"🗜️ AutoCompact 触发：usage={usage_ratio:.1%} "
            f"> threshold={AUTO_COMPACT_THRESHOLD:.0%}"
        )

        # 先做 MicroCompact
        new_state = _micro_compact(state)

        # 再做 AutoCompact（LLM 摘要）
        try:
            new_state = await _auto_compact(new_state)
            # 成功：重置熔断计数
            new_state = update_core(new_state, compact_failures=0)

            new_tokens = _estimate_supervisor_tokens(new_state)
            logger.info(
                f"   AutoCompact 完成: {used_tokens} → {new_tokens} tokens"
                f" ({new_tokens/MAX_SUPERVISOR_TOKEN_BUDGET:.1%})"
            )
            return new_state, True

        except Exception as e:
            # 压缩失败：递增熔断计数
            new_failures = compact_failures + 1
            logger.error(
                f"❌ AutoCompact 失败 (failures={new_failures}/{CIRCUIT_BREAKER_MAX_FAILURES}): {e}"
            )
            # 至少 MicroCompact 已生效，记录失败次数后返回
            new_state = update_core(new_state, compact_failures=new_failures)
            return new_state, True  # MicroCompact 已执行算 True


# 全局单例
_monitor: ContextBudgetMonitor | None = None


def get_context_budget_monitor() -> ContextBudgetMonitor:
    """获取全局监控器单例"""
    global _monitor
    if _monitor is None:
        _monitor = ContextBudgetMonitor()
    return _monitor

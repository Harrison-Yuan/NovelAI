"""
上下文裁剪池 — L1工作台 + L2压缩池 + 交接机制

三阶流水线（2026 最佳实践）：

L1 工作台（原始数据窗口）
  保留 system + user + 最近一段完整工具交互（额度 = 窗口的 L1_RETAIN_TOKEN_RATIO）。
  超出窗口的轮次被"滑出" → 进入 L2 压缩队列。

L2 压缩池（轻量 LLM 蒸馏）
  收集从 L1 滑出的工具结果和对话，用 Flash 模型异步蒸馏为 kv 状态。
  结果（compressed_state）随时注入回 L1 的 System Prompt。
  成本：每次压缩 ~200-500 input tokens → 50-100 output tokens。

交接机制（断点存档/重启）
  当 token 用量 > HANDOFF_TOKEN_RATIO 时（**只看压力，不看轮数**）:
    1. 调用 LLM 生成 handoff 协议（任务进度 + 已获取信息 + 下一步）
    2. 清空 messages，注入 handoff 作为 user context
    3. 重置轮次计数，Agent 以"新实例"继续执行
"""

import asyncio
import contextvars
import re
import time
import uuid
from pathlib import Path
from typing import List, Optional, Tuple
from app.core.logging_config import get_logger
from app.core.llm_config import llm_config

logger = get_logger(__name__)

# ═══════════════════════════════════════════════════════════
# 配置常量
# ═══════════════════════════════════════════════════════════

L1_TOKEN_RATIO = 0.8         # 🔥 消息量达上下文窗口 80% 才开始滑出（对齐 harness thresholdRatio）
L1_RETAIN_TOKEN_RATIO = 0.16 # 🔥 逐字保留的最近上下文预算 = 窗口的 16%（对齐 harness retainRatio）
L2_EVICT_BUFFER_MIN = 2      # 累积 N 个被驱逐轮次后触发 L2 压缩
HANDOFF_TOKEN_RATIO = 0.85   # 触发交接的 token 比例
COMPRESSED_STATE_MAX_CHARS = 800  # L2 压缩状态注入上限


# ═══════════════════════════════════════════════════════════
# 消息角色访问（兼容 dict 和 LLMMessage）
# ═══════════════════════════════════════════════════════════

def _role(msg) -> Optional[str]:
    if isinstance(msg, dict):
        return msg.get("role")
    return getattr(msg, "role", None)


def _content_str(msg) -> str:
    if isinstance(msg, dict):
        c = msg.get("content", "")
        return c if isinstance(c, str) else str(c)
    return str(getattr(msg, "content", ""))


def _tool_calls(msg):
    if isinstance(msg, dict):
        return msg.get("tool_calls")
    return getattr(msg, "tool_calls", None)


def _make_msg(role: str, content: str, tool_call_id: str = None) -> dict:
    """创建兼容 dict 的消息"""
    msg = {"role": role, "content": content}
    if tool_call_id:
        msg["tool_call_id"] = tool_call_id
    return msg


# ═══════════════════════════════════════════════════════════
# Token 估算
# ═══════════════════════════════════════════════════════════

def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    # 🔥 tiktoken 下载无超时（网络受限会无限挂起）→ 统一走超时保护入口，
    # 网络不可用时自动降级为字符估算（不影响压缩/交接判断的正确性）。
    from app.llm.tokenizer_utils import count_tokens
    return count_tokens(text)


def _msg_tokens(msg) -> int:
    t = estimate_tokens(_content_str(msg))
    tcs = _tool_calls(msg)
    if tcs:
        for tc in tcs:
            f = tc.get("function", {}) if isinstance(tc, dict) else getattr(tc, "function", None)
            if f:
                name = f.get("name", "") if isinstance(f, dict) else getattr(f, "name", "")
                args = f.get("arguments", "") if isinstance(f, dict) else getattr(f, "arguments", "")
                t += estimate_tokens(name) + estimate_tokens(args)
    return t


def estimate_messages_tokens(messages: list) -> int:
    return sum(_msg_tokens(m) for m in messages) + len(messages) * 4


def estimate_messages_tokens_hybrid(messages: list, baseline_msg_count: Optional[int] = None) -> int:
    """混合记账：API 权威基线 + 新增部分估算（对齐 Codex history.rs get_total_token_usage）

    核心思想：模型实际看到的上下文 = 最后一次 API 响应的 prompt_tokens（服务端权威值，
    已包含全部历史），无需每轮对全量消息跑 tiktoken 重算。只需估算「自上次 API 响应
    之后新增的消息」。

    Args:
        messages: 当前消息链
        baseline_msg_count: 上次 API 响应时的消息条数（None/越界 → 全量估算兜底）

    Returns:
        当前上下文估算 token 数
    """
    # 无基线（首轮）→ 全量估算
    if not baseline_msg_count or baseline_msg_count <= 0 or baseline_msg_count >= len(messages):
        return estimate_messages_tokens(messages)

    # 权威基线：最后一次 API 响应的 prompt_tokens
    try:
        from app.llm.token_tracker import get_token_tracker, get_current_session
        sid = get_current_session()
        last_prompt = get_token_tracker().get_stats(sid).last_prompt_tokens if sid else 0
    except Exception:
        last_prompt = 0

    # 基线不可用（尚未有任何 API 响应 / 被压缩重置）→ 全量估算
    if last_prompt <= 0:
        return estimate_messages_tokens(messages)

    # 新增部分 = 基线之后的消息（上一轮 LLM 响应后追加的 assistant 声明/tool 结果等）
    delta = estimate_messages_tokens(messages[baseline_msg_count:])
    return last_prompt + delta


def _reset_api_baseline():
    """重置混合记账权威基线（交接/L2 压缩后调用）

    交接与 L2 压缩都会发起额外的 LLM 请求（handoff / 摘要生成），
    这些"小请求"的 prompt_tokens 会覆盖 last_prompt_tokens 权威值——
    若不清零，下一轮混合记账会错误地用压缩请求的 prompt_tokens 当基线。
    """
    try:
        from app.llm.token_tracker import get_token_tracker, get_current_session
        sid = get_current_session()
        if sid:
            get_token_tracker().reset_last_prompt(sid)
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════
# 轮次识别
# ═══════════════════════════════════════════════════════════

def _find_rounds(messages: list) -> List[Tuple[int, int]]:
    """找到所有工具交互轮次: [(start_idx, end_idx), ...]"""
    rounds = []
    i = 0
    while i < len(messages):
        m = messages[i]
        if _role(m) == "assistant" and _tool_calls(m):
            start = i
            i += 1
            while i < len(messages) and _role(messages[i]) == "tool":
                i += 1
            rounds.append((start, i))
        else:
            i += 1
    return rounds


def _tail_start(messages: list, rounds: List[Tuple[int, int]], retain_tokens: int) -> int:
    """最近上下文的保留起点：能整体装进 retain_tokens 的**最早**那一轮的起始下标。

    为什么按 token 而不按轮数：一轮可以是 20 字的确认，也可以是 4000 字的整章正文，
    两者相差两百倍。"保留最近 4 轮"名义上是个预算，实际是个和真实占用无关的数字 ——
    碰上连着几轮长正文就爆窗，碰上短问答又白留一堆空位。

    切点只落在轮次边界上（绝不会劈开 assistant 的 tool_calls 与它对应的 tool 结果），
    这是 DeepSeek/OpenAI 消息链合法性的硬要求。所以可切的位置只有 len(rounds) 个。

    Returns:
        rounds[k][0]，k ∈ [0, len(rounds)-1]；**至少保留最新一轮**，即便它单独就已超出
        预算 —— 一轮内部没法再安全劈开，硬切只会造出孤儿 tool 消息。
    """
    keep = len(rounds) - 1
    while keep > 0:
        candidate = rounds[keep - 1][0]
        if estimate_messages_tokens(messages[candidate:]) <= retain_tokens:
            keep -= 1          # 装得下就再多留一轮
        else:
            break
    return rounds[keep][0]


def _round_text(messages: list, start: int, end: int, max_chars: int = 800) -> str:
    """提取一轮交互的文本摘要（用于 L2 压缩）"""
    parts = []
    total = 0
    for i in range(start, end):
        m = messages[i]
        role = _role(m)
        content = _content_str(m)
        if content:
            truncated = content[:300]  # 每条最多取 300 字符
            parts.append(f"[{role}] {truncated}")
            total += len(truncated)
            if total > max_chars:
                parts.append("...(已截断)")
                break
    return "\n".join(parts)


# ═══════════════════════════════════════════════════════════
# L2 压缩池 — 轻量 LLM 蒸馏
# ═══════════════════════════════════════════════════════════

_L2_SUMMARY_PROMPT = """你是上下文压缩器。将以下 Agent 工具调用历史提炼为简洁的 "进度状态"。

输出格式（纯文本，不超过 150 字）：
已完成: <一句话描述做了什么>
已获信息: <关键发现/具体数据，用分号分隔；务必保留搜索结果中的章节号、文件名、角色名等具体锚点>
当前状态: <当前进度或阻塞点>

重要：
- "已获信息" 必须包含具体的锚点信息（如章节号、文件名、搜索关键词等），
  不能只说"已读取章节"而要说"已读取第12章，角色A在调查事件B",
  后续 Agent 需要靠这些信息继续工作。
- 推断语气（如"可能是""看起来"） → 标明 [推断]"""


async def _l2_compress(evicted_rounds: List[Tuple[str, str]]) -> str:
    """L2 压缩：用轻量 LLM 将驱逐轮次蒸馏为进度状态

    Args:
        evicted_rounds: [(round_summary_text, tool_result_summary), ...]

    Returns:
        压缩后的进度状态文本
    """
    try:
        from app.llm.factory import get_llm_provider
        from app.llm.base import Message as LLMMessage

        # 🔥 拼接被驱逐的内容：同时包含对话摘要和工具结果的具体数据
        # 修复：之前 tool_content 完全被丢弃（用 _ 忽略），
        # 导致 L2 压缩只能看到流程描述，丢失了具体的数据锚点。
        evicted_parts = []
        for i, (summary, tool_content) in enumerate(evicted_rounds):
            part = f"轮次{i+1}:\n{summary}"
            if tool_content:
                # 工具结果截断到 300 字，保留核心数据
                truncated_tool = tool_content[:300]
                part += f"\n[工具结果]: {truncated_tool}"
            evicted_parts.append(part)

        evicted_text = "\n---\n".join(evicted_parts)

        # 内务模型：优先最便宜的内置档；作者只配了自定义端点时退回他选的主模型
        llm = get_llm_provider(llm_config.get_utility_model())
        msgs = [
            LLMMessage(role="system", content=_L2_SUMMARY_PROMPT),
            LLMMessage(role="user", content=evicted_text[:2500]),  # 给工具结果留更多空间
        ]

        response = await llm.chat(msgs, max_tokens=200)
        from app.llm.response_cleaner import clean as clean_response
        result = clean_response(response.content) if hasattr(response, 'content') else ""
        if not result:
            result = str(response).strip()
        logger.info(f"🧠 L2 压缩完成: {len(evicted_text)} → {len(result)} 字符")
        return result[:COMPRESSED_STATE_MAX_CHARS]

    except Exception as e:
        logger.warning(f"L2 压缩失败（降级为文本截断）: {e}")
        # 降级：直接拼接驱逐文本的头部（含工具结果数据锚点）
        fallback_parts = []
        for s, tc in evicted_rounds[:3]:
            anchor = s[:60]
            if tc:
                anchor += f" | 数据: {tc[:60]}"
            fallback_parts.append(anchor)
        fallback = "; ".join(fallback_parts)
        return fallback[:COMPRESSED_STATE_MAX_CHARS]


# ═══════════════════════════════════════════════════════════
# 交接机制 — 断点存档/重启
# ═══════════════════════════════════════════════════════════

_HANDOFF_PROMPT = """你是 Agent 交接协议生成器。当前 Agent 即将达到上下文上限，需要将进度移交给新实例。

请生成交接协议：
## 任务目标
<用户最初想完成什么>

## 已完成进度
<已执行了哪些操作，得到了什么结果>

## 关键发现
<重要信息，新实例必须知道>

## 下一步
<接下来应该做什么>

限制 300 字以内。"""


async def _generate_handoff(
    messages: list,
    compressed_state: str,
    user_input: str,
) -> str:
    """生成交接协议"""
    try:
        from app.llm.factory import get_llm_provider
        from app.llm.base import Message as LLMMessage

        # 提取最近 3 轮交互作为上下文
        rounds = _find_rounds(messages)
        recent_text = ""
        if rounds:
            last = rounds[-1]
            recent_text = "\n".join(
                f"[{_role(messages[i])}] {_content_str(messages[i])[:200]}"
                for i in range(max(0, last[0] - 2), last[1])
            )[:1500]

        context = f"用户任务: {user_input[:200]}\n\nL2压缩状态: {compressed_state}\n\n最近交互:\n{recent_text}"

        llm = get_llm_provider(llm_config.get_utility_model())
        msgs = [
            LLMMessage(role="system", content=_HANDOFF_PROMPT),
            LLMMessage(role="user", content=context),
        ]

        response = await llm.chat(msgs, max_tokens=400)
        from app.llm.response_cleaner import clean as clean_response
        handoff = clean_response(response.content) if hasattr(response, 'content') else ""
        if not handoff:
            handoff = str(response).strip()
        logger.info(f"📋 交接协议已生成: {len(handoff)} 字符")
        return handoff

    except Exception as e:
        logger.warning(f"交接协议生成失败（降级）: {e}")
        return f"[交接失败] 用户任务: {user_input[:100]}\nL2状态: {compressed_state[:200]}"


# ═══════════════════════════════════════════════════════════
# 运行时状态（contextvar，一个 turn 一份）
# ═══════════════════════════════════════════════════════════

class CompactorState:
    """压缩器运行时状态"""
    def __init__(self):
        self.compressed_state: str = ""        # L2 压缩池累积状态
        self.eviction_buffer: List[Tuple[str, str]] = []  # 待 L2 压缩的驱逐轮次
        self.total_rounds: int = 0             # 累计轮次
        self.handoff_count: int = 0            # 已执行交接次数
        self.l2_pending: Optional[asyncio.Task] = None  # 后台 L2 压缩任务


# 状态挂在 contextvar 上，而不是模块级全局变量。压缩池是"某一次运行的私有账本"：
# 它记录 L2 已蒸馏到什么程度、哪些轮次还压在驱逐缓冲里、后台压缩任务句柄。
# 放在模块级就意味着全进程共享一份 —— 并发运行的两个 turn 会互相把对方的缓冲清掉，
# 交接次数与 handoff 判定也会读到对方的轮数。
_current_compactor_state: "contextvars.ContextVar[Optional[CompactorState]]" = (
    contextvars.ContextVar("compactor_state", default=None)
)


def set_current_compactor_state(state: Optional[CompactorState]) -> None:
    """绑定/解绑（传 None）当前运行的压缩器状态 —— 由 AgentRunContext 调用"""
    _current_compactor_state.set(state)


def current_compactor_state() -> Optional[CompactorState]:
    """当前绑定的状态，未绑定时返回 None。

    与 get_compactor_state() 的区别就是不惰性创建 —— AgentRunContext 进入时要
    如实记录"外面有没有一份"，才能原样恢复。
    """
    return _current_compactor_state.get()


def reset_compactor_state() -> CompactorState:
    """开一份全新的压缩器状态并绑定到当前运行（每个 turn 开始时调用）"""
    state = CompactorState()
    _current_compactor_state.set(state)
    return state


def get_compactor_state() -> CompactorState:
    state = _current_compactor_state.get()
    if state is None:
        # 不在 Agent 运行上下文中（独立调用 / 测试）：就地开一份，行为可继续
        state = reset_compactor_state()
    return state


# ═══════════════════════════════════════════════════════════
# 主入口 — compact_or_handoff
# ═══════════════════════════════════════════════════════════

async def compact_or_handoff(
    messages: list,
    model: str,
    user_input: str = "",
    context_length: Optional[int] = None,
    baseline_msg_count: Optional[int] = None,
) -> Tuple[list, bool]:
    """上下文预算管理的统一入口

    每轮 LLM 调用前执行一次，按顺序检查:
    1. 是否需要交接（压力 > 85% 窗口；**只看压力，不看轮数**）
    2. 是否需要 L1 滑出 + L2 压缩（压力 > 80% 窗口，逐字保留额度按 token 算）
    3. 工具结果截断

    Args:
        messages: 当前消息列表
        model: 模型名称
        user_input: 用户原始输入（交接时需要）
        context_length: 手动指定上下文窗口
        baseline_msg_count: 混合记账基线（上次 API 响应时的消息条数；
            传 None 则退化为全量估算）

    Returns:
        (压缩后的 messages, 是否执行了交接)
    """
    state = get_compactor_state()

    if not messages:
        state.total_rounds = 0
        return messages, False

    # 获取上下文窗口 — DeepSeek V4 全系 1M token。
    # 🔥 移除旧版 128K 硬上限：V4 官方配置已达 1M，放宽后充分利用长上下文，
    # 减少不必要的 L2 压缩与交接（交接会清空消息链，打断工具循环连续性）。
    if context_length is None:
        try:
            from app.core.llm_config import llm_config
            context_length = llm_config.get_context_length(model)
        except Exception:
            context_length = 128_000  # fallback（仅配置异常时）

    rounds = _find_rounds(messages)
    state.total_rounds = len(rounds)
    # 🔥 混合记账：权威基线 + 新增估算（每轮 API 调用后由调用方传入基线消息数）
    current_tokens = estimate_messages_tokens_hybrid(messages, baseline_msg_count)
    token_ratio = current_tokens / context_length

    # 🔥 上下文估算结果回写 tracker（供前端展示 "上下文占用"）
    try:
        from app.llm.token_tracker import get_token_tracker, get_current_session
        sid = get_current_session()
        if sid:
            get_token_tracker().set_context_estimated(sid, current_tokens)
    except Exception:
        pass

    # ═══════════════════════════════════════════════
    # 检查交接条件
    # ═══════════════════════════════════════════════
    # 判据只有压力一项。以前还要求"轮数 ≥ 15"，而它挂在 MAX_TOOL_ROUNDS=20 的帽下 ——
    # 意味着交接实际从来没有触发过：能到 85% 压力的对话几乎不可能已经跑了 15 轮
    # （一两个超大工具结果就够了）。留着那条只会让这道闸看着存在、其实从不落下。
    if token_ratio >= HANDOFF_TOKEN_RATIO:
        logger.warning(
            f"📋 触发交接: token_ratio={token_ratio:.1%}, rounds={state.total_rounds}"
        )
        handoff = await _generate_handoff(messages, state.compressed_state, user_input)

        # 收集 system + 第一个 user
        new_messages = []
        for m in messages:
            if _role(m) == "system":
                new_messages.append(m)

        # 注入交接协议作为新的 user 消息
        for m in messages:
            if _role(m) == "user" and len([x for x in new_messages if _role(x) == "user"]) == 0:
                handoff_msg = _make_msg(
                    "user",
                    f"[Agent交接协议 #{state.handoff_count + 1}]\n\n{handoff}\n\n---\n之前的上下文已存档。请基于以上协议继续执行任务。"
                )
                new_messages.append(handoff_msg)
                break

        # 保留 L2 压缩状态
        state.compressed_state = ""
        state.eviction_buffer = []
        state.handoff_count += 1

        new_tokens = estimate_messages_tokens(new_messages)
        logger.info(f"📋 交接完成: {current_tokens} → {new_tokens} tokens")
        # 🔥 交接调用了 LLM（生成 handoff 协议），会污染 last_prompt_tokens 基线
        # （小请求的 prompt_tokens 覆盖权威值）→ 重置基线，下一轮退化为全量估算。
        _reset_api_baseline()
        return new_messages, True

    # ═══════════════════════════════════════════════
    # L1 滑出 + L2 压缩（仅超限触发）
    # ═══════════════════════════════════════════════
    # 🔥 只在消息量达到窗口 80% 之后才动消息链：短对话完全透传，一次压缩都不做。
    # 阈值从 50% 抬到 80% 的理由很直接 —— 0.5 等于把一百万的窗口当五十万用，还远没
    # 接近上限就开始逐字丢细节，而那些细节正是"记得前文怎么写的"的全部依据。
    if token_ratio >= L1_TOKEN_RATIO and rounds:
        retain_tokens = int(context_length * L1_RETAIN_TOKEN_RATIO)
        cut = _tail_start(messages, rounds, retain_tokens)
        victims = [(s, e) for (s, e) in rounds if s < cut]

        if victims:
            remove_idx = set()
            for start, end in victims:
                # 收集被驱逐的内容 → L2 缓冲
                summary = _round_text(messages, start, end)
                tool_content = ""
                for j in range(start, end):
                    if _role(messages[j]) == "tool":
                        tool_content = _content_str(messages[j])[:500]
                        break
                state.eviction_buffer.append((summary, tool_content))

                for j in range(start, end):
                    remove_idx.add(j)

            messages = [m for idx, m in enumerate(messages) if idx not in remove_idx]
            logger.info(
                f"🪟 L1 滑出: 驱逐 {len(victims)} 轮, 保留起点 idx={cut}"
                f"（逐字预算 {retain_tokens} tokens）, L2 缓冲: {len(state.eviction_buffer)} 条"
            )

    # ═══════════════════════════════════════════════
    # L2 压缩触发
    # ═══════════════════════════════════════════════
    if len(state.eviction_buffer) >= L2_EVICT_BUFFER_MIN:
        buffer_snapshot = list(state.eviction_buffer)
        state.eviction_buffer = []

        try:
            new_compressed = await _l2_compress(buffer_snapshot)
            if state.compressed_state:
                # 合并新旧状态
                state.compressed_state = f"{state.compressed_state}; {new_compressed}"[:COMPRESSED_STATE_MAX_CHARS]
            else:
                state.compressed_state = new_compressed
        except Exception as e:
            logger.warning(f"L2 压缩异常: {e}")
            state.eviction_buffer = buffer_snapshot  # 恢复缓冲

        # 🔥 L2 压缩调用了 Flash LLM（小请求），污染权威基线 → 重置，
        # 下一轮混合记账退化为全量估算（防用压缩请求的 prompt_tokens 记账）。
        _reset_api_baseline()

    # ═══════════════════════════════════════════════
    # 注入 L2 压缩状态（对齐 Codex「静态前缀 + 可变内容后置」）
    # ═══════════════════════════════════════════════
    # 🔥 关键设计：L2 状态是动态内容，绝不能写进 system 消息——
    # 否则每次压缩后 system 前缀变化，DeepSeek 前缀缓存（prompt_cache_hit）
    # 全部 miss，每次请求全量计价。改为链尾 upsert 单条 user 消息，
    # 保持 system 字节级稳定（前缀缓存命中，命中输入按折扣计费）。
    if state.compressed_state:
        # 🔥 拉取追踪文件上下文（零 LLM 调用，纯文件读取）
        tracking_ctx = ""
        try:
            from app.langgraph_agent.tracking_state import get_tracker
            from app.langgraph_agent.run_context import current_project_path
            pp = current_project_path()
            if pp:
                tracker = get_tracker(pp)
                tracking_ctx = tracker.build_context_summary()
                if tracking_ctx and tracking_ctx != "（无追踪数据）":
                    tracking_ctx = f"\n## 📍 项目追踪（文件系统恢复）\n{tracking_ctx[:600]}\n"
        except Exception:
            pass

        l2_block = f"## 📦 进度状态（L2压缩池）\n{state.compressed_state}\n{tracking_ctx}"

        # upsert：已有进度消息 → 原位替换；否则链尾追加（仅保留一条，防多轮堆积）
        marker = "## 📦 进度状态（L2压缩池）"
        replaced = False
        for i, m in enumerate(messages):
            if _role(m) == "user" and marker in _content_str(m):
                if isinstance(m, dict):
                    messages[i]["content"] = l2_block
                else:
                    messages[i] = type(m)(role=m.role, content=l2_block)
                replaced = True
                break
        if not replaced:
            messages.append(_make_msg("user", l2_block))

    return messages, False


def compact_after_overflow(messages: list) -> Tuple[list, bool]:
    """provider 明确回了"超出窗口"之后的强制压缩。返回 (新消息链, 是否真的压小了)。

    与常规滑出的三点区别（对齐 harness 的 context-overflow 分支）：

      1. **不看阈值。** 能走到这里说明已经撞墙，"占窗口 80% 才动"这类比例判据当场失效
         —— 继续拿它判断只会得出"无需压缩"，然后原样再撞一次。
      2. **逐字保留额度按 0 给**，只留最新一轮。一轮内部不可劈：assistant 的 tool_calls
         与它对应的 tool 结果分家，DeepSeek 直接 400（还是同一个错，只是换了个理由）。
      3. 不追求"压到某个长度"，只追求"比刚才小"。压不动就返回 False，让调用方把原始
         错误如实交回，而不是原地撞第二次。

    被丢弃的轮次照样进 L2 缓冲，不做静默蒸发 —— 下一轮压缩状态会被注回链尾。
    这一步刻意**不额外调 LLM**：恢复路径上再引入一次网络往返，只会多一个失败点。
    """
    state = get_compactor_state()
    rounds = _find_rounds(messages)
    if len(rounds) < 2:
        return messages, False

    first_start = rounds[0][0]
    cut = rounds[-1][0]

    # 轮次之前的头部（system + 首条 user + 既有进度状态）逐字保留
    kept = [m for i, m in enumerate(messages) if i < first_start or i >= cut]
    before = estimate_messages_tokens(messages)
    after = estimate_messages_tokens(kept)
    if after >= before:
        # 压不小（例如头部本身就超重）：本轮什么都不改，交回原始错误
        logger.warning(f"🩹 溢出恢复无进展：{before} → {after} tokens，保持原链")
        return messages, False

    for start, end in rounds[:-1]:
        summary = _round_text(messages, start, end)
        tool_content = ""
        for j in range(start, end):
            if _role(messages[j]) == "tool":
                tool_content = _content_str(messages[j])[:500]
                break
        state.eviction_buffer.append((summary, tool_content))

    logger.warning(f"🩹 溢出恢复: {before} → {after} tokens（只留最新一轮）")
    # 消息链已被改写，服务端权威基线不再描述它 → 重置，下一轮退化为全量估算
    _reset_api_baseline()
    return kept, True


# ═══════════════════════════════════════════════════════════
# 工具结果进历史前的收口：截断 / 溢出落盘
# ═══════════════════════════════════════════════════════════

# 单条工具结果允许占用的 inline 预算（字符）。
#
# 旧写法是调用点现拼一个 `8000 + 4000`，而模块里另有一个 `TOOL_RESULT_MAX_CHARS = 4000`
# 只当默认形参、从来没被真正用过 —— 一个从不生效的常量与一个魔法数并存，读代码的人
# 会以为上限是 4000（本轮排查就这么记错过一次，写进了方案表）。收成一处。
#
# 20000 的依据：一章 5000 字正文连 ¶N 段落号一起约 6500 字符，三条完整章节放得下；
# 一次 50 条命中的 grep（每条 200 字符 + 路径）约 14000，也在预算内。
# 这根线该兜的是"异常大"，不是"正常大"。
TOOL_RESULT_INLINE_CHARS = 20000

# 这些工具不做溢出：它们自带分页。read_file(path, offset, limit) 本来就能续读，
# 把它的尾部另存一份反而造出 read → spill → read 的循环（harness 也跳过 read 的结果）。
_SPILL_EXEMPT_TOOLS = frozenset({"read_file"})

# 每部作品最多留多少份溢出全文。这些是模型的临时缓存、不是用户数据，
# 但它们躺在作者的作品目录里，不能无限堆。
_SPILL_KEEP_FILES = 40
# 单份全文的字节上限：再大的多半是异常堆栈或误操作，不值得为它写盘。
_SPILL_MAX_BYTES = 2_000_000
# 通知文案自己要占的预算。留着它才能保证"替换后的整体不超过 max_chars"。
_SPILL_NOTICE_RESERVE = 600


_TRUNCATION_MARK = "\n... [中间 {0} 字符已截断] ...\n"
# 标记里除那个数字以外的固定文字长度。数字最多和"原文总长"同位数，所以拿
# len(str(len(text))) 兜它，不用循环试。
_TRUNCATION_MARK_FIXED = len(_TRUNCATION_MARK.format(""))


def truncate_tool_result(
    text: str, max_chars: int = TOOL_RESULT_INLINE_CHARS
) -> str:
    """截断工具返回结果，保留头尾。

    这是一条**信息已经丢失**的路径：中间那段没了，而且拿不回来。只在两种情况下用它 ——
    结果本来就能分页续读（read_file），或者落盘失败/内容过大不便存盘。

    预算含标记自己：旧写法 `half = max_chars // 2` 之后又往两头各贴一份原文，标记那
    二十几个字符全算在账外，结果恒定超出 max_chars（实测 20026 > 20000）。bound_tool_result
    的第一条纪律"替换后整体不超过预算"要靠这里兑现，否则为省空间做的截断比预算还长。
    """
    if len(text) <= max_chars:
        return text
    budget = max_chars - _TRUNCATION_MARK_FIXED - len(str(len(text)))
    half = budget // 2
    if half < 1:
        return text[:max_chars]
    return _TRUNCATION_MARK.format(len(text) - 2 * half).join((text[:half], text[-half:]))


def _spill_file_name(tool_name: str) -> str:
    """`20260904-153000_grep_a1b2c3d4.txt`

    时间戳打头 ⇒ 按文件名排序就等于按时间排序，清理时不必逐个 stat。
    工具名要净化：它来自注册表，但路径分隔符一旦混进来就是越界写。
    """
    safe = re.sub(r"[^0-9A-Za-z_.-]", "_", tool_name or "tool")[:40] or "tool"
    return f"{time.strftime('%Y%m%d-%H%M%S')}_{safe}_{uuid.uuid4().hex[:8]}.txt"


def _prune_spill(out_dir: Path) -> None:
    """只留最近 _SPILL_KEEP_FILES 份。删不掉的不报错——缓存清理不该影响主流程。"""
    try:
        files = sorted(
            (p for p in out_dir.glob("*.txt") if p.is_file()),
            key=lambda p: p.name,
        )
        for stale in files[:-_SPILL_KEEP_FILES] if len(files) > _SPILL_KEEP_FILES else []:
            try:
                stale.unlink()
            except OSError:
                pass
    except OSError as e:
        logger.debug(f"溢出目录清理失败（忽略）: {e}")


def spill_full_result(project_path: Path, tool_name: str, text: str) -> Optional[str]:
    """把全文写进 .novelai/tool_outputs/，返回**相对作品根**的路径；写不了就返回 None。

    返回相对路径而不是绝对路径，是为了让模型能把它原样塞回 read_file 的 file_path ——
    那条路径要求相对作品根（越界会被 _resolve_safe_path 拒掉）。
    """
    from app.services.summary.storage_config import StorageConfig

    try:
        out_dir = StorageConfig.get_tool_outputs_dir(Path(project_path))
        path = out_dir / _spill_file_name(tool_name)
        path.write_text(text, encoding="utf-8")
        _prune_spill(out_dir)
        try:
            # `as_posix()` 不是美化：这一串是**交给模型再读回来的那个路径**，
            # 判据 `path_key_separator_gaps` 记着它在 Windows 上会变成反斜杠那一串。
            return path.relative_to(Path(project_path)).as_posix()
        except ValueError:
            return str(path)
    except OSError as e:
        # 落盘失败绝不能把一次成功的工具调用变成失败：交回普通截断即可。
        logger.warning(f"⚠️ 工具结果溢出落盘失败（改用普通截断）: {e}")
        return None


def bound_tool_result(
    project_path: Optional[Path],
    tool_name: str,
    text: str,
    max_chars: int = TOOL_RESULT_INLINE_CHARS,
) -> str:
    """工具结果入历史前的收口：装得下原样进，装不下留头尾 + 把全文溢到盘上。

    和纯截断的差别就是那句"中间 N 字符已截断"背后的东西：旧行为下那 N 个字符**永久
    消失**，模型唯一能猜的是"再调一次这个工具"，而它拿到的是同一个超长结果、同一刀
    截断 —— 于是只能凭开头结尾脑补，或者反复重试烧轮次。grep / search_chapters /
    analyze_structure 这类没有分页参数的工具尤其无解。

    三条纪律（对齐 harness 的 spill-policy）：
      1. **替换后的整体不超过 max_chars** —— 通知文案自己也要算进预算，否则"为了省
         空间而做的截断"反而更长。
      2. **落盘失败保留原结果** —— 一次缓存写不进去，不该把成功的调用变成 error。
      3. **read_file 豁免** —— 它本来就能 offset/limit 续读，溢出去只会造循环。
    """
    if len(text) <= max_chars:
        return text

    if project_path is None or tool_name in _SPILL_EXEMPT_TOOLS:
        return truncate_tool_result(text, max_chars)

    if len(text.encode("utf-8")) > _SPILL_MAX_BYTES:
        logger.warning(
            f"⚠️ 工具结果过大不做溢出（{tool_name}: {len(text)} 字符），仅截断"
        )
        return truncate_tool_result(text, max_chars)

    preview_budget = max_chars - _SPILL_NOTICE_RESERVE
    if preview_budget < 400:
        # 预算小到装不下像样的预览，就别演"我留了个链接"了，直接截
        return truncate_tool_result(text, max_chars)

    saved = spill_full_result(project_path, tool_name, text)
    if saved is None:
        return truncate_tool_result(text, max_chars)

    half = preview_budget // 2
    dropped = len(text) - 2 * half
    # 措辞是"本次输出全文"，不是"结果完整全文"：落盘的是**送进模型的那段文本**的全文，
    # 而那段文本是 `tool_runner` 渲染出来的，渲染器有权不渲染某些东西（例如
    # `data["content"]` 超 8000 字符时的头尾兜底）。说成"工具拿到的全都在这儿"就把
    # 一个不由这里保证的性质保证掉了 —— 而这个函数恰恰无法感知上游渲染了什么。
    notice = (
        f"[中间 {dropped} 字符未包含（本次结果共 {len(text)} 字符）。"
        f"本次输出全文已存到 {saved}，"
        f'用 read_file(file_path="{saved}", offset=行号, limit=行数) 续读。'
        "这是工具输出缓存，不是作品内容，检索不会命中它。]"
    )
    return f"{text[:half]}\n{notice}\n{text[-half:]}"

"""
消息压缩器 — 工具调用循环的上下文预算管理

在 agent_node 的工具使用循环中，messages 列表会随每轮工具调用膨胀
（system + user + N × (assistant_tool_call + tool_result)）。
当累积 token 超过模型上下文窗口的 70% 时，丢弃时间上最旧的工具交互对，
保留 system prompt、用户消息和最近的工具交互。

设计原则（2026 最佳实践）：
1. 零额外 LLM 调用 — 纯结构感知的丢弃策略，不引入摘要 LLM
2. 优先级保留 — system > user > 最新 N 轮工具交互 > 旧工具交互
3. Token-aware — 使用 tiktoken 精确计数，中文降级估算
4. 渐进式 — 70% 软压缩 / 90% 激进压缩，避免突发性上下文断裂
"""

from typing import List, Dict, Any, Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)

SOFT_COMPACT_RATIO = 0.70   # 软压缩：开始丢弃旧 tool 对
HARD_COMPACT_RATIO = 0.90   # 激进压缩：只保留 system+user+最近2轮
MIN_KEEP_RECENT_ROUNDS = 4  # 软压缩至少保留的最近轮数
TOOL_RESULT_MAX_CHARS = 4000  # 单条工具结果最大字符数


# ── 消息角色访问（兼容 dict 和 LLMMessage 对象）──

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


# ── Token 估算 ──

def estimate_tokens(text: str) -> int:
    """精确估算文本的 token 数（tiktoken 优先，中文降级）"""
    if not text:
        return 0
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        cn = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
        return cn + (len(text) - cn) // 4


def _msg_tokens(msg) -> int:
    """估算单条消息的 token 数"""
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
    """估算消息列表的总 token 数"""
    total = sum(_msg_tokens(m) for m in messages)
    total += len(messages) * 4  # 每条消息格式开销
    return total


# ── 压缩逻辑 ──

def compact_messages(
    messages: list,
    model: str,
    context_length: Optional[int] = None,
) -> list:
    """按上下文预算压缩消息列表

    策略：
    - 识别所有 assistant(tool_calls) + tool 的消息对（"轮次"）
    - >70%: 丢弃最旧的轮次，保留最近 MIN_KEEP_RECENT_ROUNDS 轮
    - >90%: 激进模式，只保留 system + user + 最近 2 轮
    - system 和第一个 user 消息永远保留

    Args:
        messages: 当前消息列表（混合 LLMMessage 和 dict）
        model: 模型名称
        context_length: 手动指定，None 则从 llm_config 读取
    """
    if not messages:
        return messages

    if context_length is None:
        try:
            from app.core.llm_config import llm_config
            context_length = llm_config.get_context_length(model)
        except Exception:
            context_length = 128_000

    current = estimate_messages_tokens(messages)
    soft_limit = int(context_length * SOFT_COMPACT_RATIO)
    hard_limit = int(context_length * HARD_COMPACT_RATIO)

    if current <= soft_limit:
        return messages

    # 找出所有 tool 交互轮次: [(start_idx, end_idx), ...]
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

    if current >= hard_limit or len(rounds) <= 2:
        # 激进模式
        keep = set()
        for idx, m in enumerate(messages):
            if _role(m) == "system":
                keep.add(idx)
        # 第一个 user
        for idx, m in enumerate(messages):
            if _role(m) == "user" and idx not in keep:
                keep.add(idx)
                break
        # 最后 2 轮
        for ri in range(max(0, len(rounds) - 2), len(rounds)):
            for j in range(rounds[ri][0], rounds[ri][1]):
                keep.add(j)
        compacted = [m for idx, m in enumerate(messages) if idx in keep]
        logger.warning(
            f"🔥 HardCompact: {current} → {estimate_messages_tokens(compacted)} tokens "
            f"(保留 system+user+最近2轮)"
        )
        return compacted

    # 软压缩
    if len(rounds) <= MIN_KEEP_RECENT_ROUNDS:
        return messages

    remove_count = len(rounds) - MIN_KEEP_RECENT_ROUNDS
    remove_idx = set()
    for ri in range(remove_count):
        for j in range(rounds[ri][0], rounds[ri][1]):
            remove_idx.add(j)

    compacted = [m for idx, m in enumerate(messages) if idx not in remove_idx]
    logger.info(
        f"🗜️ SoftCompact: 丢弃 {remove_count} 个旧轮次, "
        f"{current} → {estimate_messages_tokens(compacted)} tokens"
    )
    return compacted


def truncate_tool_result(text: str, max_chars: int = TOOL_RESULT_MAX_CHARS) -> str:
    """截断工具返回结果，防止过大的文件内容撑爆上下文"""
    if len(text) <= max_chars:
        return text
    # 保留头部和尾部
    half = max_chars // 2
    head = text[:half]
    tail = text[-half:]
    return f"{head}\n... [中间 {len(text) - max_chars} 字符已截断] ...\n{tail}"

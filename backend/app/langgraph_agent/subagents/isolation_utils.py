"""
子 Agent 隔离工具集

参考 ClaudeCode AgentSummary（子图独立 context window）设计，
防止以下隔离漏洞：
  1. novel_context 整体传入（含增长字段）→ sanitize_novel_context_for_subagent()
  2. lore_context 无大小限制传入 → truncate_lore_context()
  3. subagent_results 大 result 写入 checkpoint → trim_subagent_result()
  4. 子图无超时硬上限 → wrap_with_timeout()
"""

import asyncio
from typing import Any, Dict, Coroutine, Optional, TypeVar

from app.langgraph_agent.smart_context_loader import estimate_tokens
from app.core.logging_config import get_logger

logger = get_logger(__name__)

T = TypeVar("T")

# ========== 各 Worker 所需的 novel_context 最小字段集 ==========

# 子图真正需要的 novel_context 字段
_NOVEL_CONTEXT_FIELDS_COMMON = {
    "model",            # 选用哪个 LLM
    "user_id",          # 用户标识
    "novel_genre",      # 类型（指导写作风格）
    "writing_style",    # 文风参考（静态，不增长）
}

_NOVEL_CONTEXT_FIELDS_BY_WORKER = {
    "LoreKeeper":   _NOVEL_CONTEXT_FIELDS_COMMON,
    "Ghostwriter":  _NOVEL_CONTEXT_FIELDS_COMMON | {
        "previous_chapter_tail",   # 续写衔接（截断后只取最近500字）
    },
    "Polisher":     _NOVEL_CONTEXT_FIELDS_COMMON | {
        "writing_style",           # 文风参考（润色用）
    },
    "Architect":    _NOVEL_CONTEXT_FIELDS_COMMON,
    "IDEEditor":    {"model"},     # IDEEditor 只需 model
}

# novel_context 里可能很大的增长字段（一律截断）
_DYNAMIC_FIELDS_MAX_CHARS = {
    "previous_chapter_tail": 600,    # 只取最近600字符
    "writing_style": 1000,           # 文风参考截断
}

# ========== lore_context token 预算 ==========
LORE_CONTEXT_MAX_TOKENS = 2500       # 约 2500 个中文字（不超过子图 lore 预算）
LORE_CONTEXT_HARD_CHARS = 8000       # 快速路径：字符数超过此值才走 tiktoken

# ========== subagent_result 的 result 字段截断 ==========
RESULT_TRIM_CHARS = 500              # result 字段只保留前 500 字

# ========== 子图超时（秒）==========
SUBAGENT_TIMEOUT = {
    "LoreKeeper":  60,
    "Ghostwriter": 150,
    "Polisher":    120,
    "Architect":   90,
    "IDEEditor":   60,
}


# ==================== 工具函数 ====================

def sanitize_novel_context_for_subagent(
    novel_context: Dict[str, Any],
    worker_type: str,
) -> Dict[str, Any]:
    """净化 novel_context，只保留目标 worker 需要的最小字段集

    避免把 characters、outline 大 JSON 等增长字段传入子图。

    Args:
        novel_context: 主图中完整的 novel_context dict
        worker_type: "LoreKeeper" / "Ghostwriter" / "Polisher" / "Architect" / "IDEEditor"

    Returns:
        净化后的小 dict（通常只有 3-6 个字段）
    """
    if not isinstance(novel_context, dict):
        return {"model": "deepseek"}

    allowed_fields = _NOVEL_CONTEXT_FIELDS_BY_WORKER.get(
        worker_type, _NOVEL_CONTEXT_FIELDS_COMMON
    )

    result = {}
    for field in allowed_fields:
        if field in novel_context:
            value = novel_context[field]

            # 对可能增长的动态字段截断
            if field in _DYNAMIC_FIELDS_MAX_CHARS:
                max_chars = _DYNAMIC_FIELDS_MAX_CHARS[field]
                if isinstance(value, str) and len(value) > max_chars:
                    value = "..." + value[-max_chars:]   # 取最近 max_chars 字符（尾部）

            result[field] = value

    # 确保 model 字段存在（fallback）
    if "model" not in result:
        result["model"] = novel_context.get("model", "deepseek")

    original_size = len(str(novel_context))
    sanitized_size = len(str(result))
    saved = original_size - sanitized_size

    if saved > 100:
        logger.debug(
            f"🛡️ novel_context 净化 [{worker_type}]: "
            f"{len(novel_context)} 字段 → {len(result)} 字段，"
            f"节省 ~{saved} 字符"
        )

    return result


def truncate_lore_context(
    lore_context: str,
    max_tokens: int = LORE_CONTEXT_MAX_TOKENS,
) -> str:
    """截断 lore_context 到 token 预算上限

    使用两段策略：
    1. 快速路径：字符数 < LORE_CONTEXT_HARD_CHARS → 直接返回
    2. 精确路径：估算 token 数，从后向前截断到 max_tokens

    保留尾部（最新的上下文）而非头部，因为最近的角色状态更重要。
    """
    if not lore_context:
        return ""

    # 快速路径
    if len(lore_context) <= LORE_CONTEXT_HARD_CHARS:
        return lore_context

    # 精确路径
    token_count = estimate_tokens(lore_context)
    if token_count <= max_tokens:
        return lore_context

    # 按比例截断（保留尾部）
    ratio = max_tokens / token_count
    keep_chars = int(len(lore_context) * ratio)
    truncated = "...[上下文已截断，仅保留最近内容]...\n\n" + lore_context[-keep_chars:]

    logger.info(
        f"✂️ lore_context 截断: {token_count} → ~{max_tokens} tokens "
        f"({len(lore_context)} → {len(truncated)} chars)"
    )
    return truncated


def trim_subagent_result_for_checkpoint(
    result_entry: Dict[str, Any],
    max_chars: int = RESULT_TRIM_CHARS,
) -> Dict[str, Any]:
    """截断 subagent_results 条目中的大 result 字段，防止 checkpoint 膨胀

    只截断 checkpoint 存储的副本，不影响已写入 scratchpad 的内容。

    Args:
        result_entry: subagent_results 中的一条记录
        max_chars: result 字段保留的最大字符数

    Returns:
        截断后的记录（新 dict，不修改原始）
    """
    entry = dict(result_entry)

    result_val = entry.get("result")
    if isinstance(result_val, str) and len(result_val) > max_chars:
        entry["result"] = result_val[:max_chars] + "...[已截断]"
        entry["_result_truncated"] = True
    elif isinstance(result_val, dict):
        # 对 dict 类型（Ghostwriter 返回的 result dict）截断 content 字段
        content = result_val.get("content", "")
        if isinstance(content, str) and len(content) > max_chars:
            trimmed = dict(result_val)
            trimmed["content"] = content[:max_chars] + "...[已截断]"
            entry["result"] = trimmed
            entry["_result_truncated"] = True

    return entry


async def wrap_with_timeout(
    coro: Coroutine[Any, Any, T],
    subagent_name: str,
    timeout_seconds: Optional[int] = None,
) -> T:
    """给子图调用加超时硬上限

    Args:
        coro: 子图 ainvoke() 协程
        subagent_name: 子图名称（用于日志和超时查找）
        timeout_seconds: 超时秒数，None 时查 SUBAGENT_TIMEOUT 配置

    Returns:
        子图结果

    Raises:
        asyncio.TimeoutError: 超时后抛出，由调用方的 except 捕获
    """
    timeout = timeout_seconds or SUBAGENT_TIMEOUT.get(subagent_name, 120)

    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        logger.error(
            f"⏰ [{subagent_name}] 子图超时 ({timeout}s)，强制中止"
        )
        raise

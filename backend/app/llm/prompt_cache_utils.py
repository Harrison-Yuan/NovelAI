"""
Prompt Cache 工具（2026 最佳实践精简版）

DeepSeek 前缀缓存机制:
- 消息列表中从第一条开始连续匹配的字节自动命中缓存（最小 64 tokens）
- 动态部分放 user turn 中不破坏 system 字节稳定性
- 成本: cache_hit_tokens 按原价 10% 计费，cache_miss_tokens 原价

使用:
    messages = build_messages_for_deepseek(static_system, dynamic_ctx, user_input)
    # → [system(static)] [user(ctx)] [user(input)]
    #    └─ 每次相同 → 自动前缀缓存命中

统计:
    record_cache_usage(hit_tokens, miss_tokens)
    # deepseek.py 在每次 API 响应后自动调用
"""

from typing import Any, Dict, List, Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def build_messages_for_deepseek(
    static_system: str,
    dynamic_user_context: str,
    user_input: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> List[Dict[str, str]]:
    """为 DeepSeek Prefix Cache 构造消息列表。

    顺序: system(static) → user(dynamic_ctx+input) → [history...]

    动态上下文直接拼入 user turn 开头，不插入多余 assistant 回复。
    system 块保持字节不变 → DeepSeek 自动命中前缀缓存。

    Args:
        static_system:        静态规则/角色定义（不含任何动态变量）
        dynamic_user_context: 本次请求的动态上下文（章节/记忆/L2状态等）
        user_input:           用户指令
        history:              历史对话 [{"role":"user"/"assistant", "content":"..."}]

    Returns:
        OpenAI-compatible messages 列表（dict 格式）
    """
    messages: List[Dict[str, str]] = []

    # ① 静态 System — DeepSeek 前缀缓存的锚点
    messages.append({"role": "system", "content": static_system})

    # ② 用户消息：动态上下文 + 用户输入合并在一个 user turn
    user_content = user_input
    if dynamic_user_context.strip():
        user_content = f"[本次任务上下文]\n\n{dynamic_user_context}\n\n---\n\n{user_content}"
    messages.append({"role": "user", "content": user_content})

    # ③ 历史对话（放在后面，不干扰 system→user 前缀匹配）
    if history:
        for msg in history:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

    return messages


# ── 缓存统计 ──

_CACHE_STATS: Dict[str, int] = {
    "requests": 0,
    "hit_tokens": 0,
    "miss_tokens": 0,
}


def record_cache_usage(hit_tokens: int, miss_tokens: int) -> None:
    """记录单次请求的缓存命中情况（deepseek.py 在 API 响应后调用）"""
    _CACHE_STATS["requests"] += 1
    _CACHE_STATS["hit_tokens"] += hit_tokens
    _CACHE_STATS["miss_tokens"] += miss_tokens

    total = hit_tokens + miss_tokens
    if total > 0 and hit_tokens > 0:
        rate = hit_tokens / total * 100
        logger.info(
            f"📊 [PromptCache] #{_CACHE_STATS['requests']} "
            f"命中率={rate:.1f}% (hit={hit_tokens}, miss={miss_tokens})"
        )

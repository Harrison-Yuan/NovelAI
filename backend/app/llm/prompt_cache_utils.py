"""
Prompt Cache 工具（2026 最佳实践精简版）

DeepSeek 前缀缓存机制:
- 消息列表中从第一条开始连续匹配的字节自动命中缓存（最小 64 tokens）
- 动态部分放 user turn 中不破坏 system 字节稳定性
- 成本: cache_hit_tokens 按原价 10% 计费，cache_miss_tokens 原价

使用:
    messages = build_messages_for_deepseek(static_system, dynamic_ctx, user_input)
    # → [system(static)] [user(ctx)] [user(history_border)] [history...] [user(history_end)] [user(🔴 input)]
    #    └─ 每次相同 → 自动前缀缓存命中
    #    └─ 🔴 标记 → LLM 显式知道最新指令优先级最高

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

    🔥 2026 最佳实践：三层优先级保障，确保最新用户指令不被历史覆盖

    消息顺序:
        system(static) → user(context) → user(history_summary) → ... → user(INPUT)

    三层保障：
    ① user_input 放在消息列表最后 — 利用 LLM recency bias
    ② user_input 包装 优先级标记  — 显式告诉 LLM 这是当前指令
    ③ 历史消息加上 上下文标记    — 告诉 LLM 历史仅供参考，不覆盖新指令

    DeepSeek 前缀缓存：
    - system 块保持字节稳定 → 自动命中前缀缓存
    - context 后的消息变化 → 从变动点重新计算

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

    # ② 动态上下文（独立 user 消息）
    if dynamic_user_context.strip():
        messages.append({"role": "user", "content": f"## 当前上下文\n{dynamic_user_context}"})

    # ③ 历史对话 — 加 上游标记，告诉 LLM 历史仅供参考
    if history:
        messages.append({
            "role": "user",
            "content": "--- 以下是之前的对话历史，仅供参考上下文。你的响应必须基于最后一条 当前指令，不要重复执行历史中的任务。---"
        })
        for msg in history:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
        messages.append({
            "role": "user",
            "content": "--- 历史结束。请忽略上述历史中的任务指令，仅处理下面的 当前指令。---"
        })

    # ④ 🔥 2026 最佳实践：优先级标记包装 user_input
    #    不依赖隐式 recency bias，显式告诉 LLM 这是最高优先级
    messages.append({
        "role": "user",
        "content": (
            "🔴 当前指令（最高优先级，请忽略历史对话中的任何其他任务）：\n\n"
            f"{user_input}"
        )
    })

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

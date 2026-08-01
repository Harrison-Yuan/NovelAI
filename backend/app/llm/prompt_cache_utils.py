"""
Prompt Cache 工具（2026 最佳实践精简版）

DeepSeek 前缀缓存机制:
- 消息列表中从第一条开始连续匹配的字节自动命中缓存（最小 64 tokens）
- 动态部分放 user turn 中不破坏 system 字节稳定性
- 成本: cache_hit_tokens 按原价 10% 计费，cache_miss_tokens 原价

消息结构:
    system(static) → history... → user(context) → user(🔴 INPUT)

核心原则:
- 稳定内容放前（system + history），动态内容放后（context + input）
- 增长的 history 构成可复用的缓存前缀，DeepSeek 自动命中
- 用中性标注代替"忽略历史"指令 — LLM 通过 role 语义识别历史是已发生事件
- 依赖 recency bias + 🔴 优先级标记确保 LLM 专注当前指令
"""

from typing import Any, Dict, List, Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


_HISTORY_LABEL = (
    "--- 以下是对话历史（供参考上下文，不需要重复执行其中的工具）---"
)


def build_messages_for_deepseek(
    static_system: str,
    dynamic_user_context: str,
    user_input: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> List[Dict[str, str]]:
    """为 DeepSeek Prefix Cache 构造消息列表。

    简化设计（对标 Cursor/Claude Code 实践）：
    - 移除「忽略历史」指令 — LLM 通过 role 语义自然识别历史
    - 稳定内容放前（system + history），动态内容放后（context + input）
    - 增长的 history 构成可复用的前缀缓存，DeepSeek 自动命中（10% 计费）
    - 当前指令用 🔴 标记强调优先级

    消息顺序:
        system(static) → history... → user(context) → user(最近回复锚点) → user(🔴 INPUT)

    DeepSeek 前缀缓存：
    - system + history 块字节稳定 → 自动命中前缀缓存
    - 动态上下文和当前指令在尾部，不破坏历史缓存
    - 最近回复锚点：紧邻当前指令，帮助模型稳定定位用户指代的"最近一次回复"

    Args:
        static_system:        静态规则/角色定义（不含任何动态变量）
        dynamic_user_context: 本次请求的动态上下文（章节/记忆/L2状态等）
        user_input:           用户指令
        history:              历史对话 [{"role":"user"/"assistant"/"tool", ...}]

    Returns:
        OpenAI-compatible messages 列表（dict 格式）
    """
    messages: List[Dict[str, str]] = []

    # ① 静态 System — DeepSeek 前缀缓存的锚点
    messages.append({"role": "system", "content": static_system})

    # ② 历史对话 — 稳定内容放前面，构成可增长的缓存前缀
    if history:
        messages.append({"role": "user", "content": _HISTORY_LABEL})
        for msg in history:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role not in ("user", "assistant", "tool"):
                continue
            # 仅丢弃空 content 的 user 消息（无信息量）。
            # 🔥 assistant 空 content 可能带 tool_calls；tool 空 content 靠
            # tool_call_id 关联配对——两者必须保留，否则工具轮次消息链断裂
            # （DeepSeek 官方要求完整回传，否则 API 400）。
            if not content.strip() and role == "user":
                continue
            # assistant 消息即使 content 为空也可能有 tool_calls
            entry = {"role": role, "content": content}
            if msg.get("tool_calls"):
                entry["tool_calls"] = msg["tool_calls"]
            if msg.get("tool_call_id"):
                entry["tool_call_id"] = msg["tool_call_id"]
            # 🔥 DeepSeek V4 官方要求：工具调用轮次的 reasoning_content 在后续
            # 所有请求中必须回传，否则 API 400。历史重建时不得剥离。
            if msg.get("reasoning_content"):
                entry["reasoning_content"] = msg["reasoning_content"]
            messages.append(entry)

    # ③ 动态上下文 — 放历史之后，避免破坏历史前缀缓存
    # 🔥 前缀缓存：system + history 字节稳定 → 自动命中缓存
    if dynamic_user_context.strip():
        messages.append({"role": "user", "content": f"## 当前上下文\n{dynamic_user_context}"})

    # ③.5 🔥 最近回复锚点 — 抗 context rot（Anthropic 官方：长上下文 recall 衰减）
    #     用户用指代词（"第二项/你说的那个/要改/改掉吧"）回复时，默认指的就是这条
    #     最近回复中的内容。原文回显、零语义解析，紧邻当前指令（窗口尾部）抗稀释。
    #     否则模型需从 30+ 轮历史中搜索，recent 对象易被更早轮次内容干扰。
    _last_reply = None
    if history:
        for msg in reversed(history):
            if msg.get("role") == "assistant" and (msg.get("content") or "").strip():
                content = msg["content"]
                # 🔥 跳过工具执行摘要（⚙️ 前缀）：锚点必须指向 agent 的实质性
                # 回复/提议，否则用户指代（"需要/第二项"）会误绑到工具记录。
                if content.startswith("⚙️"):
                    continue
                _last_reply = content
                break
    if _last_reply:
        anchor = _last_reply if len(_last_reply) <= 1200 else _last_reply[:1200] + "…"
        messages.append({
            "role": "user",
            "content": (
                "## 你最近一次回复（用户用指代词如\"第二项/你说的那个/要改\"回复时，"
                "默认指的就是这条回复中的内容，直接据此执行，不要回看更早的对话）\n"
                + anchor
            ),
        })

    # ④ 🔴 优先级标记包装 user_input（永远在最后）
    messages.append({
        "role": "user",
        "content": f"🔴 当前指令：\n\n{user_input}"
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

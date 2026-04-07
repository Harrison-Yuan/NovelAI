"""
Prompt Cache 工具模块
=====================
同时兼容两种缓存体系：

1. DeepSeek Prefix Cache（自动）
   - 无需特殊请求头，把静态内容放消息列表最前且保持字节一致就能命中
   - 最小缓存单位：64 tokens

2. Anthropic Cache-Control（显式标记）
   - 在 content block 上加 {"type": "ephemeral"}
   - 明确控制哪些块进入缓存

核心思路：
  - 用 SHA-256 fingerprint 检测静态块是否真的"静态"
  - 提供 build_messages_for_deepseek() / build_messages_for_anthropic() 两个出口
  - 提供统计接口 log_cache_stats() 汇总命中情况
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ──────────────────────────────────────────────
# 1. 静态块数据结构
# ──────────────────────────────────────────────

@dataclass
class StaticBlock:
    """
    一个「应当保持稳定」的 Prompt 内容块。

    content:     实际文本内容
    fingerprint: SHA-256[:8]，用于检测内容是否意外变化
    label:       可读标签（用于日志）
    """
    content: str
    label: str = "static"
    fingerprint: str = field(init=False)

    def __post_init__(self):
        self.fingerprint = hashlib.sha256(self.content.encode()).hexdigest()[:8]

    def has_changed(self, other_content: str) -> bool:
        """传入新内容，判断是否与当前内容不同（fingerprint 比对）"""
        new_fp = hashlib.sha256(other_content.encode()).hexdigest()[:8]
        return new_fp != self.fingerprint


# 进程级静态块注册表 —— 确保同一进程内同一 label 的内容只计算一次
_STATIC_REGISTRY: Dict[str, StaticBlock] = {}


def register_static_block(label: str, content: str) -> StaticBlock:
    """
    注册（或刷新）一个静态块。

    - 若 label 已存在且内容相同 → 直接返回缓存对象
    - 若内容发生变化 → 发出警告（说明"静态"块被意外修改）并更新
    """
    if label in _STATIC_REGISTRY:
        existing = _STATIC_REGISTRY[label]
        if existing.has_changed(content):
            logger.warning(
                f"⚠️ [PromptCache] 静态块 '{label}' 内容发生变化 "
                f"(旧 fingerprint={existing.fingerprint})，DeepSeek 缓存将失效！"
            )
    block = StaticBlock(content=content, label=label)
    _STATIC_REGISTRY[label] = block
    return block


def get_static_block(label: str) -> Optional[StaticBlock]:
    """获取已注册的静态块，不存在则返回 None"""
    return _STATIC_REGISTRY.get(label)


# ──────────────────────────────────────────────
# 2. 消息构建器
# ──────────────────────────────────────────────

def build_messages_for_deepseek(
    static_system: str,
    dynamic_user_context: str,
    user_input: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> List[Dict[str, str]]:
    """
    为 DeepSeek Prefix Cache 构造消息列表。

    顺序严格按照：
      [system(static)] → [user(dynamic_ctx)] → [assistant(ack)] → [history...] → [user(input)]

    规则：
    - system: 只放绝对静态的内容（规则/角色定义），不含任何 {} 占位符填充后的变量
    - user(dynamic_ctx): 放本次请求的动态上下文（lore、outline、前文等）
    - 同样的 system 内容连续请求时，DeepSeek 自动命中前缀缓存

    Args:
        static_system:        静态 system prompt（角色规则，不含动态变量）
        dynamic_user_context: 本次请求的动态上下文（lore/outline/设定等）
        user_input:           真正的用户指令
        history:              可选的最近几轮对话历史 [{"role": ..., "content": ...}]

    Returns:
        标准 OpenAI-compatible messages 列表（dict 格式）
    """
    messages: List[Dict[str, str]] = []

    # ① 静态 System（对 DeepSeek 来说，这是缓存的关键前缀）
    messages.append({"role": "system", "content": static_system})

    # ② 动态上下文（packed into user turn，不破坏系统消息的字节稳定性）
    if dynamic_user_context.strip():
        messages.append({"role": "user", "content": f"[本次任务上下文]\n\n{dynamic_user_context}"})
        messages.append({"role": "assistant", "content": "已收到上下文，准备执行任务。"})

    # ③ 历史对话（最近 K 轮）
    if history:
        for msg in history:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

    # ④ 当前用户指令（最后）
    messages.append({"role": "user", "content": user_input})

    logger.debug(
        f"[PromptCache/DeepSeek] 消息构建完成: "
        f"system={len(static_system)}字符, "
        f"dynamic_ctx={len(dynamic_user_context)}字符, "
        f"history={len(history or [])}条, "
        f"input={len(user_input)}字符"
    )
    return messages


def build_messages_for_anthropic(
    static_system: str,
    dynamic_user_context: str,
    user_input: str,
    history: Optional[List[Dict[str, Any]]] = None,
) -> tuple[List[Dict[str, Any]], str]:
    """
    为 Anthropic cache_control 构造消息列表。

    Anthropic API 的 system 参数接受 content block 列表：
      [{"type": "text", "text": "...", "cache_control": {"type": "ephemeral"}}]

    返回：
      (messages, anthropic_system_param)
      - messages:              user/assistant 轮次
      - anthropic_system_param: 传给 Anthropic API 的 system 参数（JSON 序列化后的字符串）

    调用示例（伪代码）：
      msgs, sys_param = build_messages_for_anthropic(...)
      client.messages.create(system=json.loads(sys_param), messages=msgs, ...)
    """
    import json

    # system: 静态块加 cache_control 标记
    system_blocks = [
        {
            "type": "text",
            "text": static_system,
            "cache_control": {"type": "ephemeral"},   # 让 Anthropic 缓存这个块
        }
    ]
    anthropic_system_param = json.dumps(system_blocks, ensure_ascii=False)

    # messages 与 DeepSeek 版本相同逻辑
    messages: List[Dict[str, Any]] = []

    if dynamic_user_context.strip():
        messages.append({
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": f"[本次任务上下文]\n\n{dynamic_user_context}",
                    # 动态上下文也可以加 cache_control，如果它在此会话内不变的话
                    # 此处保守处理，不加 cache_control
                }
            ]
        })
        messages.append({
            "role": "assistant",
            "content": "已收到上下文，准备执行任务。"
        })

    if history:
        for msg in history:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": user_input})

    return messages, anthropic_system_param


# ──────────────────────────────────────────────
# 3. 统计工具
# ──────────────────────────────────────────────

# 进程级累计统计
_CACHE_STATS = {
    "total_requests": 0,
    "total_hit_tokens": 0,
    "total_miss_tokens": 0,
    "started_at": time.time(),
}


def record_cache_usage(hit_tokens: int, miss_tokens: int) -> None:
    """由 LLM provider 在收到 API 响应后调用，记录缓存命中情况"""
    _CACHE_STATS["total_requests"] += 1
    _CACHE_STATS["total_hit_tokens"] += hit_tokens
    _CACHE_STATS["total_miss_tokens"] += miss_tokens

    total = hit_tokens + miss_tokens
    if total > 0:
        rate = hit_tokens / total * 100
        # 达到一定阈值才打印，避免日志噪音
        if hit_tokens > 0 or _CACHE_STATS["total_requests"] % 5 == 0:
            logger.info(
                f"📊 [PromptCache] 本次命中率: {rate:.1f}% "
                f"(hit={hit_tokens}, miss={miss_tokens}) | "
                f"累计节省: {_CACHE_STATS['total_hit_tokens']} tokens"
            )


def get_cache_summary() -> Dict[str, Any]:
    """返回当前进程的缓存使用统计摘要"""
    total = _CACHE_STATS["total_hit_tokens"] + _CACHE_STATS["total_miss_tokens"]
    hit_rate = (_CACHE_STATS["total_hit_tokens"] / total * 100) if total > 0 else 0.0
    uptime = time.time() - _CACHE_STATS["started_at"]
    return {
        "requests": _CACHE_STATS["total_requests"],
        "hit_tokens": _CACHE_STATS["total_hit_tokens"],
        "miss_tokens": _CACHE_STATS["total_miss_tokens"],
        "overall_hit_rate_pct": round(hit_rate, 1),
        "uptime_seconds": round(uptime),
        "registered_static_blocks": list(_STATIC_REGISTRY.keys()),
    }


def log_cache_summary() -> None:
    """将累计缓存统计打印到日志（适合定时任务或关闭时调用）"""
    summary = get_cache_summary()
    logger.info(
        f"📊 [PromptCache 汇总] "
        f"请求数={summary['requests']}, "
        f"命中率={summary['overall_hit_rate_pct']}%, "
        f"节省={summary['hit_tokens']} tokens, "
        f"静态块={summary['registered_static_blocks']}"
    )


# ──────────────────────────────────────────────
# 4. 便捷函数：分离 prompt 模板的静态前缀
# ──────────────────────────────────────────────

def split_static_prefix(prompt_template: str) -> tuple[str, str]:
    """
    自动从带有 {variable} 占位符的 prompt 模板中分离出「静态前缀」和「动态后缀」。

    规则：
    - 找到第一个 { 符号的位置
    - 取其所在行之前的全部内容作为静态前缀
    - 其余部分作为动态后缀（调用方负责 .format() 填充）

    使用示例：
        DRAFT_SYSTEM_PROMPT = "你是写手。\\n## 铁律\\n1. ...\\n{style_context}\\n{instruction}"
        static, dynamic_tpl = split_static_prefix(DRAFT_SYSTEM_PROMPT)
        # static → "你是写手。\\n## 铁律\\n1. ..."  （固定不变）
        # dynamic_tpl → "{style_context}\\n{instruction}"
    """
    brace_pos = prompt_template.find("{")
    if brace_pos == -1:
        # 没有占位符，整个模板都是静态的
        return prompt_template, ""

    # 找到 { 所在行的起始位置（回退到上一个换行符）
    line_start = prompt_template.rfind("\n", 0, brace_pos)
    cut_pos = line_start + 1 if line_start != -1 else 0

    static = prompt_template[:cut_pos].rstrip()
    dynamic = prompt_template[cut_pos:]
    return static, dynamic

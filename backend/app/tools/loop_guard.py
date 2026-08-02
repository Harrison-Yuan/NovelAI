"""工具循环守卫 — 重复调用检测（防死循环，对齐 2026 业界实践）

死循环的核心特征：agent 反复调用"相同工具 + 相同参数"而不产生实质进展
（Claude Code #6004 真实事故：反复 read 同一批文件、反复触发压缩、永不前进）。

实现：在 registry.execute 统一入口对每次调用做签名计数
- 签名 = tool_name + 规范化参数（dict 稳定排序 / 长字符串截断）
- 相同签名 ≥ 3 次 → 阻止执行，返回可操作错误
  （配合 agent_node 的工具失败反思机制，引导 LLM 换策略而非盲目重试）

会话隔离：contextvars（任务隔离，多会话并发安全），
生命周期由 agent_node 管理（set_current_guard / 结束时置 None）。
"""
import contextvars
import json
from typing import Any, Dict, Optional

# 相同签名的调用次数阈值（对齐 Gemini 规则：相同参数最多 2 次，第 3 次拦截）
DUPLICATE_CALL_THRESHOLD = 3
# 长字符串参数截断长度：只取头部代表意图（防大 content 淹没签名，且分段写入不误伤）
_SIGNATURE_STR_MAX = 200


class LoopGuardState:
    """会话级工具调用签名计数"""

    def __init__(self) -> None:
        self._counts: Dict[str, int] = {}

    def check_and_record(self, tool_name: str, arguments: Dict[str, Any]) -> Optional[str]:
        """登记一次调用；若该签名已达阈值，返回拦截错误消息，否则返回 None"""
        sig = _call_signature(tool_name, arguments)
        count = self._counts.get(sig, 0) + 1
        self._counts[sig] = count
        if count >= DUPLICATE_CALL_THRESHOLD:
            return (
                f"检测到重复工具调用：{tool_name} 已用相同参数执行 {count} 次，疑似陷入循环。"
                "请停止重复该调用，改用不同参数 / 不同工具，或先读取新信息重新规划后再继续。"
            )
        return None


def _normalize(value: Any) -> Any:
    """规范化参数值：dict 稳定排序 + 长字符串截断（保证签名可复现）"""
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in sorted(value.items(), key=lambda x: x[0])}
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    if isinstance(value, str) and len(value) > _SIGNATURE_STR_MAX:
        return value[:_SIGNATURE_STR_MAX]
    return value


def _call_signature(tool_name: str, arguments: Dict[str, Any]) -> str:
    """生成调用签名：tool_name + 规范化参数 JSON"""
    norm = _normalize(arguments)
    return f"{tool_name}|{json.dumps(norm, ensure_ascii=False, sort_keys=True, default=str)}"


_guard_ctx: "contextvars.ContextVar[Optional[LoopGuardState]]" = contextvars.ContextVar(
    "tool_loop_guard", default=None
)


def set_current_guard(state: Optional[LoopGuardState]) -> None:
    """注册 / 注销会话级循环守卫（agent_node 生命周期管理）"""
    _guard_ctx.set(state)


def get_current_guard() -> Optional[LoopGuardState]:
    """获取当前会话的循环守卫（无会话时为 None）"""
    return _guard_ctx.get()

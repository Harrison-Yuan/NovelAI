"""工具循环守卫 — 重复调用检测（防死循环，对齐 2026 业界实践）

死循环的核心特征：agent 反复调用"相同工具 + 相同参数"而不产生实质进展
（Claude Code #6004 真实事故：反复 read 同一批文件、反复触发压缩、永不前进）。

实现：在 registry.execute 统一入口对每次调用做签名计数
- 签名 = tool_name + 规范化参数（dict 稳定排序 / 长字符串折成"头部+长度+全文摘要"）
- 相同签名 ≥ 3 次 → 阻止执行，返回可操作错误
  （配合 agent_node 的工具失败反思机制，引导 LLM 换策略而非盲目重试）

**只读工具不进这道闸**，见 repeats_are_harmless。

会话隔离：contextvars（任务隔离，多会话并发安全），
生命周期由 agent_node 管理（set_current_guard / 结束时置 None）。
"""
import contextvars
import hashlib
import json
from typing import Any, Dict, Optional, TYPE_CHECKING

from app.tools.base import RiskLevel, ToolCategory

if TYPE_CHECKING:
    from app.tools.base import Tool

# 相同签名的调用次数阈值（对齐 Gemini 规则：相同参数最多 2 次，第 3 次拦截）
DUPLICATE_CALL_THRESHOLD = 3
# 长字符串只保留这么长的头部用于人读签名，其余压成摘要。
# ⚠️ 头部**不能单独**当判据：那会把"同前缀、不同内容"折成同一个签名，见 _normalize。
_SIGNATURE_STR_MAX = 200

# 再调一次不会产生任何副作用的分类
_READ_CATEGORIES = frozenset({ToolCategory.READ, ToolCategory.INSPECT, ToolCategory.SEARCH})


def repeats_are_harmless(tool: "Tool") -> bool:
    """这个工具用**完全相同的参数**再调一次，会不会造成损害？

    守卫要拦的是"反复应用同一个改动"（double-apply）和"反复触发同一个流程"，
    不是"反复读同一份东西"。而重复调用读工具不但无害，有好几种正是设计好的用法：

      - `index_status()`：**没有参数**，签名恒定 ⇒ 按旧判据同一会话里第 3 次起
        这个工具永久不可用。而它的说明正写着"跨章分析前调用"，且 `extract_chapter_l1`
        补完索引之后必须再查一次才能确认补齐 —— 重查是它的正常用法。
      - `deslop_chapter(chapter_id)`：按报告改完，拿同样参数复验一遍，这是它唯一的
        正确闭环。
      - `read_file(path, offset, limit)`：期间作者或别的工具动过盘，重读同一份。

    读工具真的 loop 起来，代价只是浪费一轮 —— 那由轮次安全网兜，不该由这里承担。
    harness 对此的态度更彻底：重复检测 **advisory, not veto**，连拦都不拦
    （dsh-repeat-tool-reminder：明确写了"升级到 blocking 未实现"）。

    判据要 category 与 risk_level **两条独立信号同时说"无害"**才算无害：
    只声明了 READ 类却把风险标在 MEDIUM/HIGH 的工具，照样留在守卫里。
    """
    return tool.category in _READ_CATEGORIES and tool.risk_level == RiskLevel.LOW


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
    """规范化参数值：dict 稳定排序 + 长字符串折成定长摘要（保证签名可复现）

    这道闸的判据写在阈值注释里：**相同参数**最多 2 次。所以"同前缀但内容不同"
    的两份参数必须是两个签名 —— 旧的实现只取头部 200 字，把下面两种正当用法
    判成了循环，且都在第 3 次 CONFLICT 掉：

      - `write_file` 分段写同一章：每段都是全量覆盖，头部自然一样，差别全在尾部。
      - `spawn_subagent` 一轮并行发三个 task：模板一样的委派（"为第N章写X视角，
        先读……，产出……"）前 200 字完全重合是常态，而这三件事并不相同。
        这条尤其糟 —— 工具自己的说明正推荐"同一轮并行发出多个"。

    摘要取全文而非尾部：模型反复微调尾部重试时（改了又改回去）也各自是不同签名，
    这与"相同参数"的字面判据一致。真要靠近似重复拦循环，这里拦不住（改一个字符
    就绕过），那由轮次安全网与成本熔断承担 —— 与 repeats_are_harmless 的口径一致。
    """
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in sorted(value.items(), key=lambda x: x[0])}
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    if isinstance(value, str) and len(value) > _SIGNATURE_STR_MAX:
        digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:12]
        return f"{value[:_SIGNATURE_STR_MAX]}<{len(value)}:{digest}>"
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

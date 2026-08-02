"""TrajectoryRecorder — Agent 轨迹记录器（对齐 trae-agent 的 TrajectoryRecorder）

功能：
- 全量记录 LLM 交互（输入消息、响应、token 用量、工具调用）
- 全量记录 Agent 步骤（状态、工具执行、结果、错误）
- 每次事件后实时落盘 JSON（执行中断不丢失）

存储路径：{project_path}/.novelai/agent/trajectories/trajectory_{session_id}_{ts}.json

设计原则（对齐 trae-agent）：
- 透明度：agent 的每次 LLM 决策与工具调用都有完整回放档案
- 实时持久化：每个事件写入后立即落盘，中断不丢失
- 体积控制：长内容头尾保留 + 中间省略，避免轨迹文件膨胀
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 单条消息/响应内容的最大记录长度（控制轨迹文件体积）
_CONTENT_MAX_CHARS = 2000
# 工具结果最大记录长度
_TOOL_RESULT_MAX_CHARS = 1500


def _clip(text: Any, limit: int = _CONTENT_MAX_CHARS) -> str:
    """裁剪文本到限制长度（保留头尾）"""
    if text is None:
        return ""
    s = str(text)
    if len(s) <= limit:
        return s
    half = limit // 2
    return f"{s[:half]}\n...[中间省略 {len(s) - limit} 字符]...\n{s[-half:]}"


def _msg_summary(msg: Any) -> Dict[str, Any]:
    """将消息转为可序列化摘要（支持 dict 和 LLMMessage）"""
    if isinstance(msg, dict):
        entry: Dict[str, Any] = {
            "role": msg.get("role", ""),
            "content": _clip(msg.get("content", "")),
        }
        tool_calls = msg.get("tool_calls")
        if tool_calls:
            entry["tool_calls"] = [
                {
                    "id": tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", None),
                    "name": (tc.get("function", {}).get("name")
                             if isinstance(tc, dict) and isinstance(tc.get("function"), dict)
                             else getattr(tc, "name", "")),
                    "arguments": _clip((tc.get("function", {}).get("arguments", "")
                                        if isinstance(tc, dict) and isinstance(tc.get("function"), dict)
                                        else json.dumps(getattr(tc, "arguments", {}), ensure_ascii=False)),
                                       1000),
                }
                for tc in tool_calls
            ]
        return entry
    # LLMMessage / 其他对象
    return {
        "role": getattr(msg, "role", ""),
        "content": _clip(getattr(msg, "content", "")),
        "tool_call_id": getattr(msg, "tool_call_id", None),
    }


class TrajectoryRecorder:
    """Agent 轨迹记录器"""

    def __init__(self, trajectories_dir: Path):
        self._dir = trajectories_dir
        self._data: Dict[str, Any] = {}
        self._path: Optional[Path] = None
        self._active = False

    # ── 生命周期 ──

    def start_recording(self, session_id: str, task: str, model: str = "", provider: str = "") -> None:
        """开始记录（新任务）"""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._dir.mkdir(parents=True, exist_ok=True)
        self._path = self._dir / f"trajectory_{session_id}_{ts}.json"
        self._data = {
            "session_id": session_id,
            "task": _clip(task, 500),
            "model": model,
            "provider": provider,
            "start_time": datetime.now().isoformat(),
            "end_time": None,
            "success": None,
            "final_result": None,
            "tool_call_count": 0,
            "llm_interactions": [],
            "agent_steps": [],
        }
        self._active = True
        self._save()

    def finalize_recording(self, success: bool, final_result: str = "", tool_call_count: int = 0) -> None:
        """结束记录"""
        self._data["success"] = success
        self._data["final_result"] = _clip(final_result, 4000)
        self._data["end_time"] = datetime.now().isoformat()
        self._data["tool_call_count"] = tool_call_count
        self._active = False
        self._save()

    # ── 记录 LLM 交互 ──

    def record_llm_interaction(self, messages: List[Any],
                               response: Any, tools: List[Dict],
                               round_num: Optional[int] = None) -> None:
        """记录一轮 LLM 调用（输入消息 + 响应 + token 用量 + 工具调用）

        Args:
            messages: 输入消息列表
            response: LLM 响应
            tools: 可用工具 schema 列表
            round_num: 可选轮次号——客户端层下沉记录时无轮次上下文（对齐 trae-agent）
        """
        tool_calls = getattr(response, "tool_calls", None)
        entry: Dict[str, Any] = {
            "round": round_num,
            "timestamp": datetime.now().isoformat(),
            "input_messages": [_msg_summary(m) for m in messages],
            "tools_available": [
                (t.get("function", {}).get("name") if isinstance(t, dict) else "")
                for t in tools
            ],
            "response": {
                "content": _clip(getattr(response, "content", "")),
                "reasoning_content": _clip(getattr(response, "reasoning_content", ""), 1000),
                "finish_reason": getattr(response, "finish_reason", None),
                "usage": {
                    "prompt_tokens": getattr(response, "prompt_tokens", None),
                    "completion_tokens": getattr(response, "completion_tokens", None),
                    "cache_hit_tokens": getattr(response, "cache_hit_tokens", None),
                    "cache_miss_tokens": getattr(response, "cache_miss_tokens", None),
                },
                "tool_calls": [
                    {
                        "name": tc.name,
                        "arguments": _clip(json.dumps(tc.arguments, ensure_ascii=False), 1000),
                    }
                    for tc in tool_calls
                ] if tool_calls else None,
            },
        }
        self._data["llm_interactions"].append(entry)
        self._save()

    # ── 记录 Agent 步骤 ──

    def record_agent_step(self, state: str,
                          tool_calls: Optional[List[Dict]] = None,
                          tool_results: Optional[List[Dict]] = None,
                          error: str = "",
                          round_num: Optional[int] = None) -> None:
        """记录一个 Agent 步骤（工具执行前后，对齐 trae-agent record_agent_step）

        Args:
            state: 步骤状态（executing/reflecting/completed 等）
            tool_calls: 本轮工具调用列表
            tool_results: 工具执行结果列表（含耗时 duration_ms）
            error: 错误信息
            round_num: 可选轮次号——工具系统层下沉记录时无轮次上下文，用自增 step_number 索引
        """
        entry: Dict[str, Any] = {
            "step_number": len(self._data["agent_steps"]) + 1,
            "round": round_num,
            "timestamp": datetime.now().isoformat(),
            "state": state,
            "tool_calls": tool_calls,
            "tool_results": tool_results,
            "error": _clip(error, 1000) if error else None,
        }
        self._data["agent_steps"].append(entry)
        self._save()

    # ── 持久化 ──

    def _save(self) -> None:
        """落盘（每次记录后，防中断丢失）"""
        if not self._path:
            return
        try:
            self._path.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as e:
            logger.warning(f"轨迹落盘失败: {e}")


# ═══════════════════════════════════════════════════════════
# 当前 recorder 注册（供工具系统层下沉埋点）
# ═══════════════════════════════════════════════════════════
# 对齐 trae-agent：工具执行步骤统一在工具系统层记录，覆盖所有调用入口。
# agent_node 在会话生命周期内 set_current_recorder()，registry.execute()
# 通过 get_current_recorder() 获取并记录——工具执行不再依赖 agent 循环埋点。
# 使用 contextvars 实现 asyncio 任务隔离，多会话并发互不干扰。

import contextvars

_current_recorder: "contextvars.ContextVar[Optional[TrajectoryRecorder]]" = contextvars.ContextVar(
    "trajectory_recorder", default=None
)


def set_current_recorder(recorder: Optional[TrajectoryRecorder]) -> None:
    """注册当前会话的轨迹记录器（agent_node 生命周期内有效，任务隔离）"""
    _current_recorder.set(recorder)


def get_current_recorder() -> Optional[TrajectoryRecorder]:
    """获取当前会话的轨迹记录器（供工具系统层埋点使用）"""
    return _current_recorder.get()

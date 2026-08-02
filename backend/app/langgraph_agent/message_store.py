"""会话级消息链仓库 — 链完整性由单一管理方保证（对齐 trae 消息下沉思想）

背景：agent_node 此前在循环多处散落 append 消息（dict 与 Message 对象混用），
链的「assistant 声明 tool_calls → tool 结果配对」依赖人肉遵守，曾导致
DeepSeek 400（反思消息插入 tool 结果之间破坏配对）。

设计（对齐 trae：链完整性由管理方保证，调用方只提交增量意图）：
- 统一 dict 存储（API 格式），消除 dict / Message 对象混用
- 配对操作原子化：append_assistant_tool_round() 与 append_tool_result()
  成对生成 assistant 声明与 tool 响应，杜绝"声明了但没有响应"的孤儿
- 全量视图 get_all() 供压缩 / 净化 / 调试——保留我们强于 trae 的上下文管理优势
  （trae 客户端自持历史导致压缩困难；我们全量可见可压缩可净化）
- 实例由 agent_node 每次调用创建（局部变量），无全局状态、天然会话隔离
"""
from typing import Any, Dict, List, Optional


def _to_dict(msg: Any) -> Dict[str, Any]:
    """统一为 API 格式 dict：dict 透传，pydantic Message 转 dict"""
    if isinstance(msg, dict):
        return msg
    if hasattr(msg, "model_dump"):
        d = msg.model_dump(exclude_none=True)
        # Message 无 tool_calls 字段，但保险起见保留
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            d["tool_calls"] = msg.tool_calls
        return d
    return {"role": getattr(msg, "role", "user"), "content": getattr(msg, "content", "")}


class MessageStore:
    """会话级消息链仓库

    职责：
    - 唯一持有当前工具循环的消息链（统一 dict 格式）
    - 提供原子化配对追加（assistant tool_calls 声明 与 tool 结果必须成对）
    - 全量视图供压缩 / 净化 / LLM 调用 / 历史构建
    """

    def __init__(self) -> None:
        self._messages: List[Dict[str, Any]] = []

    def reset(self, messages: List[Any]) -> None:
        """整体替换消息链（初始构建 / 压缩 / 净化后回写）"""
        self._messages = [_to_dict(m) for m in messages]

    def get_all(self) -> List[Dict[str, Any]]:
        """返回完整消息链副本（供压缩 / 净化 / LLM 调用）"""
        return list(self._messages)

    def append(self, msg: Any) -> None:
        """追加单条消息（user / assistant 纯文本 / tool 结果）"""
        self._messages.append(_to_dict(msg))

    def extend(self, msgs: List[Any]) -> None:
        """批量追加（本轮工具结果之后的注入消息）"""
        self._messages.extend(_to_dict(m) for m in msgs)

    def append_assistant_tool_round(
        self,
        content: str,
        tool_calls: List[Dict[str, Any]],
        reasoning_content: str = "",
    ) -> None:
        """原子化追加 assistant 工具声明轮（含 reasoning_content 回传）

        DeepSeek V4 官方要求：工具调用轮次的 reasoning_content 必须回传 API，
        否则后续工具决策轮缺少思考上下文。仅工具调用轮回传。
        """
        msg: Dict[str, Any] = {"role": "assistant", "content": content, "tool_calls": tool_calls}
        if reasoning_content:
            msg["reasoning_content"] = reasoning_content
        self._messages.append(msg)

    def append_tool_result(self, tool_call_id: str, content: str) -> None:
        """原子化追加工具响应（tool_call_id 必须匹配上一条 assistant 声明的 id）"""
        self._messages.append({"role": "tool", "content": content, "tool_call_id": tool_call_id})

    def __len__(self) -> int:
        return len(self._messages)

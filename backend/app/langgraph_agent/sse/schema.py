"""
SSE 事件统一协议定义 — 精简版

设计哲学：工具调用退化为底层数据事件，用户和模型始终处于单线程流畅对话中。
事件类型：
- content: 最终回复正文（用户可见，流式追加）
- thought: 模型推理过程（独立通道，前端折叠展示，不混入正文）
- done: 会话结束标记
推理与回复在协议层分离（对齐 Anthropic thinking block / DeepSeek reasoning_content 最佳实践），
前端按事件类型渲染，不做文本正则反解。
"""

from typing import Dict, Any, List, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime


# ==================== 事件类型定义 ====================

EventType = Literal[
    "content",         # 最终回复正文（流式追加）
    "thought",         # 模型推理过程（独立通道）
    "notice",          # 系统提示（主题分档：budget/overflow/handoff/limit/quality/failure/info）
    "done",            # ✅ 会话结束标记
]


# ==================== SSE 事件基础模型 ====================

class SSEEvent(BaseModel):
    type: EventType
    content: str = Field(..., description="事件内容（正文流式追加 / 推理文本）")
    is_streaming: bool = Field(True, description="是否正在流式推送")
    is_final: bool = Field(False, description="是否为最后一块")

    # 🔽 内嵌的底层操作信息（前端不主动展示，仅用于触发副作用）
    called_tools: Optional[List[Dict[str, Any]]] = Field(
        default=None, description="本轮执行的工具列表（内嵌，不展示）"
    )
    actions: Optional[List[Dict[str, str]]] = Field(
        default=None,
        description="需要触发的副作用（如刷新章节列表），action.type ∈ "
                    "[chapter_saved, proposal_pending]。"
                    "proposal_pending 表示该章有待审改动，值都在提案接口里取，不塞进事件。",
    )

    # 🔽 思考步骤归属：Agent tool loop 轮次（1-based），用于前端按轮组织思考卡片
    round: Optional[int] = Field(
        default=None, description="tool loop 轮次（1-based），thought 事件与 called_tools 借此归属到同一思考步骤"
    )

    # 🔽 该轮阶段性结论：查了什么 → 得到什么 → 进展到哪 → 下一步做什么
    # 由 LLM 在 tool_calls 消息的 content 中按【阶段结论】标记输出，后端透传
    conclusion: Optional[str] = Field(
        default=None, description="该轮阶段性结论（查询内容、结果、进展与下一步动作）"
    )

    # 🔽 系统提示类别（仅 type="notice" 有值）—— 记"这件事是什么"，不记"多严重"
    kind: Optional[str] = Field(
        default=None,
        description="notice 主题：budget | overflow | handoff | limit | quality | failure | info",
    )

    # 🔽 会话级 Token 统计（流结束时推送，前端用于展示消耗）
    stats: Optional[Dict[str, Any]] = Field(
        default=None, description="会话级 token 统计：{tokens, prompt_tokens, completion_tokens, cache_hit_rate, tokens_saved}"
    )

    # 会话元数据
    session_id: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())

    class Config:
        json_schema_extra = {
            "example": {
                "type": "content",
                "content": "好的，我已经完成了第五章的修改...",
                "is_streaming": True,
                "is_final": False,
                "called_tools": [
                    {"tool": "read_file", "target": "chapters/chapter_00005_雨夜.md"},
                    {"tool": "write_file", "target": "chapters/chapter_00005_雨夜.md", "word_count": 1234}
                ],
                # actions 里的 chapter_id 一律是规范标识（5 位零填充）。
                # 前端拿它当不透明键用；写成 "chapter_005" 这种示例形态会被照着模仿。
                "actions": [{"type": "chapter_saved", "chapter_id": "chapter_00005"}],
                "session_id": "session_123",
                "timestamp": "2024-01-20T10:30:00"
            }
        }


# ==================== 事件构建器 ====================

class SSEEventBuilder:
    """SSE 事件构建器"""

    @staticmethod
    def content(
        content: str,
        is_streaming: bool = True,
        is_final: bool = False,
        called_tools: Optional[List[Dict[str, Any]]] = None,
        actions: Optional[List[Dict[str, str]]] = None,
        stats: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
        round: Optional[int] = None,
        conclusion: Optional[str] = None,
    ) -> SSEEvent:
        """构建正文内容事件"""
        return SSEEvent(
            type="content",
            content=content,
            is_streaming=is_streaming,
            is_final=is_final,
            called_tools=called_tools or None,
            actions=actions or None,
            stats=stats or None,
            session_id=session_id,
            round=round,
            conclusion=conclusion,
        )

    @staticmethod
    def thought(
        content: str,
        is_streaming: bool = True,
        is_final: bool = False,
        session_id: Optional[str] = None,
        round: Optional[int] = None,
    ) -> SSEEvent:
        """构建推理过程事件（独立通道，不混入正文）"""
        return SSEEvent(
            type="thought",
            content=content,
            is_streaming=is_streaming,
            is_final=is_final,
            session_id=session_id,
            round=round,
        )

    @staticmethod
    def notice(
        text: str,
        kind: str = "info",
        session_id: Optional[str] = None,
    ) -> SSEEvent:
        """构建系统提示事件。

        与 content 的区别不是"格式不同"，而是**说话人不同**：content 是模型在回答，
        notice 是系统在说话（轮次预警、成本熔断、压缩告知、失败、审计发现）。
        两者混在一个通道里时，前端按 round 排序会把无轮的 notice 顶到整条链最前，
        作者读到的顺序与真实发生顺序相反。
        """
        return SSEEvent(
            type="notice",
            content=text,
            kind=kind,
            is_streaming=False,
            is_final=False,
            session_id=session_id,
        )

    @staticmethod
    def done(
        session_id: Optional[str] = None,
    ) -> SSEEvent:
        """构建会话结束事件"""
        return SSEEvent(
            type="done",
            content="",
            is_streaming=False,
            is_final=True,
            session_id=session_id,
        )


# ==================== 辅助函数 ====================

def format_sse_message(event: SSEEvent) -> str:
    """将 SSEEvent 格式化为 SSE 协议字符串"""
    import json
    json_str = event.model_dump_json(exclude_none=True)
    return f"event: {event.type}\ndata: {json_str}\n\n"

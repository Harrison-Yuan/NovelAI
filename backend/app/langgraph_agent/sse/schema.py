"""
SSE 事件统一协议定义 —— 四条车道各归其位

设计哲学：**UI 是事件流的可重放投影**（对齐 deepseek-harness），
所以这里只有两类帧：
- `process`：**投影节点**的增量补丁，由 `transcript.Projector` 从事件流折出来。
  "干了什么 / 正在干什么 / 接下来干什么"三条车道都在里面。
- `content` / `thought`：模型正在逐字生成的**预览文本**（尚未尘埃落定的那一格）。
  它不是事实 —— 事实是 `assistant/attempt` / `assistant/message`，
  落地时前端用同一个 node_id 覆盖预览，所以"看着不一样"这件事结构上不会发生。
- `done`：会话结束。

事件类型曾长期只有 content / thought / done 三种，于是所有别的东西都被塞进
content 的字段里（called_tools / conclusion / 无轮的 system 话术），
前端只能靠猜 —— P1/P3/P8/P12 全是这一个原因的四种表现。
"""

from typing import Dict, Any, List, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime


# ==================== 事件类型定义 ====================

EventType = Literal[
    "process",         # ✅ 投影节点增量（done / now / next 三条车道）
    "content",         # 正文预览（流式追加，最终被 assistant/message 覆盖）
    "thought",         # 推理预览（流式追加，最终被 assistant/attempt 覆盖）
    "notice",          # 系统提示（过渡期保留；投影的 NoticeNode 落地后删除）
    "done",            # ✅ 会话结束标记
]


# ==================== SSE 事件基础模型 ====================

class SSEEvent(BaseModel):
    type: EventType
    # 过渡期的 notice/process 帧没有文本，content 因此从必填改为可空。
    # 若强行让 process 也塞一段文本进 content，等于逼它"自己讲一遍节点里有什么" ——
    # 而"后端已经知道的绝不让模型（或任何一层）转述"正是本次重构的立身原则。
    content: str = Field("", description="预览文本（仅 content / thought / notice 帧有值）")
    is_streaming: bool = Field(True, description="是否正在流式推送")
    is_final: bool = Field(False, description="是否为最后一块")

    # 🔽 投影增量（仅 type="process"）。形状 = transcript.patch_to_dict()，
    # 与 GET /transcript 的响应同一套字段清单（那份序列化就在同一个模块里）。
    patch: Optional[Dict[str, Any]] = Field(
        default=None, description="TurnPatch 的 JSON 形态：{turn, nodes, goal, answer, ...}"
    )

    # 🔽 需要触发的副作用（如刷新章节列表）。
    # 它表达的是"磁盘上的东西变了，去重读"，不是"过程长什么样" ——
    # 过程那一半已经由 ToolNode(kind/locations) 承载，这里不再重复。
    actions: Optional[List[Dict[str, str]]] = Field(
        default=None,
        description="action.type ∈ [chapter_saved, proposal_pending]。"
                    "proposal_pending 表示该章有待审改动，值都在提案接口里取，不塞进事件。",
    )

    # 🔽 轮次坐标：**由事件流自己盖章**（见 service 里的 _coordinates），
    # 不由调用方传 —— 以前 push_content 可以带 round 也可以不带，
    # 不带的就是 P3（无轮的话术被排到整条链最前），带的又常与事件流那份不一致。
    turn: Optional[int] = Field(default=None, description="用户轮序号（1-based）")
    step: Optional[int] = Field(default=None, description="工具轮序号（1-based）；曾用名 round")

    # 注意：这里曾有 `round` 与 `called_tools`。
    # `round` 改名 `step` 是因为它和事件流里那个字段本来就是同一个数，
    # 两个名字就会长出两套解释（P2 的"前端 ?? 0 / 后端 or 1"）。
    # `called_tools` 删除是因为它转述了 tool/call + tool/result 已经记下的东西。
    # 也曾有 `conclusion`（模型按【阶段结论】标记输出、后端 rfind 反解）——
    # 实测命中率 33.9%，整条链路已删，理由见 docs/transcript-projection.md §4.2 / §6.4。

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
                "type": "process",
                "patch": {
                    "turn": 1,
                    "seq": 42,
                    "nodes": [{
                        "node_type": "tool", "node_id": "tool:call_abc",
                        "call_id": "call_abc", "name": "write_file",
                        "kind": "edit", "headline": "改了 第5章《雨夜》",
                        "state": "ok", "locations": ["chapters/chapter_00005_雨夜.md"],
                    }],
                },
                "session_id": "session_123",
                "timestamp": "2026-09-06T10:30:00",
            }
        }


# ==================== 事件构建器 ====================

class SSEEventBuilder:
    """SSE 事件构建器"""

    @staticmethod
    def process(
        patch: Dict[str, Any],
        session_id: Optional[str] = None,
    ) -> SSEEvent:
        """投影增量帧 —— done / now / next 三条车道都走这一条。"""
        return SSEEvent(
            type="process",
            patch=patch,
            is_streaming=True,
            session_id=session_id,
        )

    @staticmethod
    def content(
        content: str,
        is_streaming: bool = True,
        is_final: bool = False,
        actions: Optional[List[Dict[str, str]]] = None,
        stats: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
        turn: Optional[int] = None,
        step: Optional[int] = None,
    ) -> SSEEvent:
        """正文预览帧"""
        return SSEEvent(
            type="content",
            content=content,
            is_streaming=is_streaming,
            is_final=is_final,
            actions=actions or None,
            stats=stats or None,
            session_id=session_id,
            turn=turn,
            step=step,
        )

    @staticmethod
    def thought(
        content: str,
        is_streaming: bool = True,
        is_final: bool = False,
        session_id: Optional[str] = None,
        turn: Optional[int] = None,
        step: Optional[int] = None,
    ) -> SSEEvent:
        """推理预览帧（独立通道，不混入正文）"""
        return SSEEvent(
            type="thought",
            content=content,
            is_streaming=is_streaming,
            is_final=is_final,
            session_id=session_id,
            turn=turn,
            step=step,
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

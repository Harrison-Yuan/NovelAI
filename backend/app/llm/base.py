"""
LLM 提供商基类（Seam Definition 层）

对齐 DeepSeek Harness 的 seam 三件套：
- **Definition**（本文件）：LLMProvider 抽象接口 + 统一后处理管道
- **Provider**（deepseek.py / openai.py / 未来 qwen 等）：只做协议层适配
- **Consumer**（agent_node 等）：通过 get_llm_provider 获取，不感知具体提供商

统一后处理 `_finalize_response`（所有 Provider 共享，杜绝补偿逻辑复制）：
1. 响应净化（response_cleaner.clean：虚构 XML / 思考标签 / 无意义开头）
2. Token 统计 + 成本换算（token_tracker）
3. 会话事件流埋点（llm/request + llm/response，唯一事实源）
4. 轨迹派生（由事件流提供）

Provider 职责边界：
- 请求构造（messages → API payload，含工具 schema）
- 流式响应解析（SSE → content / reasoning / tool_calls / usage）
- 提供商专属怪癖的**本地**修复（仅当协议层无法通用时）
"""
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any, AsyncGenerator
from pydantic import BaseModel


class Message(BaseModel):
    """消息模型"""
    role: str  # system, user, assistant, tool
    content: str
    tool_call_id: Optional[str] = None  # 用于 tool 消息


class ToolCall(BaseModel):
    """工具调用"""
    id: str
    name: str
    arguments: Dict[str, Any]


class LLMResponse(BaseModel):
    """LLM 响应"""
    content: str
    tool_calls: Optional[List[ToolCall]] = None
    finish_reason: Optional[str] = None
    # 🔥 Token 统计
    tokens_used: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0
    # 🔥 DeepSeek V4 思考模式：思维链内容
    reasoning_content: str = ""


class ContextOverflowError(Exception):
    """请求超出模型的上下文窗口。

    这是唯一一类**可以自己救自己**的 provider 失败：把消息链压小一点再发一次，大概率
    就成了，而不是等网络好转或让用户重述需求。所以它必须能被 isinstance 判出来 ——
    所有 HTTP 失败过去都收敛成 `Exception("API 返回错误: 400: {body}")`，对用户够用，
    对上层却是聋的，而 400 里"超长"又最容易和"参数非法""内容审查"混成一团。
    """

    def __init__(self, message: str, *, status_code: int = 400, body: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


# 各家把"超长"说成什么。小写字面量匹配，刻意不用正则。
_OVERFLOW_MARKERS = (
    "context_length_exceeded",
    "context length",
    "maximum context",
    "too many tokens",
    "input tokens exceed",
    "reduce the length",
    "prompt is too long",
)


def looks_like_context_overflow(status_code: int, body: str) -> bool:
    """这个错误到底是"超长"，还是"参数非法/内容审查"？只有前者值得压缩重试。

    锁死在 400：401/403/429 的正文里偶然出现这些词也不该触发压缩。措辞判断本身偏宽松
    是有意的 —— 误判的代价是白花一次压缩、再撞一次同样的 400（行为与今天一致），
    漏判的代价是用户看到一句不透明的报错、任务就地停下。两边不对称。
    """
    if status_code != 400:
        return False
    low = (body or "").lower()
    return any(marker in low for marker in _OVERFLOW_MARKERS)


def context_overflow_error(
    status_code: int, body: str
) -> Optional[ContextOverflowError]:
    """是超长就给出类型化错误；不是就返回 None，让调用方按原路径处理。"""
    if not looks_like_context_overflow(status_code, body):
        return None
    return ContextOverflowError(
        f"上下文已超出模型窗口（HTTP {status_code}）。",
        status_code=status_code,
        body=(body or "")[:300],
    )


class LLMProvider(ABC):
    """LLM 提供商基类（Seam Definition）

    Provider 只需实现协议适配（chat / stream_chat / stream_chat_with_tools），
    通用的响应净化、token 统计、事件流埋点由 `_finalize_response` 统一完成。
    """

    # Provider 能力声明（Seam 契约的一部分）
    supports_tools: bool = False            # 是否支持 function calling
    supports_streaming: bool = True         # 是否支持流式
    supports_reasoning: bool = False        # 是否返回 reasoning_content（思考链）
    supports_prefix_cache: bool = False     # 是否支持自动前缀缓存

    def __init__(self, api_key: str, model: str, **kwargs):
        self.api_key = api_key
        self.model = model
        self.kwargs = kwargs
        # 流式调用的结构化结果（Provider 在流结束时设置，Consumer 直接访问）
        self._stream_result = LLMResponse(content="")

    # ── 协议层抽象 ──

    @abstractmethod
    async def chat(
        self,
        messages: List[Message],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> LLMResponse:
        """聊天完成"""
        pass

    @abstractmethod
    async def stream_chat(
        self,
        messages: List[Message],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """流式聊天完成"""
        pass

    async def chat_with_tools(
        self,
        messages: List[Message],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> LLMResponse:
        """
        带工具调用的聊天完成（非流式）

        Provider 可覆写；默认退化为 chat（不支持工具时）。
        """
        return await self.chat(messages, temperature, max_tokens, **kwargs)

    async def stream_chat_with_tools(
        self,
        messages: List[Message],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """
        流式聊天 + 工具调用。yield "#reasoning ..." / "#content ..." 前缀文本。
        流结束后通过 self._stream_result 获取结构化结果。

        基类提供默认实现：退化为 stream_chat（Provider 不实现时）。
        """
        async for chunk in self.stream_chat(messages, temperature, max_tokens, **kwargs):
            yield "#content" + chunk

    # ── 统一后处理管道（所有 Provider 共享）──

    def _finalize_response(
        self,
        messages: List[Any],
        content: str,
        finish_reason: Optional[str],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_calls: Optional[List[ToolCall]] = None,
        reasoning_content: str = "",
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cache_hit_tokens: int = 0,
        cache_miss_tokens: int = 0,
        record_tokens: bool = True,
    ) -> LLMResponse:
        """统一后处理：净化 + token 统计 + 事件流埋点

        所有 Provider 的响应必须经过此方法，保证：
        1. 响应净化（虚构 XML / 思考标签 / 无意义开头）
        2. Token 成本记账（token_tracker + 缓存统计）
        3. 会话事件流埋点（llm/request + llm/response，唯一事实源）

        record_tokens=False：记账已在别处完成，这里传入的同一份 usage 只用于
        构造响应对象与事件流埋点，不得再次累加。流式路径就是这种情况——
        它在 chunk 循环内按 usage 记过账，若此处再传 0，事件流里的单轮用量
        就永远是 0（此前 llm/response.usage 全 0 的根因）。
        """
        from app.llm.response_cleaner import clean as clean_response
        from app.llm.token_tracker import get_token_tracker, get_current_session
        from app.llm.prompt_cache_utils import record_cache_usage

        # 1. 净化
        cleaned = clean_response(content) if content else ""

        # 2. Token 统计（有 usage 且允许记账时才记）
        session_id = get_current_session()
        if record_tokens and session_id and (
            prompt_tokens or completion_tokens or cache_hit_tokens or cache_miss_tokens
        ):
            record_cache_usage(cache_hit_tokens, cache_miss_tokens)
            get_token_tracker().add_tokens(
                session_id,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cache_hit=cache_hit_tokens,
                cache_miss=cache_miss_tokens,
            )

        response = LLMResponse(
            content=cleaned,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            tokens_used=prompt_tokens + completion_tokens,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cache_hit_tokens=cache_hit_tokens,
            cache_miss_tokens=cache_miss_tokens,
            reasoning_content=reasoning_content,
        )

        # 3. 事件流埋点（唯一事实源）
        try:
            from app.langgraph_agent.event_log import get_current_event_log
            event_log = get_current_event_log()
            if event_log:
                event_log.record_llm_request(messages, tools)
                event_log.record_llm_response(response)
        except Exception:
            pass

        return response

    def get_model(self):
        """获取模型实例（用于 LangChain 集成）"""
        return None

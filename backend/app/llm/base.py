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
    """工具调用

    `arguments_raw` / `arguments_error` 是一对：解析成功时后者为空，前者只是留个底；
    解析失败时**绝不能再把 arguments 伪造成 `{}` 就往下走** —— 那样工具只会说
    "你漏传了必填参数"，而真相可能是参数在半路被截。届时既查不出原因，还会把
    伪造出来的空参数回写进消息链，让模型下一轮以为真是自己忘了。
    """
    id: str
    name: str
    arguments: Dict[str, Any]
    arguments_raw: str = ""
    arguments_error: str = ""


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


class ProviderHTTPError(Exception):
    """厂商以某个 HTTP 状态码拒了这一次请求。

    为什么要有这一只，而不是继续 `Exception(f"API 返回错误: {code}: {body}")`：
    那句话对**人**是够的，对**上层是聋的** —— `model_verification.classify_failure` 判的
    正是"401（key 被拒）/ 402（没钱）/ 400（没这个模型）/ 429（限流）分别是哪一件事"，
    而这几家给的下一步动作完全不同（换 key、充值、换别名、等一会），它自己那段 docstring
    明写着"这几件事不许合成一句话"。上一版那里写着 `except httpx.HTTPStatusError`，
    但 provider 早就把那个异常换成裸 `Exception` 了 ⇒ **那条分支永不可能命中**，
    八档全塌成"验真时撞上一个没预料到的错误"。今天把自定义端点接进验真，才让它成了主路径。

    ⚠️ `str()` 必须与换掉之前**逐字相同**：agent 那一侧有按这句话的文本做判断的路径
    （`ContextOverflowError` 的注释记着 400 里"超长"要与"参数非法"分开那一族），
    改了措辞就是改了契约。它同时是 `Exception` 的子类，所以所有 `except Exception`
    的调用点行为一个字都不变。
    """

    def __init__(self, status_code: int, body: str = ""):
        super().__init__(f"API 返回错误: {status_code}: {body}")
        self.status_code = status_code
        self.body = body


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


class StreamResult:
    """一次流式调用的结构化结果槽位：调用方创建，Provider 在流末尾填入。

    它取代此前挂在 Provider 实例上的 `_stream_result`。实例是按模型名缓存复用的
    （`llm/factory.get_llm_provider`），把结果存在实例上等于把「一次调用」的产物
    存进「一个长命对象」—— 同模型的两次并发流式调用会互相覆盖，后开始的那次读到
    前一次的响应。这个缺陷不依赖任何新架构就能触发：agent 循环已用 `asyncio.gather`
    并行执行同轮工具，任一工具内部再调一次 LLM 即撞上。

    隔离粒度因此从「实例」降到「调用」：槽位随调用创建、随调用销毁，Provider 本身
    不再持有任何跨调用可变状态。
    """

    __slots__ = ("response", "filled")

    def __init__(self) -> None:
        self.response: LLMResponse = LLMResponse(content="")
        self.filled: bool = False

    def fill(self, response: LLMResponse) -> None:
        """Provider 在流末尾写入结构化结果。"""
        self.response = response
        self.filled = True


class LLMProvider(ABC):
    """LLM 提供商基类（Seam Definition）

    Provider 只需实现协议适配（chat / stream_chat / stream_chat_with_tools），
    通用的响应净化、token 统计、事件流埋点由 `_finalize_response` 统一完成。

    实现约定：Provider 不得持有跨调用的可变状态。一次调用的产物要么随返回值走，
    要么随调用方传入的 `StreamResult` 槽位走。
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
        result: Optional[StreamResult] = None,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """流式聊天完成

        `result` 是具名参数：它绝不能随 **kwargs 混进发给服务端的 payload。
        Provider 若不产出结构化结果，可以不填这个槽位（调用方读到的是空响应）。
        """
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
        result: Optional[StreamResult] = None,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """
        流式聊天 + 工具调用。yield "#reasoning ..." / "#content ..." 前缀文本。
        结构化结果写入调用方传入的 `result` 槽位（见 StreamResult）。

        基类提供默认实现：退化为 stream_chat（Provider 不实现时）。
        """
        accumulated = ""
        async for chunk in self.stream_chat(
            messages, temperature, max_tokens, result=result, **kwargs
        ):
            accumulated += chunk
            yield "#content" + chunk
        # Provider 的 stream_chat 若已给出结构化结果（OpenAI 会），沿用它；
        # 没有结果可用时才退化成"把正文原样包一层"。
        if result is not None and not result.filled:
            result.fill(LLMResponse(content=accumulated))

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
            from app.langgraph_agent.run_context import current_prompt_stamp
            event_log = get_current_event_log()
            if event_log:
                event_log.record_llm_request(
                    messages, tools, model=self.model, prompt=current_prompt_stamp()
                )
                event_log.record_llm_response(response)
        except Exception:
            pass

        return response

    def get_model(self):
        """获取模型实例（用于 LangChain 集成）"""
        return None

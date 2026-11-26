"""OpenAI 兼容协议的通用 Provider（Seam Provider 层）。

为什么它和 `deepseek.py` 是两份实现而不是一份继承：DeepSeek 那一份带着厂商专属的
前缀缓存字段（`prompt_cache_hit_tokens`）与思考字段（`reasoning_content`），而这里的
职责是"任何自称 OpenAI 兼容的端点都能发出去"，两边的差异正好落在解析层。harness 也
明确保留了两条结构不同的 adapter，因为它俩要适配的东西确实不同。合成一份的代价是
两边的特例互相污染，而收益只是少一个文件。

这一份多出来的东西是三组**兼容开关**（都来自用户对这条端点的声明，见
`core/model_config.py`）：

· `max_tokens_field` —— 新式端点只认 `max_completion_tokens`，老网关只认 `max_tokens`；
· `system_role` —— 思考型模型的 system 提示要写成 `developer`，很多网关见它就 400；
· `thinking_format` —— `deepseek` 形态用 `thinking: {type}`，别的端点用 `reasoning_effort`。

`stream_options.include_usage` 是本模块自己处理的一个坑：它让我们拿到 token 用量，
但部分网关见到这个字段就 400。所以第一次带它，撞 400 且正文提到了它才去掉重发一次——
这不是"猜"，是照着厂商回的那句话改。
"""
from typing import List, Union, Dict, Any, AsyncGenerator, Optional

import json

import httpx

from app.core.logging_config import get_logger
from app.llm.base import (
    LLMProvider,
    LLMResponse,
    Message,
    ProviderHTTPError,
    StreamResult,
    ToolCall,
    context_overflow_error,
)
from app.llm.deepseek import parse_tool_arguments
from app.llm.retry_utils import retry_async

logger = get_logger(__name__)

#: 流式请求里"要不要 token 用量"的那个字段。撞 400 时可以整格去掉（见模块 docstring）。
_STREAM_USAGE_OPTION = {"include_usage": True}


class OpenAICompatibleProvider(LLMProvider):
    """任何 OpenAI Chat Completions 兼容端点。

    能力声明（`capabilities`）与兼容开关（`compat`）都是**这条端点**的属性，
    由 factory 从模型配置里取来传进来；内置的 OpenAI 别名不传，走类级默认。
    """

    supports_tools: bool = True
    supports_streaming: bool = True
    supports_reasoning: bool = False
    supports_prefix_cache: bool = False

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o",
        base_url: Optional[str] = None,
        capabilities: Optional[Dict[str, Any]] = None,
        compat: Optional[Dict[str, str]] = None,
        **kwargs,
    ):
        super().__init__(api_key, model, **kwargs)
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        caps = capabilities or {}
        # 实例级覆盖类级默认：同一份配置里两个模型可以一个有工具、一个没有
        self.supports_tools = bool(caps.get("supports_tools", self.supports_tools))
        self.supports_reasoning = bool(caps.get("supports_reasoning", self.supports_reasoning))
        self._compat = compat or {}
        self._max_tokens_field = self._compat.get("max_tokens_field", "max_tokens")
        self._system_role = self._compat.get("system_role", "system")
        self._thinking_format = self._compat.get("thinking_format", "")
        # 这条端点在本次进程里已经证明过"不认识 stream_options"（见 `_open_stream`）
        self._stream_usage_unsupported = False

    # ── 请求构造 ──

    @staticmethod
    def _serialize_messages(
        messages: List[Union[Message, Dict[str, Any]]]
    ) -> List[Dict[str, Any]]:
        """统一序列化消息（兼容 dict 与 Message 对象）。"""
        result = []
        for msg in messages:
            if isinstance(msg, dict):
                result.append(dict(msg))
            else:
                item: Dict[str, Any] = {"role": msg.role, "content": msg.content}
                if msg.tool_call_id:
                    item["tool_call_id"] = msg.tool_call_id
                result.append(item)
        return result

    def _messages_payload(self, messages) -> List[Dict[str, Any]]:
        """把 system 提示改成这条端点要求的角色名（`developer` 只在声明了才用）。"""
        api_messages = self._serialize_messages(messages)
        if self._system_role == "developer":
            for item in api_messages:
                if item.get("role") == "system":
                    item["role"] = "developer"
        return api_messages

    def _payload(
        self,
        messages,
        tools: Optional[List[Dict[str, Any]]],
        temperature: float,
        max_tokens: int,
        *,
        stream: bool,
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": self._messages_payload(messages),
            "temperature": temperature,
            self._max_tokens_field: max_tokens,
            **(extra or {}),
        }
        if tools and self.supports_tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if stream:
            payload["stream"] = True
        if self._thinking_format == "deepseek":
            # 这一格的含义是"这条端点用 DeepSeek 那种 thinking 对象，而不是 reasoning_effort"。
            # 作者声明它，通常意味着"这个模型默认会思考，需要显式开启"。
            payload["thinking"] = {"type": "enabled"}
        return payload

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _timeout(self, max_tokens: int) -> float:
        """与 DeepSeek 那份同一套估算：按输出预算给，下限 120 秒、上限 10 分钟。"""
        return min(max(max_tokens / 1000 * 20, 120), 600)

    # ── 非流式 ──

    async def chat(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs,
    ) -> LLMResponse:
        return await self.chat_with_tools(
            messages, tools=None, temperature=temperature, max_tokens=max_tokens, **kwargs
        )

    async def chat_with_tools(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs,
    ) -> LLMResponse:
        payload = self._payload(
            messages, tools, temperature, max_tokens, stream=False, extra=kwargs
        )
        timeout_seconds = self._timeout(max_tokens)

        async def _post_once():
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                    headers=self._headers(),
                    timeout=timeout_seconds,
                )
                resp.raise_for_status()
                return resp.json()

        try:
            data = await retry_async(_post_once)
        except httpx.TimeoutException:
            raise Exception(f"API 调用超时（{timeout_seconds}秒），请稍后重试或减少上下文长度")
        except httpx.HTTPStatusError as e:
            body = (e.response.text or "")[:300]
            logger.error(f"❌ 模型端点 HTTP 错误: {e.response.status_code} - {body}")
            overflow = context_overflow_error(e.response.status_code, body)
            if overflow is not None:
                raise overflow from None
            raise ProviderHTTPError(e.response.status_code, body)

        usage = data.get("usage") or {}
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        content = message.get("content", "") or ""

        tool_calls = None
        if message.get("tool_calls"):
            tool_calls = []
            for tc in message["tool_calls"]:
                function = tc.get("function") or {}
                raw = function.get("arguments", "") or ""
                args, arg_err = parse_tool_arguments(raw)
                if arg_err:
                    logger.warning(f"⚠️ 工具 {function.get('name')} 参数解析失败: {arg_err[:200]}")
                tool_calls.append(
                    ToolCall(
                        id=tc.get("id", ""),
                        name=function.get("name", ""),
                        arguments=args,
                        arguments_raw=raw,
                        arguments_error=arg_err,
                    )
                )

        return self._finalize_response(
            messages=messages,
            content=content,
            finish_reason=choice.get("finish_reason"),
            tools=tools,
            tool_calls=tool_calls,
            reasoning_content=self._reasoning_of(message),
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            cache_hit_tokens=usage.get("prompt_cache_hit_tokens", 0),
            cache_miss_tokens=usage.get("prompt_cache_miss_tokens", usage.get("prompt_tokens", 0)),
        )

    # ── 流式 ──

    async def stream_chat(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        result: Optional[StreamResult] = None,
        **kwargs,
    ) -> AsyncGenerator[str, None]:
        async for chunk in self.stream_chat_with_tools(
            messages,
            tools=None,
            temperature=temperature,
            max_tokens=max_tokens,
            result=result,
            **kwargs,
        ):
            # 没有工具时，思考与正文照样按同一个前缀出流（调用方只认这两个前缀）
            yield chunk

    async def _open_stream(self, payload: Dict[str, Any], timeout_seconds: float):
        """建立流。撞 400 且正文点名 `stream_options` / `usage` 时去掉它重试一次。"""
        async def _once(body: Dict[str, Any]):
            client = httpx.AsyncClient(timeout=timeout_seconds)
            try:
                request = client.build_request(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    json=body,
                    headers=self._headers(),
                )
                resp = await client.send(request, stream=True)
                if resp.status_code >= 400:
                    # stream=True 的响应体是惰性的：先 aread 才读得到 400 的原因
                    try:
                        await resp.aread()
                    except Exception as read_err:  # noqa: BLE001 - 只影响取证
                        logger.warning(f"⚠️ 读取错误响应体失败（仅影响取证）: {read_err}")
                    overflow = context_overflow_error(resp.status_code, resp.text or "")
                    if overflow is not None:
                        raise overflow
                resp.raise_for_status()
                return client, resp
            except Exception:
                await client.aclose()
                raise

        try:
            return await retry_async(lambda: _once(payload))
        except httpx.HTTPStatusError as e:
            text = (e.response.text or "").lower()
            if (
                e.response.status_code == 400
                and not self._stream_usage_unsupported
                and ("stream_options" in text or "include_usage" in text)
            ):
                self._stream_usage_unsupported = True
                retry_payload = dict(payload)
                retry_payload.pop("stream_options", None)
                logger.info("🔁 这条端点不认 stream_options，去掉后重试一次（本进程内记住）")
                return await retry_async(lambda: _once(retry_payload))
            raise

    async def stream_chat_with_tools(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        result: Optional[StreamResult] = None,
        **kwargs,
    ) -> AsyncGenerator[str, None]:
        from app.llm.prompt_cache_utils import record_cache_usage
        from app.llm.token_tracker import get_current_session, get_token_tracker

        session_id = get_current_session()
        extra: Dict[str, Any] = dict(kwargs)
        if not self._stream_usage_unsupported:
            extra["stream_options"] = dict(_STREAM_USAGE_OPTION)
        payload = self._payload(
            messages, tools, temperature, max_tokens, stream=True, extra=extra
        )

        tool_call_buf: Dict[int, Dict[str, Any]] = {}
        accumulated_content = ""
        accumulated_reasoning = ""
        finish_reason = None
        bad_chunks = 0
        stream_usage: Optional[Dict[str, Any]] = None

        client, response = await self._open_stream(payload, self._timeout(max_tokens))
        try:
            async for line in response.aiter_lines():
                if not line or not line.startswith("data: "):
                    continue
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                try:
                    data = json.loads(data_str)
                    usage = data.get("usage")
                    if usage:
                        stream_usage = usage
                        if session_id:
                            cache_hit = usage.get("prompt_cache_hit_tokens", 0)
                            cache_miss = usage.get("prompt_cache_miss_tokens", 0)
                            record_cache_usage(cache_hit, cache_miss)
                            get_token_tracker().add_tokens(
                                session_id,
                                prompt_tokens=usage.get("prompt_tokens", 0),
                                completion_tokens=usage.get("completion_tokens", 0),
                                cache_hit=cache_hit,
                                cache_miss=cache_miss,
                            )

                    choices = data.get("choices")
                    if not choices:
                        continue
                    choice = choices[0]
                    delta = choice.get("delta") or {}
                    finish_reason = choice.get("finish_reason") or finish_reason

                    reasoning = self._reasoning_of(delta)
                    if reasoning:
                        accumulated_reasoning += reasoning
                        yield "#reasoning" + reasoning

                    for tc_delta in delta.get("tool_calls") or []:
                        idx = tc_delta.get("index", 0)
                        if idx not in tool_call_buf:
                            tool_call_buf[idx] = {"id": "", "name": "", "arguments": ""}
                        if tc_delta.get("id"):
                            tool_call_buf[idx]["id"] = tc_delta["id"]
                        function = tc_delta.get("function") or {}
                        if function.get("name"):
                            tool_call_buf[idx]["name"] = function["name"]
                        if function.get("arguments"):
                            tool_call_buf[idx]["arguments"] += function["arguments"]

                    text = delta.get("content", "")
                    if text:
                        accumulated_content += text
                        yield "#content" + text
                except json.JSONDecodeError:
                    # 单帧解析不动只能跳过（SSE 里混着心跳/非 JSON 注释行），
                    # 但跳过了必须留声音：参数正好断在这一帧时，下游只会看到空参数对象。
                    bad_chunks += 1
                    continue
        finally:
            await response.aclose()
            await client.aclose()

        if bad_chunks:
            logger.warning(
                f"⚠️ 流式响应中有 {bad_chunks} 帧无法解析（已跳过）。"
                "若本轮工具参数出现缺失/截断，元凶多半就在这些帧里。"
            )

        parsed_tool_calls = []
        for tc in sorted(tool_call_buf.values(), key=lambda item: item.get("id", "")):
            raw = tc.get("arguments", "") or ""
            args, arg_err = parse_tool_arguments(raw)
            if arg_err:
                logger.warning(f"⚠️ 工具 {tc.get('name')} 参数解析失败: {arg_err[:200]}")
            parsed_tool_calls.append(
                ToolCall(
                    id=tc.get("id", ""),
                    name=tc.get("name", ""),
                    arguments=args,
                    arguments_raw=raw,
                    arguments_error=arg_err,
                )
            )

        # 有些端点把工具调用写成 content 里的 XML（DeepSeek 也这么干过），先提取再净化
        if not parsed_tool_calls and accumulated_content:
            from app.llm.response_cleaner import extract_fake_tool_calls

            fake_calls = extract_fake_tool_calls(accumulated_content)
            if fake_calls:
                parsed_tool_calls = [
                    ToolCall(id=call["id"], name=call["name"], arguments=call["arguments"])
                    for call in fake_calls
                ]
                logger.info(f"🔄 从 content 恢复 {len(parsed_tool_calls)} 个工具调用")

        if accumulated_reasoning and session_id:
            try:
                from app.llm.tokenizer_utils import count_tokens

                reasoning_tokens = count_tokens(accumulated_reasoning)
            except Exception:  # noqa: BLE001 - 估算失败不影响主流程
                reasoning_tokens = len(accumulated_reasoning) // 2
            get_token_tracker().add_tokens(
                session_id,
                prompt_tokens=0,
                completion_tokens=0,
                reasoning_tokens=reasoning_tokens,
            )

        usage = stream_usage or {}
        response_obj = self._finalize_response(
            messages=messages,
            content=accumulated_content,
            finish_reason=finish_reason,
            tools=tools,
            tool_calls=parsed_tool_calls if parsed_tool_calls else None,
            reasoning_content=accumulated_reasoning,
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            cache_hit_tokens=usage.get("prompt_cache_hit_tokens", 0),
            cache_miss_tokens=usage.get("prompt_cache_miss_tokens", usage.get("prompt_tokens", 0)),
            record_tokens=False,
        )
        if result is not None:
            result.fill(response_obj)

    @staticmethod
    def _reasoning_of(message: Dict[str, Any]) -> str:
        """思考正文：DeepSeek 与多数中转用 `reasoning_content`，OpenRouter 用 `reasoning`。"""
        return str(message.get("reasoning_content") or message.get("reasoning") or "")

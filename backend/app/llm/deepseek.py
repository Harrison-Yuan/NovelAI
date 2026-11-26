"""
DeepSeek LLM 提供商
支持：OpenAI-compatible API + 自动前缀缓存（无需额外配置）
"""

from typing import List, AsyncGenerator, Optional, Dict, Any, Union
from app.llm.base import (
    LLMProvider,
    LLMResponse,
    Message,
    ProviderHTTPError,
    StreamResult,
    ToolCall,
    context_overflow_error,
)
from app.llm.retry_utils import retry_async
from app.core.logging_config import get_logger
import httpx
import json

logger = get_logger(__name__)


def parse_tool_arguments(raw: str) -> tuple:
    """工具参数 JSON -> (参数字典, 解析失败文案)。

    解析失败时不能只把参数伪造成 `{}` 就往下走：工具那边只会回一句"缺少必填参数"，
    而真相可能是参数在半路被截。到那一步，"模型真发了空对象"与"我们没接住 3.4KB 的
    JSON"在事件流里长得一模一样，事后无从分辨；而伪造出来的空参数还会被回写进消息链，
    让模型下一轮认定是自己忘了传。

    空字符串单独处理：无参工具本来就发 `{}`/空，那是合法调用，不该报解析错误。
    """
    text = raw or ""
    if not text.strip():
        return {}, ""
    try:
        return json.loads(text), ""
    except json.JSONDecodeError as e:
        tail = text[-60:].replace("\n", "\\n")
        head = text[:40].replace("\n", "\\n")
        return {}, (
            f"参数 JSON 解析失败：收到 {len(text)} 字符（开头 `{head}`，末尾 `{tail}`），"
            f"解析器停在第 {e.colno} 列（{e.msg}）。"
            "若不是你漏传参数，就是这份内容太长在传输中断了——请拆成多次更小的调用，别在一次调用里塞整本书。"
        )


class DeepSeekProvider(LLMProvider):
    """DeepSeek LLM 提供商"""

    # Seam 能力声明：前缀缓存 / 工具调用 / 思考链 / 流式
    supports_tools: bool = True
    supports_streaming: bool = True
    supports_reasoning: bool = True
    supports_prefix_cache: bool = True

    #: 厂商默认入口。**只有没传 base_url 时**才用它。
    #:
    #: 这一行原来写的是 `self.base_url = "https://api.deepseek.com/v1"`——把工厂传进来的
    #: `config["base_url"]` 直接吃掉塞进 kwargs。后果有两层：
    #: `DEEPSEEK_API_BASE` 这个配置项对 DeepSeek 侧**从来没有效过**（零消费者的旋钮，
    #: 与本轮清理掉的"挂着名字的未实现能力"同形）；而接上推理网关时，
    #: 桌面端会被静默地指向厂商直连——**带着网关凭据去敲 DeepSeek 的门**，
    #: 401 之后没人看得出根因是这一行。
    DEFAULT_BASE_URL = "https://api.deepseek.com/v1"

    def __init__(
        self,
        api_key: str,
        model: str = "deepseek-v4-flash",
        base_url: str | None = None,
        **kwargs,
    ):
        super().__init__(api_key, model, **kwargs)
        self.base_url = (base_url or self.DEFAULT_BASE_URL).rstrip("/")

    @staticmethod
    def _serialize_messages(
        messages: List[Union[Message, Dict[str, Any]]]
    ) -> List[Dict[str, Any]]:
        """
        统一序列化消息列表。

        支持两种格式：
        - Message 对象（旧接口向后兼容）
        - dict（build_messages_for_deepseek 返回的范式，缓存优化新接口）
        """
        result = []
        for msg in messages:
            if isinstance(msg, dict):
                result.append(msg)
            else:
                # Message 模型
                item: Dict[str, Any] = {
                    "role": msg.role,
                    "content": msg.content,
                }
                if msg.tool_call_id:
                    item["tool_call_id"] = msg.tool_call_id
                result.append(item)
        return result

    async def chat(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> LLMResponse:
        """DeepSeek 聊天完成
        
        🔥 支持 thinking 参数（kwargs 透传）：
            - extra_body={"thinking": {"type": "enabled"}}
            - reasoning_effort="high" / "max"
        """
        
        api_messages = self._serialize_messages(messages)
        
        # 构建请求
        payload = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs
        }
        
        # 调用 API
        # 🔥 修复：增加超时时间，特别是对于大上下文场景
        estimated_time = max(max_tokens / 1000 * 20, 120)  # 至少 120 秒
        timeout_seconds = min(estimated_time, 600)  # 最多 10 分钟
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                timeout=timeout_seconds
            )
            response.raise_for_status()
            data = response.json()
        
        # 解析 usage
        usage = data.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        cache_hit = usage.get("prompt_cache_hit_tokens", 0)
        cache_miss = usage.get("prompt_cache_miss_tokens", 0)
        
        # 解析响应
        choice = data["choices"][0]
        message = choice["message"]
        content = message.get("content", "") or ""
        finish_reason = choice.get("finish_reason")
        # 🔥 思考模式：提取 reasoning_content（即使 None 也安全）
        reasoning_content = message.get("reasoning_content", "") or ""

        # 🔥 统一后处理：净化 + token 记账 + 事件流埋点（Seam Definition 层共享）
        return self._finalize_response(
            messages=messages,
            content=content,
            finish_reason=finish_reason,
            tools=None,
            reasoning_content=reasoning_content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cache_hit_tokens=cache_hit,
            cache_miss_tokens=cache_miss,
        )
    
    async def chat_with_tools(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> LLMResponse:
        """DeepSeek 带工具调用的聊天完成"""
        
        api_messages = self._serialize_messages(messages)
        
        # 构建请求
        payload = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs
        }
        
        # 添加工具定义
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
            logger.info(f"🔧 携带 {len(tools)} 个工具定义")
        
        # 调用 API
        # 🔥 修复：增加超时时间，特别是对于大上下文场景（如长正文创作轮）
        estimated_time = max(max_tokens / 1000 * 20, 120)  # 至少 120 秒
        timeout_seconds = min(estimated_time, 600)  # 最多 10 分钟
        
        logger.debug(f"🕐 API 超时设置: {timeout_seconds}s (max_tokens={max_tokens})")
        
        async def _post_once():
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    timeout=timeout_seconds
                )
                resp.raise_for_status()
                return resp.json()

        # 🔥 自动重试（对齐 trae-agent retry_utils）：瞬时故障 429/5xx/网络抖动自动退避重试
        try:
            data = await retry_async(_post_once)
        except httpx.TimeoutException as e:
            logger.error(f"❌ DeepSeek API 超时 ({timeout_seconds}s): {e}")
            raise Exception(f"API 调用超时（{timeout_seconds}秒），请稍后重试或减少上下文长度")
        except httpx.HTTPStatusError as e:
            body = (e.response.text or "")[:300]
            logger.error(f"❌ DeepSeek API HTTP 错误: {e.response.status_code} - {body}")
            # 上下文超长要单独抬出来：它是唯一一类上层能自救的失败（压缩后重试），
            # 混在一句"API 返回错误: 400"里就只能整个任务失败收场。
            overflow = context_overflow_error(e.response.status_code, body)
            if overflow is not None:
                raise overflow from None
            raise ProviderHTTPError(e.response.status_code, body)
        except Exception as e:
            logger.error(f"❌ DeepSeek API 调用失败: {type(e).__name__}: {e}")
            raise
        
        # 解析 usage
        usage = data.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        cache_hit = usage.get("prompt_cache_hit_tokens", 0)
        cache_miss = usage.get("prompt_cache_miss_tokens", 0)
        
        # 解析响应
        choice = data["choices"][0]
        message = choice["message"]
        content = message.get("content", "") or ""
        finish_reason = choice.get("finish_reason")
        
        # 解析工具调用
        tool_calls = None
        if "tool_calls" in message and message["tool_calls"]:
            tool_calls = []
            for tc in message["tool_calls"]:
                raw = tc["function"].get("arguments", "") or ""
                args, arg_err = parse_tool_arguments(raw)
                if arg_err:
                    logger.warning(
                        f"⚠️ 工具 {tc['function']['name']} 参数解析失败: {arg_err[:200]}"
                    )
                tool_calls.append(ToolCall(
                    id=tc["id"],
                    name=tc["function"]["name"],
                    arguments=args,
                    arguments_raw=raw,
                    arguments_error=arg_err,
                ))
            logger.info(f"🔧 LLM 请求调用 {len(tool_calls)} 个工具: {[tc.name for tc in tool_calls]}")

        # 🔥 统一后处理：净化 + token 记账 + 事件流埋点（Seam Definition 层共享）
        return self._finalize_response(
            messages=messages,
            content=content,
            finish_reason=finish_reason,
            tools=tools,
            tool_calls=tool_calls,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cache_hit_tokens=cache_hit,
            cache_miss_tokens=cache_miss,
        )
    
    async def stream_chat_with_tools(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        result: Optional[StreamResult] = None,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """流式聊天 + 工具调用。yield "#reasoning text" 或 "#content text"。
        结构化结果写入调用方传入的 `result` 槽位（见 StreamResult）。

        `result` 是具名参数而非 **kwargs 的一员：它绝不能混进发给服务端的 payload。
        """
        from app.llm.token_tracker import get_token_tracker, get_current_session
        from app.llm.prompt_cache_utils import record_cache_usage

        session_id = get_current_session()
        api_messages = self._serialize_messages(messages)

        payload = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
            **kwargs,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        estimated_time = max(max_tokens / 1000 * 20, 120)
        timeout_seconds = min(estimated_time, 600)

        tool_call_buf: Dict[int, Dict] = {}
        accumulated_content = ""
        accumulated_reasoning = ""
        finish_reason = None
        bad_chunks = 0  # 流里解析不动的帧数（跳过了也得留个声音）
        # 流式最后一帧的 usage（stream_options.include_usage 已开启，服务端会回传）
        stream_usage: Optional[Dict[str, Any]] = None

        # 🔥 自动重试（对齐 trae-agent retry_utils）：流建立阶段瞬时故障自动退避重试。
        # 进入流消费后不重试（重新生成会导致内容重复）。
        async def _open_stream_once():
            # client 必须存活到流消费结束（流式响应依赖底层连接），重试失败时关闭
            client = httpx.AsyncClient(timeout=timeout_seconds)
            try:
                request = client.build_request(
                    "POST", f"{self.base_url}/chat/completions",
                    json=payload,
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                )
                resp = await client.send(request, stream=True)
                if resp.status_code >= 400:
                    # 🔥 错误响应必须先 aread() 再抛。stream=True 的响应体是惰性的，
                    # 直接 raise_for_status() 交出去的 HTTPStatusError.response 读不出正文
                    # ——取 .text 会抛 ResponseNotRead，而 4xx 的原因偏偏只写在那段正文里
                    # （invalid_parameter / 内容审查 / 上下文超限）。上层曾为"透传响应体
                    # 定位 400"写的日志行正是被它击穿：证据与故障处理一起消失。
                    # aread() 会把内容缓冲进内存，故随后关闭 client 也不影响下游读取。
                    try:
                        await resp.aread()
                    except Exception as read_err:
                        logger.warning(f"⚠️ 读取错误响应体失败（仅影响取证）: {read_err}")
                    # 正文已经缓冲进内存了，这里才读得到"超长"这件事。抬成类型化错误后
                    # 交给 agent 循环去压缩重试；下面的 client 清理由外层 except 负责。
                    overflow = context_overflow_error(resp.status_code, resp.text or "")
                    if overflow is not None:
                        logger.error(f"❌ 上下文超出模型窗口: {(resp.text or '')[:200]}")
                        raise overflow
                resp.raise_for_status()
                return client, resp
            except Exception:
                await client.aclose()
                raise

        client, response = await retry_async(_open_stream_once)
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
                        # 🔥 留存最后一帧的 usage：它要进响应对象与事件流埋点，
                        # 否则 llm/response.usage 恒为 0，单轮思考开销不可见。
                        stream_usage = usage
                    if usage and session_id:
                        cache_hit = usage.get("prompt_cache_hit_tokens", 0)
                        cache_miss = usage.get("prompt_cache_miss_tokens", 0)
                        record_cache_usage(cache_hit, cache_miss)
                        get_token_tracker().add_tokens(
                            session_id,
                            prompt_tokens=usage.get("prompt_tokens", 0),
                            completion_tokens=usage.get("completion_tokens", 0),
                            cache_hit=cache_hit, cache_miss=cache_miss,
                        )

                    choices = data.get("choices")
                    if not choices:
                        continue
                    choice = choices[0]
                    delta = choice.get("delta", {})
                    finish_reason = choice.get("finish_reason") or finish_reason

                    reasoning = delta.get("reasoning_content", "")
                    if reasoning:
                        accumulated_reasoning += reasoning
                        yield "#reasoning" + reasoning

                    for tc_delta in delta.get("tool_calls") or []:
                        idx = tc_delta.get("index", 0)
                        if idx not in tool_call_buf:
                            tool_call_buf[idx] = {"id": "", "name": "", "arguments": ""}
                        if tc_delta.get("id"):
                            tool_call_buf[idx]["id"] = tc_delta["id"]
                        func = tc_delta.get("function", {})
                        if func.get("name"):
                            tool_call_buf[idx]["name"] = func["name"]
                        if func.get("arguments"):
                            tool_call_buf[idx]["arguments"] += func["arguments"]

                    text = delta.get("content", "")
                    if text:
                        accumulated_content += text
                        yield "#content" + text

                except json.JSONDecodeError:
                    # 单帧解析不动只能跳过（SSE 里混着心跳/非 JSON 注释行），
                    # 但跳过了就必须留声音：参数正好断在这一帧时，下游只会看到一个
                    # 空参数对象，没有这一行就永远查不到是哪儿掉的。
                    bad_chunks += 1
                    continue
        finally:
            await response.aclose()
            await client.aclose()

        if bad_chunks:
            logger.warning(
                f"⚠️ 流式响应中有 {bad_chunks} 帧无法解析（已跳过）。"
                f"若本轮工具参数出现缺失/截断，元凶多半就在这些帧里。"
            )

        parsed_tool_calls = []
        for tc in sorted(tool_call_buf.values(), key=lambda x: x.get("id", "")):
            raw = tc.get("arguments", "") or ""
            args, arg_err = parse_tool_arguments(raw)
            if arg_err:
                logger.warning(f"⚠️ 工具 {tc.get('name')} 参数解析失败: {arg_err[:200]}")
            parsed_tool_calls.append(ToolCall(
                id=tc.get("id", ""), name=tc.get("name", ""), arguments=args,
                arguments_raw=raw, arguments_error=arg_err,
            ))

        # 🔥 降级恢复：DeepSeek 有时不在 structured tool_calls 中返回，
        # 而是把 <tool_calls> XML 当文本写入 content。先提取再净化。
        if not parsed_tool_calls and accumulated_content:
            from app.llm.response_cleaner import extract_fake_tool_calls
            fake_calls = extract_fake_tool_calls(accumulated_content)
            if fake_calls:
                parsed_tool_calls = [ToolCall(id=fc["id"], name=fc["name"], arguments=fc["arguments"]) for fc in fake_calls]
                logger.info(f"🔄 从 content 恢复 {len(parsed_tool_calls)} 个工具调用")

        # 🔥 Reasoning 预算统计：估算思考 token 量并上报
        if accumulated_reasoning and session_id:
            try:
                # tiktoken 下载无超时 → 走统一超时保护入口，失败降级字符估算
                from app.llm.tokenizer_utils import count_tokens
                rt = count_tokens(accumulated_reasoning)
            except Exception:
                rt = len(accumulated_reasoning) // 2  # fallback
            get_token_tracker().add_tokens(
                session_id,
                prompt_tokens=0, completion_tokens=0,
                reasoning_tokens=rt,
            )

        # 🔥 统一后处理：净化 + 事件流埋点（Seam Definition 层共享）。
        # 记账已在 chunk 循环内按 usage 完成，所以 record_tokens=False；
        # 但 usage 本身必须传下去——它是响应对象与 llm/response 事件里
        # 唯一的单轮用量来源，此前一律传 0 让事件流的 usage 字段恒为空。
        _u = stream_usage or {}
        response = self._finalize_response(
            messages=messages,
            content=accumulated_content,
            finish_reason=finish_reason,
            tools=tools,
            tool_calls=parsed_tool_calls if parsed_tool_calls else None,
            reasoning_content=accumulated_reasoning,
            prompt_tokens=_u.get("prompt_tokens", 0),
            completion_tokens=_u.get("completion_tokens", 0),
            cache_hit_tokens=_u.get("prompt_cache_hit_tokens", 0),
            cache_miss_tokens=_u.get("prompt_cache_miss_tokens", 0),
            record_tokens=False,
        )
        if result is not None:
            result.fill(response)

    async def stream_chat(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        result: Optional[StreamResult] = None,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """DeepSeek 流式聊天完成

        这条路径不走统一后处理（无净化、无事件流埋点），因此不填 `result` 槽位 ——
        调用方拿到空响应。带工具的轮次请走 stream_chat_with_tools()。
        """
        
        from app.llm.token_tracker import get_token_tracker, get_current_session
        from app.llm.prompt_cache_utils import record_cache_usage
        
        session_id = get_current_session()
        api_messages = self._serialize_messages(messages)
        
        # 构建请求
        payload = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,  # 启用流式
            "stream_options": {"include_usage": True},  # 🔥 请求返回usage信息
            **kwargs
        }
        
        # 调用 API（流式）
        # 流式接口超时时间更长（因为是逐步返回）
        estimated_time = max(max_tokens / 1000 * 20, 120)  # 至少 120 秒
        timeout_seconds = min(estimated_time, 600)  # 最多 10 分钟
        
        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                timeout=timeout_seconds
            ) as response:
                response.raise_for_status()
                
                # 逐行读取 SSE 流
                async for line in response.aiter_lines():
                    if not line or line.strip() == "":
                        continue
                    
                    # SSE 格式：data: {...}
                    if line.startswith("data: "):
                        data_str = line[6:]  # 去掉 "data: " 前缀
                        
                        # 检查是否是结束标记
                        if data_str.strip() == "[DONE]":
                            break
                        
                        try:
                            data = json.loads(data_str)
                            
                            # 🔥 检查并累积usage信息（流式结束时返回）
                            # 注意：usage可能是None（API返回"usage": null的情况）
                            usage = data.get("usage")
                            if usage and session_id:
                                prompt_tokens = usage.get("prompt_tokens", 0)
                                completion_tokens = usage.get("completion_tokens", 0)
                                # 🔥 DeepSeek 缓存监控
                                cache_hit = usage.get("prompt_cache_hit_tokens", 0)
                                cache_miss = usage.get("prompt_cache_miss_tokens", 0)
                                if cache_hit > 0 or cache_miss > 0:
                                    hit_rate = cache_hit / (cache_hit + cache_miss) * 100 if (cache_hit + cache_miss) > 0 else 0
                                    from app.core.logging_config import get_logger
                                    logger = get_logger(__name__)
                                    logger.info(f"📊 DeepSeek Cache: hit={cache_hit}, miss={cache_miss}, rate={hit_rate:.1f}%")
                                record_cache_usage(cache_hit, cache_miss)  # 🔥 汇总统计
                                get_token_tracker().add_tokens(
                                    session_id,
                                    prompt_tokens=prompt_tokens,
                                    completion_tokens=completion_tokens,
                                    cache_hit=cache_hit,
                                    cache_miss=cache_miss
                                )
                            
                            # 提取内容
                            if "choices" in data and len(data["choices"]) > 0:
                                delta = data["choices"][0].get("delta", {})
                                content = delta.get("content", "")
                                
                                if content:
                                    yield content
                        except json.JSONDecodeError:
                            # 忽略无法解析的行
                            continue

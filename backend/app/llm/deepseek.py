"""
DeepSeek LLM 提供商
支持：OpenAI-compatible API + 自动前缀缓存（无需额外配置）
"""

from typing import List, AsyncGenerator, Optional, Dict, Any, Union
from app.llm.base import LLMProvider, LLMResponse, Message, ToolCall
from app.llm.retry_utils import retry_async
import httpx
import json


def _record_llm_interaction(messages, response, tools) -> None:
    """轨迹：LLM 交互记录（客户端层统一埋点，对齐 trae-agent）

    所有 LLM 调用（主循环 / 压缩器 / 审计等）都会经过这里——
    只要当前会话注册了轨迹记录器（contextvars），即自动落盘。
    """
    try:
        from app.langgraph_agent.trajectory_recorder import get_current_recorder
        recorder = get_current_recorder()
        if recorder:
            recorder.record_llm_interaction(messages, response, tools)
    except Exception:
        pass

class DeepSeekProvider(LLMProvider):
    """DeepSeek LLM 提供商"""
    
    def __init__(self, api_key: str, model: str = "deepseek-v4-flash", **kwargs):
        super().__init__(api_key, model, **kwargs)
        self.base_url = "https://api.deepseek.com/v1"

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
        
        # 🔥 记录 token 使用（与 stream_chat 保持一致）
        usage = data.get("usage")
        prompt_tokens = 0
        completion_tokens = 0
        cache_hit = 0
        cache_miss = 0
        
        if usage and session_id:
            prompt_tokens = usage.get("prompt_tokens", 0)
            completion_tokens = usage.get("completion_tokens", 0)
            cache_hit = usage.get("prompt_cache_hit_tokens", 0)
            cache_miss = usage.get("prompt_cache_miss_tokens", 0)
            record_cache_usage(cache_hit, cache_miss)  # 🔥 汇总统计
            get_token_tracker().add_tokens(
                session_id,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cache_hit=cache_hit,
                cache_miss=cache_miss
            )
        
        # 解析响应
        choice = data["choices"][0]
        message = choice["message"]
        content = message.get("content", "") or ""
        finish_reason = choice.get("finish_reason")
        # 🔥 思考模式：提取 reasoning_content（即使 None 也安全）
        reasoning_content = message.get("reasoning_content", "") or ""
        
        llm_response = LLMResponse(
            content=content,
            finish_reason=finish_reason,
            tokens_used=prompt_tokens + completion_tokens,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cache_hit_tokens=cache_hit,
            cache_miss_tokens=cache_miss,
            reasoning_content=reasoning_content,
        )

        # 🔥 轨迹：LLM 交互记录下沉到客户端层（对齐 trae-agent）——所有 LLM 调用自动记录
        _record_llm_interaction(messages, llm_response, None)
        return llm_response
    
    async def chat_with_tools(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> LLMResponse:
        """DeepSeek 带工具调用的聊天完成"""
        
        from app.llm.token_tracker import get_token_tracker, get_current_session
        from app.llm.prompt_cache_utils import record_cache_usage
        from app.core.logging_config import get_logger
        
        logger = get_logger(__name__)
        session_id = get_current_session()
        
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
        # 🔥 修复：增加超时时间，特别是对于大上下文场景（如 Supervisor 决策）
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
            raise Exception(f"API 返回错误: {e.response.status_code}: {body}")
        except Exception as e:
            logger.error(f"❌ DeepSeek API 调用失败: {type(e).__name__}: {e}")
            raise
        
        # 记录 token 使用
        usage = data.get("usage")
        prompt_tokens = 0
        completion_tokens = 0
        cache_hit = 0
        cache_miss = 0
        
        if usage and session_id:
            prompt_tokens = usage.get("prompt_tokens", 0)
            completion_tokens = usage.get("completion_tokens", 0)
            cache_hit = usage.get("prompt_cache_hit_tokens", 0)
            cache_miss = usage.get("prompt_cache_miss_tokens", 0)
            record_cache_usage(cache_hit, cache_miss)  # 🔥 汇总统计
            get_token_tracker().add_tokens(
                session_id,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cache_hit=cache_hit,
                cache_miss=cache_miss
            )
        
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
                try:
                    args = json.loads(tc["function"]["arguments"])
                except json.JSONDecodeError:
                    args = {}
                
                tool_calls.append(ToolCall(
                    id=tc["id"],
                    name=tc["function"]["name"],
                    arguments=args
                ))
            logger.info(f"🔧 LLM 请求调用 {len(tool_calls)} 个工具: {[tc.name for tc in tool_calls]}")
        
        llm_response = LLMResponse(
            content=content,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            tokens_used=prompt_tokens + completion_tokens,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cache_hit_tokens=cache_hit,
            cache_miss_tokens=cache_miss
        )

        # 🔥 轨迹：LLM 交互记录下沉到客户端层（对齐 trae-agent）——所有 LLM 调用自动记录
        _record_llm_interaction(messages, llm_response, tools)
        return llm_response
    
    async def stream_chat_with_tools(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """流式聊天 + 工具调用。yield "#reasoning text" 或 "#content text"。
        流结束后通过 llm._stream_result 获取结构化结果。"""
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
                    continue
        finally:
            await response.aclose()
            await client.aclose()

        parsed_tool_calls = []
        for tc in sorted(tool_call_buf.values(), key=lambda x: x.get("id", "")):
            try:
                args = json.loads(tc.get("arguments", "{}"))
            except json.JSONDecodeError:
                args = {}
            parsed_tool_calls.append(ToolCall(
                id=tc.get("id", ""), name=tc.get("name", ""), arguments=args,
            ))

        # 🔥 降级恢复：DeepSeek 有时不在 structured tool_calls 中返回，
        # 而是把 <tool_calls> XML 当文本写入 content。先提取再净化。
        if not parsed_tool_calls and accumulated_content:
            from app.llm.response_cleaner import extract_fake_tool_calls
            fake_calls = extract_fake_tool_calls(accumulated_content)
            if fake_calls:
                parsed_tool_calls = [ToolCall(id=fc["id"], name=fc["name"], arguments=fc["arguments"]) for fc in fake_calls]
                logger.info(f"🔄 从 content 恢复 {len(parsed_tool_calls)} 个工具调用")

        # 🔥 净化 content：移除虚构 XML / 推理标签 / 无意义开头
        from app.llm.response_cleaner import clean as clean_response
        accumulated_content = clean_response(accumulated_content) if accumulated_content else ""

        # 🔥 Reasoning 预算统计：估算思考 token 量并上报
        if accumulated_reasoning and session_id:
            try:
                import tiktoken
                enc = tiktoken.get_encoding("cl100k_base")
                rt = len(enc.encode(accumulated_reasoning))
            except Exception:
                rt = len(accumulated_reasoning) // 2  # fallback
            get_token_tracker().add_tokens(
                session_id,
                prompt_tokens=0, completion_tokens=0,
                reasoning_tokens=rt,
            )

        self._stream_result = LLMResponse(
            content=accumulated_content,
            reasoning_content=accumulated_reasoning,
            tool_calls=parsed_tool_calls if parsed_tool_calls else None,
            finish_reason=finish_reason,
        )

        # 🔥 轨迹：LLM 交互记录下沉到客户端层（对齐 trae-agent）——主循环调用自动记录
        _record_llm_interaction(messages, self._stream_result, tools)

    async def stream_chat(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """DeepSeek 流式聊天完成"""
        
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

"""
OpenAI LLM 提供商（Seam Provider 层）

只做协议层适配：请求构造 + 流式响应解析。
通用补偿逻辑（响应净化 / token 记账 / 事件流埋点）由基类
`LLMProvider._finalize_response` 统一完成（Seam Definition 层共享）。
"""
from typing import List, Union, Dict, Any, AsyncGenerator, Optional
from app.llm.base import LLMProvider, LLMResponse, Message, StreamResult
import httpx
import json


class OpenAIProvider(LLMProvider):
    """OpenAI LLM 提供商（Seam Provider）"""

    # Seam 能力声明：OpenAI 不支持 DeepSeek 式前缀缓存（按 token 计费）
    supports_tools: bool = False
    supports_streaming: bool = True
    supports_reasoning: bool = False
    supports_prefix_cache: bool = False

    def __init__(self, api_key: str, model: str = "gpt-4o", base_url: str = None, **kwargs):
        super().__init__(api_key, model, **kwargs)
        self.base_url = base_url or "https://api.openai.com/v1"

    @staticmethod
    def _serialize_messages(
        messages: List[Union[Message, Dict[str, Any]]]
    ) -> List[Dict[str, Any]]:
        """统一序列化消息（兼容 dict 与 Message 对象）"""
        result = []
        for msg in messages:
            if isinstance(msg, dict):
                result.append(msg)
            else:
                item: Dict[str, Any] = {"role": msg.role, "content": msg.content}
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
        """OpenAI 聊天完成（统一后处理：净化 + token 记账 + 事件流埋点）"""

        api_messages = self._serialize_messages(messages)

        payload = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                timeout=60.0
            )
            response.raise_for_status()
            data = response.json()

        usage = data.get("usage") or {}
        choice = data["choices"][0]
        content = choice["message"].get("content", "") or ""
        finish_reason = choice.get("finish_reason")

        # 🔥 统一后处理（Seam Definition 层共享）
        return self._finalize_response(
            messages=messages,
            content=content,
            finish_reason=finish_reason,
            tools=None,
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            cache_hit_tokens=0,
            cache_miss_tokens=usage.get("prompt_tokens", 0),
        )

    async def stream_chat(
        self,
        messages: List[Union[Message, Dict[str, Any]]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        result: Optional[StreamResult] = None,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """OpenAI 流式聊天完成（usage 由统一后处理在流结束时记账）"""

        api_messages = self._serialize_messages(messages)

        payload = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
            **kwargs
        }

        accumulated_content = ""
        finish_reason = None
        usage: Dict[str, Any] = {}

        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                timeout=60.0
            ) as response:
                response.raise_for_status()

                async for line in response.aiter_lines():
                    if not line.strip() or not line.startswith("data: "):
                        continue
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        break
                    try:
                        data = json.loads(data_str)
                        if data.get("usage"):
                            usage = data["usage"]
                        choices = data.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta", {})
                        finish_reason = choices[0].get("finish_reason") or finish_reason
                        text = delta.get("content", "")
                        if text:
                            accumulated_content += text
                            yield text
                    except json.JSONDecodeError:
                        continue

        # 🔥 统一后处理：净化 + token 记账 + 事件流埋点（Seam Definition 层共享）
        finalized = self._finalize_response(
            messages=messages,
            content=accumulated_content,
            finish_reason=finish_reason,
            tools=None,
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            cache_hit_tokens=0,
            cache_miss_tokens=usage.get("prompt_tokens", 0),
        )
        if result is not None:
            result.fill(finalized)

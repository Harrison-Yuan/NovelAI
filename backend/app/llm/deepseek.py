"""
DeepSeek LLM 提供商
"""

from typing import List, AsyncGenerator
from app.llm.base import LLMProvider, LLMResponse, Message
import httpx
import json


class DeepSeekProvider(LLMProvider):
    """DeepSeek LLM 提供商"""
    
    def __init__(self, api_key: str, model: str = "deepseek-chat", **kwargs):
        super().__init__(api_key, model, **kwargs)
        self.base_url = "https://api.deepseek.com/v1"
    
    async def chat(
        self,
        messages: List[Message],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> LLMResponse:
        """DeepSeek 聊天完成"""
        
        from app.llm.token_tracker import get_token_tracker, get_current_session
        
        # 获取当前session_id用于token统计
        session_id = get_current_session()
        
        # 转换消息格式
        api_messages = [
            {"role": msg.role, "content": msg.content}
            for msg in messages
        ]
        
        # 构建请求
        payload = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs
        }
        
        # 调用 API
        # 根据 max_tokens 动态设置超时时间
        # 估算：每 1000 tokens 约需 10-15 秒
        estimated_time = max(max_tokens / 1000 * 15, 60)  # 至少 60 秒
        timeout_seconds = min(estimated_time, 300)  # 最多 5 分钟
        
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
            get_token_tracker().add_tokens(
                session_id, 
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cache_hit=cache_hit,
                cache_miss=cache_miss
            )
        
        # 解析响应
        choice = data["choices"][0]
        content = choice["message"]["content"]
        finish_reason = choice.get("finish_reason")
        
        return LLMResponse(
            content=content,
            finish_reason=finish_reason
        )
    
    async def stream_chat(
        self,
        messages: List[Message],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """DeepSeek 流式聊天完成"""
        
        from app.llm.token_tracker import get_token_tracker, get_current_session
        
        # 获取当前session_id用于token统计
        session_id = get_current_session()
        
        # 转换消息格式
        api_messages = [
            {"role": msg.role, "content": msg.content}
            for msg in messages
        ]
        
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

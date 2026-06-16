"""
LLM 提供商基类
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


class LLMProvider(ABC):
    """LLM 提供商基类"""
    
    def __init__(self, api_key: str, model: str, **kwargs):
        self.api_key = api_key
        self.model = model
        self.kwargs = kwargs
    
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
        带工具调用的聊天完成
        
        Args:
            messages: 消息列表
            tools: 工具定义列表（OpenAI function calling 格式）
            temperature: 温度
            max_tokens: 最大 token 数
            
        Returns:
            LLMResponse: 包含 content 或 tool_calls
        """
        # 默认实现：不支持工具调用，直接调用 chat
        return await self.chat(messages, temperature, max_tokens, **kwargs)
    
    def get_model(self):
        """获取模型实例（用于 LangChain 集成）"""
        return None

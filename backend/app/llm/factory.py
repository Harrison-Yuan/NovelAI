"""
LLM 工厂
"""

import os
from typing import Optional
from app.llm.base import LLMProvider
from app.llm.deepseek import DeepSeekProvider
from app.llm.openai import OpenAIProvider
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 全局 LLM 提供商实例
_llm_provider: Optional[LLMProvider] = None


def get_llm_provider(provider: str = "deepseek") -> LLMProvider:
    """
    获取 LLM 提供商实例（单例）
    
    Args:
        provider: 提供商名称 (deepseek, openai)
        
    Returns:
        LLM 提供商实例
    """
    global _llm_provider
    
    if _llm_provider is not None:
        return _llm_provider
    
    # 从环境变量获取配置
    if provider == "deepseek":
        api_key = os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise ValueError("DEEPSEEK_API_KEY not set")
        model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        _llm_provider = DeepSeekProvider(api_key=api_key, model=model)
        logger.info(f"Initialized DeepSeek provider with model: {model}")
        
    elif provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY not set")
        model = os.getenv("OPENAI_MODEL", "gpt-3.5-turbo")
        _llm_provider = OpenAIProvider(api_key=api_key, model=model)
        logger.info(f"Initialized OpenAI provider with model: {model}")
        
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")
    
    return _llm_provider


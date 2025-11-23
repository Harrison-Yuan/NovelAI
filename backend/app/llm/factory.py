"""
LLM 工厂 - 统一配置管理
"""

from typing import Optional
from app.llm.base import LLMProvider
from app.llm.deepseek import DeepSeekProvider
from app.llm.openai import OpenAIProvider
from app.core.llm_config import llm_config
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 全局 LLM 提供商实例缓存
_llm_providers: dict[str, LLMProvider] = {}


def get_llm_provider(model: Optional[str] = None) -> LLMProvider:
    """
    获取 LLM 提供商实例（缓存）
    
    Args:
        model: 模型名称 (deepseek, gpt-4o, gpt-4, gpt-3.5-turbo)
               如果为 None，使用默认模型（从环境变量 DEFAULT_LLM_MODEL 读取）
        
    Returns:
        LLM 提供商实例
        
    Raises:
        ValueError: 模型不支持或 API Key 未配置
    """
    global _llm_providers
    
    # 如果未指定模型，使用默认模型
    if model is None:
        model = llm_config.get_default_model()
        logger.info(f"使用默认模型: {model}")
    
    # 检查缓存
    if model in _llm_providers:
        return _llm_providers[model]
    
    # 获取模型配置
    try:
        config = llm_config.get_model_config(model)
    except ValueError as e:
        logger.error(f"获取模型配置失败: {e}")
        raise
    
    provider = config["provider"]
    model_name = config["model"]
    api_key = config["api_key"]
    base_url = config.get("base_url")
    
    # 创建提供商实例
    if provider == "deepseek":
        instance = DeepSeekProvider(
            api_key=api_key,
            model=model_name,
            base_url=base_url
        )
        logger.info(f"✅ 初始化 DeepSeek provider: {model_name}")
        
    elif provider == "openai":
        instance = OpenAIProvider(
            api_key=api_key,
            model=model_name,
            base_url=base_url
        )
        logger.info(f"✅ 初始化 OpenAI provider: {model_name}")
        
    else:
        raise ValueError(f"不支持的提供商: {provider}")
    
    # 缓存实例
    _llm_providers[model] = instance
    return instance


def get_available_models() -> list[str]:
    """
    获取所有可用的模型列表
    
    Returns:
        可用模型列表
    """
    return llm_config.get_available_models()


def get_default_model() -> str:
    """
    获取默认模型
    
    Returns:
        默认模型名称
    """
    return llm_config.get_default_model()


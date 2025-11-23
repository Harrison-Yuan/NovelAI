"""
LLM 配置管理
统一管理所有 LLM 相关配置
"""

import os
from typing import Literal

# 支持的模型类型
LLMModel = Literal["deepseek", "gpt-4o", "gpt-4", "gpt-3.5-turbo"]


class LLMConfig:
    """LLM 配置类"""
    
    # 默认模型（可通过环境变量 DEFAULT_LLM_MODEL 配置）
    DEFAULT_MODEL: LLMModel = os.getenv("DEFAULT_LLM_MODEL", "deepseek")
    
    # DeepSeek 配置
    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    
    # OpenAI 配置
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o")
    OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    
    # 模型映射：前端模型名 -> 实际模型配置
    MODEL_MAPPING = {
        "deepseek": {
            "provider": "deepseek",
            "model": DEEPSEEK_MODEL,
            "api_key": DEEPSEEK_API_KEY,
            "base_url": DEEPSEEK_BASE_URL,
        },
        "gpt-4o": {
            "provider": "openai",
            "model": "gpt-4o",
            "api_key": OPENAI_API_KEY,
            "base_url": OPENAI_BASE_URL,
        },
        "gpt-4": {
            "provider": "openai",
            "model": "gpt-4",
            "api_key": OPENAI_API_KEY,
            "base_url": OPENAI_BASE_URL,
        },
        "gpt-3.5-turbo": {
            "provider": "openai",
            "model": "gpt-3.5-turbo",
            "api_key": OPENAI_API_KEY,
            "base_url": OPENAI_BASE_URL,
        },
    }
    
    @classmethod
    def get_default_model(cls) -> str:
        """获取默认模型"""
        return cls.DEFAULT_MODEL
    
    @classmethod
    def get_model_config(cls, model: str) -> dict:
        """
        获取模型配置
        
        Args:
            model: 模型名称
            
        Returns:
            模型配置字典
        """
        if model not in cls.MODEL_MAPPING:
            raise ValueError(f"不支持的模型: {model}，支持的模型: {list(cls.MODEL_MAPPING.keys())}")
        
        config = cls.MODEL_MAPPING[model]
        
        # 验证 API Key
        if not config["api_key"]:
            raise ValueError(f"模型 {model} 的 API Key 未配置")
        
        return config
    
    @classmethod
    def is_model_available(cls, model: str) -> bool:
        """
        检查模型是否可用
        
        Args:
            model: 模型名称
            
        Returns:
            是否可用
        """
        if model not in cls.MODEL_MAPPING:
            return False
        
        config = cls.MODEL_MAPPING[model]
        return bool(config["api_key"])
    
    @classmethod
    def get_available_models(cls) -> list[str]:
        """
        获取所有可用的模型列表
        
        Returns:
            可用模型列表
        """
        return [
            model for model in cls.MODEL_MAPPING.keys()
            if cls.is_model_available(model)
        ]


# 全局配置实例
llm_config = LLMConfig()

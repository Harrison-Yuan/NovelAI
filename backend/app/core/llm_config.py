"""
LLM 配置管理（2026 年 V4 模型矩阵）

统一配置数据源：所有模型名/API Key/Base URL 来自 app.core.settings。
本模块只做模型映射和工厂入口，不自行读取环境变量。
"""

from typing import Literal
from app.core.settings import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_V4_FLASH_MODEL,
    DEEPSEEK_V4_PRO_MODEL,
    DEEPSEEK_API_BASE,
    OPENAI_API_KEY,
    OPENAI_BASE_URL,
)

# 支持的模型类型
LLMModel = Literal["deepseek-v4-flash", "deepseek-v4-pro", "gpt-4o", "gpt-4", "gpt-3.5-turbo"]


class LLMConfig:
    """LLM 配置（配置数据源：app.core.settings）"""

    DEFAULT_MODEL: LLMModel = "deepseek-v4-flash"

    # 🔥 模型分层：Supervisor 用强推理模型，Worker 用性价比模型
    SUPERVISOR_MODEL: LLMModel = "deepseek-v4-pro"    # 路由决策 → 需要全局理解能力
    WORKER_MODEL: LLMModel = "deepseek-v4-flash"       # 内容生成/检索 → 量大需要便宜

    # 模型映射：前端模型名 → 实际模型配置
    MODEL_MAPPING = {
        "deepseek": {                                    # 向后兼容别名 → deepseek-v4-flash
            "provider": "deepseek",
            "model": DEEPSEEK_V4_FLASH_MODEL,
            "api_key": DEEPSEEK_API_KEY,
            "base_url": DEEPSEEK_API_BASE,
            "context_length": 1_000_000,
            "max_output_tokens": 384_000,
            # 定价（元/百万 tokens）— 官方价，缓存命中输入 / 未命中输入 / 输出
            "pricing": {"cache_hit_input": 0.02, "input": 1.0, "output": 2.0},
        },
        "deepseek-v4-flash": {
            "provider": "deepseek",
            "model": DEEPSEEK_V4_FLASH_MODEL,
            "api_key": DEEPSEEK_API_KEY,
            "base_url": DEEPSEEK_API_BASE,
            "context_length": 1_000_000,
            "max_output_tokens": 384_000,
            "pricing": {"cache_hit_input": 0.02, "input": 1.0, "output": 2.0},
        },
        "deepseek-v4-pro": {
            "provider": "deepseek",
            "model": DEEPSEEK_V4_PRO_MODEL,
            "api_key": DEEPSEEK_API_KEY,
            "base_url": DEEPSEEK_API_BASE,
            "context_length": 1_000_000,
            "max_output_tokens": 384_000,
            "pricing": {"cache_hit_input": 0.025, "input": 3.0, "output": 6.0},
        },
        "gpt-4o": {
            "provider": "openai",
            "model": "gpt-4o",
            "api_key": OPENAI_API_KEY,
            "base_url": OPENAI_BASE_URL,
            "context_length": 128_000,
            "max_output_tokens": 16_000,
        },
        "gpt-4": {
            "provider": "openai",
            "model": "gpt-4",
            "api_key": OPENAI_API_KEY,
            "base_url": OPENAI_BASE_URL,
            "context_length": 128_000,
            "max_output_tokens": 4_000,
        },
        "gpt-3.5-turbo": {
            "provider": "openai",
            "model": "gpt-3.5-turbo",
            "api_key": OPENAI_API_KEY,
            "base_url": OPENAI_BASE_URL,
            "context_length": 16_000,
            "max_output_tokens": 4_000,
        },
    }

    @classmethod
    def get_default_model(cls) -> str:
        return cls.DEFAULT_MODEL

    @classmethod
    def get_default_model_config(cls) -> dict:
        """获取默认模型的完整配置"""
        return cls.MODEL_MAPPING[cls.DEFAULT_MODEL]

    @classmethod
    def get_model_config(cls, model: str | None = None) -> dict:
        """
        获取模型配置，入参为 None 时返回默认模型配置
        """
        model = model or cls.DEFAULT_MODEL
        if model not in cls.MODEL_MAPPING:
            raise ValueError(f"不支持的模型: {model}，支持的模型: {list(cls.MODEL_MAPPING.keys())}")
        config = cls.MODEL_MAPPING[model]
        if not config["api_key"]:
            raise ValueError(f"模型 {model} 的 API Key 未配置")
        return config

    @classmethod
    def get_context_length(cls, model: str | None = None) -> int:
        """获取模型上下文窗口大小"""
        return cls.get_model_config(model)["context_length"]

    @classmethod
    def get_max_output_tokens(cls, model: str | None = None) -> int:
        """获取模型最大输出 token 数"""
        return cls.get_model_config(model)["max_output_tokens"]

    @classmethod
    def get_pricing(cls, model: str | None = None) -> dict:
        """获取模型定价（元/百万 tokens）: {cache_hit_input, input, output}

        缺省时返回默认模型的定价；未配置定价的模型返回 0（成本显示为 0）。
        """
        try:
            return cls.get_model_config(model).get("pricing", {})
        except Exception:
            return {}

    @classmethod
    def estimate_cost_rmb(
        cls,
        cache_hit_tokens: int = 0,
        cache_miss_tokens: int = 0,
        output_tokens: int = 0,
        model: str | None = None,
    ) -> float:
        """按官方定价换算 RMB 成本

        成本 = 缓存命中输入 × 0.02 + 缓存未命中输入 × 1.0 + 输出 × 2.0（元/百万 tokens）。
        未配置定价的模型返回 0（不做换算）。

        Args:
            cache_hit_tokens: 缓存命中输入 tokens
            cache_miss_tokens: 缓存未命中输入 tokens
            output_tokens: 输出 tokens
            model: 模型名（None → 默认模型）
        """
        pricing = cls.get_pricing(model)
        if not pricing:
            return 0.0
        hit_price = pricing.get("cache_hit_input", 0)
        input_price = pricing.get("input", 0)
        output_price = pricing.get("output", 0)
        cost = (
            cache_hit_tokens * hit_price
            + cache_miss_tokens * input_price
            + output_tokens * output_price
        ) / 1_000_000
        return round(cost, 4)

    @classmethod
    def get_supervisor_context_budget(cls, model: str | None = None) -> int:
        """
        获取 Supervisor 上下文预算（模型 context 的 50%，上限 128K）
        用于 context_budget_monitor 的 AutoCompact 阈值计算
        """
        raw = int(cls.get_context_length(model) * 0.5)
        return min(raw, 128_000)

    @classmethod
    def is_model_available(cls, model: str) -> bool:
        if model not in cls.MODEL_MAPPING:
            return False
        return bool(cls.MODEL_MAPPING[model]["api_key"])

    @classmethod
    def get_available_models(cls) -> list[str]:
        return [m for m in cls.MODEL_MAPPING if cls.is_model_available(m)]


# 全局配置实例
llm_config = LLMConfig()

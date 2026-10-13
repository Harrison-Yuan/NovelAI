"""
LLM 配置管理（2026 年 V4 模型矩阵）

统一配置数据源：所有模型名/API Key/Base URL 来自 app.core.settings。
本模块只做模型映射和工厂入口，不自行读取环境变量。
"""

from typing import Literal

from app.core.gateway import desktop_provider_base_url
from app.core.settings import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_V4_FLASH_MODEL,
    DEEPSEEK_V4_PRO_MODEL,
    DEEPSEEK_API_BASE,
    GATEWAY_TOKEN,
    GATEWAY_URL,
    OPENAI_API_KEY,
    OPENAI_BASE_URL,
    ROLE,
)

# 支持的模型类型
LLMModel = Literal["deepseek-v4-flash", "deepseek-v4-pro", "gpt-4o", "gpt-4", "gpt-3.5-turbo"]


def resolve_wire_config(
    alias: str,
    config: dict,
    role: str,
    gateway_url: str = "",
    gateway_token: str = "",
) -> dict:
    """把"产品侧的模型别名配置"解析成"这一侧真正发请求要的三元组"（key / base_url / model）。

    分支只写在这一处——它是 `get_model_config` 与 `get_available_models` 共用的判据，
    分成两处就会漂移成"列表说能用、调用说不能用"。

    · **gateway 角色** → 上游原样。平台的厂商 key **只在这一侧存在**。
    · **desktop 角色且"网关地址 + 我的凭据"齐全** → 指向网关，带的是用户凭据，
      并且**发给网关的是别名**：别名 → 厂商模型 id 的翻译权归网关，
      桌面端不该知道第二个名字（知道了就会有两个模型 id 产地）。
    · **desktop 角色但还没配网关** → 沿用上游直连。**这是 L0-2 第 4 格要砍掉的那条腿**，
      留着只因开发机的 `backend/.env` 里有 key，而砍掉它的时机是网关真上线之后；
      在那之前它每次被走到都会在 factory 里打一行 warning，不静默。
    """
    if role == "gateway":
        if not config["api_key"]:
            raise ValueError(f"gateway 角色缺模型 {alias} 的上游 API Key（这是平台侧配置）")
        return config

    if not (gateway_url and gateway_token):
        if not config["api_key"]:
            raise ValueError(f"模型 {alias} 的 API Key 未配置")
        return config

    return {
        **config,
        "api_key": gateway_token,
        "base_url": desktop_provider_base_url(gateway_url),
        "model": alias,
    }


class LLMConfig:
    """LLM 配置（配置数据源：app.core.settings）"""

    DEFAULT_MODEL: LLMModel = "deepseek-v4-flash"

    # 🔥 Agent 统一用性价比模型：单核循环不做意图路由，完整对话历史让 LLM 自主判断任务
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

        返回的是**按角色解析后**的运行时配置（见 `resolve_wire_config`）：
        同一个别名在网关侧给出上游 key，在桌面侧给出网关地址与用户凭据。
        """
        model = model or cls.DEFAULT_MODEL
        if model not in cls.MODEL_MAPPING:
            raise ValueError(f"不支持的模型: {model}，支持的模型: {list(cls.MODEL_MAPPING.keys())}")
        return resolve_wire_config(model, cls.MODEL_MAPPING[model], ROLE, GATEWAY_URL, GATEWAY_TOKEN)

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
    def is_model_available(cls, model: str) -> bool:
        """这个模型**在当前角色下**能不能发请求。

        判据必须走 `resolve_wire_config`，不能自己去看 `MODEL_MAPPING[..]["api_key"]`——
        否则接上网关之后会出现"列表说能用、调用说不能用"（或者反过来）：
        桌面端的可用性从来不取决于本机有没有厂商 key。
        """
        config = cls.MODEL_MAPPING.get(model)
        if config is None:
            return False
        try:
            resolve_wire_config(model, config, ROLE, GATEWAY_URL, GATEWAY_TOKEN)
        except ValueError:
            return False
        return True

    @classmethod
    def get_available_models(cls) -> list[str]:
        return [m for m in cls.MODEL_MAPPING if cls.is_model_available(m)]


# 全局配置实例
llm_config = LLMConfig()

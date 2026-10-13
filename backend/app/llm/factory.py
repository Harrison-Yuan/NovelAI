"""
LLM 提供商工厂（Seam Consumer 层）

对齐 DeepSeek Harness 的 seam 三件套：
- **Definition**：app.llm.base.LLMProvider（抽象接口 + 统一后处理管道）
- **Provider**：deepseek.py / openai.py（协议层适配，注册到工厂即可用）
- **Consumer**（本文件）：按模型名获取 Provider 实例，不感知具体提供商

工厂维护 **Provider 注册表**（provider_name → Provider 类）：
- 新增提供商只需 `register_provider("qwen", QwenProvider)` + 在
  llm_config.MODEL_MAPPING 增加一条配置，无需修改本文件
- 实例缓存：同模型复用实例，避免重复初始化
"""
from typing import Optional, Type

from app.llm.base import LLMProvider
from app.core.gateway import gateway_entry_is_configured
from app.core.llm_config import llm_config
from app.core.logging_config import get_logger
from app.core.settings import ROLE

logger = get_logger(__name__)

# ═══════════════════════════════════════════════════════════
# Provider 注册表（Seam：注册即扩展）
# ═══════════════════════════════════════════════════════════

_provider_registry: dict[str, Type[LLMProvider]] = {}


def register_provider(provider_name: str, provider_cls: Type[LLMProvider]) -> None:
    """注册 Provider 类（幂等，重复注册覆盖）"""
    _provider_registry[provider_name] = provider_cls
    logger.info(f"✅ 注册 LLM Provider: {provider_name} -> {provider_cls.__name__}")


def get_provider_class(provider_name: str) -> Type[LLMProvider]:
    """按名称获取 Provider 类（未注册时抛 ValueError）"""
    if provider_name not in _provider_registry:
        raise ValueError(
            f"未注册的 LLM Provider: {provider_name}，"
            f"可用: {list(_provider_registry.keys())}。"
            f"请调用 register_provider() 注册"
        )
    return _provider_registry[provider_name]


# 全局 LLM 提供商实例缓存
_llm_providers: dict[str, LLMProvider] = {}


def get_llm_provider(model: Optional[str] = None) -> LLMProvider:
    """
    获取 LLM 提供商实例（缓存）

    Args:
        model: 模型名称（deepseek-v4-flash / gpt-4o 等，与 llm_config 对齐）
               如果为 None，使用默认模型（llm_config.get_default_model）

    Returns:
        LLM 提供商实例

    Raises:
        ValueError: 模型不支持、Provider 未注册或 API Key 未配置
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

    provider_name = config["provider"]
    model_name = config["model"]
    api_key = config["api_key"]
    base_url = config.get("base_url")

    # 桌面端还没配网关 ⇒ 这一条腿直连厂商（key 从本机 .env 来）。
    # 它是 L0-2 第 4 格要砍掉的过渡腿，所以每次真构造都留一行 warning：
    # "平台出 key"这条前提在开发机上看起来永远成立，就是因为没人把这种过渡态标出来。
    if ROLE == "desktop" and not gateway_entry_is_configured():
        logger.warning(
            "⚠️ 模型调用走**厂商直连**（%s）：未配置 AINOVEL_GATEWAY_URL / "
            "AINOVEL_GATEWAY_TOKEN。发布包里没有 .env，这一条在生产形态下不存在；"
            "开发期可用，但别把它当成「网关已接通」。" % provider_name
        )

    # 按注册表创建提供商实例（Seam：新增 Provider 只需注册，不改本文件）
    try:
        provider_cls = get_provider_class(provider_name)
        instance = provider_cls(
            api_key=api_key,
            model=model_name,
            base_url=base_url,
        )
        logger.info(f"✅ 初始化 LLM Provider: {provider_name} ({model_name})")
    except ValueError as e:
        logger.error(f"❌ Provider 未注册或创建失败: {e}")
        raise

    # 缓存实例
    _llm_providers[model] = instance
    return instance


def get_available_models() -> list[str]:
    """获取所有可用的模型列表"""
    return llm_config.get_available_models()


def get_default_model() -> str:
    """获取默认模型"""
    return llm_config.get_default_model()


def reset_llm_providers() -> None:
    """重置 Provider 缓存（测试用）"""
    global _llm_providers
    _llm_providers = {}


# ═══════════════════════════════════════════════════════════
# 内置 Provider 注册（Seam：内建 Provider 启动即注册）
# ═══════════════════════════════════════════════════════════

from app.llm.deepseek import DeepSeekProvider  # noqa: E402
from app.llm.openai import OpenAIProvider      # noqa: E402

register_provider("deepseek", DeepSeekProvider)
register_provider("openai", OpenAIProvider)

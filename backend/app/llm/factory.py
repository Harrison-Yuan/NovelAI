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
from app.core.llm_config import llm_config
from app.core.logging_config import get_logger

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
#
# 键是 `(模型别名, 这一把 api_key, base_url, 能力声明, 兼容开关)`：
# **缓存必须覆盖实例真正依赖的东西**。key 属于"这台机器现在的配置"（作者随时能在界面里
# 换一把），base_url 同理——自定义端点改地址而不换 key 是常见动作。
#
# ⚠️ `capabilities` 与 `compat` 也在这一串里，它们不是"调用时才读的参数"：
# `OpenAICompatibleProvider.__init__` 在**构造期**就把 `_max_tokens_field` /
# `_system_role` / `_thinking_format` 固化进了实例。只按前三项做键，作者按厂商那句 400
# 回到设置页把「输出上限字段名」从 `max_tokens` 改成 `max_completion_tokens`（或勾掉
# 「支持工具调用」），key 与地址一个字没动 ⇒ 命中旧实例 ⇒ 发出去的请求形状一个字没变。
# 那恰好是本注释原先声称要杀掉的"改了配置没反应，得重启"——只是这次是它自己造的。
# 这两格取自 `llm_config.get_model_static`（唯一的产地），在这里只做规范化，不另判一遍。
_llm_providers: dict[tuple, LLMProvider] = {}


def _instance_cache_key(model: str, api_key: str, base_url: Optional[str], config: dict) -> tuple:
    """实例真正依赖的那几格。顺序无关（dict 键可能来自配置文件）。"""
    caps = config.get("capabilities") or {}
    compat = config.get("compat") or {}
    return (
        model,
        api_key,
        base_url or "",
        tuple(sorted(caps.items())),
        tuple(sorted(compat.items())),
    )


def get_llm_provider(model: Optional[str] = None) -> LLMProvider:
    """
    获取 LLM 提供商实例（按"模型 + 当前这把 key"缓存）

    Args:
        model: 模型名称（deepseek-v4-flash / gpt-4o 等，与 llm_config 对齐）
               如果为 None，使用默认模型（llm_config.get_default_model）

    Returns:
        LLM 提供商实例

    Raises:
        ValueError: 模型不支持、Provider 未注册，或**这一侧唯一的 key 来源是空的**
            （gateway 缺上游配置 / desktop 没配模型 key，见 `resolve_wire_config`。
            desktop 缺 key 是 `MissingModelKey`——它与"连不上""厂商拒绝"是三件不同的事）
    """
    global _llm_providers

    # 如果未指定模型，使用默认模型
    if model is None:
        model = llm_config.get_default_model()
        logger.info(f"使用默认模型: {model}")

    # 获取模型配置：key 在这里**现读**（`get_model_config` 调 `model_config.api_keys()`），
    # 不在实例上留一份快照，也不在这里读环境变量。
    try:
        config = llm_config.get_model_config(model)
    except ValueError as e:
        logger.error(f"获取模型配置失败: {e}")
        raise

    provider_name = config["provider"]
    model_name = config["model"]
    api_key = config["api_key"]
    base_url = config.get("base_url")

    key = _instance_cache_key(model, api_key, base_url, config)
    if key in _llm_providers:
        return _llm_providers[key]

    # 按注册表创建提供商实例（Seam：新增 Provider 只需注册，不改本文件）
    try:
        provider_cls = get_provider_class(provider_name)
        instance = provider_cls(
            api_key=api_key,
            model=model_name,
            base_url=base_url,
            # 自定义端点带上 per-model 的能力与兼容开关；内置模型没有这两格，
            # 走各 Provider 自己的类级默认（与加这层之前完全一致）
            capabilities=config.get("capabilities"),
            compat=config.get("compat"),
        )
        logger.info(f"✅ 初始化 LLM Provider: {provider_name} ({model_name})")
    except ValueError as e:
        logger.error(f"❌ Provider 未注册或创建失败: {e}")
        raise

    # 同模型只留当前这把 key 那一份：旧 key 的实例继续躺在缓存里，就是把一份已经撤掉的凭据
    # 驻留在内存中，而它一旦被别的调用路径捞到，症状是"删掉的 key 还在用"。
    # 并发时正在用旧实例的调用不受影响（它们各自持有引用），只是不再被复用。
    for stale in [k for k in _llm_providers if k[0] == model and k != key]:
        _llm_providers.pop(stale)

    _llm_providers[key] = instance
    return instance


def get_default_model() -> str:
    """默认模型别名（薄壳，供不认识 `llm_config` 的调用方用）"""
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

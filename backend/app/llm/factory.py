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
from app.core.gateway import current_credential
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
# 键是 `(模型别名, 递给网关的凭据)`：**缓存必须覆盖实例真正依赖的东西**。
# 凭据现在属于一次运行（登录、刷新、换用户都会变），而实例按模型名缓存——只按模型名做键，
# 就是"第一个请求的凭据一路用到底"：刷新后的请求仍拿着旧 token，症状是"过一阵子突然 401"，
# 而根因藏在一张进程级 dict 里。
_llm_providers: dict[tuple[str, str], LLMProvider] = {}


def get_llm_provider(model: Optional[str] = None) -> LLMProvider:
    """
    获取 LLM 提供商实例（按"模型 + 当次凭据"缓存）

    Args:
        model: 模型名称（deepseek-v4-flash / gpt-4o 等，与 llm_config 对齐）
               如果为 None，使用默认模型（llm_config.get_default_model）

    Returns:
        LLM 提供商实例

    Raises:
        ValueError: 模型不支持、Provider 未注册，或**当前角色缺它唯一的出口**
            （gateway 缺上游 key / desktop 没配网关地址或本次执行段没有用户凭据，
            见 `resolve_wire_config`）
    """
    global _llm_providers

    # 如果未指定模型，使用默认模型
    if model is None:
        model = llm_config.get_default_model()
        logger.info(f"使用默认模型: {model}")

    # 凭据的唯一产地：当前执行段的绑定（请求由 auth 中间件绑，后台任务由 `credential_segment`
    # 绑它入队时捕获的快照）。不在这里读配置、也不在实例上留一份——那正是这一格要拆掉的两条后门。
    credential = current_credential()

    key = (model, credential)
    if key in _llm_providers:
        return _llm_providers[key]

    # 获取模型配置
    try:
        config = llm_config.get_model_config(model, credential=credential)
    except ValueError as e:
        logger.error(f"获取模型配置失败: {e}")
        raise

    provider_name = config["provider"]
    model_name = config["model"]
    api_key = config["api_key"]
    base_url = config.get("base_url")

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

    # 同模型只留当前凭据那一份：旧 token 的实例继续躺在缓存里，就是把一份过期凭据驻留在内存中，
    # 而它一旦被别的调用路径捞到，症状是"用刚登出的身份打网关"。并发时正在用旧实例的调用
    # 不受影响（它们各自持有引用），只是不再被复用。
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

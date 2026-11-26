"""
LLM 配置管理（2026 年 V4 模型矩阵）

模型事实（provider / 厂商 id / base_url / 窗口 / 上限 / 定价）**只在这一处**内置。
桌面角色的 key 不在这里，也不在 `settings`——它是用户自己配的，产地是 `app.core.model_config`。
本模块不自行读取环境变量（除了网关角色那一侧的上游配置），也不在任何地方留"两条腿"。
"""

from typing import Literal, Optional

from app.core import model_config
from app.core.settings import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_V4_FLASH_MODEL,
    DEEPSEEK_V4_PRO_MODEL,
    DEEPSEEK_API_BASE,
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
    keys: Optional[dict] = None,
) -> dict:
    """把"产品侧的模型别名配置"解析成"这一侧真正发请求要的三元组"（key / base_url / model）。

    一个角色只有一个行为，**没有"看情况退回另一条路"这一支**。分支只写在这里——
    它是 `get_model_config`、`served_aliases` 与桌面清单**共用**的判据，
    分成两处就会漂成"列表说能用、调用说不能用"。
    纯函数：不读全局、不读环境变量、不碰盘——`keys` 由调用方在调用时取来传进来。

    · **gateway** → 上游原样。平台的厂商 key **只在这一侧存在**。
    · **desktop** → `base_url` 与厂商模型 id 用上面那张内置表里的值，
      key 取**用户自己配的那一把**（`model_config`，按 provider 存）。
      没配就抛 `MissingModelKey`，**绝不回落 `backend/.env` 里那个全局 key**：
      回落一次就有两个产地，而开发机上恰好有那个值 ⇒ 这台机器永远测不出用户走的那条路
      （清单 v3.0 换尺子的第 2 条——开发机和用户走同一个框）。
    """
    if role == "gateway":
        if not config["api_key"]:
            raise ValueError(f"gateway 角色缺模型 {alias} 的上游 API Key（这是平台侧配置）")
        return config

    # 桌面侧唯一的 key 产地。`config` 里那条 `api_key` 是给网关用的上游配置，
    # 在这里读它 = 把刚断掉的回落腿从后门装回来，所以整张表只覆盖那一个字段。
    #
    # `key_provider` 只在自定义 provider 上出现：它的 `provider` 是驱动名（openai），
    # 而 key 存在用户起的那个 id 下（`my-gateway`）。两者分开，判据仍只有这一处。
    key_provider = config.get("key_provider") or config["provider"]
    return {**config, "api_key": model_config.resolve_key(key_provider, keys or {})}


def _custom_static(alias: str) -> dict:
    """用户自建 provider 的模型 → 与内置表同形的静态事实。

    别名的形状是 `{provider}/{model}`。`provider` 一律换成驱动名 `openai`（那是
    `llm/factory.py` 查注册表用的名字），用户起的 id 放进 `key_provider`（key 查找用）。
    两个字段分开是刻意的：合成一个，`provider` 就得同时当"驱动"和"key 的家"，
    而这两件事在自定义端点上是不同的两个字符串。
    """
    provider, separator, model_id = alias.partition("/")
    if not separator or not provider or not model_id:
        raise ValueError(f"不支持的模型: {alias}")
    entry = model_config.custom_providers().get(provider)
    if entry is None:
        raise ValueError(f"不支持的模型: {alias}（本机没有名为 {provider} 的模型服务）")
    model = next((item for item in entry.models if item.id == model_id), None)
    if model is None:
        raise ValueError(f"不支持的模型: {alias}（{provider} 下没有这个模型）")
    return {
        "provider": "openai",
        "key_provider": provider,
        "model": model.id,
        "base_url": entry.base_url,
        "context_length": model.context_length,
        "max_output_tokens": model.max_output_tokens,
        # 能力与兼容开关随静态事实一起走：factory 建实例时只有这一个来源，
        # 不允许它再去读一次配置文件（那就是第二个产地）。
        # 这里没有 `supports_reasoning`：作者那一侧"要不要思考"由 `compat.thinking_format`
        # 一个人说（见 `_parse_compat`），再放一格同义的声明就是两个产地管同一件事。
        "capabilities": {
            "supports_tools": model.supports_tools,
        },
        "compat": dict(model.compat),
        "custom": True,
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

    #: provider 级别的**展示事实**（界面上那一句"去哪拿 key"、显示名）。
    #: 与 key、base_url 一样属于"内置、不给用户编辑"的那一类（清单 v3.0 换尺子第 1 条）：
    #: 作者只需要知道去哪儿申请、这一家大概什么价，不需要在我们的界面里重新发明一个 provider。
    #: 单独一层（而不是塞进 `MODEL_MAPPING` 的每一条）：同一把 key 下的多个别名共用这些字段，
    #: 抄三遍就有三个产地，改 URL 时漏一处的症状是"三个入口有两个还指向旧页面"。
    #:
    #: `offers_setup` = 这一家**要不要出现在设置页**。刻意不是"内置了就都摆出来"：
    #: `MODEL_MAPPING` 里还挂着 openai 那三个别名，但它们在 BYOK 形态下既没有可靠定价、
    #: 也没有做过一次真验实，把输入框摆出去等于给作者一个"照着做就会失败"的入口，
    #: 而最坏的一下是他把 DeepSeek 的 key 粘进 OpenAI 那格——后端会照存并去 OpenAI 验，
    #: 回来说的一句他看不懂的话。上线形态只支持 DeepSeek；要加一家，先补齐它的定价与验实。
    PROVIDER_PRESENTATION = {
        "deepseek": {
            "display_name": "DeepSeek",
            "key_page_url": "https://platform.deepseek.com/api_keys",
            "offers_setup": True,
        },
        "openai": {
            "display_name": "OpenAI",
            "key_page_url": "https://platform.openai.com/api-keys",
            "offers_setup": False,
        },
    }

    @classmethod
    def get_default_model(cls) -> str:
        """默认模型：用户选过就用它，没选过用内置那一格。

        选过的别名认不出来（手改坏 / provider 被删）时**静默退回内置默认**，不抛异常：
        这个函数被"打开应用"的路径调用，为一个坏字段让整个界面起不来，代价远大于
        悄悄用回默认（作者在设置页里仍看得见自己选的那一项已经不在了）。
        """
        chosen = model_config.default_model()
        if chosen:
            try:
                cls.get_model_static(chosen)
                return chosen
            except ValueError:
                pass
        return cls.DEFAULT_MODEL

    @classmethod
    def get_worker_model(cls) -> str:
        """Agent 主循环用的模型：跟用户选的默认模型走。

        `WORKER_MODEL` 保留为"没选过"时的兜底常量。写作链的每一步都走这个模型，
        所以"接入高级模型"能不能真的生效，判据就在这一格。
        """
        chosen = model_config.default_model()
        if chosen:
            try:
                cls.get_model_static(chosen)
                return chosen
            except ValueError:
                pass
        return cls.WORKER_MODEL

    @classmethod
    def get_utility_model(cls) -> str:
        """内务模型（上下文压缩、摘要、起名）：优先内置的便宜那一档。

        为什么需要它：这些调用发生在主任务内部，用主模型会按主模型的价反复计费；
        但**不能**因此写死 `deepseek-v4-flash`——只配了自定义端点的作者没有那把 key，
        压缩一跑就抛 `MissingModelKey`，表现是"聊到一半突然报错"。所以：
        内置那档真能用就用它，否则退回用户选的主模型（贵一点，但不会失败）。
        """
        try:
            resolve_wire_config(
                "deepseek-v4-flash",
                cls.MODEL_MAPPING["deepseek-v4-flash"],
                ROLE,
                model_config.api_keys(),
            )
            return "deepseek-v4-flash"
        except (ValueError, KeyError):
            return cls.get_worker_model()

    @classmethod
    def get_default_model_config(cls) -> dict:
        """获取默认模型的完整配置"""
        return cls.MODEL_MAPPING[cls.DEFAULT_MODEL]

    @classmethod
    def get_model_config(cls, model: str | None = None) -> dict:
        """
        获取模型配置，入参为 None 时返回默认模型配置

        返回的是**按角色解析后**的运行时配置（见 `resolve_wire_config`）：
        同一个别名在网关侧给出上游 key，在桌面侧给出内置的 base_url 与**用户自己配的 key**。

        桌面侧的 key 在**调用时**读（`model_config.api_keys()`），不在 import 期固化：
        作者粘完 key 不该需要重启进程——而 Provider 实例是缓存的，所以缓存键也带上这把 key
        （见 `llm/factory.py`）。
        """
        alias = model or cls.DEFAULT_MODEL
        return resolve_wire_config(alias, cls.get_model_static(alias), ROLE, model_config.api_keys())

    @classmethod
    def get_model_static(cls, model: str | None = None) -> dict:
        """模型的**静态事实**（上下文窗口、最大输出、定价）：不解析角色、不看凭据。

        这些数字属于"模型是什么"，不属于"这一侧能不能把请求发出去"。让它们走
        `resolve_wire_config` 会造出一个假象：没配网关的桌面端连"窗口有多大"都答不上来，
        于是崩溃点从"发请求"漂进 `message_compactor` 的预算算术里——
        该抛的是同一句 `ValueError`，但读代码的人得先懂预算才知道根因在配置。
        """
        model = model or cls.get_default_model()
        if model in cls.MODEL_MAPPING:
            return cls.MODEL_MAPPING[model]
        if "/" in model:
            return _custom_static(model)
        raise ValueError(f"不支持的模型: {model}，支持的模型: {cls.known_aliases()}")

    @classmethod
    def known_aliases(cls) -> list[str]:
        """"这个版本认识的模型别名"的唯一清单：内置表 + 用户自建。

        清单端点、`desktop_aliases` 与报错文案都从这里取，别的地方不许再拼一遍
        `MODEL_MAPPING.keys() + 自定义`——那正是"列表说能用、调用说不能用"的产地。
        """
        aliases = list(cls.MODEL_MAPPING.keys())
        for provider, entry in model_config.custom_providers().items():
            aliases.extend(f"{provider}/{item.id}" for item in entry.models)
        return aliases

    @classmethod
    def get_context_length(cls, model: str | None = None) -> int:
        """获取模型上下文窗口大小"""
        return cls.get_model_static(model)["context_length"]

    @classmethod
    def get_max_output_tokens(cls, model: str | None = None) -> int:
        """获取模型最大输出 token 数"""
        return cls.get_model_static(model)["max_output_tokens"]

    @classmethod
    def get_pricing(cls, model: str | None = None) -> dict:
        """获取模型定价（元/百万 tokens）: {cache_hit_input, input, output}

        缺省时返回默认模型的定价；未配置定价的模型返回 0（成本显示为 0）。

        ⚠️ 这张表在 desktop 角色下**仍然是本机的**：定价权威回服务端是 L0-2 第 5 格，
        不在这一格解决。
        """
        return cls.get_model_static(model).get("pricing", {})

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
    def served_aliases(cls) -> list[str]:
        """**站在网关立场上**回答：平台真配了上游 key、因此能服务的别名。

        判据走 `resolve_wire_config(..., "gateway")`，不复述"有没有 key"——
        复述一遍就会漂成"列表说能用、调用说不能用"。
        角色是**写死的 gateway**，不是读进程 `ROLE`：3a 的清单端点只会挂在网关角色上，
        而这个函数回答的本来就只有"上游那边够不够得着"这一件事。

        BYOK（清单 v3.0 改判）之后桌面端不再连它，但**这份实现要留着**——
        它就是以后"订阅档"那一档的网关侧实现，删掉等于把那一档重新写一遍。

        它**不是**一个可用性谓词。原先这里成对写着 `is_model_available` / `get_available_models`，
        会按进程角色猜"桌面端能不能用"——那才是第二个产地。桌面侧的答案在
        `desktop_aliases()`（本机那份用户配置），两边各自只有一个判据处。
        """
        served = []
        for alias, config in cls.MODEL_MAPPING.items():
            try:
                resolve_wire_config(alias, config, "gateway")
            except ValueError:
                continue
            served.append(alias)
        return served

    @classmethod
    def desktop_aliases(cls, keys: dict) -> list[str]:
        """**站在桌面立场上**回答：用户配了 key 的 provider 底下，哪些别名现在能发请求。

        与 `served_aliases()` 同一个形状：**判据走解析器，不复述**"这个 provider 有没有 key"。
        复述一遍的结局是"下拉里能选、点发送必 500"，而这两句话隔着一次网络往返，没人对得上。
        `keys` 由调用方传进来（清单端点自己现读一次），所以这里也不藏第二个产地。
        """
        usable = []
        for alias in cls.known_aliases():
            try:
                resolve_wire_config(alias, cls.get_model_static(alias), "desktop", keys)
            except ValueError:
                continue
            usable.append(alias)
        return usable


# 全局配置实例
llm_config = LLMConfig()

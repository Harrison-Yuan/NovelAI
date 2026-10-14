"""
LLM 配置管理（2026 年 V4 模型矩阵）

统一配置数据源：所有模型名/API Key/Base URL 来自 app.core.settings。
本模块只做模型映射和工厂入口，不自行读取环境变量。
"""

from typing import Literal

from app.core.gateway import MissingEgressCredential, desktop_provider_base_url
from app.core.settings import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_V4_FLASH_MODEL,
    DEEPSEEK_V4_PRO_MODEL,
    DEEPSEEK_API_BASE,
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
    credential: str = "",
) -> dict:
    """把"产品侧的模型别名配置"解析成"这一侧真正发请求要的三元组"（key / base_url / model）。

    一个角色只有一个行为，**没有"看情况退回另一条路"这一支**。分支只写在这里——
    它是 `get_model_config` 与 `served_aliases` 共用的判据，分成两处就会漂成
    "列表说能用、调用说不能用"。

    · **gateway** → 上游原样。平台的厂商 key **只在这一侧存在**。
    · **desktop** → 网关地址 + **当次运行的用户凭据**，且**发给网关的是别名**
      （别名 → 厂商 id 的翻译权归网关；两边都认识厂商 id 就是两个模型 id 产地）。
      缺任何一件就抛，**绝不退回厂商 key**：退一次，"平台出 key"这条前提就从后门没了——
      而开发机的 `backend/.env` 里恰好有 key，于是这台机器上永远看不出自己在退。
    """
    if role == "gateway":
        if not config["api_key"]:
            raise ValueError(f"gateway 角色缺模型 {alias} 的上游 API Key（这是平台侧配置）")
        return config

    if not gateway_url:
        raise ValueError(
            "desktop 角色的模型调用只有网关这一个出口，缺 AINOVEL_GATEWAY_URL；"
            "不会退回厂商 key——那等于让每台客户端自己决定走不走网关。"
            "本地要跑通模型调用，请再起一个 AINOVEL_ROLE=gateway 的进程，然后配上这个地址。"
        )

    if not credential:
        # 与上一条**必须分开报**：缺地址是"这台机器没配出口"（改配置），
        # 缺凭据是"这次执行段不在任何登录态里"（后台任务、脚本、请求没带 Authorization）。
        # 合成一句会让人去查错的那个旋钮；而给它留进程级兜底，就等于把刚删掉的
        # `AINOVEL_GATEWAY_TOKEN` 从后门装回来——没登录的调用也能烧平台的钱。
        raise MissingEgressCredential(
            f"desktop 角色没有可递给网关的用户凭据（模型 {alias}）：本次执行段不在任何登录态里。"
            f"请求由 auth 中间件把 Authorization 绑进执行段（middlewares/auth_middleware.py）；"
            f"后台任务用的是**排它那一刻**捕获的快照（services/background_tasks.py、"
            f"novel_services/data/story_state.py、services/summary/understanding.py）——"
            f"快照为空说明排这次任务时就没有登录态（或进程重启后从盘上恢复），请重新登录后重新触发。"
            f"本机不判 token 过期：判过期要的就是签发密钥，那正是桌面端不许持有的东西，"
            f"过期由网关拒绝。"
        )

    return {
        **config,
        "api_key": credential,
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
    def get_model_config(cls, model: str | None = None, credential: str = "") -> dict:
        """
        获取模型配置，入参为 None 时返回默认模型配置

        返回的是**按角色解析后**的运行时配置（见 `resolve_wire_config`）：
        同一个别名在网关侧给出上游 key，在桌面侧给出网关地址与**当次运行的用户凭据**。
        `credential` 由出网点（`llm/factory.py`）从执行段绑定里取来传进来——
        配置项里没有它，实例上也不存它，缺了就是硬失败。
        """
        alias = model or cls.DEFAULT_MODEL
        return resolve_wire_config(
            alias, cls.get_model_static(alias), ROLE, GATEWAY_URL, credential
        )

    @classmethod
    def get_model_static(cls, model: str | None = None) -> dict:
        """模型的**静态事实**（上下文窗口、最大输出、定价）：不解析角色、不看凭据。

        这些数字属于"模型是什么"，不属于"这一侧能不能把请求发出去"。让它们走
        `resolve_wire_config` 会造出一个假象：没配网关的桌面端连"窗口有多大"都答不上来，
        于是崩溃点从"发请求"漂进 `message_compactor` 的预算算术里——
        该抛的是同一句 `ValueError`，但读代码的人得先懂预算才知道根因在配置。
        """
        model = model or cls.DEFAULT_MODEL
        if model not in cls.MODEL_MAPPING:
            raise ValueError(f"不支持的模型: {model}，支持的模型: {list(cls.MODEL_MAPPING.keys())}")
        return cls.MODEL_MAPPING[model]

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

        它**不是**一个可用性谓词。原先这里成对写着 `is_model_available` / `get_available_models`，
        会按进程角色猜"桌面端能不能用"——而桌面端能不能用**从来不是本机的事实**：
        取决于网关活不活、这个用户有没有凭据、平台给他剩多少额度，三样都在对面。
        留着一个会猜的谓词就是留着第二个产地，所以整对删掉（生产代码里本来也零读者）。
        桌面侧的可用性由网关的清单回答，见 L0-2 第 3 格 3b。
        """
        served = []
        for alias, config in cls.MODEL_MAPPING.items():
            try:
                resolve_wire_config(alias, config, "gateway")
            except ValueError:
                continue
            served.append(alias)
        return served


# 全局配置实例
llm_config = LLMConfig()

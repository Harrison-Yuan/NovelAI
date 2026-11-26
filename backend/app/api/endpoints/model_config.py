"""模型配置的读写口（上线清单 L0-2 b2）：界面上那一个输入框接的就是这里。

三件事的形状由"作者的上手难度"定，不由 REST 的整洁定：

① **保存即验真**（`PUT` 里顺手发一次最小请求）。原本可以拆成"保存"和"验证"两个按钮，
   但那是把"要不要验"这个决定推给了用户——他不知道需要验、也不会主动去点。粘完就知道
   成不成，是 BYOK 唯一不能省的一步：等他写完一段 prompt 点生成才发现 key 错，
   砸的是口碑，而且他会以为是应用坏了。
② **验真失败也保留那把 key**。丢掉他的粘贴等于让他从头再粘一次，而第二次很可能因为
   多了个空格又失败；正确形状是"存下来了，但厂商不认它"＋分档的原因（见 model_verification）。
③ **这个口永远不回显 key 原文**，只有掩码。它是唯一一个**收到**凭据的端点，
   也因此是审计中间件最容易顺手记下来的那一个——脱敏在
   `middlewares/audit_middleware.py` 按字段名做，封条见 `tests/test_model_key_leak.py`。
"""

from typing import Any, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.core import model_config
from app.core.llm_config import LLMConfig
from app.llm.tokenizer_utils import count_tokens
from app.services import model_verification as verify

router = APIRouter()


class KeySubmit(BaseModel):
    """提交一把 key。字段名刻意就叫 `api_key`：审计脱敏按这个名字认，改名要同步过去。"""

    provider: str = Field(min_length=1, max_length=40)
    api_key: str = Field(min_length=1, max_length=400)


class ProviderView(BaseModel):
    provider: str
    display_name: str
    key_page_url: str
    configured: bool
    masked_key: str
    aliases: List[str]
    pricing: dict
    cost_preview: dict
    #: 用户自建的 provider。内置的 `False`，界面上也就没有"编辑 / 删除"两颗按钮。
    custom: bool = False
    #: 自定义 provider 的端点地址。它**不是凭据**，可以出参；内置 provider 给空串。
    base_url: str = ""
    #: 自定义 provider 的模型清单（含能力与兼容开关），界面据此画模型行。
    models: List[dict] = []
    #: 这条 provider 的 key 是否可由界面撤掉（内置的也 true，自定义的删整条另有入口）
    removable: bool = True
    #: 地址会把 key 明文送出本机时的那句提醒（空串 = 不必提醒）。
    #: 判据与话都只有一个产地：`model_config.insecure_transport_verdict`。
    transport_note: str = ""


def _unknown_cost_preview() -> dict:
    """自定义端点没有定价数据时的成本预告。

    与内置 provider 的"没定价"是同一句话（见 `_cost_preview`）：不猜价格，
    更不许落到 0——那在界面上读起来像"这家免费"。
    """
    return {
        "known": False,
        "output_chars": PREVIEW_OUTPUT_CHARS,
        "approx_output_tokens": None,
        "approx_cost_rmb": None,
        "scope": "自定义端点没有定价数据，这里不猜价格（不代表免费）",
    }


def _provider_views(stored: model_config.StoredConfig) -> List[ProviderView]:
    """把内置表与用户自建的 provider 收成界面要的那串卡片。

    `configured` / `masked_key` 都来自**这一次读盘的结果**（`stored`），不在这里再读一遍文件：
    读了就有第二个"当前配置"，而它与端点另一处给的 `problem` 迟早会各说一套。
    """
    grouped: dict[str, list[str]] = {}
    for alias, config in LLMConfig.MODEL_MAPPING.items():
        grouped.setdefault(config["provider"], []).append(alias)

    views: List[ProviderView] = []
    for provider, aliases in grouped.items():
        presentation = LLMConfig.PROVIDER_PRESENTATION.get(provider, {})
        if not presentation.get("offers_setup", False):
            # 内置不等于该出现在第一屏，理由见 PROVIDER_PRESENTATION 那段
            continue
        key = stored.keys.get(provider, "")
        default_alias = aliases[0]
        views.append(
            ProviderView(
                provider=provider,
                display_name=str(presentation.get("display_name") or provider),
                key_page_url=str(presentation.get("key_page_url") or ""),
                configured=bool(key),
                masked_key=model_config.mask(key),
                aliases=aliases,
                pricing=LLMConfig.get_pricing(default_alias),
                cost_preview=_cost_preview(default_alias),
            )
        )

    for provider, entry in stored.custom.items():
        key = entry.api_key or stored.keys.get(provider, "")
        views.append(
            ProviderView(
                provider=provider,
                display_name=entry.label or provider,
                key_page_url="",
                configured=bool(key),
                masked_key=model_config.mask(key),
                aliases=[f"{provider}/{model.id}" for model in entry.models],
                pricing={},
                cost_preview=_unknown_cost_preview(),
                custom=True,
                base_url=entry.base_url,
                transport_note=model_config.insecure_transport_verdict(entry.base_url),
                models=[
                    {
                        "id": model.id,
                        "label": model.label,
                        "context_length": model.context_length,
                        "max_output_tokens": model.max_output_tokens,
                        "supports_tools": model.supports_tools,
                        "compat": dict(model.compat),
                    }
                    for model in entry.models
                ],
            )
        )
    return views


#: 成本预告的口径：**只按输出估**这么多个汉字。
#: 为什么不估输入：一次生成的输入是整个工作上下文（大纲 + 前文 + 设定），长度随书与轮次变，
#: 报一个"通常这么大"的平均值只会让真实账单看起来"不对，是不是坑我"。
#: 界面因此要说清这是下限性质的估算，而不是"一章就这么多"。
PREVIEW_OUTPUT_CHARS = 3_000


def _cost_preview(alias: str) -> dict[str, Any]:
    """"写出 3000 字大约花多少钱"——数字由后端的两个既有产地算，界面只印。

    token 估算走 `tokenizer_utils.count_tokens`（它对中文的降级路径**恒偏大**，
    用在成本预告上正好：报高了作者不会在账单上被惊吓第二次，报低了才会）。

    ⚠️ 没有定价数据时给的是 `known: False`，**不是 0**。上一版让它落到 0，界面照搬就成了
    「写出 3000 字 ≈ ¥0」——在 BYOK 里"显示得比实际便宜"是最伤信任的一种错法，
    而那一句还读起来像"这家免费"。宁可承认不知道。
    """
    pricing = LLMConfig.get_pricing(alias)
    if not pricing:
        return {
            "known": False,
            "output_chars": PREVIEW_OUTPUT_CHARS,
            "approx_output_tokens": None,
            "approx_cost_rmb": None,
            "scope": "这一家还没有可靠的定价数据，这里不猜价格（不代表免费）",
        }
    approx_tokens = count_tokens("字" * PREVIEW_OUTPUT_CHARS)
    return {
        "known": True,
        "output_chars": PREVIEW_OUTPUT_CHARS,
        "approx_output_tokens": approx_tokens,
        "approx_cost_rmb": LLMConfig.estimate_cost_rmb(output_tokens=approx_tokens, model=alias),
        "scope": "只按输出估，不含输入上下文（那部分随书与轮次变）",
    }


def known_providers() -> set[str]:
    """这个版本**开放设置**的 provider 集合。

    刻意不是"`MODEL_MAPPING` 里有谁"：内置表里还挂着没定价、没验实的家（见
    `PROVIDER_PRESENTATION.offers_setup`）。放进来的判据是"作者照着做不会失败"——
    认全表等于允许绕过界面去配一家我们还没测过的厂商，而那一条路径上的失败会由我们来挨骂。

    `DELETE` 不受此限：撤掉一把历史遗留的 key 永远是安全动作，不该因为"这家现在不开放"而拒绝。
    """
    return {
        config["provider"]
        for config in LLMConfig.MODEL_MAPPING.values()
        if LLMConfig.PROVIDER_PRESENTATION.get(config["provider"], {}).get("offers_setup", False)
    }


def keyable_providers() -> set[str]:
    """能收 key、能验真的 provider 集合 = 开放设置的内置那几家 **+ 作者自己建过定义的**。

    自定义 provider 必须算进来，否则设置页里那张卡片上的 key 输入框是条死路：
    `ProviderCardBlock` 给每张卡片（含自定义的）都画了输入框与「保存并验证」，
    而它打的是 `PUT /model-config` —— 只认 `known_providers()` 时，作者照表单文案
    "先建端点、之后再填 key" 回来补 key，永远只会看到
    「这个应用目前只支持在设置页里给出的那几家的 key」。
    那家是他刚亲手加的，这句话在这个界面上就是假的。

    判据仍然只有一处：这一格不重复校验 id 形状，只回答"盘上有没有这家"。
    """
    return known_providers() | set(model_config.custom_providers())


def _verdict_payload(verdict: verify.Verdict) -> dict[str, Any]:
    return {
        "ok": verdict.ok,
        "reason": verdict.reason,
        "message": verdict.message,
        # detail 只放厂商原文与状态码，永不含 key：它会被界面直接显示出来
        "detail": verdict.detail,
    }


@router.get("/model-config")
def read_model_config(current_user=Depends(get_current_user)) -> dict[str, Any]:
    """设置页的初始状态：每个 provider 一张卡片（配没配、掩码、去哪拿 key、大概什么价）。"""
    stored = model_config.load()
    views = _provider_views(stored)
    return {
        "providers": [view.model_dump() for view in views],
        # 与清单端点同一句分野：没配 ≠ 配过但读不出来。合成一句会让人重做已经做过的那一步。
        "problem": stored.problem,
        "config_path": str(model_config.config_path()),
        # 界面顶部那个"默认模型"下拉要显示当前选中项；空串 = 用内置默认
        "default": LLMConfig.get_default_model(),
        "selected": stored.default_model,
    }


@router.put("/model-config")
async def submit_model_key(
    body: KeySubmit, current_user=Depends(get_current_user)
) -> dict[str, Any]:
    """存下这把 key，并**当场验一次**（见模块 docstring 的 ①②）。"""
    name = (body.provider or "").strip().lower()
    if name not in keyable_providers():
        # 这句会原样出现在界面上：不许有 Python 的 repr 列表，也不许有函数名。
        # 上一版把 `sorted(known_providers())` 直接印出来，作者看到的是一串方括号和引号。
        raise HTTPException(
            status_code=400,
            detail="这个应用目前只支持在设置页里给出的那几家的 key。",
        )

    try:
        model_config.set_api_key(name, body.api_key)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None

    verdict = await verify.verify_provider(name)
    stored = model_config.load()
    views = _provider_views(stored)
    return {
        "saved": True,
        "provider": name,
        "masked_key": model_config.mask(stored.keys.get(name, "")),
        "verified": verdict.ok,
        "verification": _verdict_payload(verdict),
        "providers": [view.model_dump() for view in views],
    }


class VerifyRequest(BaseModel):
    """要求重验**盘上那把**。刻意不收 key——见下面那段注释。"""

    provider: str = Field(min_length=1, max_length=40)


@router.post("/model-config/verify")
async def reverify_saved_key(
    body: VerifyRequest, current_user=Depends(get_current_user)
) -> dict[str, Any]:
    """重验一次已经存着的 key（"刚才网络不好，再试一下"那颗按钮）。

    这里原本设计成"可以拿一串还没保存的 key 先试试"，被自己否掉了两个理由：
    ① 为了用那把临时 key，得先写进配置文件再改回来——"我只是试试看"于是在盘上留下了
       一个他以为没保存的凭据，这与 b1 选机器级文件的初衷（不悄悄扩散）相反；
    ② 它是**第二个收凭据的口**，多一个口就多一处审计与日志的外泄面，而它换来的便利
       只有"保存前先看一眼"——可 `PUT` 已经做到了：存下来、验、失败也保留并说清原因。
    """
    name = (body.provider or "").strip().lower()
    if name not in keyable_providers():
        raise HTTPException(status_code=400, detail="这一家现在不在设置页里，无法验证。")

    verdict = await verify.verify_provider(name)
    return {"provider": name, "verified": verdict.ok, "verification": _verdict_payload(verdict)}


@router.delete("/model-config/{provider}")
def remove_model_key(provider: str, current_user=Depends(get_current_user)) -> dict[str, Any]:
    """撤掉一把 key。没配过也当成功（界面上的"清除"不该因为本来就没有而报错）。"""
    name = (provider or "").strip().lower()
    model_config.clear_api_key(name)
    stored = model_config.load()
    views = _provider_views(stored)
    return {
        "cleared": True,
        "provider": name,
        "providers": [view.model_dump() for view in views],
    }


# ═══════════════════════════════════════════════════════════
# 自定义模型服务（OpenAI 兼容端点）
# ═══════════════════════════════════════════════════════════


class CustomModelSpec(BaseModel):
    """一家自定义端点下的一个模型。字段与盘上 JSON 同形，校验只有 `save_provider` 一处。"""

    id: str = Field(min_length=1, max_length=120)
    label: str = ""
    # 默认取内置 DeepSeek V4 的同一档（"默认最高"）：窗口按小算会让压缩比实际更早触发
    context_length: int = 1_000_000
    max_output_tokens: int = 384_000
    supports_tools: bool = True
    #: 兼容开关（`max_tokens_field` / `system_role` / `thinking_format`），闭集见 model_config
    compat: dict = Field(default_factory=dict)


class ProviderSubmit(BaseModel):
    """新建或整份替换一家自定义模型服务。

    `api_key` 允许为空：先建好端点与模型、之后再填 key 是合理的一步
    （此时这家卡片是"未配置"，第一次生成会报 `MissingModelKey`，那正是它该说的话）。
    """

    provider: str = Field(min_length=1, max_length=40)
    label: str = Field(default="", max_length=80)
    base_url: str = Field(min_length=1, max_length=500)
    api_key: str = Field(default="", max_length=400)
    models: List[CustomModelSpec] = Field(min_length=1, max_length=50)


@router.put("/model-config/provider")
async def submit_custom_provider(
    body: ProviderSubmit, current_user=Depends(get_current_user)
) -> dict[str, Any]:
    """保存一家自定义端点，并在有 key 的情况下**当场验一次**（与内置 provider 同一规矩）。

    没有 key 就不验：那会得到"本机还没有这一家的 key"，而作者此刻明明刚被告知
    "可以不填"——把两句互相打架的话连着弹出来，比不弹更糟。
    """
    name = (body.provider or "").strip().lower()
    try:
        model_config.save_provider(
            name,
            api_key=body.api_key,
            base_url=body.base_url,
            label=body.label,
            models=[model.model_dump() for model in body.models],
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None

    stored = model_config.load()
    verdict = None
    if stored.keys.get(name):
        verdict = await verify.verify_provider(name)
    views = _provider_views(stored)
    return {
        "saved": True,
        "provider": name,
        "masked_key": model_config.mask(stored.keys.get(name, "")),
        "verification": _verdict_payload(verdict) if verdict else None,
        "providers": [view.model_dump() for view in views],
    }


@router.delete("/model-config/provider/{provider}")
def delete_custom_provider(
    provider: str, current_user=Depends(get_current_user)
) -> dict[str, Any]:
    """整条删掉一家自定义端点（定义 + key）。没建过也当成功（幂等）。"""
    name = (provider or "").strip().lower()
    model_config.remove_provider(name)
    stored = model_config.load()
    views = _provider_views(stored)
    return {
        "removed": True,
        "provider": name,
        "providers": [view.model_dump() for view in views],
    }


class DefaultModelSelect(BaseModel):
    """设默认模型。空串 = 恢复内置默认。"""

    alias: str = Field(default="", max_length=160)


@router.put("/model-config/default")
def choose_default_model(
    body: DefaultModelSelect, current_user=Depends(get_current_user)
) -> dict[str, Any]:
    """选定默认模型（agent 的每一步都走它）。

    这里校验别名认不认识——用的是 `get_model_static` 这个既有判据，不另写一套：
    设进去一个不认识的别名，症状是"设置页说保存成功、第一次生成说模型不支持"。
    空串是合法输入（恢复内置默认），不校验。
    """
    alias = (body.alias or "").strip()
    if alias:
        try:
            LLMConfig.get_model_static(alias)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from None
    model_config.set_default_model(alias)
    return {
        "default": LLMConfig.get_default_model(),
        "selected": alias,
    }

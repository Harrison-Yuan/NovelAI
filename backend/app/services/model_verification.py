"""验真：这把 key 到底能不能用，以及**不能用的是哪一件**（上线清单 L0-2 b2）。

BYOK 把账单从运营方挪到作者手上，连带把厂商的错误也挪到了界面上。原来那些 401/402/429
是网关的事，界面只需说"平台那边不行"；现在它们直接落在作者眼前，而**翻译错了就是"作者
以为是我们坏了"**——所以这一格的产品要求不是"报错要全"，而是"这几件事不许合成一句话"：

· 本机没配 key        → 作者自己能修，重跑不会好（`model_config.MissingModelKey`）
· 配了但厂商不认这把 key → 要么重粘、要么去厂商后台看，跟网络无关
· 余额不足            → 去充值，配置一个字都没错
· 被限流 / 连不上      → 等一会或看网络，**别让他去改那份没错的配置**
· 连上了但厂商没回话   → 只有"稍后再验一次"这一件事可做，且**key 已经存下了**（别叫他重粘）

分档只写在这一处（`classify_failure` 是纯函数：不碰盘、不发请求、不读环境变量），
界面上的每一句话都由它派生。前端重述一遍就有两套答案——那条纪律从 3b 起一直没改。
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Optional

#: 分档名。**前端按这些值挑语气**（绿/红），句子全部由本模块写好原样上屏，所以这些值是一份
#: 契约不是实现细节：加一档要同时给一句人话，改一档要问界面那边的测试。
REASON_OK = "ok"
REASON_KEY_REJECTED = "key_rejected"
REASON_INSUFFICIENT_BALANCE = "insufficient_balance"
REASON_RATE_LIMITED = "rate_limited"
REASON_MODEL_UNAVAILABLE = "model_unavailable"
REASON_NETWORK = "network"
REASON_TIMEOUT = "timeout"
REASON_UNEXPECTED = "unexpected"
#: 本机这一侧的失败：那把 key 根本不在盘上。它**必须与 `key_rejected` 分开**——
#: 后者说的是"厂商看过、拒了"，作者该去重粘或查后台；前者说的是"没东西可发"，
#: 去查网络、去厂商后台重发一把 key 都是白跑一趟。
REASON_NO_LOCAL_KEY = "no_local_key"

#: 验真这一等**最多等多久**（秒）。
#:
#: 它必须**明显小于渲染进程那个 30 秒的 axios 超时**（`frontend-electron/src/api/client.ts`）：
#: 超了就是 axios 先掐断，作者看到的是 `timeout of 30000ms exceeded` 那句英文，
#: 而真相是"key 已经存下了、我们还在等厂商"——一步好好的保存被显示成整步失败。
#: 厂商侧那条腿自己不会这么快放手（`DeepSeekProvider` 的超时下限是 120 秒），
#: 所以这个上限必须由验真自己钉住。
VERIFY_TIMEOUT_SECONDS = 25.0

#: 正文里出现这些片段就归到对应一档，**优先看正文、其次看状态码**：
#: 各家网关对同一个拒绝给的码并不一致（余额不足常见 402，也有包成 400 的），
#: 只认码会把"该去充值"说成"配置有误"，那是最坏的一种误报——他会去改一份没错的配置。
_BALANCE_MARKS = ("insufficient balance", "余额不足", "insufficient_quota", "quota exceeded")
_MODEL_MARKS = (
    "does not exist",
    "模型不存在",
    "unknown model",
    "no access to model",
)
_RATE_MARKS = ("rate limit", "too many requests", "限流")
_AUTH_MARKS = ("authentication", "invalid api key", "api key is invalid", "unauthorized", "身份")


@dataclass(frozen=True)
class Verdict:
    """一次验真的结论。`detail` 只放**不含凭据**的厂商原文与码——原文可能被日志带走。"""

    reason: str
    ok: bool
    message: str
    detail: str = ""


def _mark_hit(text: str, marks: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(mark in lowered for mark in marks)


def _is_model_unknown(text: str) -> bool:
    """"这个模型不认识"这一档要**两个词同时出现**才算。

    只认 "does not exist" 会把"文件不存在""作品不存在"也算成模型问题，而那句文案叫作者
    "换个别名"——他会照着去改一份没错的配置。真实措辞也不是整齐的一句：
    OpenAI 是 ``The model `gpt-9` does not exist``（model 与 does not exist 中间夹着反引号里的名字），
    所以判据按"这句话说的是模型不存在"来认，而不是照抄某一家的整句。
    """
    lowered = text.lower()
    if not _mark_hit(lowered, _MODEL_MARKS):
        return False
    return "model" in lowered or "模型" in lowered


def classify_failure(
    status_code: Optional[int],
    vendor_text: str = "",
    network_error: bool = False,
    timed_out: bool = False,
    local_missing_key: bool = False,
    vendor_name: str = "DeepSeek",
) -> Verdict:
    """把"厂商回了什么"翻成档名 + 一句人话。纯函数，无副作用。

    判定顺序刻意是 **正文 → 状态码 → 兜底**，理由写在上面 `_BALANCE_MARKS` 那段里。
    网络那一档先走：连不上的时候既没有码也没有正文，别掉进"配置有误"。

    三个布尔各说一件事，**不许合并**：
    · `local_missing_key` —— 本机这一侧，盘上没有那把 key（去做保存）；
    · `timed_out` —— 连上了但厂商没在 `VERIFY_TIMEOUT_SECONDS` 秒内回话（稍后再验一次）；
    · `network_error` —— 连都没连上（去查这台机器的网络或代理）。
    合并其中任何一句，作者就会去做三件事里的错那一件。

    `vendor_name` 只影响**称呼**：接进第三方端点之后还说"被 DeepSeek 拒了"，
    会让人去查错的那一家。判据（哪一档）与称呼无关。
    """
    text = vendor_text or ""
    vendor = vendor_name or "厂商"

    if local_missing_key:
        return Verdict(
            reason=REASON_NO_LOCAL_KEY,
            ok=False,
            message=(
                "本机还没有这一家的 key（上一步没存下来，或存进去是空的）。"
                "重新粘一次就行——厂商那边还没被问过，谈不上它认不认。"
            ),
            detail=text,
        )

    if timed_out:
        return Verdict(
            reason=REASON_TIMEOUT,
            ok=False,
            message=(
                f"{vendor} 在 {int(VERIFY_TIMEOUT_SECONDS)} 秒内没回话（key 已经存下来了，不用重粘）。"
                "这多半是厂商那边慢——稍等一会儿点「再验一次」就行，这里的配置不用动。"
            ),
            detail=text,
        )

    if network_error:
        return Verdict(
            reason=REASON_NETWORK,
            ok=False,
            message=f"连不上 {vendor}（不是配置被拒）。检查这台机器的网络或代理，再试一次。",
            detail=text,
        )

    if status_code is None:
        return Verdict(
            reason=REASON_UNEXPECTED,
            ok=False,
            message="厂商回了个没应答上来的答复（既没状态码也没正文）。",
            detail=text,
        )

    # 正文优先：同一件"没钱了"可能挂在 402、也可能挂在 400 上
    if _mark_hit(text, _BALANCE_MARKS):
        return Verdict(
            reason=REASON_INSUFFICIENT_BALANCE,
            ok=False,
            message=f"{vendor} 说这个账户余额不足。去充一笔就能继续写，这里的配置一个字都没错。",
            detail=text,
        )
    if status_code == 402:
        return Verdict(
            reason=REASON_INSUFFICIENT_BALANCE,
            ok=False,
            message=f"{vendor} 说这个账户余额不足（402）。去充一笔就能继续写，这里的配置一个字都没错。",
            detail=text,
        )
    if _is_model_unknown(text):
        return Verdict(
            reason=REASON_MODEL_UNAVAILABLE,
            ok=False,
            message="这把 key 用不了那个模型（厂商说不认识它）。换个别名再试，或去厂商后台看这个模型是否开放。",
            detail=text,
        )
    if status_code == 429 or _mark_hit(text, _RATE_MARKS):
        return Verdict(
            reason=REASON_RATE_LIMITED,
            ok=False,
            message=f"{vendor} 暂时限流（429）。等几十秒再试一次——这不是配错了，别去改配置。",
            detail=text,
        )
    if status_code in (401, 403) or _mark_hit(text, _AUTH_MARKS):
        return Verdict(
            reason=REASON_KEY_REJECTED,
            ok=False,
            message=(
                f"这把 key 被 {vendor} 拒了。最常见的两个原因：粘贴时漏了字符（整串没有空格），"
                "或者这把 key 已经被删掉/停用。重新粘一次试试。"
            ),
            detail=text,
        )
    if status_code >= 500:
        return Verdict(
            reason=REASON_UNEXPECTED,
            ok=False,
            message=f"{vendor} 自己没应答上（HTTP {status_code}）。稍后再试，配置这边不用动。",
            detail=text,
        )
    return Verdict(
        reason=REASON_UNEXPECTED,
        ok=False,
        message=f"{vendor} 回了一个这里不认识的答案（HTTP {status_code}）。",
        detail=text,
    )


def vendor_error_text(payload: Any) -> str:
    """从厂商的错误体里取出那句**给人看的话**。

    OpenAI 兼容的形状是 `{"error": {"message": …, "type": …}}`，但也见过 error 直接是字符串、
    以及整包是纯文本的（代理网关）。这里只做取字，不做判断——判断在 `classify_failure`。
    """
    if isinstance(payload, str):
        return payload
    if not isinstance(payload, dict):
        return "" if payload is None else str(payload)

    error = payload.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or error.get("code") or "")
    if isinstance(error, str):
        return error
    return str(payload.get("message") or payload.get("detail") or "")


def _candidate_alias(provider: str) -> Optional[str]:
    """这个 provider 下用哪个别名去验——内置取表里第一个，自定义取第一家模型。

    刻意不选"默认模型"：默认别名属于另一个 provider 时，验这一家的 key 会去碰一个
    压根没配的 provider，报回来的错与作者刚粘的那把 key 无关——那是把两件事说成一件事。
    """
    from app.core import model_config
    from app.core.llm_config import LLMConfig

    for alias, config in LLMConfig.MODEL_MAPPING.items():
        if config["provider"] == provider:
            return alias
    entry = model_config.custom_providers().get(provider)
    if entry is not None and entry.models:
        return f"{provider}/{entry.models[0].id}"
    return None


def _vendor_label(provider: str) -> str:
    """界面与文案里怎么称呼这一家：内置用展示名，自定义用用户起的名字。"""
    from app.core import model_config
    from app.core.llm_config import LLMConfig

    presentation = LLMConfig.PROVIDER_PRESENTATION.get(provider) or {}
    if presentation.get("display_name"):
        return str(presentation["display_name"])
    entry = model_config.custom_providers().get(provider)
    if entry is not None:
        return entry.label or entry.provider
    return provider or "厂商"


async def verify_provider(provider: str) -> Verdict:
    """用刚存下来的那把 key **真发一次**最小请求。

    为什么必须真发，而不是查一下 key 长得对不对：拒绝的理由（没钱 / 已停用 / 没这个模型的权限）
    **全在对面**，本机任何静态校验都说不出来。而这件事要在粘完的那一刻做一次并把结果告诉他——
    等他写完一段 prompt 点生成才发现 key 错，是 BYOK 最容易砸口碑的一下。

    `max_tokens=8`：厂商的思考型输出会先把额度吃光，给 1 会收到"HTTP 200 但正文为空"，
    那个形状既证不了可用、又容易被读成我们新引入的 bug。
    """
    import httpx

    from app.core import model_config
    from app.llm.base import ProviderHTTPError
    from app.llm.factory import get_llm_provider

    name = (provider or "").strip().lower()
    alias = _candidate_alias(name)
    if alias is None:
        return Verdict(
            reason=REASON_UNEXPECTED,
            ok=False,
            message=f"这里没有名为「{name or '（空）'}」的模型 provider，无法验真。",
        )
    vendor = _vendor_label(name)

    try:
        model_config.resolve_key(name, model_config.api_keys())
    except model_config.MissingModelKey:
        # 与"厂商拒了这把 key"分开：这一句说的是本机还没有那把 key，去做保存，不是去查网络，
        # 也不是"厂商不认识这个模型"（第一版误借了那一档，读起来像要他去换别名）
        return classify_failure(
            None, f"provider={name}", local_missing_key=True, vendor_name=vendor
        )

    try:
        provider_obj = get_llm_provider(alias)
        # 验真**必须自己带上限**：厂商那条腿的超时下限是 120 秒（见 `VERIFY_TIMEOUT_SECONDS`
        # 那段），而渲染进程 30 秒就掐——不钉这个上限，作者会在"正在存下并验证…"上干等两分钟，
        # 然后看到一句 axios 的英文，而那一刻 key 其实已经存好了。
        await asyncio.wait_for(
            provider_obj.chat([{"role": "user", "content": "只回一个字：好"}], max_tokens=8),
            timeout=VERIFY_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        return classify_failure(None, f"别名={alias}", timed_out=True, vendor_name=vendor)
    except ProviderHTTPError as e:
        # ⚠️ 分档判据必须走**这一条**，而不是下面那条 `except httpx.HTTPStatusError`：
        # provider 那一侧早就把 HTTPStatusError 换成 `Exception("API 返回错误: 401: …")` 了，
        # 那条分支在真链路上一次都命中不了（`test_model_key_setup` 用假 Provider 直接抛
        # HTTPStatusError，测的是分支而不是链路，所以封条一直是绿的）。
        # 现在 provider 抛的是带 `status_code` 的那一只，401/402/400/429 才分得开。
        return classify_failure(
            e.status_code, vendor_error_text(_try_json(e.body)), vendor_name=vendor
        )
    except httpx.HTTPStatusError as e:
        # 仍然留着：不是所有调用路都过 provider 那层翻译（未来的直接请求会走这里）。
        body = e.response.text
        return classify_failure(
            e.response.status_code, vendor_error_text(_try_json(body)), vendor_name=vendor
        )
    except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as e:
        return classify_failure(
            None, type(e).__name__, network_error=True, vendor_name=vendor
        )
    except ValueError as e:
        # 别名不认识、Provider 未注册这类是本机的错，不许伪装成厂商的拒绝
        return Verdict(
            reason=REASON_UNEXPECTED,
            ok=False,
            message=f"没能发出这次验真：{e}",
            detail=f"别名={alias}",
        )
    except Exception as e:  # noqa: BLE001 - 兜底也得给个档名，不能把栈丢给界面
        return Verdict(
            reason=REASON_UNEXPECTED,
            ok=False,
            message=f"验真时撞上一个没预料到的错误（{type(e).__name__}）。",
            detail=str(e)[:200],
        )

    return Verdict(
        reason=REASON_OK,
        ok=True,
        message=f"能用了。厂商认这把 key（用别名 {alias} 验的）。",
    )


def _try_json(text: str) -> Any:
    """厂商的错误体优先按 JSON 取；不是 JSON 就当纯文本交给分档器（代理网关常这样回）。"""
    import json

    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return text

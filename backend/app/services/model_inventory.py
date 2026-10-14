"""桌面侧那份"平台现在能服务哪些模型"：问网关、带缓存、按**上次成功的时间**分级（L0-2 3b）。

这一格存在的理由写在第 2 格留下的下界里：桌面端接上网关之后**再也没有能力**判断某个模型
可用不可用——只有网关知道自己给哪些别名配了上游 key。3c-1 又把桌面侧那对会按角色猜的谓词
（`is_model_available` / `get_available_models`）整对删除并禁止回来，所以这里是桌面端唯一的来源。

三条不可让的形状：

① **不许静默回落到本机 `MODEL_MAPPING`**。拿本机表顶上去看着是"界面还有东西可选"，实际是把
   平台没配 key 的模型列成可用项，第一次调用就撞 500，而 500 的根因在两个进程之间。
   清单不可用时这里给的就是**空的**：那一档只剩"为什么不能用 + 做什么能好"。

② **缓存记两样**：清单本身 + 最近一次成功拉取的时间。分级只看这两样（`availability_for`），
   不看这一次请求顺不顺——"上次成功"是唯一的事实，"这次问到没问到"只是它的变化。

③ **拿不到就说拿不到**，而且原因分档给出（缺地址 / 没登录 / 连不上 / 网关答非 2xx / 答的不是清单）。
   "缺哪个点哪个"是第 4 格定下的规矩：一句笼统的"清单获取失败"会让人去查错的那个旋钮。

缓存**只在内存里**。落盘就成了第二份"平台能服务什么"，而这份事实天然会过期：重启后拉一次就是了，
拉不到正好说明"现在不知道"——3b 的判据是**我们不知道**，不是"上次知道过什么"。
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Literal, Optional

import httpx

from app.core.gateway import desktop_inventory_url
from app.core.logging_config import get_logger
from app.core.settings import GATEWAY_INVENTORY_STALE_HOURS

logger = get_logger(__name__)

_UTC = timezone.utc

#: 隔多久重新问一次网关。刻意**不是**配置项：没人会调它，它只负责别每次开下拉都白跑一趟网络
REFRESH_ATTEMPT = timedelta(seconds=60)

#: 一次清单请求的超时。它是"打开应用就要答"的那件事，慢不如直接算拿不到
FETCH_TIMEOUT_SECONDS = 10.0

Availability = Literal["fresh", "stale", "unavailable"]

#: 拿不到清单的原因。每个都对应一个**不同的**补救动作，所以不合并成一句"获取失败"
Reason = Literal[
    "ok",               # 这一次问到了（或缓存还新到不必问）
    "never",            # 从来没有成功过
    "no_gateway_url",   # 本机没配网关地址：改配置
    "no_credential",    # 这一段执行没有登录凭据：重新登录
    "network",          # 连不上 / 超时：看网络
    "gateway_status",   # 网关答了非 2xx：平台侧的事
    "bad_payload",      # 答回来的不是清单：契约破了
]


@dataclass(frozen=True)
class _Outcome:
    """一次拉取的结果。`reason == "ok"` 时 `models` 才是可信的。"""

    reason: Reason
    detail: str = ""
    models: tuple[dict, ...] = ()
    default: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.reason == "ok"


@dataclass(frozen=True)
class _Cache:
    """进程内缓存：清单 + **最近一次成功的时间**（两样一起换，不分开更新）。"""

    models: tuple[dict, ...]
    default: Optional[str]
    fetched_at: datetime


_cache: Optional[_Cache] = None


def reset_inventory_cache() -> None:
    """清空缓存（测试用；也是"重新登录后重拉一次"这一类动作的入口）。"""
    global _cache
    _cache = None


def current_cache_age(now: datetime) -> Optional[float]:
    """缓存里那份清单的年龄（秒）；没有缓存就是 None。"""
    if _cache is None:
        return None
    return (now - _cache.fetched_at).total_seconds()


def should_attempt_fetch(age: Optional[float]) -> bool:
    """要不要真的去问一次网关。没有缓存当然要问；刚问过（60 秒内）就别再问。"""
    return age is None or age >= REFRESH_ATTEMPT.total_seconds()


def availability_for(age: Optional[float], stale_after_seconds: float) -> Availability:
    """把"这份清单多旧"落在哪一档——3b 的分级判据**只写在这一处**。

    · `age is None` ⇒ 从未成功过，谈不上旧不旧，就是不知道。
    · 60 秒以内 ⇒ `fresh`（等价于"这一次就是刚问到的"）。
    · 窗口内（默认 24 小时）⇒ `stale`：**继续用**，但界面必须明说它旧。
    · 超窗 ⇒ `unavailable`。这一档给的是空清单，不是"照旧能用"——
      定价、下架、配额这些事实旧过一天，"我们不知道哪个能用"才是真话。
    """
    if age is None:
        return "unavailable"
    if age <= REFRESH_ATTEMPT.total_seconds():
        return "fresh"
    if age <= stale_after_seconds:
        return "stale"
    return "unavailable"


def _usable_inventory(payload: Any) -> Optional[tuple[tuple[dict, ...], Optional[str]]]:
    """把网关那份清单收成可信形态；形状不对就返回 None（= 这次没拿到）。

    为什么不"尽力解析出几项算几项"：一份残缺的清单会被标成 `fresh`，下拉照着它给出选项，
    而那比"拿不到"更糟。3a 定的项形状是"别名 + 实现名 + 两个静态事实"，缺一项这项就不可信。
    `default` 不在清单里时**不许从清单里挑一个顶替**（同 3a 那条判据）：那等于本机造出
    第二个"默认模型"产地，而界面会把顶替那项当默认可用项，第一次调用就撞 500。
    """
    if not isinstance(payload, dict):
        return None
    raw_models = payload.get("models")
    if not isinstance(raw_models, list):
        return None

    models: list[dict] = []
    for item in raw_models:
        if not isinstance(item, dict):
            return None
        alias = item.get("alias")
        provider = item.get("provider")
        context_length = item.get("context_length")
        max_output = item.get("max_output_tokens")
        if not isinstance(alias, str) or not alias:
            return None
        if not isinstance(provider, str) or not provider:
            return None
        if not isinstance(context_length, int) or not isinstance(max_output, int):
            return None
        models.append(
            {
                "alias": alias,
                "provider": provider,
                "context_length": context_length,
                "max_output_tokens": max_output,
            }
        )

    default = payload.get("default")
    if default is not None and not any(model["alias"] == default for model in models):
        return None
    return tuple(models), default


def _make_client(timeout: float) -> httpx.AsyncClient:
    """发清单请求的客户端工厂——存在的理由与网关那侧同一个：让这一格**真的发过一次请求**可测。"""
    return httpx.AsyncClient(timeout=timeout)


async def _fetch(
    gateway_url: str,
    credential: str,
    client_factory: Callable[[float], httpx.AsyncClient],
) -> _Outcome:
    url = desktop_inventory_url(gateway_url)
    try:
        async with client_factory(FETCH_TIMEOUT_SECONDS) as client:
            resp = await client.get(url, headers={"Authorization": f"Bearer {credential}"})
    except httpx.HTTPError as e:
        return _Outcome("network", type(e).__name__)

    if resp.status_code // 100 != 2:
        return _Outcome("gateway_status", str(resp.status_code))

    try:
        payload = resp.json()
    except ValueError:
        return _Outcome("bad_payload", "响应不是 JSON")

    parsed = _usable_inventory(payload)
    if parsed is None:
        return _Outcome("bad_payload", "缺少 models 或某项不成形（别名/实现名/两个静态事实）")
    models, default = parsed
    return _Outcome("ok", "", models, default)


def build_view(
    *,
    models: tuple[dict, ...],
    default: Optional[str],
    age: Optional[float],
    reason: Reason,
    detail: str,
    stale_after_seconds: float,
) -> dict:
    """分级并组装出参。**超窗那一档给的是空清单**——这是 ①与②交汇处的唯一诚实形状。

    出参里没有凭据，也没有厂商 id：清单不是凭据（3a），而翻译权在网关（第 2 格）。
    `age_seconds` 一起给出去，界面上"上次成功：3 天前"就不用自己解析时间字符串（两处各算一遍
    就会有一处在夏令时或时区偏移上算歪）。
    """
    availability = availability_for(age, stale_after_seconds)
    if availability == "unavailable":
        models, default = (), None
        # `never` 只用于"没有缓存、也没试过"这一种。试过了就必须把真实原因留下——
        # 覆盖成"从未成功过"会把"网关答 500"和"这台机器没配网关地址"说成同一句话。
        if age is None and reason == "ok":
            reason = "never"
    return {
        "availability": availability,
        "reason": reason,
        "detail": detail,
        "models": list(models),
        "default": default,
        "age_seconds": age,
        "stale_after_seconds": stale_after_seconds,
    }


async def read_inventory(
    *,
    gateway_url: str,
    credential: str,
    now: Optional[datetime] = None,
    stale_after: Optional[timedelta] = None,
    client_factory: Optional[Callable[[float], httpx.AsyncClient]] = None,
) -> dict:
    """桌面端关于"现在能用什么模型"的唯一一问。缓存新就不出网，出网失败就如实分级。

    `client_factory` 缺省时在**调用时**去取模块里的那个 `_make_client`（写成默认参数值就
    等于在 import 时把它绑死了，测试换不掉它——而"这一格真的发过一次请求"只能靠换掉它来验）。
    """
    global _cache

    make_client = client_factory or _make_client
    moment = now or datetime.now(_UTC)
    stale_seconds = (
        stale_after.total_seconds()
        if stale_after is not None
        else timedelta(hours=GATEWAY_INVENTORY_STALE_HOURS).total_seconds()
    )

    age = current_cache_age(moment)
    reason: Reason = "ok"
    detail = ""

    if should_attempt_fetch(age):
        if not gateway_url:
            reason, detail = "no_gateway_url", "缺 AINOVEL_GATEWAY_URL"
            logger.warning("📋 桌面端没有配置网关地址，模型清单无从可问")
        elif not credential:
            reason, detail = "no_credential", "本次执行段没有登录凭据"
            logger.warning("📋 本次执行段没有凭据，问不了平台模型清单（重新登录后会自动重拉）")
        else:
            outcome = await _fetch(gateway_url, credential, make_client)
            reason, detail = outcome.reason, outcome.detail
            if outcome.ok:
                _cache = _Cache(outcome.models, outcome.default, moment)
                logger.info(f"📋 平台模型清单已更新：{len(outcome.models)} 项")

    cache = _cache
    age = current_cache_age(moment) if cache is not None else None
    return build_view(
        models=cache.models if cache else (),
        default=cache.default if cache else None,
        age=age,
        reason=reason,
        detail=detail,
        stale_after_seconds=stale_seconds,
    )

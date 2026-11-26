"""桌面端问"现在能用哪些模型"（L0-2 b1）：答案就在本机那份用户配置里。

3b 那一格这里是在**代问网关**（带缓存、按"上次成功的时间"分级）。BYOK 之后没有"对面"可问：
可用与否完全取决于"这个 provider 有没有 key"，而那就是 `app/core/model_config.py` 里的一行数据。
于是"清单旧了"这个概念也随之消失——配置是本机的，不存在"对面改了而我还不知道"。

三条不可让的形状：

① **判据不复述**：清单里的每一项都必须能被 `resolve_wire_config` 解析出来
   （走 `LLMConfig.desktop_aliases`，与真调用同一个判据）。自己看一眼 key 再列表，
   就会漂成"下拉里能选、点发送必 500"——本项目为这句话写过不止一条封条。
② **key 一个字都不出**：清单不是凭据。出参里没有 `api_key`，也没有 base_url、厂商 id、定价。
③ **没配就是没配，而且要分得清"没配"与"配过但读不出来"**：给空清单 + 一个能翻译成人话的
   原因码。合成一句"模型不可用"会让人去重做已经做过的那一步（继承"缺哪个点哪个"那条规矩）。
"""

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.core import model_config
from app.core.llm_config import LLMConfig

router = APIRouter()

#: 清单的整体状态。BYOK 下只有两种：**能用**，与**还没配 key（或配置读不出来）**。
#: 没有第三种"我们不知道"——那份事实不再住在对面。
AVAILABILITY_READY = "ready"
AVAILABILITY_UNCONFIGURED = "unconfigured"


def _entry(alias: str) -> dict[str, Any]:
    """清单里的一项：**别名 + provider + 两个静态事实**，多一个字都不给。

    · 不给 `api_key`：它是用户的钱，界面从来不需要它（外泄面封条见 tests/test_model_key_leak.py）。
    · 不给厂商模型 id / `base_url`：翻译与出口的唯一产地是模型表与用户配置，
      搬到界面上就是第二个产地，改天换 id 时两边各改一半。
    · 不给定价：b2 的成本预告另有出处（`get_pricing`），清单只管"能选哪个"。
    · `provider` 对自定义端点给**用户起的那个 id**（不是驱动名 `openai`）：
      界面要靠它把模型归到那张卡上，而两张自定义卡本质上是同一个驱动。
    """
    static = LLMConfig.get_model_static(alias)
    return {
        "alias": alias,
        "provider": static.get("key_provider") or static["provider"],
        "context_length": static["context_length"],
        "max_output_tokens": static["max_output_tokens"],
    }


def build_catalog(stored: model_config.StoredConfig) -> dict[str, Any]:
    """把"本机现在的配置"翻成界面要的那份答案。分级（在这里就是"能不能用"）只写这一处。"""
    usable = LLMConfig.desktop_aliases(stored.keys)
    models = [_entry(alias) for alias in usable]
    # "配了 key 的 provider"只报**认识的**那些：内置表里有名字的 + 用户建过定义的。
    # 盘上可能还躺着历史遗留或手写进来的 key（例如一行 `qwen`），把它报成"已配置"
    # 会让界面出现"配过了却一个模型都没有"这种没人能解释的中间态。
    known = {config["provider"] for config in LLMConfig.MODEL_MAPPING.values()} | set(stored.custom)
    configured = sorted(name for name in stored.keys if name in known)

    if models:
        availability, reason, detail = AVAILABILITY_READY, "ok", ""
    elif stored.problem:
        # 配过但读不出来：这句话必须与"还没配"分开，否则作者会去重做已经做过的那一步
        availability, reason, detail = AVAILABILITY_UNCONFIGURED, "config_unreadable", stored.problem
    else:
        availability, reason = AVAILABILITY_UNCONFIGURED, "no_model_key"
        detail = "本机没有任何 provider 配了模型 key"

    default = LLMConfig.get_default_model()
    return {
        "availability": availability,
        "reason": reason,
        "detail": detail,
        "models": models,
        # 默认值只在该别名**也能用**时才给，否则 `None`：顶替会造出第二个"默认模型"产地，
        # 而界面会把顶替那项当默认可用项，第一次调用就撞墙（3a 那条判据一字未改）。
        "default": default if default in usable else None,
        "providers_configured": configured,
    }


@router.get("/models")
def local_models(current_user=Depends(get_current_user)) -> dict[str, Any]:
    """可用模型的**唯一**来源（本机现读，不落缓存：配置文件才是事实源）。"""
    return build_catalog(model_config.load())

"""桌面侧的模型清单（L0-2 3b 后端那一半）：问网关、带缓存、按上次成功的时间分级。

这里钉的是三条红线，每条都对应一个"看起来更省事"的错法：

① **不许静默回落到本机 `MODEL_MAPPING`**。回落之后界面照样有东西可选，但列出来的是
   "本机以为自己有的模型"，而可用性这件事的事实源已经在平台侧——第一次调用就撞 500。
② **分级只看"上次成功是什么时候"**（`availability_for` 是唯一的判据处）。窗口内继续用旧清单
   并明说它旧；超窗就给**空清单**——"我们不知道哪个能用"既不是"照旧能用"也不是"全都不能用"。
③ **拿不到的原因分档给出**（缺地址 / 没登录 / 连不上 / 网关非 2xx / 答的不是清单）。
   合成一句会让人去查错的那个旋钮（第 4 格定的规矩）。

出网那一段用 `httpx.MockTransport` 走真请求形状（不是读源码形状）：URL 拼法与网关挂载
的路径**对拍**——这类错只在真连上网关那一刻才暴露，而它是"必 404"那一族。
"""

import asyncio
import ast
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import router as router_module
from app.api.deps import get_current_user
from app.api.endpoints import model_catalog
from app.core import settings as settings_module
from app.core.gateway import (
    INFERENCE_PREFIX,
    INVENTORY_PATH,
    bind_credential,
    desktop_inventory_url,
    reset_credential,
)
from app.core.llm_config import LLMConfig
from app.core.settings import API_V1_STR
from app.main import create_app
from app.services import model_inventory

USER_TOKEN = "user-access-token-abcdef"
VENDOR_KEY = "vendor-secret-key"
GATEWAY_URL = "https://gw.example.com"
STALE = timedelta(hours=24)

T0 = datetime(2026, 10, 14, 12, 0, tzinfo=timezone.utc)

_INVENTORY = {
    "default": "test-flash",
    "models": [
        {
            "alias": "test-flash",
            "provider": "deepseek",
            "context_length": 100_000,
            "max_output_tokens": 8_000,
            # 这三样都不该出现在桌面侧的答案里（3a 的判据：清单不是凭据、也不许搬厂商 id）
            "model": "vendor-model-id",
            "api_key": VENDOR_KEY,
            "base_url": "https://api.vendor.test/v1",
        }
    ],
}

_OTHER_INVENTORY = {
    "default": None,
    "models": [
        {
            "alias": "test-pro",
            "provider": "deepseek",
            "context_length": 200_000,
            "max_output_tokens": 16_000,
        }
    ],
}

#: 本机那张表里"看着可用"的别名——用来证明桌面侧一个字都没读它
_LOCAL_ONLY_ALIASES = ("deepseek", "deepseek-v4-pro", "gpt-4o")


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=_INVENTORY)


def _offline(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("no route to host")


@pytest.fixture(autouse=True)
def clean_everything():
    """缓存与执行段绑定都必须归零，否则测试之间会串——分级判据吃的就是时间。"""
    model_inventory.reset_inventory_cache()
    token = bind_credential("")
    try:
        yield
    finally:
        reset_credential(token)
        model_inventory.reset_inventory_cache()


def _use_gateway(monkeypatch: pytest.MonkeyPatch, handler) -> list[httpx.Request]:
    """把发清单请求的客户端换成 MockTransport，并记下发出去的那几发。"""
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    monkeypatch.setattr(
        model_inventory,
        "_make_client",
        lambda timeout: httpx.AsyncClient(
            transport=httpx.MockTransport(recording), timeout=timeout
        ),
    )
    return seen


def _read(
    monkeypatch: pytest.MonkeyPatch,
    handler=_ok,
    *,
    now: datetime = T0,
    credential: str = USER_TOKEN,
    gateway_url: str = GATEWAY_URL,
    stale_after: timedelta = STALE,
) -> tuple[list[httpx.Request], dict]:
    seen = _use_gateway(monkeypatch, handler)
    answer = asyncio.run(
        model_inventory.read_inventory(
            gateway_url=gateway_url,
            credential=credential,
            now=now,
            stale_after=stale_after,
        )
    )
    return seen, answer


def _aliases(answer: dict) -> list[str]:
    return [model["alias"] for model in answer["models"]]


# ═══════════════════════════════════════════════════════════
# A · 分级判据（只此一处）
# ═══════════════════════════════════════════════════════════


def test_the_grader_only_looks_at_when_we_last_succeeded() -> None:
    """四档年龄落在哪，只看"上次成功"到现在多久，不看这一次请求顺不顺。"""
    day = STALE.total_seconds()
    assert model_inventory.availability_for(None, day) == "unavailable"
    assert model_inventory.availability_for(10.0, day) == "fresh"
    assert model_inventory.availability_for(7200.0, day) == "stale"
    assert model_inventory.availability_for(day + 1, day) == "unavailable"


def test_a_list_older_than_the_window_is_not_served_as_usable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """超窗就给空清单："我们不知道哪个能用"不许画成"照旧能用"，也不许画成"全都不能用"。"""
    _read(monkeypatch, _ok)

    answer = _read(monkeypatch, _offline, now=T0 + timedelta(hours=25))[1]
    assert answer["availability"] == "unavailable"
    assert answer["models"] == []
    assert answer["default"] is None, "清单不可用时默认项也不许留着——否则界面照它发第一次调用"
    assert answer["reason"] == "network"
    assert answer["age_seconds"] == pytest.approx(25 * 3600)


def test_an_unreachable_gateway_inside_the_window_serves_the_old_list_but_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """窗口内：继续用旧清单，同时把"它有点旧、这次没问到"一起说明白。"""
    first = _read(monkeypatch, _ok)[1]
    assert first["availability"] == "fresh"

    answer = _read(monkeypatch, _offline, now=T0 + timedelta(hours=2))[1]
    assert answer["availability"] == "stale"
    assert _aliases(answer) == ["test-flash"]
    assert answer["reason"] == "network"
    assert answer["age_seconds"] == pytest.approx(7200.0)


# ═══════════════════════════════════════════════════════════
# B · 出网的形状（与网关对拍，不是读源码）
# ═══════════════════════════════════════════════════════════


def test_the_question_carries_the_credential_and_targets_the_inventory_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen, answer = _read(monkeypatch, _ok)
    assert answer["availability"] == "fresh"
    assert len(seen) == 1
    assert seen[0].url.path == f"{API_V1_STR}{INFERENCE_PREFIX}{INVENTORY_PATH}"
    assert seen[0].headers["Authorization"] == f"Bearer {USER_TOKEN}"


def test_the_url_we_ask_matches_what_the_gateway_mounts() -> None:
    """拼法与挂载**对拍**：两处各写一遍的错法依旧是"必 404"，而它只在两进程之间暴露。"""
    probe = FastAPI()
    for claimed_router, prefix, tag in router_module.GATEWAY_ROUTERS:
        probe.include_router(claimed_router, prefix=f"{API_V1_STR}{prefix}", tags=[tag])
    mounted = {route.path for route in probe.routes}

    asked = httpx.URL(desktop_inventory_url(GATEWAY_URL)).path
    assert asked in mounted, f"桌面端在问 {asked}，网关挂的是 {sorted(mounted)}"


def test_no_credential_means_we_do_not_even_ask(monkeypatch: pytest.MonkeyPatch) -> None:
    """没登录就不出去问（问了也是 401），且原因写清是"没有凭据"而不是"连不上"。"""
    seen, answer = _read(monkeypatch, _ok, credential="")
    assert seen == [], "没有凭据时一次都不该出网"
    assert answer["availability"] == "unavailable"
    assert answer["reason"] == "no_credential"
    assert answer["models"] == []


def test_a_missing_gateway_url_names_that_knob(monkeypatch: pytest.MonkeyPatch) -> None:
    """缺地址与缺凭据**分开报**：笼统的"清单获取失败"会让人去查错的那个旋钮。"""
    seen, answer = _read(monkeypatch, _ok, gateway_url="")
    assert seen == []
    assert answer["reason"] == "no_gateway_url"
    assert "AINOVEL_GATEWAY_URL" in answer["detail"]


def test_a_throttled_read_does_not_hit_the_gateway_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    """60 秒内不重复出网；这份清单此时仍然算 fresh（它没旧到需要另开一档）。

    计数的是** recorder 里实际发出去的那几发**——第二次读复用同一个 mock 传输，
    所以"没再出网"是直接看得见的，不靠推断。
    """
    seen, first = _read(monkeypatch, _ok)
    assert first["availability"] == "fresh"

    answer = asyncio.run(
        model_inventory.read_inventory(
            gateway_url=GATEWAY_URL,
            credential=USER_TOKEN,
            now=T0 + timedelta(seconds=30),
            stale_after=STALE,
        )
    )
    assert len(seen) == 1, "节流命中时不该再发一次请求"
    assert answer["availability"] == "fresh"
    assert answer["reason"] == "ok"


def test_a_refetch_replaces_both_the_list_and_its_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """缓存的两样必须一起换：只换清单不换时间，旧清单就能一直顶着 fresh。"""
    _read(monkeypatch, _ok)  # 第一次：test-flash，@T0

    later = T0 + timedelta(seconds=61)
    seen, answer = _read(
        monkeypatch, lambda request: httpx.Response(200, json=_OTHER_INVENTORY), now=later
    )
    assert len(seen) == 1
    assert _aliases(answer) == ["test-pro"]
    assert answer["availability"] == "fresh"

    # 此刻"上次成功"是 `later` 而不是最初那次：两小时后它是 stale（还能用），不是 unavailable
    offline_answer = _read(monkeypatch, _offline, now=later + timedelta(hours=2))[1]
    assert offline_answer["availability"] == "stale"
    assert _aliases(offline_answer) == ["test-pro"]
    assert offline_answer["age_seconds"] == pytest.approx(7200.0)


# ═══════════════════════════════════════════════════════════
# C · 答回来的东西：不猜、不补、不回落
# ═══════════════════════════════════════════════════════════


def test_the_desktop_side_never_falls_back_to_its_own_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """平台只服务一项时，界面就只能看到那一项——本机表里有三项也不算数。"""
    monkeypatch.setattr(
        LLMConfig,
        "MODEL_MAPPING",
        {
            alias: {
                "provider": "deepseek",
                "model": "vendor-model-id",
                "api_key": VENDOR_KEY,
                "base_url": "https://api.vendor.test/v1",
                "context_length": 1,
                "max_output_tokens": 1,
            }
            for alias in _LOCAL_ONLY_ALIASES
        },
    )
    _, answer = _read(monkeypatch, _ok)

    assert _aliases(answer) == ["test-flash"]
    for alias in _LOCAL_ONLY_ALIASES:
        assert alias not in _aliases(answer)


def _referenced_names(path: Path) -> set[str]:
    """这个模块**真的引用了**哪些名字（属性名 + 裸名），按 AST 认。

    上一轮的教训还挂着：拿文本扫"有没有出现"，第一条命中的永远是**讲道理的那句 docstring**。
    认动作不认提及，才轮得到"不许顺手读本机表"这句话来挡兜底。
    """
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.Name):
            names.add(node.id)
    return names


def test_the_inventory_module_does_not_read_the_local_table() -> None:
    """上一条是行为，这一条守方向：清单这一格**不许**去碰本机模型表。

    形状封条的理由与 3c-1 那条一样——一旦有人"顺手读一下本机表当兜底"，网关可达时
    行为测试看不见，要等到第一次断网才暴露。
    """
    forbidden = {
        "MODEL_MAPPING",
        "served_aliases",
        "is_model_available",
        "get_available_models",
        "get_model_static",
        "get_model_config",
    }
    hit = forbidden & _referenced_names(Path(model_inventory.__file__))
    assert not hit, f"清单这一格又去读本机表了：{sorted(hit)}"


def test_the_gateway_answers_are_handed_over_without_the_private_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """桌面侧只搬"能选哪个"，不搬厂商 id / key / base_url，也不搬凭据。

    这份答案要经由本机后端发给界面：多一个字就多一处会被人当真用的产地。
    """
    _, answer = _read(monkeypatch, _ok)
    dumped = json.dumps(answer, ensure_ascii=False)
    for forbidden in (VENDOR_KEY, "vendor-model-id", "api.vendor.test", USER_TOKEN):
        assert forbidden not in dumped


def test_a_non_2xx_is_not_read_as_an_empty_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    """网关答 500 就说"网关答了 500"，不说"平台没有可用模型"——后者把运营方的错推给作者。"""
    _, answer = _read(monkeypatch, lambda request: httpx.Response(500, json={"detail": "no key"}))
    assert answer["availability"] == "unavailable"
    assert answer["reason"] == "gateway_status"
    assert answer["detail"] == "500"


def test_a_malformed_answer_is_a_failed_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    """项形状不齐就当没拿到。"尽力解析出几项算几项"会被标成 fresh，比拿不到更糟。"""
    broken = {"default": None, "models": [{"alias": "x", "provider": "deepseek"}]}
    _, answer = _read(monkeypatch, lambda request: httpx.Response(200, json=broken))
    assert answer["reason"] == "bad_payload"
    assert answer["models"] == []


def test_a_default_outside_the_list_breaks_the_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    """3a 保证 `default` 要么在清单里要么为 None。它没做到就是契约破了；
    桌面侧不许"挑一个顶替"——那会在本机长出第二个默认模型产地。"""
    stray = {"default": "not-in-list", "models": _INVENTORY["models"]}
    _, answer = _read(monkeypatch, lambda request: httpx.Response(200, json=stray))
    assert answer["reason"] == "bad_payload"


def test_an_empty_list_is_a_real_answer_not_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """平台一个模型都没配 key 时清单就是空的——那是**问到了**的答复，不是获取失败。

    这一档给 `fresh` + 空清单：界面上该说"平台当前没有可服务的模型"，
    而不是"拿不到清单"（作者会去查网络，而网络是好的）。
    """
    _, answer = _read(
        monkeypatch, lambda request: httpx.Response(200, json={"default": None, "models": []})
    )
    assert answer["availability"] == "fresh"
    assert answer["reason"] == "ok"
    assert answer["models"] == []


# ═══════════════════════════════════════════════════════════
# D · 本机端点与角色方向
# ═══════════════════════════════════════════════════════════


def _desktop_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr("app.main.ROLE", "desktop")
    monkeypatch.setattr(settings_module, "GATEWAY_URL", GATEWAY_URL)
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=7)
    return TestClient(app)


def test_the_local_endpoint_answers_with_the_platform_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """整条链走真 HTTP：前端带 Authorization → 中间件绑进执行段 → 本机端点问网关 → 答给界面。

    这条是"3b 用的就是 3c-1 建的那条凭据通路"的证据。单测 `read_inventory` 传进去的字符串
    证不了它——那只证明了函数，没证明链。
    """
    client = _desktop_client(monkeypatch)
    seen = _use_gateway(monkeypatch, _ok)

    answer = client.get("/api/models", headers={"Authorization": f"Bearer {USER_TOKEN}"}).json()

    assert answer["availability"] == "fresh"
    assert _aliases(answer) == ["test-flash"]
    assert answer["default"] == "test-flash"
    assert len(seen) == 1
    assert seen[0].headers["Authorization"] == f"Bearer {USER_TOKEN}"


def test_the_local_endpoint_refuses_gracefully_without_a_bearer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """不带 Authorization 时端点照样回答（200），答的是"我现在不知道"——不是崩，也不是本机表。"""
    client = _desktop_client(monkeypatch)
    seen = _use_gateway(monkeypatch, _ok)

    resp = client.get("/api/models")

    assert resp.status_code == 200
    assert resp.json()["reason"] == "no_credential"
    assert resp.json()["models"] == []
    assert seen == []


def test_the_gateway_role_does_not_mount_the_local_question(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """问的一方不许出现在答的一方的路由面上（3b 换边的方向性）。"""
    monkeypatch.setattr("app.main.ROLE", "gateway")
    monkeypatch.setattr("app.main.ENV", "production")
    paths = {route.path for route in create_app().routes}

    assert f"{API_V1_STR}/models" not in paths
    assert model_catalog.router not in [
        claimed for claimed, _prefix, _tag in router_module.GATEWAY_ROUTERS
    ], "有人把「问的一方」挂到了「答的一方」的路由面上"


def test_the_desktop_surface_does_mount_the_local_question(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """反向也封一条：桌面端确实挂着它。漏挂的话前端调过去是 404，而"界面没有模型"看着像断网。"""
    client = _desktop_client(monkeypatch)
    _use_gateway(monkeypatch, _ok)
    assert client.get(
        "/api/models", headers={"Authorization": f"Bearer {USER_TOKEN}"}
    ).status_code == 200


def test_the_desktop_app_still_mounts_no_forward_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    """3b 给桌面端加的是**问路**，不是转发入口：`/api/inference/*` 依旧只属于网关。"""
    monkeypatch.setattr("app.main.ROLE", "desktop")
    paths = {route.path for route in create_app().routes}
    assert not [p for p in paths if p.startswith(f"{API_V1_STR}{INFERENCE_PREFIX}")]

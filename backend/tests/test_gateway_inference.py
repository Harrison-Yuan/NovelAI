"""推理网关第 2 格：角色解析（谁拿厂商 key）+ OpenAI 兼容的逐帧透传。

这层最要紧的性质只有一句：**网关不改协议**。
`ContextOverflowError` 的判据活在"上游状态码 + 错误正文"里，`usage` 的判据活在
流式最后一帧里——两者一旦被网关"友好地包装一下"，客户端就只是"偶尔报错"，
而根因在两个进程之间（L0-1 已经把这类形状实测过一遍）。
所以这里的测试全部拿一个假上游跑真请求，而不是读源码形状。
"""

import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.endpoints import inference as inference_endpoint
from app.core import llm_config as llm_config_module
from app.core.gateway import CHAT_COMPLETIONS_PATH, INFERENCE_PREFIX, desktop_provider_base_url
from app.core.llm_config import LLMConfig, resolve_wire_config
from app.core.settings import API_V1_STR
from app.main import create_app

VENDOR_KEY = "vendor-secret-key"
GATEWAY_KEY = "user-session-token"
GATEWAY_URL = "https://gw.example.com"

#: 一张与本机 .env 无关的模型表：测试不能因为开发机有没有配 key 而变绿变红
_FAKE_MAPPING = {
    "test-flash": {
        "provider": "deepseek",
        "model": "vendor-model-id",
        "api_key": VENDOR_KEY,
        "base_url": "https://api.vendor.test/v1",
        "context_length": 100_000,
        "max_output_tokens": 8_000,
        "pricing": {"cache_hit_input": 0.02, "input": 1.0, "output": 2.0},
    },
    "no-key-model": {
        "provider": "deepseek",
        "model": "vendor-model-id-2",
        "api_key": "",
        "base_url": "https://api.vendor.test/v1",
        "context_length": 100_000,
        "max_output_tokens": 8_000,
    },
}


@pytest.fixture()
def fake_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(LLMConfig, "MODEL_MAPPING", _FAKE_MAPPING)


# ═══════════════════════════════════════════════════════════
# A · 角色解析：谁持有厂商 key
# ═══════════════════════════════════════════════════════════


def test_gateway_role_resolves_to_the_vendor(fake_mapping: None) -> None:
    """网关侧解析出的是上游三元组——厂商 key 只在这一侧出现。"""
    resolved = resolve_wire_config("test-flash", _FAKE_MAPPING["test-flash"], "gateway")

    assert resolved["api_key"] == VENDOR_KEY
    assert resolved["base_url"] == "https://api.vendor.test/v1"
    assert resolved["model"] == "vendor-model-id", "网关发给上游的必须是厂商模型 id"


def test_desktop_with_gateway_never_touches_the_vendor_key(fake_mapping: None) -> None:
    """封条 A：桌面端配上网关之后，**即便厂商 key 就在同一份配置里**也不许用它。

    一次静默回退就等于把"平台出 key"这条前提从后门拆掉：
    看起来跑得好好的，其实是每台客户端都在花自己的 .env 直连厂商。
    """
    resolved = resolve_wire_config(
        "test-flash",
        _FAKE_MAPPING["test-flash"],
        "desktop",
        gateway_url=GATEWAY_URL,
        gateway_token=GATEWAY_KEY,
    )

    assert resolved["api_key"] == GATEWAY_KEY
    assert resolved["base_url"] == desktop_provider_base_url(GATEWAY_URL)
    # 发给网关的是产品别名：别名 → 厂商 id 的翻译权在网关，桌面端不知道第二个名字
    assert resolved["model"] == "test-flash"


def test_desktop_without_gateway_still_takes_the_transitional_direct_leg(
    fake_mapping: None,
) -> None:
    """还没配网关的桌面端 = 直连厂商。**这是 L0-2 第 4 格要砍掉的过渡腿**（factory 里会打 warning）。

    今天留着它，是因为开发机的 .env 里有 key 而网关还没上线；
    砍掉它的时机由第 4 格定，不是"以后再说"。
    """
    resolved = resolve_wire_config("test-flash", _FAKE_MAPPING["test-flash"], "desktop")

    assert resolved is _FAKE_MAPPING["test-flash"]


def test_gateway_role_without_the_vendor_key_says_so(fake_mapping: None) -> None:
    """网关角色缺上游 key：这是**运营方**的配置缺失，文案必须点名 gateway 角色。"""
    with pytest.raises(ValueError, match="gateway 角色缺模型"):
        resolve_wire_config("no-key-model", _FAKE_MAPPING["no-key-model"], "gateway")


def test_desktop_on_the_direct_leg_without_any_key_says_so(fake_mapping: None) -> None:
    """桌面端还没接网关、本机又没有厂商 key：报的是"API Key 未配置"。

    这正是 L0-1 在发布包里实测到的那一句（`500 生成名字失败: 模型 … 的 API Key 未配置`）。
    """
    with pytest.raises(ValueError, match="API Key 未配置"):
        resolve_wire_config("no-key-model", _FAKE_MAPPING["no-key-model"], "desktop")


def test_availability_uses_the_same_resolver_as_the_call(fake_mapping: None) -> None:
    """可用性与真调用必须同一判据，否则会漂成"列表说能用、调用说不能用"。"""
    monkey = pytest.MonkeyPatch()
    try:
        # 过渡腿（没配网关）：可用性仍取决于本机有没有厂商 key
        monkey.setattr(llm_config_module, "ROLE", "desktop")
        monkey.setattr(llm_config_module, "GATEWAY_URL", "")
        monkey.setattr(llm_config_module, "GATEWAY_TOKEN", "")
        assert LLMConfig.is_model_available("test-flash") is True
        assert LLMConfig.is_model_available("no-key-model") is False

        # 网关角色：平台没配 key 的模型不可用
        monkey.setattr(llm_config_module, "ROLE", "gateway")
        assert LLMConfig.is_model_available("no-key-model") is False

        # 桌面端接上网关：能不能用**不再取决于本机有没有厂商 key**
        monkey.setattr(llm_config_module, "ROLE", "desktop")
        monkey.setattr(llm_config_module, "GATEWAY_URL", GATEWAY_URL)
        monkey.setattr(llm_config_module, "GATEWAY_TOKEN", GATEWAY_KEY)
        assert LLMConfig.is_model_available("test-flash") is True
        assert LLMConfig.is_model_available("不存在的别名") is False
        assert LLMConfig.get_available_models() == ["test-flash", "no-key-model"]
    finally:
        monkey.undo()


def test_the_desktop_model_list_is_no_longer_the_truth_about_pricing(
    fake_mapping: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """接上网关后，桌面端**看不见**平台侧到底给哪个模型配了 key。

    `get_available_models()` 在桌面角色下会同时列出 `no-key-model`——本机没有厂商 key
    这件事不再参与判断，而这只是"桌面端不再持有上游事实"的第一处体现：
    配额、定价、可用模型清单都必须改由网关回答（L0-2 第 3 格）。
    这条测试钉的是"已经变成这样"，不是"应该这样"。
    """
    monkeypatch.setattr(llm_config_module, "ROLE", "desktop")
    monkeypatch.setattr(llm_config_module, "GATEWAY_URL", GATEWAY_URL)
    monkeypatch.setattr(llm_config_module, "GATEWAY_TOKEN", GATEWAY_KEY)

    assert "no-key-model" in LLMConfig.get_available_models()
    # 但真调用会在网关那边撞上"gateway 角色缺模型 …"——桌面端无从预知
    assert LLMConfig.is_model_available("no-key-model") is True


# ═══════════════════════════════════════════════════════════
# B · 拼法只有一个产地：桌面端算出的 URL == 网关挂上的路径
# ═══════════════════════════════════════════════════════════


def test_the_desktop_base_url_lands_exactly_on_the_mounted_gateway_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """两处各写一遍的错法是"桌面端调网关必 404"，而那只在真连上网关那一刻才暴露。

    所以这条不是风格检查：它把客户端的拼法（`desktop_provider_base_url` + provider 内部
    拼的 `/chat/completions`）与网关的实际挂载点**对拍**。
    """
    monkeypatch.setattr("app.main.ROLE", "gateway")
    monkeypatch.setattr("app.main.ENV", "production")
    app = create_app()
    mounted = {route.path for route in app.routes}

    expected = f"{API_V1_STR}{INFERENCE_PREFIX}{CHAT_COMPLETIONS_PATH}"
    assert expected in mounted
    assert desktop_provider_base_url("https://gw.example.com") + CHAT_COMPLETIONS_PATH == (
        f"https://gw.example.com{expected}"
    )


# ═══════════════════════════════════════════════════════════
# C · 转发：一个字都不改
# ═══════════════════════════════════════════════════════════


@pytest.fixture()
def gateway_client(monkeypatch: pytest.MonkeyPatch, fake_mapping: None) -> TestClient:
    """一个真挂上网由路由的网关 app + 一个假上游。"""
    monkeypatch.setattr("app.main.ROLE", "gateway")
    monkeypatch.setattr("app.main.ENV", "production")
    monkeypatch.setattr(llm_config_module, "ROLE", "gateway")

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=7)
    return TestClient(app)


def _use_upstream(monkeypatch: pytest.MonkeyPatch, handler) -> list[httpx.Request]:
    """把 `_make_client` 换成带 MockTransport 的 client，并记下发给上游的请求。"""
    seen: list[httpx.Request] = []

    def recording_handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    monkeypatch.setattr(
        inference_endpoint,
        "_make_client",
        lambda timeout: httpx.AsyncClient(transport=httpx.MockTransport(recording_handler), timeout=timeout),
    )
    return seen


def test_non_stream_forwards_the_alias_replaced_and_the_vendor_key_used(
    monkeypatch: pytest.MonkeyPatch, gateway_client: TestClient
) -> None:
    """出去的那一发：模型 id 已翻译成厂商的，Authorization 是厂商 key。"""
    seen = _use_upstream(
        monkeypatch,
        lambda request: httpx.Response(200, json={"choices": [{"message": {"content": "好"}}]}),
    )

    resp = gateway_client.post(
        f"{API_V1_STR}{INFERENCE_PREFIX}/chat/completions",
        json={"model": "test-flash", "messages": [{"role": "user", "content": "第一章"}]},
    )

    assert resp.status_code == 200
    assert json.loads(resp.content)["choices"][0]["message"]["content"] == "好"
    assert len(seen) == 1
    sent = json.loads(seen[0].content)
    assert sent["model"] == "vendor-model-id", "网关必须完成别名 → 厂商 id 的翻译"
    assert seen[0].headers["Authorization"] == f"Bearer {VENDOR_KEY}"
    assert seen[0].url.path == "/v1/chat/completions"


def test_upstream_400_body_is_carried_out_untouched(
    monkeypatch: pytest.MonkeyPatch, gateway_client: TestClient
) -> None:
    """这条是 `ContextOverflowError` 的命。

    "超长"只写在上游 400 的正文里（`base.py:looks_like_context_overflow` 在措辞上判）。
    网关把它换成 500 或一句自己的话，客户端的自动压缩重试就永远不会触发——
    而表现只是"长对话偶尔直接报错"。
    """
    body = {"error": {"code": "context_length_exceeded", "message": "This model's maximum context length is 100000 tokens"}}
    _use_upstream(monkeypatch, lambda request: httpx.Response(400, json=body))

    resp = gateway_client.post(
        f"{API_V1_STR}{INFERENCE_PREFIX}/chat/completions",
        json={"model": "test-flash", "messages": []},
    )

    assert resp.status_code == 400, "状态码不许改"
    assert json.loads(resp.content) == body, "正文不许改"
    # 客户端的自救判据能直接从这具正文里读出"是超长"
    from app.llm.base import context_overflow_error

    overflow = context_overflow_error(resp.status_code, resp.text)
    assert isinstance(overflow, type(overflow)) and overflow is not None


def test_stream_reaches_the_client_frame_for_frame_including_usage(
    monkeypatch: pytest.MonkeyPatch, gateway_client: TestClient
) -> None:
    """流式逐帧透传：最后一帧的 `usage` 必须原样到达客户端。

    它是 `llm/response.usage` 唯一的单轮用量来源，也是按元熔断的实时输入
    ——攒完再吐、或把 usage 吃掉，都会让熔断读数变成 0。
    """
    pieces = [
        b'data: {"choices":[{"delta":{"content":"\xe7\xac\xac"}}]}\n\n',
        b'data: {"choices":[{"delta":{"content":"\xe4\xb8\x80"}}]}\n\n',
        b'data: {"usage":{"prompt_tokens":11,"completion_tokens":7}}\n\n',
        b"data: [DONE]\n\n",
    ]
    frames = b"".join(pieces)

    async def upstream_sse():
        # 一块一块给：MockTransport 要的是**异步**可迭代对象，
        # 而这恰好也是真上游的行为——同步迭代器会把"能不能逐帧搬"这件事糊掉。
        for piece in pieces:
            yield piece

    _use_upstream(
        monkeypatch,
        lambda request: httpx.Response(
            200,
            content=upstream_sse(),
            headers={"content-type": "text/event-stream"},
        ),
    )

    resp = gateway_client.post(
        f"{API_V1_STR}{INFERENCE_PREFIX}/chat/completions",
        json={"model": "test-flash", "messages": [], "stream": True},
    )

    assert resp.status_code == 200
    assert resp.content == frames, "逐帧搬运：不解析、不重组、不攒批"
    assert resp.headers["content-type"].startswith("text/event-stream")
    usage_lines = [line for line in resp.content.splitlines() if b'"usage"' in line]
    assert len(usage_lines) == 1, "usage 帧必须原样到达，且只有一份"
    assert json.loads(usage_lines[0][len("data: "):])["usage"]["completion_tokens"] == 7


def test_streaming_upstream_error_keeps_its_status_and_body(
    monkeypatch: pytest.MonkeyPatch, gateway_client: TestClient
) -> None:
    """流式路径上的 4xx 也一样不许动——**Agent 走的正是这条路**。

    `stream_chat_with_tools` 在"流建立阶段"拿到 400，`_open_stream_once` 先 `aread()`
    再从正文里判"是不是超长"。网关在流式分支上把状态码写死成 200（或把正文换成自己的话），
    上面那条非流式测试照样是绿的——因为两条分支各自决定一次状态码。
    """
    body = json.dumps(
        {"error": {"code": "context_length_exceeded", "message": "prompt is too long"}}
    ).encode("utf-8")

    async def one_frame():
        yield body

    _use_upstream(
        monkeypatch,
        lambda request: httpx.Response(
            400, content=one_frame(), headers={"content-type": "text/event-stream"}
        ),
    )

    resp = gateway_client.post(
        f"{API_V1_STR}{INFERENCE_PREFIX}/chat/completions",
        json={"model": "test-flash", "messages": [], "stream": True},
    )

    assert resp.status_code == 400, "流式分支也不能吞状态码"
    assert resp.content == body, "正文原样搬出：'超长'那句话只写在这里"
    from app.llm.base import looks_like_context_overflow

    assert looks_like_context_overflow(resp.status_code, resp.text) is True


def test_gateway_own_failures_are_not_disguised_as_upstream_answers(
    gateway_client: TestClient
) -> None:
    """网关**自己**的失败（缺 model / 别名不认识）走 4xx + 明确文案，绝不伪装成上游响应。"""
    missing = gateway_client.post(
        f"{API_V1_STR}{INFERENCE_PREFIX}/chat/completions", json={"messages": []}
    )
    assert missing.status_code == 400
    assert "model" in missing.text

    unknown = gateway_client.post(
        f"{API_V1_STR}{INFERENCE_PREFIX}/chat/completions",
        json={"model": "不存在的别名", "messages": []},
    )
    assert unknown.status_code == 400
    assert "不支持的模型" in unknown.text

    not_json = gateway_client.post(
        f"{API_V1_STR}{INFERENCE_PREFIX}/chat/completions",
        content="不是 JSON".encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert not_json.status_code == 400


def test_inference_is_not_mounted_on_the_desktop_role(monkeypatch: pytest.MonkeyPatch) -> None:
    """互斥是双向的：桌面端不该挂出自己的转发入口——
    那会变成一个绕过配额、直接以桌面进程身份打上游的旁路。
    """
    monkeypatch.setattr("app.main.ROLE", "desktop")
    paths = {route.path for route in create_app().routes}

    assert f"{API_V1_STR}{INFERENCE_PREFIX}{CHAT_COMPLETIONS_PATH}" not in paths

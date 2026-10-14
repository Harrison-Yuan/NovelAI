"""推理网关：角色解析（谁拿厂商 key）+ OpenAI 兼容的逐帧透传 + 本地侧断根 + 平台侧模型清单。

第 4 格之后这里还钉着一件事：**桌面端只有一个出口**。没配网关就抛，
不退回厂商 key、不"先用本机的顶一下"——退一次，"平台出 key"这条前提就从后门没了。
3a 之后又钉上第二件：**"哪些模型真能服务"由网关回答**，答只由别名 + 静态事实组成，
厂商 id、key、定价都不在它嘴里（各有各的产地，各有各的格要解决）。

这层最要紧的性质只有一句：**网关不改协议**。
`ContextOverflowError` 的判据活在"上游状态码 + 错误正文"里，`usage` 的判据活在
流式最后一帧里——两者一旦被网关"友好地包装一下"，客户端就只是"偶尔报错"，
而根因在两个进程之间（L0-1 已经把这类形状实测过一遍）。
所以这里的测试全部拿一个假上游跑真请求，而不是读源码形状。
"""

import ast
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.endpoints import inference as inference_endpoint
from app.core import llm_config as llm_config_module
from app.core.gateway import (
    CHAT_COMPLETIONS_PATH,
    INFERENCE_PREFIX,
    bearer_from_authorization,
    bind_credential,
    current_credential,
    desktop_provider_base_url,
    reset_credential,
)
from app.core.llm_config import LLMConfig, resolve_wire_config
from app.core.settings import API_V1_STR
from app.llm import factory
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
    """封条 A：桌面端**即便厂商 key 就在同一份配置里**也不许用它，用的必须是当次凭据。

    一次静默回退就等于把"平台出 key"这条前提从后门拆掉：
    看起来跑得好好的，其实是每台客户端都在花自己的 .env 直连厂商。
    3c-1 之后这个"我的凭据"是**运行态**的（请求带进来的 access token），不再来自配置项。
    """
    resolved = resolve_wire_config(
        "test-flash",
        _FAKE_MAPPING["test-flash"],
        "desktop",
        gateway_url=GATEWAY_URL,
        credential=GATEWAY_KEY,
    )

    assert resolved["api_key"] == GATEWAY_KEY
    assert resolved["base_url"] == desktop_provider_base_url(GATEWAY_URL)
    # 发给网关的是产品别名：别名 → 厂商 id 的翻译权在网关，桌面端不知道第二个名字
    assert resolved["model"] == "test-flash"


def test_gateway_role_without_the_vendor_key_says_so(fake_mapping: None) -> None:
    """网关角色缺上游 key：这是**运营方**的配置缺失，文案必须点名 gateway 角色。"""
    with pytest.raises(ValueError, match="gateway 角色缺模型"):
        resolve_wire_config("no-key-model", _FAKE_MAPPING["no-key-model"], "gateway")


@pytest.mark.parametrize(
    ("gateway_url", "credential", "named", "unnamed"),
    [
        ("", "", ("AINOVEL_GATEWAY_URL",), ("没有可递给网关的用户凭据",)),
        ("", GATEWAY_KEY, ("AINOVEL_GATEWAY_URL",), ("没有可递给网关的用户凭据",)),
        (GATEWAY_URL, "", ("没有可递给网关的用户凭据",), ("AINOVEL_GATEWAY_URL",)),
    ],
)
def test_desktop_names_whichever_half_of_the_outlet_is_missing(
    fake_mapping: None, gateway_url: str, credential: str, named: tuple, unnamed: tuple
) -> None:
    """桌面端**只有一个出口**：缺网关地址或缺当次凭据都抛，绝不退回厂商 key（第 4 格断根）。

    留着退路就等于让每台客户端自己决定走不走网关，而开发机的 `.env` 里恰好有 key
    ——于是这台机器上永远看不出自己在退。
    两半**必须分开报**：缺地址是配置问题（改 `.env`、起一个网关进程），缺凭据是
    "这次执行段不在登录态里"（后台任务、没带 Authorization 的请求）。合成一句
    "配置有误"会让人去查错的那个旋钮，而两种答案做的事完全不同。
    """
    with pytest.raises(ValueError) as exc:
        resolve_wire_config(
            "test-flash",
            _FAKE_MAPPING["test-flash"],
            "desktop",
            gateway_url=gateway_url,
            credential=credential,
        )

    message = str(exc.value)
    for knob in named:
        assert knob in message, f"缺 {knob} 却没点名它：{message}"
    for knob in unnamed:
        assert knob not in message, f"不该一起报出来：{knob} —— {message}"
    assert VENDOR_KEY not in message


def test_desktop_never_blames_the_local_machine_for_a_missing_vendor_key(
    fake_mapping: None,
) -> None:
    """桌面端的失败**永远不以"本机没 key"的形态出现**。

    L0-1 在发布包里实测到的正是那句 `500 … 的 API Key 未配置`：它把"平台没出 key"
    说成"你这台机器没配 key"，而用户手里没有任何能纠正它的东西。
    """
    with pytest.raises(ValueError) as exc:
        resolve_wire_config("no-key-model", _FAKE_MAPPING["no-key-model"], "desktop")

    assert "API Key" not in str(exc.value)
    assert "AINOVEL_GATEWAY_URL" in str(exc.value)


def test_served_aliases_is_the_gateway_side_answer_and_nothing_else(fake_mapping: None) -> None:
    """清单的判据与真调用同源，而且它**只**回答"上游够不够得着"。

    这里刻意把进程 `ROLE` 设成 desktop：`served_aliases()` 写死站在网关立场，
    不因进程身份换答案——"同一个函数在不同角色下给出两种可用性"正是
    "列表说能用、调用说不能用"的成因，也是原来那对 `is_model_available` 会踩的地方。
    """
    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(llm_config_module, "ROLE", "desktop")
        assert LLMConfig.served_aliases() == ["test-flash"], "平台没配 key 的模型不该进清单"
    finally:
        monkey.undo()


def test_served_aliases_goes_through_the_resolver() -> None:
    """清单的判据必须是那个解析器，不许复述成"自己看一眼 api_key"。

    这条只能用**形状**钉，靠行为杀不掉：今天两种写法给出同一个答案（网关能不能服务就一条条件），
    所以复述是个**等价变异**。但解析器每多一条条件（配额、下架、灰度），两者立刻分叉，
    而那时的症状是"列表说能用、调用说不能用"——本仓那条老判据就是为它写的。
    """
    module = ast.parse(inspect.getsource(llm_config_module))
    function = next(
        node
        for node in ast.walk(module)
        if isinstance(node, ast.FunctionDef) and node.name == "served_aliases"
    )
    called = {
        node.func.id
        for node in ast.walk(function)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "resolve_wire_config" in called, f"判据被复述了，函数体里只调用过：{sorted(called)}"


def test_the_desktop_side_has_no_availability_predicate() -> None:
    """桌面端**不许再自备**"哪个模型可用"的判断——答案在对面（网关清单 + 用户凭据 + 剩余额度）。

    原先这里是 `is_model_available` / `get_available_models` 一对会按角色猜的谓词：
    生产代码零读者，却每次被调用都在替桌面端编一个上游事实。整对删除，3b 改问网关。
    封条按"**名字不存在**"钉，比钉"返回什么"更难绕过——把它加回来就红。
    """
    for banned in ("is_model_available", "get_available_models"):
        assert not hasattr(LLMConfig, banned), f"桌面侧的可用性谓词又回来了：{banned}"
        assert not hasattr(factory, banned), f"工厂又包了一层壳：{banned}"


def test_static_facts_do_not_depend_on_the_outlet(fake_mapping: None) -> None:
    """"模型是什么"与"这一侧能不能把请求发出去"是两件事，不许混进同一个解析。

    让 `get_context_length` 也走角色解析的后果：没配网关的桌面端连窗口大小都答不出来，
    于是崩溃点从"发请求"漂进 `message_compactor` 的预算算术里——同一句 `ValueError`，
    但读栈的人得先懂预算才知道根因在配置。
    """
    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(llm_config_module, "ROLE", "desktop")
        monkey.setattr(llm_config_module, "GATEWAY_URL", "")

        assert LLMConfig.get_context_length("test-flash") == 100_000
        assert LLMConfig.get_max_output_tokens("test-flash") == 8_000
        assert LLMConfig.get_pricing("test-flash")["input"] == 1.0

        # 该响的地方没有变哑：真调用的解析照样因为没出口而抛
        with pytest.raises(ValueError, match="AINOVEL_GATEWAY_URL"):
            LLMConfig.get_model_config("test-flash")
    finally:
        monkey.undo()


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
    整段 `/inference` 前缀都不许出现（清单同理：桌面端是消费者，不是回答者）。
    """
    monkeypatch.setattr("app.main.ROLE", "desktop")
    paths = {route.path for route in create_app().routes}

    for suffix in (CHAT_COMPLETIONS_PATH, "/models"):
        assert f"{API_V1_STR}{INFERENCE_PREFIX}{suffix}" not in paths


# ═══════════════════════════════════════════════════════════
# D · 3a：可用性这件事的事实源在网关，不在客户端
# ═══════════════════════════════════════════════════════════

MODELS_PATH = f"{API_V1_STR}{INFERENCE_PREFIX}/models"


def _route_gates(app: FastAPI, path: str) -> set[str]:
    """这条路由声明的入站依赖（闸在路由层的样子）。"""
    for route in app.routes:
        if getattr(route, "path", None) == path:
            return {dep.call.__name__ for dep in route.dependant.dependencies}
    raise AssertionError(f"路由没挂上：{path}")


def test_models_lists_only_the_aliases_the_platform_can_serve(
    gateway_client: TestClient,
) -> None:
    """第 2 格证明过桌面端再无能力判断可用性；这一格让网关把这件事回答出来。

    `no-key-model` 在这张表里**没有上游 key**——它出现在清单里就意味着界面会把它列成
    可选项，而第一次调用必撞 500。判据复用 `get_available_models()`（与真调用同一个解析器），
    不复述"有没有 key"。
    """
    resp = gateway_client.get(MODELS_PATH)

    assert resp.status_code == 200
    body = resp.json()
    assert [m["alias"] for m in body["models"]] == ["test-flash"]
    assert body["models"][0]["context_length"] == 100_000
    assert body["models"][0]["max_output_tokens"] == 8_000


def test_the_inventory_leaks_neither_the_vendor_id_nor_a_credential(
    gateway_client: TestClient,
) -> None:
    """清单就是清单：**别名 + 静态事实**，其余一概不给。

    厂商 id 一旦出现在这里，桌面端就有了第二个模型 id 产地（翻译权本该独占）；
    key/base_url 出现就是凭据外流；`pricing` 出现就是把"定价权威还没换边"（第 5 格）
    默认成网关的副产品，从此谁都可能拿它算钱。
    """
    text = gateway_client.get(MODELS_PATH).text

    for banned in (
        VENDOR_KEY,
        "vendor-model-id",
        "api.vendor.test",
        "pricing",
        "base_url",
        "api_key",
        "supports_tools",
    ):
        assert banned not in text, f"清单里出现了 {banned}"


def test_every_offered_alias_names_a_provider_the_desktop_can_construct(
    gateway_client: TestClient,
) -> None:
    """清单说"能服务"，就必须同时给出桌面端**据此建出 Provider** 的实现名。

    少这个字段，3b 就没法把本机 `MODEL_MAPPING` 退役——桌面端只能回查本机那张表，
    而"模型事实"就有了第二个产地；给错名字，清单就答了一个自己兑现不了的事实，
    而它要等到第一次真调用才暴露（那已经是用户面前了）。
    反过来，能力布尔（`supports_tools` 等）**不在这里**：它们唯一产地是 Provider 类的属性，
    复制进清单就有第二份声明，一漂移是"agent 以为能发 tools"。
    """
    items = gateway_client.get(MODELS_PATH).json()["models"]

    assert [item["provider"] for item in items] == ["deepseek"]
    for item in items:
        assert isinstance(factory.get_provider_class(item["provider"]), type)


@pytest.mark.parametrize(
    ("default", "expected"),
    [("test-flash", "test-flash"), ("no-key-model", None)],
)
def test_a_default_the_platform_cannot_serve_answers_null_not_a_substitute(
    gateway_client: TestClient, monkeypatch: pytest.MonkeyPatch, default: str, expected
) -> None:
    """默认值也必须"真能服务"才给；否则 `None`，**不许从清单里挑一个顶替**。

    顶替就是第二个"默认模型"产地：本机常量说 A，网关却回了 B，界面按 B 显示默认项——
    而用户以为默认值永远是可用的。
    """
    monkeypatch.setattr(LLMConfig, "DEFAULT_MODEL", default)

    assert gateway_client.get(MODELS_PATH).json()["default"] == expected


def test_the_inventory_and_the_forward_share_one_inbound_gate(
    monkeypatch: pytest.MonkeyPatch, fake_mapping: None
) -> None:
    """两条路由的闸必须一模一样。

    "清单不用登录也能看"这种例外，正是第二套机制的开始：将来 3c 换真验签时，
    只有一条路由被换到，另一条继续裸奔，而测试全绿。
    """
    monkeypatch.setattr("app.main.ROLE", "gateway")
    monkeypatch.setattr("app.main.ENV", "production")
    app = create_app()

    assert _route_gates(app, MODELS_PATH) == {"get_current_user"}
    assert _route_gates(app, f"{API_V1_STR}{INFERENCE_PREFIX}{CHAT_COMPLETIONS_PATH}") == {
        "get_current_user"
    }


# ═══════════════════════════════════════════════════════════
# E · 3c-1：凭据从请求走到出网点，每一环只有一处
# ═══════════════════════════════════════════════════════════

APP_DIR = Path(__file__).resolve().parents[1] / "app"


@pytest.fixture()
def clean_credential():
    """每个测试从"没有凭据"的执行段开始，并且把绑定成对归还。

    contextvar 不会随测试结束自动干净（同一条线程共享上下文），
    于是"上一个测试残留的凭据"会让下一个测试**随运行顺序**变绿变红——
    那正是本项目最反对的那类不确定性。
    """
    token = bind_credential("")
    try:
        yield
    finally:
        reset_credential(token)


def _probe_app():
    """挂一个只回显"当前执行段拿到的凭据"的路由——用来验通路，不用来验逻辑。"""

    def probe() -> dict[str, str]:
        return {"credential": current_credential()}

    app = create_app()
    app.get("/__credential_probe__")(probe)
    return app


@pytest.fixture()
def desktop_monkey(monkeypatch: pytest.MonkeyPatch, fake_mapping: None) -> None:
    """桌面角色 + 假模型表 + 配好网关地址（凭据留给各测试自己绑）。"""
    monkeypatch.setattr("app.main.ROLE", "desktop")
    monkeypatch.setattr(llm_config_module, "ROLE", "desktop")
    monkeypatch.setattr(llm_config_module, "GATEWAY_URL", GATEWAY_URL)
    factory.reset_llm_providers()


def test_the_request_bearer_reaches_the_egress_point(
    desktop_monkey: None, clean_credential: None
) -> None:
    """凭据的唯一通路：请求头 → 中间件 → 执行段 → 出网点，整条用真 HTTP 走一遍。

    刻意不单测 `bind_credential`——它对了不代表链通了。这条链此前有过一个真陷阱：
    `get_current_user` 是**同步依赖**（跑在 worker thread 里），线程内 set 的 contextvar
    带不回事件循环那个任务，写出来的版本"有时能用、有时读到空"，随调度飘。
    中间件在请求自己的任务上下文里，往下游（端点、SSE 生成器、子任务）都可见。
    """
    client = TestClient(_probe_app())

    got = client.get(
        "/__credential_probe__", headers={"Authorization": f"Bearer {GATEWAY_KEY}"}
    ).json()["credential"]
    assert got == GATEWAY_KEY

    # 不带就什么都没有：不许残留上一个请求的凭据——那是"用别人的身份打网关"的形状
    assert client.get("/__credential_probe__").json()["credential"] == ""


def _bearer_strip_sites(path: Path) -> list[str]:
    """这个文件里有没有"自己动手剥 Bearer 前缀"的代码。

    按 AST 认（`startswith("Bearer…")` 的调用、`[7:]` 这类切片），不按文本认：
    解释"为什么必须统一剥法"的 docstring 里必然要点名旧写法，文本扫描会把讲道理的
    那一句当成作案现场——同一个错误今天已经在本仓犯过一次（变异锚点那次），不该撞第二次。
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "startswith":
            for arg in node.args:
                if (
                    isinstance(arg, ast.Constant)
                    and isinstance(arg.value, str)
                    and arg.value.lower().startswith("bearer")
                ):
                    hits.append('自己 startswith("Bearer…")')
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            lower = node.slice.lower
            if isinstance(lower, ast.Constant) and lower.value == 7:
                hits.append("自己 [7:] 切片")
    return hits


def test_the_bearer_prefix_is_stripped_in_exactly_one_place() -> None:
    """`Bearer ` 的剥法全仓只许有一处（`gateway.bearer_from_authorization`）。

    原先 `deps.py` 自己写 `startswith("Bearer ")` + `[7:]`，中间件再来一遍就是两个产地；
    而那个前缀检查是**大小写敏感**的，RFC 里 scheme 不区分大小写——
    两处漂移的结局是"一处认一处不认"，比写错更难查。
    """
    offenders = [
        (rel, _bearer_strip_sites(APP_DIR / rel))
        for rel in sorted(str(p.relative_to(APP_DIR)) for p in APP_DIR.rglob("*.py"))
        if rel != "core/gateway.py" and _bearer_strip_sites(APP_DIR / rel)
    ]

    assert offenders == []
    for header in ("Bearer tok", "bearer tok", "BEARER tok", "  Bearer tok  "):
        assert bearer_from_authorization(header) == "tok", header
    for header in ("", "Token tok", "Bear tok", "Bearer"):
        assert bearer_from_authorization(header) == ""


def test_a_refreshed_credential_does_not_reuse_the_previous_provider(
    desktop_monkey: None, clean_credential: None
) -> None:
    """Provider 实例按**"模型 + 凭据"**缓存。只按模型名缓存 = 第一个 token 一路用到底。

    症状是"过一阵子突然 401"（token 刷新了而实例还拿着旧的），
    根因藏在一张进程级 dict 里——而那条链没有任何测试走过时会一直绿。
    """
    first_token = bind_credential("token-A")
    first = factory.get_llm_provider("test-flash")
    assert factory.get_llm_provider("test-flash") is first, "同凭据内仍该复用实例"
    reset_credential(first_token)

    second_token = bind_credential("token-B")
    try:
        second = factory.get_llm_provider("test-flash")
    finally:
        reset_credential(second_token)

    assert second is not first, "换了凭据还复用旧实例：旧 token 会继续被打出去"
    assert second.api_key == "token-B"
    factory.reset_llm_providers()


def test_no_credential_means_no_request_rather_than_an_anonymous_one(
    desktop_monkey: None, clean_credential: None
) -> None:
    """没有凭据就**不许发出去**：不是"以匿名身份烧平台的钱"。

    这条判据拦的是最容易被"先让它跑通"绕过去的一步——留一个进程级兜底凭据，
    等于把刚删掉的 `AINOVEL_GATEWAY_TOKEN` 从后门装回来（3c-2 的后台任务尤其要靠它）。
    """
    with pytest.raises(ValueError, match="没有可递给网关的用户凭据"):
        factory.get_llm_provider("test-flash")


def test_a_real_user_token_opens_the_forward_path(
    fake_mapping: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """3c 的另一半不是"桌面递得出"，而是"网关接得住"：真 JWT → 真验签 → 才转发。

    这里**没有** override 掉鉴权：用户是真写进库的、token 是 `create_access_token` 现签的，
    于是"`ENV=production` 形态下桌面递来的凭据到底能不能被验通"这件事第一次被测试走过。
    L0-1 的教训就是这类只在两进程之间坏的东西，源码态一条测不到。
    """
    from app.db.session import SessionLocal
    from app.models import User
    from app.services.auth.security import create_access_token

    monkeypatch.setattr("app.main.ROLE", "gateway")
    monkeypatch.setattr("app.main.ENV", "production")
    monkeypatch.setattr(llm_config_module, "ROLE", "gateway")
    seen = _use_upstream(
        monkeypatch,
        lambda request: httpx.Response(200, json={"choices": [{"message": {"content": "好"}}]}),
    )

    with TestClient(create_app()) as client:  # 进 with 才会跑 startup（建表）
        with SessionLocal() as db:
            user = User(email="3c-gw-user@test.local", name="gw", password="x")
            db.add(user)
            db.commit()
            db.refresh(user)
            token = create_access_token(user)

        resp = client.post(
            f"{API_V1_STR}{INFERENCE_PREFIX}{CHAT_COMPLETIONS_PATH}",
            json={"model": "test-flash", "messages": [{"role": "user", "content": "第一章"}]},
            headers={"Authorization": f"Bearer {token}"},
        )
        listed = client.get(MODELS_PATH, headers={"Authorization": f"Bearer {token}"})

        with SessionLocal() as db:
            db.delete(user)
            db.commit()

    assert resp.status_code == 200, resp.text
    assert listed.status_code == 200, listed.text
    assert [m["alias"] for m in listed.json()["models"]] == ["test-flash"]
    assert len(seen) == 1, "验签通过后确实转发了一次"
    assert seen[0].headers["Authorization"] == f"Bearer {VENDOR_KEY}", "外发的是厂商 key"

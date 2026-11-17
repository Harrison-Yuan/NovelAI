"""推理网关：角色解析（谁拿厂商 key）+ OpenAI 兼容的逐帧透传 + 平台侧模型清单。

第 4 格之后这里还钉着一件事：**一个角色只有一条路**。BYOK（清单 v3.0 改判）之后桌面侧那条路
是"内置的 base_url + 用户自己配的 key"，缺 key 就抛，**绝不回落到 `backend/.env` 里那个全局 key**
——退一次就有两个产地，而开发机上恰好有那个值，这台机器就永远看不出自己在退。
3a 之后又钉上第二件：**网关侧那份清单**答的只是"上游够不够得着"，厂商 id、key、定价都不在它嘴里。

桌面侧那条"把登录态递给网关"的通路（中间件绑定 + 后台任务快照 + `desktop_provider_base_url`）
已随改判整条删除，本文件不再为它保留用例；桌面出网的新判据在 `test_desktop_egress.py`。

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
)
from app.core.llm_config import LLMConfig, resolve_wire_config
from app.core.model_config import MissingModelKey
from app.core.settings import API_V1_STR
from app.llm import factory
from app.main import create_app

VENDOR_KEY = "vendor-secret-key"
USER_KEY = "sk-user-own-key-0011223344"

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


def test_desktop_uses_the_users_own_key_and_the_builtin_endpoint(fake_mapping: None) -> None:
    """封条 A（换了主体）：桌面端用的必须是**用户自己配的那把 key**，
    即便同一份配置里就躺着厂商 key。

    一次静默回落就有两个产地：开发机的 `backend/.env` 里恰好有 `DEEPSEEK_API_KEY`，
    于是这台机器测的永远不是用户走的那条路（清单 v3.0 换尺子的第 2 条）。
    `base_url` 与厂商模型 id 用内置值——BYOK 下桌面端**就是**直连厂商，
    翻译权也从网关搬回本机这唯一的产地。
    """
    resolved = resolve_wire_config(
        "test-flash",
        _FAKE_MAPPING["test-flash"],
        "desktop",
        {"deepseek": USER_KEY},
    )

    assert resolved["api_key"] == USER_KEY
    assert resolved["base_url"] == "https://api.vendor.test/v1", "出口是内置的那一个，不再拼网关"
    assert resolved["model"] == "vendor-model-id", "桌面侧自己完成别名 → 厂商 id 的翻译"
    assert VENDOR_KEY not in str(resolved["api_key"])


def test_gateway_role_without_the_vendor_key_says_so(fake_mapping: None) -> None:
    """网关角色缺上游 key：这是**运营方**的配置缺失，文案必须点名 gateway 角色。"""
    with pytest.raises(ValueError, match="gateway 角色缺模型"):
        resolve_wire_config("no-key-model", _FAKE_MAPPING["no-key-model"], "gateway")


def test_desktop_names_the_provider_and_where_to_fill_it(fake_mapping: None) -> None:
    """缺 key 必须**点名**：说清是哪个 provider、去哪儿填。

    沿用"缺哪个点哪个"那条判据（主体从"缺地址/缺凭据"换成"缺哪一把 key"）：
    一句笼统的"配置有误"会让人去查错的地方，而作者手里唯一能动的东西就是那个输入框。
    """
    with pytest.raises(MissingModelKey) as exc:
        resolve_wire_config("test-flash", _FAKE_MAPPING["test-flash"], "desktop", {})

    message = str(exc.value)
    assert "deepseek" in message, f"没点名是哪个 provider 缺 key：{message}"
    assert "model_config.json" in message, f"没说清去哪儿填：{message}"
    assert VENDOR_KEY not in message, "错误信息里不许带出任何一把 key 的原文"


def test_desktop_refusal_is_not_a_network_or_vendor_failure(fake_mapping: None) -> None:
    """"没配 key"与"网络不通/厂商拒绝"是三件不同的事，类型上就必须分得开。

    合成一句"AI 用不了"，作者会去查代理、去充值、去重发——而真正要做的只有粘一次 key。
    这一格不打算发明新的重试逻辑，只求**调用方认得出这是哪一类**（b2 的错误分档靠它）。
    """
    with pytest.raises(MissingModelKey) as exc:
        resolve_wire_config("test-flash", _FAKE_MAPPING["test-flash"], "desktop", {"openai": USER_KEY})

    assert issubclass(MissingModelKey, ValueError), "原有的 `except ValueError` 一律照旧"
    message = str(exc.value)
    for not_this in ("网络", "超时", "余额", "401"):
        assert not_this not in message, f"把别的失败混进这一句了：{not_this} —— {message}"


def test_desktop_never_falls_back_to_the_global_env_key(fake_mapping: None) -> None:
    """行为条：`MODEL_MAPPING` 里那条 `api_key` 是**网关的上游配置**，桌面侧一个字都不读。

    这条与 `test_the_desktop_branch_never_reads_a_global_credential`（形状条）配成一对：
    今天两种写法给同一个答案，但解析器每多一条分支（配额、灰度、订阅档）就会分叉。
    """
    assert _FAKE_MAPPING["test-flash"]["api_key"] == VENDOR_KEY, "前提：厂商 key 就在同一份配置里"

    with pytest.raises(MissingModelKey):
        resolve_wire_config("test-flash", _FAKE_MAPPING["test-flash"], "desktop", None)
    with pytest.raises(MissingModelKey):
        resolve_wire_config("test-flash", _FAKE_MAPPING["test-flash"], "desktop", {})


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
    """桌面端**不许按角色猜**"哪个模型可用"——原先那对 `is_model_available` /
    `get_available_models` 会拿进程身份编一个上游事实，整对删除并禁止回来（名字不存在就红）。

    BYOK 之后桌面侧确实有一份可用性答案，但它**不猜**：`desktop_aliases(keys)` 判的
    是"这台机器配了哪把 key"，与真调用共用同一个解析器（见
    `test_the_desktop_list_goes_through_the_resolver`）。会猜的那对没有回来的余地。
    """
    for banned in ("is_model_available", "get_available_models"):
        assert not hasattr(LLMConfig, banned), f"会按角色猜的谓词又回来了：{banned}"
        assert not hasattr(factory, banned), f"工厂又包了一层壳：{banned}"


def test_static_facts_do_not_depend_on_the_outlet(fake_mapping: None) -> None:
    """"模型是什么"与"这一侧能不能把请求发出去"是两件事，不许混进同一个解析。

    让 `get_context_length` 也走 key 解析的后果：还没配 key 的桌面端连窗口大小都答不出来，
    于是崩溃点从"发请求"漂进 `message_compactor` 的预算算术里——同一句 `ValueError`，
    但读栈的人得先懂预算才知道根因在配置。
    """
    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(llm_config_module, "ROLE", "desktop")

        assert LLMConfig.get_context_length("test-flash") == 100_000
        assert LLMConfig.get_max_output_tokens("test-flash") == 8_000
        assert LLMConfig.get_pricing("test-flash")["input"] == 1.0

        # 该响的地方没有变哑：真调用的解析照样因为本机没配 key 而抛
        with pytest.raises(MissingModelKey):
            LLMConfig.get_model_config("test-flash")
    finally:
        monkey.undo()


# ═══════════════════════════════════════════════════════════
# B · 网关的挂载点仍在前缀之下（桌面侧那条拼法腿已随 BYOK 删除）
# ═══════════════════════════════════════════════════════════


def test_the_desktop_base_url_lands_exactly_on_the_mounted_gateway_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """网关确实把转发口挂在 `API_V1_STR + INFERENCE_PREFIX` 之下。

    桌面侧那条"按同一套拼法算出口"的腿随 BYOK 删掉了（现在桌面直连厂商，出口是内置的
    `DEEPSEEK_API_BASE`），但**拼法仍只有一个产地**：`INFERENCE_PREFIX` 由 `gateway.py` 给出，
    认领表（`router.GATEWAY_ROUTERS`）与实际挂载点由 `test_app_roles.py` 逐条对拍。
    这里守的是剩下那一半——前缀写歪一格，将来订阅档接回来时就是"必 404"。
    """
    monkeypatch.setattr("app.main.ROLE", "gateway")
    monkeypatch.setattr("app.main.ENV", "production")
    mounted = {route.path for route in create_app().routes}

    expected = f"{API_V1_STR}{INFERENCE_PREFIX}{CHAT_COMPLETIONS_PATH}"
    assert expected in mounted, f"网关没挂上 {expected}：实际是 {sorted(mounted)}"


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
# E · `Bearer` 的剥法只许有一处（`deps.py` 的鉴权读它）
# ═══════════════════════════════════════════════════════════

APP_DIR = Path(__file__).resolve().parents[1] / "app"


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
        for rel in sorted(p.relative_to(APP_DIR).as_posix() for p in APP_DIR.rglob("*.py"))
        if rel != "core/gateway.py" and _bearer_strip_sites(APP_DIR / rel)
    ]

    assert offenders == []
    for header in ("Bearer tok", "bearer tok", "BEARER tok", "  Bearer tok  "):
        assert bearer_from_authorization(header) == "tok", header
    for header in ("", "Token tok", "Bear tok", "Bearer"):
        assert bearer_from_authorization(header) == ""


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

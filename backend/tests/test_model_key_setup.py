"""界面上那一个输入框接的链（L0-2 b2）：保存即验真、失败也保留、厂商的错误分档说人话。

四组判据，每组都对着一条"作者会怎么被坑"：

① **分档**（`classify_failure`，纯函数）：本机没配 key / 厂商不认这把 key / 没钱了 / 被限流 /
   模型不认识 / 连不上 / 厂商没回话，**八件事八句话**（含 `ok`）。合成一句"配置有误"会让人去查错的那个东西——
   特别是"余额不足"被说成"配置有误"时，他会把一把正确的 key 重粘三遍。
② **保存即验真**：不给他"要不要验"这个选择。他没点过的按钮不会替他挡掉
   "写完一段 prompt 才发现 key 错"这一整种失败。
③ **验真失败也保留那把 key**：丢掉他的粘贴等于让他从头再来，而第二次很可能又因为
   多个空格失败——正确形状是"存下来了 + 厂商不认它 + 为什么不认"。
④ **审计不许记下请求体里的凭据**：`PUT /api/model-config` 是全仓唯一收到 key 的体，
   而审计中间件会把 body 整份塞进 sqlite——sqlite 正是作品备份带走的那个文件。
   这条链**目前是死的**（`request.state.user` 零赋值点 ⇒ 一律不记），
   所以这里把它的 `user_id` 接通来测：**验的是"通电以后"的形状，不是"现在恰好没漏"**。
"""

import ast
import asyncio
import json
import re
from pathlib import Path
from typing import Any, Optional

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.endpoints import model_config as setup_endpoint
from app.core import model_config
from app.core import llm_config as llm_config_module
from app.core.llm_config import LLMConfig
from app.llm.tokenizer_utils import count_tokens
from app.main import create_app
from app.middlewares import audit_middleware as audit_module
from app.services import model_verification as verify
from app.services.audit_service import audit_service

USER_KEY = "sk-b2-setup-key-5566778899"

#: 一把**真 key 的形状**（前缀后跟足够长的实体）。文案里出现"sk- 开头"这种说明是合法的，
#: 出现这一族才叫泄露——所以封条认的是形状，不是那三个字符。
_KEY_SHAPE = re.compile(r"sk-[A-Za-z0-9]{12,}")

#: 允许把值写进 `details["body"] / ["response"]` 的两个包装函数：
#: JSON 正文走 `redact_credentials`，不成 JSON 的整串走 `_redact_raw_text`（只留长度）。
_REDACTORS = {"redact_credentials", "_redact_raw_text"}

BACKEND_DIR = Path(__file__).resolve().parents[1]

MODEL_TABLE = {
    "test-flash": {
        "provider": "deepseek",
        "model": "vendor-model-id",
        "api_key": "sk-the-platform-side-key",
        "base_url": "https://api.vendor.test/v1",
        "context_length": 100_000,
        "max_output_tokens": 8_000,
        "pricing": {"cache_hit_input": 0.02, "input": 1.0, "output": 2.0},
    },
    "gpt-like": {
        "provider": "openai",
        "model": "other-vendor-model",
        "api_key": "sk-the-platform-side-key",
        "base_url": "https://api.other.test/v1",
        "context_length": 8_000,
        "max_output_tokens": 1_000,
    },
}


@pytest.fixture(autouse=True)
def desktop_role(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(LLMConfig, "MODEL_MAPPING", MODEL_TABLE)
    monkeypatch.setattr(LLMConfig, "DEFAULT_MODEL", "test-flash")
    monkeypatch.setattr(llm_config_module, "ROLE", "desktop")


def _client() -> TestClient:
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleUser()
    return TestClient(app)


class SimpleUser:
    id = 1
    email = "local@local.dev"


# ═══════════════════════════════════════════════════════════
# A · 分档器：八件事八句话
# ═══════════════════════════════════════════════════════════


@pytest.mark.parametrize(
    "status,text,expect_reason",
    [
        (402, "", verify.REASON_INSUFFICIENT_BALANCE),
        # 同一件"没钱了"挂在 400 上（有些网关就这么包）——**正文优先于状态码**这条判据的意义
        (400, "Insufficient Balance", verify.REASON_INSUFFICIENT_BALANCE),
        (401, "Authentication Fails", verify.REASON_KEY_REJECTED),
        (403, "", verify.REASON_KEY_REJECTED),
        (429, "", verify.REASON_RATE_LIMITED),
        (400, "Rate limit reached for requests", verify.REASON_RATE_LIMITED),
        (400, "The model `gpt-9` does not exist", verify.REASON_MODEL_UNAVAILABLE),
        (400, "模型不存在", verify.REASON_MODEL_UNAVAILABLE),
        # ⚠️ "不存在"三个字单独出现时**不是**模型档：见下面那条具名测试（变异验证第一轮
        # 就是从这里活下来一条——那时这条判据等于没有测试走过）
        (400, "The file does not exist", verify.REASON_UNEXPECTED),
        (400, "作品不存在", verify.REASON_UNEXPECTED),
        (404, "Not Found", verify.REASON_UNEXPECTED),
        (503, "", verify.REASON_UNEXPECTED),
        (418, "whatever", verify.REASON_UNEXPECTED),
    ],
)
def test_each_vendor_failure_lands_in_its_own_bucket(
    status: int, text: str, expect_reason: str
) -> None:
    assert verify.classify_failure(status, text).reason == expect_reason


def test_model_bucket_needs_the_word_model_not_just_does_not_exist() -> None:
    """"这个模型不认识"那一档的判据是**"这句话说的是模型不存在"，不是照抄某一家的整句**。

    只认 `does not exist` 会把三种东西吸进来：厂商说文件不存在、我们的路由说这条路径不存在、
    作品不存在。而那一档的文案是"换个别名再试，或去厂商后台看这个模型是否开放"——
    作者照着做，改的是一份根本没坏的配置。**误报的代价不是难看，是这条判据以后没人当回事。**
    """
    for text in ("The file does not exist", "Session does not exist", "作品不存在", "Not Found"):
        assert verify.classify_failure(400, text).reason != verify.REASON_MODEL_UNAVAILABLE, text

    # 反过来，两家的真措辞都得进这一档（OpenAI 那句 model 与 does not exist 中间夹着反引号）
    for text in (
        "The model `gpt-9` does not exist",
        "The requested model does not exist.",
        "模型不存在",
        "no access to model",
    ):
        assert verify.classify_failure(400, text).reason == verify.REASON_MODEL_UNAVAILABLE, text


def test_a_network_problem_is_never_reported_as_a_config_problem() -> None:
    """连不上的时候既没有状态码也没有正文——不许掉进"配置有误"那一档。"""
    verdict = verify.classify_failure(None, "ConnectError", network_error=True)

    assert verdict.reason == verify.REASON_NETWORK
    # 文案要给出**该做的那件事**（查网络），并且明确排除"配置错了"这个误读
    assert "网络" in verdict.message
    assert "配置有误" not in verdict.message


def test_the_eight_reasons_say_eight_different_things() -> None:
    """这一条看着像废话，但它是"不许合成一句"唯一的守门人。

    哪天有人图省事把两档并进一句文案，功能测试照绿，而作者会照着那句话去做错的那件事。
    """
    messages = {
        reason: verify.classify_failure(*args).message
        for reason, args in {
            verify.REASON_INSUFFICIENT_BALANCE: (402, ""),
            verify.REASON_KEY_REJECTED: (401, ""),
            verify.REASON_RATE_LIMITED: (429, ""),
            verify.REASON_MODEL_UNAVAILABLE: (400, "The model `gpt-9` does not exist"),
            verify.REASON_UNEXPECTED: (418, ""),
        }.items()
    }
    # 网络那档要带 network_error=True 才是真形状
    messages[verify.REASON_NETWORK] = verify.classify_failure(
        None, "TimeoutException", network_error=True
    ).message
    # 而"厂商没在 N 秒内回话"既没有码也没有网络错误，它是第三个形状（第三句话）
    messages[verify.REASON_TIMEOUT] = verify.classify_failure(
        None, "别名=deepseek", timed_out=True
    ).message
    # 本机这一侧那一档也没有码、也没有正文：它是第四种形状，做的也是第四件事
    messages[verify.REASON_NO_LOCAL_KEY] = verify.classify_failure(
        None, "provider=deepseek", local_missing_key=True
    ).message

    assert len(set(messages.values())) == len(messages), "有两档说了同一句话"
    for reason, message in messages.items():
        assert message.strip(), f"{reason} 那档没有文案"
        # 文案里可以出现"sk- 开头"这种**说明**，但不许出现一把真 key 的形状
        assert not _KEY_SHAPE.search(message), f"{reason} 的文案里带出了凭据形状的东西"


def test_a_missing_local_key_is_not_reported_as_the_vendor_refusing_it() -> None:
    """盘上没有那把 key ≠ 厂商拒了它，更 ≠ 厂商不认识那个模型。

    第一版这里借用了 `model_unavailable` 那一档，而那档的文案叫作者**换个别名**——
    他会照着去动一份压根没配上的东西。这一条钉的是"没东西可发"这一档自己成立。
    """
    verdict = verify.classify_failure(None, "provider=deepseek", local_missing_key=True)

    assert verdict.reason == verify.REASON_NO_LOCAL_KEY
    assert "重新粘一次" in verdict.message
    assert "别名" not in verdict.message, "这一档不该叫他换别名：厂商那边根本还没被问过"
    assert verdict.reason != verify.REASON_KEY_REJECTED

    # 而且它真的是 `verify_provider` 走的那条路（key 不在盘上时一次都不出网）
    import asyncio

    verdict2 = asyncio.run(verify.verify_provider("deepseek"))
    assert verdict2.reason == verify.REASON_NO_LOCAL_KEY, verdict2.message


def test_a_vendor_that_never_answers_is_not_reported_as_a_dead_network() -> None:
    """连上了但厂商不回话：作者能做的只有"再验一次"，而不是去查代理。

    这一档是 b2 实测里冒出来的：`PUT` 里那次最小请求会一直挂着（厂商侧超时下限 120 秒），
    而渲染进程 30 秒就掐——不带上限的"粘贴即验真"会把一步成功的保存显示成整步失败。
    """
    verdict = verify.classify_failure(None, "别名=deepseek", timed_out=True)

    assert verdict.reason == verify.REASON_TIMEOUT
    assert "没回话" in verdict.message
    assert "不用动" in verdict.message or "不用重粘" in verdict.message, "要说清这一步不用重做"
    assert "代理" not in verdict.message, "别叫他去看网络：这一档网络是通的"


def test_the_verify_wait_is_bounded_below_the_renderers_timeout() -> None:
    """跨进程的那条契约：验真的上限必须**小于**渲染进程 axios 的 30 秒超时。

    漂开了就不是"我们说人话"，而是 axios 那句 `timeout of 30000ms exceeded` 上屏。
    两个数字住在两个仓里，所以这里只能钉住自己这一侧的上限——那一侧见
    `frontend-electron/src/api/client.ts`。
    """
    assert verify.VERIFY_TIMEOUT_SECONDS < 30, (
        "验真等得比前端那 30 秒还久：先掐断的是 axios，作者看到的是英文而不是分档的那句人话"
    )


def test_the_frontend_reason_contract_lists_exactly_our_buckets() -> None:
    """档名是**跨仓契约**：后端加一档、前端那份联合类型没跟着改，界面上不会报错——
    `verificationTone` 只看 `ok`，于是新增那一档会被当成一句普通的话直接上屏，
    而它恰好是谁都没审过的那一句。两个仓之间没有共享的类型文件，只能这样对账。
    """
    ts = (
        BACKEND_DIR.parent
        / "frontend-electron"
        / "src"
        / "lib"
        / "modelKeySetup.ts"
    ).read_text(encoding="utf-8")

    block = ts.split("export type VerificationReason", 1)
    assert len(block) == 2, "前端那份 VerificationReason 不见了——契约的另一半换了产地？"
    union = block[1].split("export interface", 1)[0]
    listed = set(re.findall(r"^\s*\|\s*'([a-z_]+)'", union, re.MULTILINE))
    # 第一个成员写在 `= 'ok'` 那一行里，不带头部竖线
    head = re.search(r"=\s*'([a-z_]+)'", union)
    if head:
        listed.add(head.group(1))

    ours = {
        value
        for name, value in vars(verify).items()
        if name.startswith("REASON_") and isinstance(value, str)
    }
    assert listed, "没从那份 TS 里读到任何档名——选择器失效了，这条封条就成了摆设"
    assert listed == ours, f"前端少了 {sorted(ours - listed)}，多了 {sorted(listed - ours)}"


def test_a_vendor_that_hangs_does_not_hang_the_verify_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """上限不是写在文档里的，是**真生效**的：厂商一直不回话时验真必须自己收场。

    把上限调到 0.05 秒、让假 Provider 睡 1 秒——如果 `verify_provider` 没套 `wait_for`，
    这一条会等满 1 秒再返回 `ok`（测的是"它到底掐不掐"，不是"它有没有那句话"）。
    """
    import asyncio

    from app.llm import factory

    class _HangingProvider:
        def __init__(self) -> None:
            self.calls = 0

        async def chat(self, messages, **kwargs):  # noqa: ANN001
            self.calls += 1
            await asyncio.sleep(1)
            return object()

    hanging = _HangingProvider()
    monkeypatch.setattr(factory, "get_llm_provider", lambda model=None: hanging)
    monkeypatch.setattr(verify, "VERIFY_TIMEOUT_SECONDS", 0.05)
    model_config.set_api_key("deepseek", USER_KEY)

    verdict = asyncio.run(verify.verify_provider("deepseek"))

    assert verdict.reason == verify.REASON_TIMEOUT
    assert verdict.ok is False
    assert hanging.calls == 1, "根本没发那次验真请求"


def test_rate_limited_tells_him_not_to_change_the_config() -> None:
    """429 最坏的翻译是"配置有问题"——他会去改一份没错的配置。"""
    message = verify.classify_failure(429, "Rate limit").message

    assert "别去改配置" in message or "不是配错" in message


@pytest.mark.parametrize(
    "payload,expect",
    [
        ({"error": {"message": "boom"}}, "boom"),
        ({"error": "plain"}, "plain"),
        ({"message": "top level"}, "top level"),
        ("raw text", "raw text"),
        (None, ""),
    ],
)
def test_the_vendor_message_is_extracted_whichever_shape_it_comes_in(
    payload: Any, expect: str
) -> None:
    assert verify.vendor_error_text(payload) == expect


# ═══════════════════════════════════════════════════════════
# B · 端点：保存即验真、失败也保留
# ═══════════════════════════════════════════════════════════


class _RecordingProvider:
    """假 Provider：记下有没有真被发过一次，并可按脚本抛厂商错误。"""

    def __init__(self, raise_with: Optional[Exception] = None) -> None:
        self.calls = 0
        self.raise_with = raise_with

    async def chat(self, messages, **kwargs):  # noqa: ANN001, D102
        self.calls += 1
        if self.raise_with is not None:
            raise self.raise_with
        return object()


def _status_error(status: int, body: str) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://api.vendor.test/v1/chat/completions")
    response = httpx.Response(status, request=request, text=body)
    return httpx.HTTPStatusError("vendor said no", request=request, response=response)


@pytest.fixture()
def stub_provider(monkeypatch: pytest.MonkeyPatch) -> _RecordingProvider:
    recorder = _RecordingProvider()
    from app.llm import factory

    monkeypatch.setattr(factory, "get_llm_provider", lambda model=None: recorder)
    return recorder


def test_getting_the_setup_answers_masks_the_key_and_offers_a_link(
    stub_provider: _RecordingProvider,
) -> None:
    model_config.set_api_key("deepseek", USER_KEY)
    client = _client()

    raw = client.get("/api/model-config", headers={"Authorization": "Bearer x"})
    body = raw.json()

    card = next(p for p in body["providers"] if p["provider"] == "deepseek")
    assert card["configured"] is True
    assert card["masked_key"] == model_config.mask(USER_KEY)
    assert USER_KEY not in raw.text, "配置端点把 key 原文带出去了"
    assert card["key_page_url"], "少了「去哪拿 key」那条链接——上手引导断在这里"
    assert card["pricing"], "少了价格：BYOK 之后成本是作者的事，预告不许缺席"


def test_the_cost_preview_comes_from_the_same_estimator_as_everything_else(
    stub_provider: _RecordingProvider,
) -> None:
    """成本预告的算术**不许长在界面里**。

    它必须用后端那两个既有产地（`count_tokens` 与 `estimate_cost_rmb`）——否则界面自己那套
    换算会跟着定价表的任何一次调整漂开，而漂开的方向是"显示得比实际便宜"，
    那正是 BYOK 最伤信任的一种错法。
    """

    model_config.set_api_key("deepseek", USER_KEY)
    body = _client().get("/api/model-config", headers={"Authorization": "Bearer x"}).json()
    card = next(p for p in body["providers"] if p["provider"] == "deepseek")

    preview = card["cost_preview"]
    assert preview["approx_output_tokens"] == count_tokens("字" * setup_endpoint.PREVIEW_OUTPUT_CHARS)
    assert preview["approx_cost_rmb"] > 0, "预告算出 0 元：定价表没接上，或单位漂了"
    assert "输出" in preview["scope"], "没说清这只是一个下限口径——读者会当成全部花费"


def test_the_setup_page_offers_only_the_providers_we_have_actually_tested(
    stub_provider: _RecordingProvider,
) -> None:
    """内置表里有 openai，**不等于**该把它摆到作者面前。

    没定价、没做过一次真验实的厂商出现在第一屏，等于给作者一个"照着做就会失败"的入口；
    而最坏的一下是他把 DeepSeek 的 key 粘进 OpenAI 那格（后端会照存、去 OpenAI 验，
    回一句他看不懂的话）。这条钉住"设置页只画开放的那一家"。
    """
    body = _client().get("/api/model-config", headers={"Authorization": "Bearer x"}).json()

    assert [p["provider"] for p in body["providers"]] == ["deepseek"]


def test_an_unoffered_provider_cannot_be_configured_behind_the_ui(
    stub_provider: _RecordingProvider,
) -> None:
    """绕过界面直接 PUT 一家没开放的也不能成——否则那条路径上的失败仍算在我们头上。"""
    response = _client().put(
        "/api/model-config",
        headers={"Authorization": "Bearer x"},
        json={"provider": "openai", "api_key": USER_KEY},
    )

    assert response.status_code == 400
    assert model_config.api_keys().get("openai") is None


def test_error_messages_that_reach_the_screen_do_not_leak_our_own_vocabulary() -> None:
    """这几句会**原样出现在界面上**，所以它们是写给作者看的。

    上一版的形状是「要撤掉请用 clear_api_key」「本机内置的是这些：['deepseek', 'openai']」——
    函数名与 Python 的 repr 列表。作者读不懂，而"失败要说人话"这条判据管的正是这一刻。
    按出口逐条扫（不是只扫这一版恰好写错的那两处）。
    """

    screens: list[str] = []
    for bad in ("", "   "):
        with pytest.raises(ValueError) as exc:
            model_config.set_api_key("deepseek", bad)
        screens.append(str(exc.value))
    with pytest.raises(ValueError) as exc:
        model_config.set_api_key("", USER_KEY)
    screens.append(str(exc.value))

    client = _client()
    for payload in (
        {"provider": "mistral", "api_key": USER_KEY},
        {"provider": "openai", "api_key": USER_KEY},
        {"provider": "deepseek", "api_key": "  "},
    ):
        answer = client.put(
            "/api/model-config", headers={"Authorization": "Bearer x"}, json=payload
        )
        assert answer.status_code == 400, payload
        screens.append(answer.json().get("message") or answer.json().get("detail") or "")

    for text in screens:
        assert text.strip(), "有一句界面文案是空的"
        assert "[" not in text and "'" not in text, f"界面文案里带着 repr 列表：{text}"
        assert "_" not in text, f"界面文案里带着我们的标识符：{text}"


def test_a_provider_without_pricing_says_unknown_instead_of_zero(
    stub_provider: _RecordingProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`≈ ¥0` 读起来像"免费"。BYOK 里"显示得比实际便宜"是最伤信任的一种错法——宁可承认不知道。"""
    table = {
        "cheap": {
            "provider": "deepseek",
            "model": "vendor-model-id",
            "api_key": "sk-platform",
            "base_url": "https://api.vendor.test/v1",
            "context_length": 100_000,
            "max_output_tokens": 8_000,
        }  # 没有 pricing
    }
    monkeypatch.setattr(LLMConfig, "MODEL_MAPPING", table)

    body = _client().get("/api/model-config", headers={"Authorization": "Bearer x"}).json()
    preview = body["providers"][0]["cost_preview"]

    assert preview["known"] is False
    assert preview["approx_cost_rmb"] is None, "没定价也要报个 0：界面照搬就成了「≈ ¥0」"
    assert "不猜" in preview["scope"]


def test_saving_a_key_verifies_it_in_the_same_action(
    stub_provider: _RecordingProvider,
) -> None:
    client = _client()

    answer = client.put(
        "/api/model-config",
        headers={"Authorization": "Bearer x"},
        json={"provider": "deepseek", "api_key": USER_KEY},
    ).json()

    assert answer["saved"] is True
    assert answer["verified"] is True, "保存了但没验——用户要点两次才知道成不成"
    assert stub_provider.calls == 1, "没有真发那一次验真请求"
    assert USER_KEY not in json.dumps(answer)


def test_a_rejected_key_is_still_kept_and_the_reason_is_classified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """厂商拒这把 key：要**留下**它并说清是哪一档，不是"保存失败所以什么都没存"。"""
    recorder = _RecordingProvider(raise_with=_status_error(401, "Authentication Fails"))
    from app.llm import factory

    monkeypatch.setattr(factory, "get_llm_provider", lambda model=None: recorder)
    client = _client()

    answer = client.put(
        "/api/model-config",
        headers={"Authorization": "Bearer x"},
        json={"provider": "deepseek", "api_key": USER_KEY},
    ).json()

    assert answer["saved"] is True, "把他的粘贴丢了：他得从头再粘一次"
    assert answer["verified"] is False
    assert answer["verification"]["reason"] == verify.REASON_KEY_REJECTED
    assert model_config.api_keys()["deepseek"] == USER_KEY


@pytest.mark.parametrize(
    "status,expect_reason",
    [
        (401, verify.REASON_KEY_REJECTED),
        (402, verify.REASON_INSUFFICIENT_BALANCE),
        (429, verify.REASON_RATE_LIMITED),
    ],
)
def test_the_status_code_survives_the_providers_own_translation(
    monkeypatch: pytest.MonkeyPatch, status: int, expect_reason: str
) -> None:
    """分档判据必须吃得到**真链路**上的那个状态码，不是只吃到测试自己造的 `HTTPStatusError`。

    上面那条 `test_a_rejected_key_is_still_kept_and_the_reason_is_classified` 拿
    `_status_error(401, …)` 直接抛给假 Provider —— 那测的是 `verify_provider` 里
    `except httpx.HTTPStatusError` **那一行代码**，不是那条路。真跑的时候 provider
    自己先把 `HTTPStatusError` 翻成了一句 `"API 返回错误: 401: …"`，状态码就此消失在
    文本里，于是那一档在真链路上**一次都没命中过**，八档全塌进
    "验真时撞上一个没预料到的错误"。厂商明明说了"key 不对"，作者听到的却是"出错了"，
    而他下一步就该去查网络 —— 这正是本模块 docstring 明令不许合成一句话的那件事。

    所以这里抛的是 provider **实际会抛的那一只**（`ProviderHTTPError`），
    夹具与真出口同形，判据才有靶子。
    """
    from app.llm.base import ProviderHTTPError

    # 先真存一把：`verify_provider` 第一道问的是"本机有没有 key"，
    # 没存就短路成 `no_local_key`，那一次厂商错误根本发不出去（靶子就没了）。
    model_config.set_api_key("deepseek", USER_KEY)
    recorder = _RecordingProvider(raise_with=ProviderHTTPError(status, "vendor said no"))
    from app.llm import factory

    monkeypatch.setattr(factory, "get_llm_provider", lambda model=None: recorder)

    verdict = asyncio.run(verify.verify_provider("deepseek"))

    assert recorder.calls == 1, "没走到发请求那一步，这一档测的是短路而不是分档"
    assert verdict.ok is False
    assert verdict.reason == expect_reason, (
        f"{status} 塌成了 {verdict.reason}：{verdict.message}"
    )


def test_an_unknown_provider_is_the_clients_fault_not_a_crash(
    stub_provider: _RecordingProvider,
) -> None:
    client = _client()

    response = client.put(
        "/api/model-config",
        headers={"Authorization": "Bearer x"},
        json={"provider": "mistral", "api_key": USER_KEY},
    )

    assert response.status_code == 400
    assert stub_provider.calls == 0, "不认识的名字也去发了一次真请求"


def test_saving_an_empty_key_is_refused_instead_of_looking_configured(
    stub_provider: _RecordingProvider,
) -> None:
    client = _client()

    response = client.put(
        "/api/model-config",
        headers={"Authorization": "Bearer x"},
        json={"provider": "deepseek", "api_key": "   "},
    )

    assert response.status_code == 400
    assert model_config.api_keys().get("deepseek") is None


def test_the_verify_endpoint_does_not_accept_a_key_at_all() -> None:
    """它必须是**第二个不收凭据的口**都没有。

    设计阶段这里本来打算"可以先试一把还没保存的 key"，被否了：为了用那把临时 key 得先写进
    配置文件再改回来——"我只是试试看"于是在盘上留下了一个他以为没保存的凭据，
    而且它让"收到凭据的口"从一处变成两处。这条测试钉住的是**请求体的形状**。
    """

    assert "api_key" not in setup_endpoint.VerifyRequest.model_fields
    assert set(setup_endpoint.VerifyRequest.model_fields) == {"provider"}


def test_delete_clears_the_card_and_the_listening_key(
    stub_provider: _RecordingProvider,
) -> None:
    model_config.set_api_key("deepseek", USER_KEY)
    client = _client()

    body = client.delete(
        "/api/model-config/deepseek", headers={"Authorization": "Bearer x"}
    ).json()

    assert body["cleared"] is True
    assert model_config.api_keys().get("deepseek") is None
    card = next(p for p in body["providers"] if p["provider"] == "deepseek")
    assert card["configured"] is False and card["masked_key"] == ""


def test_clearing_a_provider_that_was_never_configured_is_not_an_error(
    stub_provider: _RecordingProvider,
) -> None:
    """幂等：界面上那颗"清除"不该因为本来就没有而报错。"""
    client = _client()

    response = client.delete(
        "/api/model-config/deepseek", headers={"Authorization": "Bearer x"}
    )

    assert response.status_code == 200


# ═══════════════════════════════════════════════════════════
# C · 审计不许记下请求体里的凭据
# ═══════════════════════════════════════════════════════════


def test_redaction_is_by_field_name_and_keeps_the_shape() -> None:
    payload = {
        "provider": "deepseek",
        "api_key": USER_KEY,
        "nested": [{"Access_Token": USER_KEY}, {"harmless": 1}],
    }

    redacted = audit_module.redact_credentials(payload)

    assert redacted["provider"] == "deepseek", "非敏感字段被一起抹掉，审计就废了"
    assert redacted["api_key"] == audit_module.REDACTED
    assert redacted["nested"][0]["Access_Token"] == audit_module.REDACTED, "大小写不敏感这条没生效"
    assert redacted["nested"][1] == {"harmless": 1}


def test_a_non_json_body_records_a_length_not_the_content() -> None:
    """解析失败那一支最容易"原样记下"——而那串自由文本本身可能 just 是 一把 key。"""
    assert USER_KEY not in audit_module._redact_raw_text(USER_KEY)
    assert "字符" in audit_module._redact_raw_text(USER_KEY)


def test_the_audit_chain_records_the_request_without_the_key(
    monkeypatch: pytest.MonkeyPatch, stub_provider: _RecordingProvider
) -> None:
    """把这条死链**接通了再测**：`user_id` 恒空意味着今天什么都不记，
    而"现在恰好不漏"不是封条——L0-3 一通电就会开始记。
    """
    captured: list[dict] = []

    async def fake_user_id(self, request):  # noqa: ANN001, D103 - 模拟 L0-3 之后的样子
        return 1

    monkeypatch.setattr(audit_module.AuditMiddleware, "_get_user_id", fake_user_id)
    monkeypatch.setattr(
        audit_service,
        "log_action",
        lambda **kwargs: captured.append(kwargs),
    )

    client = _client()
    client.put(
        "/api/model-config",
        headers={"Authorization": "Bearer x"},
        json={"provider": "deepseek", "api_key": USER_KEY},
    )

    assert captured, "审计链没走通——那这条测试什么也没验，先修测试自己"
    body = captured[0]["details"]["body"]
    assert body["api_key"] == audit_module.REDACTED
    assert body["provider"] == "deepseek"
    assert USER_KEY not in json.dumps(captured[0], ensure_ascii=False), "key 进了审计"


def test_the_audit_details_are_built_through_the_redactor() -> None:
    """形状封条：下个 commit 完全可能"为了排查方便"把 body 原样记回去。

    行为测试只能证明今天这一版是好的；这条按 AST 认**赋值动作本身**，
    要求 `details["body"]` / `details["response"]` 的值必须是经过 `redact_credentials` 的表达式。
    """
    source = (BACKEND_DIR / "app/middlewares/audit_middleware.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    offenders = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if not (isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant)):
                continue
            if target.slice.value not in {"body", "response"}:
                continue
            value = node.value
            wrapped = (
                isinstance(value, ast.Call)
                and getattr(value.func, "id", "") in _REDACTORS
            )
            if not wrapped:
                offenders.append(f"{target.slice.value} 在第 {node.lineno} 行没经过脱敏")

    assert not offenders, "；".join(offenders)

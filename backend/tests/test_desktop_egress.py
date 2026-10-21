"""桌面侧出网这条腿换了（L0-2 b1 ②③）：内置出口 + 用户自己配的 key，旧的网关腿整条抽掉。

四组判据：

① **解析器**：desktop 分支的 key 只能来自 `model_config.resolve_key`，
   `base_url` 与厂商模型 id 用 `MODEL_MAPPING` 的内置值；缺 key 抛 `MissingModelKey`，
   点名 provider 与去哪儿填，且**绝不回落** `backend/.env` 里那个全局 `DEEPSEEK_API_KEY`。
   行为条 + 形状条各一：今天"自己看一眼 config 里那条 api_key"与走解析器给同一个答案，
   但解析器每多一条条件就分叉——会漂的等价性只能按形状钉（本仓已有两次先例）。
② **清单**：`GET /api/models` 从本机配置回答"现在能用哪些模型"，判据与真调用同源，
   缺 key 给空清单 + `no_model_key`，配置读不出来给 `config_unreadable`（两句话、两件事）。
③ **后台链的响亮失败**：没配 key 时索引刷新**留一条 notice**，而不是把失败收成一行 warning；
   但这一档只认领 `MissingModelKey`——别的异常不许也写成"缺 key"，那会让人去查错的地方。
④ **退役符号不许回来**：桌面侧那批网关符号（凭据通路、拼法、代问模块）按名字钉死。
"""

import ast
import asyncio
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.endpoints import model_catalog
from app.core import gateway as gateway_module
from app.core import llm_config as llm_config_module
from app.core import model_config
from app.core import settings as settings_module
from app.core.llm_config import LLMConfig
from app.core.model_config import MissingModelKey
from app.llm import factory
from app.main import create_app
from app.novel_services.data import story_state

DEEPSEEK_KEY = "sk-desktop-own-key-0011223344"
ENV_VENDOR_KEY = "sk-from-the-dev-machine-env"


# ═══════════════════════════════════════════════════════════
# A · 出网点：解析器与工厂
# ═══════════════════════════════════════════════════════════


@pytest.fixture(autouse=True)
def clean_providers():
    """Provider 实例是进程级缓存的，不清零就会把上一条测试的 key 带进下一条。"""
    factory.reset_llm_providers()
    yield
    factory.reset_llm_providers()


@pytest.fixture()
def desktop_role(monkeypatch: pytest.MonkeyPatch) -> None:
    """桌面角色 + 一张与本机 .env 无关的模型表（里面那条 api_key 是"厂商 key"的替身）。"""
    monkeypatch.setattr(
        LLMConfig,
        "MODEL_MAPPING",
        {
            "test-flash": {
                "provider": "deepseek",
                "model": "vendor-model-id",
                "api_key": ENV_VENDOR_KEY,
                "base_url": "https://api.vendor.test/v1",
                "context_length": 100_000,
                "max_output_tokens": 8_000,
                "pricing": {"cache_hit_input": 0.02, "input": 1.0, "output": 2.0},
            },
            "gpt-like": {
                "provider": "openai",
                "model": "other-vendor-model",
                "api_key": ENV_VENDOR_KEY,
                "base_url": "https://api.other.test/v1",
                "context_length": 8_000,
                "max_output_tokens": 1_000,
            },
        },
    )
    monkeypatch.setattr(LLMConfig, "DEFAULT_MODEL", "test-flash")
    monkeypatch.setattr(llm_config_module, "ROLE", "desktop")


def test_the_desktop_provider_carries_the_users_key_and_the_builtin_endpoint(
    desktop_role: None,
) -> None:
    """端到端一次：写 key → `get_llm_provider` → 实例里是**用户那把** + 内置出口。

    单测解析器只证明了函数，这条证明的是出网点真的用上了它。
    """
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)

    provider = factory.get_llm_provider("test-flash")

    assert provider.api_key == DEEPSEEK_KEY
    assert provider.api_key != ENV_VENDOR_KEY, "回落到了那张表里的厂商 key"
    assert provider.base_url == "https://api.vendor.test/v1"
    assert provider.model == "vendor-model-id", "桌面侧自己完成别名 → 厂商 id 的翻译"


def test_a_missing_key_refuses_at_the_egress_point_instead_of_firing_a_doomed_request(
    desktop_role: None,
) -> None:
    """没配 key 就**当场拒绝**，不是"先发一个必然被厂商打回的请求"。

    后者的症状是"点了生成，转圈，然后一句看不懂的 401"，而真相是这台机器上还没粘 key。
    """
    with pytest.raises(MissingModelKey) as exc:
        factory.get_llm_provider("test-flash")

    assert "deepseek" in str(exc.value)
    assert ENV_VENDOR_KEY not in str(exc.value)


def test_changing_the_key_takes_effect_without_restarting_the_process(
    desktop_role: None,
) -> None:
    """作者换一把 key 之后不该需要重启应用：`get_llm_provider` 的缓存键必须覆盖这把 key。

    只按模型名缓存 = 第一个 key 一路用到底，症状是"改了配置没反应"——
    与上一格"刷新后的 token 仍被旧实例使用"是同一个错法，只是产地从请求换成了配置文件。
    """
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)
    first = factory.get_llm_provider("test-flash")
    assert factory.get_llm_provider("test-flash") is first, "同一把 key 内仍该复用实例"

    model_config.set_api_key("deepseek", "sk-second-key-9988776655")
    second = factory.get_llm_provider("test-flash")

    assert second is not first, "换了 key 还复用旧实例：旧 key 会继续被打出去"
    assert second.api_key == "sk-second-key-9988776655"


# ═══════════════════════════════════════════════════════════
# B · 形状封条：desktop 分支不碰厂商 key，判据不复述
# ═══════════════════════════════════════════════════════════


def _function(name: str) -> ast.FunctionDef:
    tree = ast.parse(inspect.getsource(llm_config_module))
    return next(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    )


def _credential_reads(node: ast.AST) -> set[str]:
    """这截语法树里**动了手**的凭据引用：全局凭据名、`api_key` 的下标/属性读取。

    按 AST 认动作，不按文本认"有没有出现"——讲道理的那句 docstring 里必然要点名
    `DEEPSEEK_API_KEY`（本仓已经两次把这种句子当成作案现场）。
    """
    globals_ = {"DEEPSEEK_API_KEY", "OPENAI_API_KEY", "GATEWAY_URL"}
    found: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and child.id in globals_:
            found.add(child.id)
        elif isinstance(child, ast.Attribute) and child.attr in globals_ | {"api_key"}:
            found.add(child.attr)
        elif isinstance(child, ast.Subscript) and isinstance(child.slice, ast.Constant):
            if child.slice.value == "api_key":
                found.add("api_key 下标")
    return found


def test_the_desktop_branch_never_reads_a_global_credential() -> None:
    """desktop 这一支里一个字都不许提"环境变量里的那把 key"。

    回落一次就有两个产地，而开发机上恰好有那个值 ⇒ 这台机器永远测不出用户走的那条路。
    """
    body = _function("resolve_wire_config")
    gateway_branch = next(
        node
        for node in ast.walk(body)
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and any(
            isinstance(comparator, ast.Constant) and comparator.value == "gateway"
            for comparator in node.test.comparators
        )
    )

    outside = _credential_reads(body) - _credential_reads(gateway_branch)
    assert outside == set(), f"桌面这一支又去碰厂商/网关的全局凭据了：{sorted(outside)}"


def test_the_desktop_branch_asks_the_single_key_source() -> None:
    """desktop 的 key 只能问 `model_config.resolve_key`——判据不许在这里复述一遍。

    "自己看一眼 keys 里有没有"今天给同一个答案，但它每多一条条件（配额、下架、订阅档）
    就会和真调用分叉，而症状是"列表说能用、调用说不能用"。
    """
    called = {
        getattr(node.func, "attr", None) or getattr(node.func, "id", None)
        for node in ast.walk(_function("resolve_wire_config"))
        if isinstance(node, ast.Call)
    }
    assert "resolve_key" in called, f"桌面这一支没走唯一判据，它调了：{sorted(x for x in called if x)}"


def test_the_desktop_list_goes_through_the_resolver() -> None:
    """清单与真调用共用同一个解析器（`desktop_aliases` 里必须看得见那次调用）。

    与网关侧 `served_aliases` 那条封是一对：两边各自只有一个判据处，
    谁复述一遍"有没有 key"，谁就会在下一个条件下漂。
    """
    called = {
        getattr(node.func, "attr", None) or getattr(node.func, "id", None)
        for node in ast.walk(_function("desktop_aliases"))
        if isinstance(node, ast.Call)
    }
    assert "resolve_wire_config" in called, f"清单的判据被复述了，它调了：{sorted(x for x in called if x)}"


# ═══════════════════════════════════════════════════════════
# C · 本机清单端点
# ═══════════════════════════════════════════════════════════


def _client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr("app.main.ROLE", "desktop")
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    return TestClient(app)


@pytest.fixture()
def catalog_client(
    monkeypatch: pytest.MonkeyPatch, desktop_role: None
) -> TestClient:
    """桌面角色 + 那张替身模型表：清单测试不能因为内置表哪天加了一个别名就跟着改。"""
    return _client(monkeypatch)


def test_the_list_offers_only_aliases_whose_provider_has_a_key(
    catalog_client: TestClient,
) -> None:
    """一把 key 只点亮它那个 provider 底下的别名：另一个 provider 有名字没 key 就不该出现。

    列出来 = 界面把它当可用项 = 第一次调用必失败。
    """
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)

    body = catalog_client.get("/api/models").json()

    assert body["availability"] == "ready"
    assert body["reason"] == "ok"
    assert [m["alias"] for m in body["models"]] == ["test-flash"]
    assert body["default"] == "test-flash"
    assert body["providers_configured"] == ["deepseek"]


def test_the_local_catalog_asks_the_same_resolver_too() -> None:
    """端点这一层也必须走 `desktop_aliases`，不许自己 `if provider in keys` 一遍。

    清单与调用同源这件事，在网关那侧靠一条形状封条守（`served_aliases` 那条），
    桌面这侧同一条判据不能没人守——复述的代价永远是"下拉里能选、点发送必失败"。
    """
    tree = ast.parse(inspect.getsource(model_catalog))
    function = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "build_catalog"
    )
    called = {
        getattr(node.func, "attr", None)
        for node in ast.walk(function)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }

    assert "desktop_aliases" in called, f"清单的判据被复述了，它调了：{sorted(x for x in called if x)}"


def test_no_key_answers_an_empty_list_and_names_the_missing_thing(
    catalog_client: TestClient,
) -> None:
    """没配 key：空清单 + `no_model_key`。这是**问到了**的答复，不是"问不出去"。

    界面上那一句话说的是"还没有配置模型 key……本地稿子照常能写能看"，
    作者要做的事只有一件：粘一次 key。写成"拿不到清单"就会有人去查网络。
    """
    body = catalog_client.get("/api/models").json()

    assert body["availability"] == "unconfigured"
    assert body["reason"] == "no_model_key"
    assert body["models"] == []
    assert body["default"] is None, "没配 key 时默认项也不许留着——界面照它发第一次调用"


def test_a_corrupt_config_says_unreadable_not_not_configured(catalog_client: TestClient) -> None:
    """配过但读不出来 ⇒ `config_unreadable`。

    这一档与 `no_model_key` 必须分开：同一个作者在这一格看到的若是"还没配 key"，
    他会再粘一次、还是不对，然后去查一个没有问题的地方。
    """
    model_config.config_path().write_text("{截断的", encoding="utf-8")

    body = catalog_client.get("/api/models").json()

    assert body["availability"] == "unconfigured"
    assert body["reason"] == "config_unreadable"
    assert body["models"] == []


def test_the_default_is_only_given_when_it_is_itself_servable(
    catalog_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """默认模型属于**没配 key 的那个 provider** 时答 `None`，不许从清单里挑一个顶替。

    顶替会造出第二个"默认模型"产地，而界面会把顶替那项当默认可用项（3a 那条一字未改）。
    """
    monkeypatch.setattr(LLMConfig, "DEFAULT_MODEL", "gpt-like")
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)

    body = catalog_client.get("/api/models").json()

    assert [m["alias"] for m in body["models"]] == ["test-flash"]
    assert body["default"] is None


def test_a_key_for_an_unknown_provider_is_reported_as_no_key(catalog_client: TestClient) -> None:
    """粘了一把不属于任何内置 provider 的 key（手改文件、或以后的高级区）⇒ 清单仍是空的。

    `providers_configured` 只报"内置表里真有的那些"，界面上就不会出现"配过了却一个模型都没有"
    这种没人能解释的中间态。
    """
    model_config.set_api_key("qwen", "sk-not-in-the-builtin-table-1")

    body = catalog_client.get("/api/models").json()

    assert body["reason"] == "no_model_key"
    assert body["providers_configured"] == []


def test_the_local_catalog_is_mounted_for_desktop_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """方向不能反：网关角色不挂"问本机配置"的这一条（它自己是答的一方）。

    桌面端反过来也不挂转发口——那条封在 `test_gateway_inference.py` 里。
    """
    monkeypatch.setattr("app.main.ROLE", "gateway")
    monkeypatch.setattr("app.main.ENV", "production")
    gateway_paths = {route.path for route in create_app().routes}
    assert "/api/models" not in gateway_paths

    client = _client(monkeypatch)
    assert client.get("/api/models").status_code == 200


# ═══════════════════════════════════════════════════════════
# D · 后台链：缺 key 要看得见，但只认领"缺 key"这一类
# ═══════════════════════════════════════════════════════════


@pytest.fixture()
def consuming_extractor(monkeypatch: pytest.MonkeyPatch, desktop_role: None) -> list:
    """把 L1 提取换成"真的走一次出网点"的记录器。

    桩只替代 prompt 与解析那半圈，**拒绝来自被测代码**（`get_llm_provider` →
    `resolve_wire_config`）。`**kwargs` 是刻意的：`extract_chapter_l1` 的签名漂移归 L0-7 修，
    这里照着当下某一侧的写法声明参数，就等于把错的那一半钉成对的。
    """
    from app.services.summary import unified_index_extractor as uie

    calls: list[str] = []

    async def fake_extract(self, **kwargs):
        provider = factory.get_llm_provider()
        calls.append(provider.model)
        return {"metadata": {"text_hash": "fake", "model": provider.model}}

    monkeypatch.setattr(uie.UnifiedIndexExtractor, "extract_chapter_l1", fake_extract)
    return calls


def _queue(tmp_path: Path, chapter_no: int, content: str) -> str:
    key = story_state._pending_key(tmp_path, chapter_no)
    story_state._pending[key] = content
    return key


def _notices(tmp_path: Path) -> list[dict]:
    from app.langgraph_agent import notices

    path = notices._notices_path(tmp_path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_a_missing_key_leaves_a_notice_the_author_can_see(
    tmp_path: Path, consuming_extractor: list
) -> None:
    """没配 key 的那一轮索引刷新：**响亮失败 + 一条 notice**，而不是"后台正在补齐"那句假话。

    以前这一档靠 `MissingEgressCredential` 认领；BYOK 之后换 `MissingModelKey`，
    "缺一件作者能自己补的东西"就必须让他看见缺的是哪一件。
    """
    key = _queue(tmp_path, 2, "同一份正文")

    asyncio.run(story_state._consume_pending(key))

    assert consuming_extractor == []
    assert key not in story_state._recorded_hash, "没刷上就不许记成已处理"
    blocked = [n for n in _notices(tmp_path) if n.get("op") == "index_blocked"]
    assert len(blocked) == 1, f"缺 key 必须留一条看得见的话，实得 {blocked}"
    from app.services.chapter.chapter_identity import format_id

    summary = blocked[0]["summary"]
    assert "模型 key" in summary, f"没说要配的是什么：{summary}"
    assert format_id(2) in summary, f"没带上是哪一章（用的应是编号而非显示序号）：{summary}"
    assert "第 2 章" not in summary, "编号不是显示序号——删过章的书里那句会是错的"


def test_configuring_the_key_lets_the_same_text_catch_up(
    tmp_path: Path, consuming_extractor: list
) -> None:
    """补上 key 之后**重存同一份正文**就该跟上：这一条是上一句"配好就会跟上"的兑现。

    它同时杀两个形状：失败被记成"已处理"（于是永远跳过）、以及成功那一轮没记账。
    """
    content = "同一份正文"

    asyncio.run(story_state._consume_pending(_queue(tmp_path, 3, content)))
    assert consuming_extractor == []

    model_config.set_api_key("deepseek", DEEPSEEK_KEY)
    key = _queue(tmp_path, 3, content)
    asyncio.run(story_state._consume_pending(key))

    assert consuming_extractor == ["vendor-model-id"], "补上 key 之后确实刷上了"
    assert key in story_state._recorded_hash


def test_an_ordinary_failure_is_not_reported_as_a_missing_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, desktop_role: None
) -> None:
    """别的异常**不许**写成"缺模型 key"那条 notice——但**必须**留一条自己的 notice。

    认领得精确，那句"配好 key 就会跟上"才是真话；否则一次解析器 bug 会把作者支去重粘 key，
    而真正坏的是别的地方——这正是"缺哪个点哪个"反过来也成立的那一半。
    ⚠️ **v4.9 改了这里的断言**：原先断的是 `_notices(...) == []`，即"普通失败什么都不说"。
    那正是 L0-7 静默一整个版本的机制（调用方形参名与签名不一致，**每次必然抛**，
    而日志里"必然抛"与"偶尔抛"长得一模一样）。⇒ 现在要求它说，且说对的那一句（`index_failed`）。
    """
    from app.services.summary import unified_index_extractor as uie

    async def broken_extract(self, **kwargs):
        raise RuntimeError("上游返回了一具没见过的身体")

    monkeypatch.setattr(uie.UnifiedIndexExtractor, "extract_chapter_l1", broken_extract)
    key = _queue(tmp_path, 5, "另一份正文")

    asyncio.run(story_state._consume_pending(key))

    notices = _notices(tmp_path)
    assert [n.get("op") for n in notices] == ["index_failed"], (
        f"普通失败要走 index_failed 这一条（不许冒充 index_blocked，也不许静默），实得 {notices}"
    )
    assert "RuntimeError" in notices[0]["summary"], (
        f"通知里要带异常类型名——它是这条边唯一还能区分『代码写错』与『环境问题』的信息："
        f"{notices[0]['summary']}"
    )
    assert key not in story_state._recorded_hash


def test_a_job_carries_no_credential_field_at_all(tmp_path: Path) -> None:
    """jobs 的状态 JSON 落在**作品目录**里，而 `to_dict()` 同时是 API 响应体。

    BYOK 之后这里连"凭据"这个字段都不该有：模型 key 住在 `USER_DATA_DIR`，
    与作品刻意不同命——备份、同步、"发给朋友看看"都不会把它带出去。
    """
    from app.services.background_tasks import BackgroundTaskManager

    manager = BackgroundTaskManager()

    async def handler(task):
        return "ok"

    async def scenario():
        task_id = await manager.create_task("chapter_audit", 1, handler, project_path=tmp_path)
        await asyncio.sleep(0.05)
        return manager.tasks[task_id]

    task = asyncio.run(scenario())

    assert not hasattr(task, "credential"), "任务对象又带上凭据了"
    dumped = json.dumps(task.to_dict(), ensure_ascii=False)
    assert DEEPSEEK_KEY not in dumped
    for banned in ("credential", "api_key"):
        assert banned not in dumped

    written = list(tmp_path.rglob("*.json"))
    assert written, "jobs 应当落盘——这条验的不是它不落盘，是落的那份里没有凭据"
    for path in written:
        assert DEEPSEEK_KEY not in path.read_text(encoding="utf-8")


# ═══════════════════════════════════════════════════════════
# E · 退役符号不许回来（桌面侧那条网关腿）
# ═══════════════════════════════════════════════════════════


@pytest.mark.parametrize(
    "banned",
    [
        "desktop_provider_base_url",
        "desktop_inventory_url",
        "INVENTORY_PATH",
        "bind_credential",
        "current_credential",
        "reset_credential",
        "credential_segment",
        "MissingEgressCredential",
    ],
)
def test_the_desktop_egress_leg_stays_deleted(banned: str) -> None:
    """入站凭据通路与桌面拼法整对删除，"加回来"就红。

    留着一条腿，"桌面只认本机配置"这条前提就只在前台成立；而第二条腿一旦存在，
    开发机随时会在它上面跑绿、却永远测不到用户走的那条路。
    """
    assert not hasattr(gateway_module, banned), f"退役的桌面网关腿又回来了：{banned}"


def test_the_gateway_keeps_only_what_the_gateway_role_needs() -> None:
    """删完剩下的那几样仍是有读者的：路径拼法与 `Bearer` 的剥法（`deps.py` 在读它）。"""
    assert gateway_module.INFERENCE_PREFIX == "/inference"
    assert gateway_module.bearer_from_authorization("Bearer tok") == "tok"


@pytest.mark.parametrize("banned", ["GATEWAY_URL", "GATEWAY_INVENTORY_STALE_HOURS"])
def test_the_settings_module_no_longer_defines_the_gateway_knobs(banned: str) -> None:
    """两个配置项从 `settings` 删除：留着定义就是留着"配了没人读"的那个旋钮。

    `AINOVEL_ROLE` 与 `bearer_from_authorization` **留下**——网关角色本身是以后订阅档的实现。
    """
    assert not hasattr(settings_module, banned), f"已退役的配置项又回来了：{banned}"


def test_the_proxy_inventory_module_is_gone() -> None:
    """两件"只为桌面问网关而存在"的东西整块删除，而且**不许靠名字长回来**：

    · `services/model_inventory.py`：代问 + 缓存 + 分级 + 节流。BYOK 下没有"对面"可问，
      那份事实就在本机这个文件里，"清单旧了"这个概念随之消失。
    · `middlewares/auth_middleware.py`：它这辈子只做一件事——把 `Authorization` 绑进那个
      contextvar。绑定既然没了读者，中间件本身就是空转的一层（`bearer_from_authorization`
      留在 `gateway.py`，`deps.py` 的鉴权还在用）。

    留一句"没了"的注释不算封条：下一个想用这两个名字的人必须先去翻为什么没了。
    """
    import importlib

    for name in ("app.services.model_inventory", "app.middlewares.auth_middleware"):
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(name)


def test_the_env_example_offers_no_retired_gateway_knobs() -> None:
    """`.env.example` 与代码同源：示例里不许再教人配一个没有读者的旋钮。

    （本仓记过一条同形的"读了没人配"：错误信息让你配 `AINOVEL_GATEWAY_URL`，
    而示例文件里当时根本没有这个键。现在两个方向都要对上。）
    """
    text = (Path(__file__).resolve().parents[1] / ".env.example").read_text(encoding="utf-8")

    for banned in ("AINOVEL_GATEWAY_URL", "AINOVEL_GATEWAY_INVENTORY_STALE_HOURS"):
        assert banned not in text, f"示例文件还在教人配它：{banned}"
    assert "AINOVEL_ROLE" in text, "网关角色还在，这个旋钮不能跟着一起删"

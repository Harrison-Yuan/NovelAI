"""后台执行段的凭据（L0-2 3c-2）：入队时捕获、执行时重绑、没有就响亮失败。

三条起跑链都在这里的射程内：jobs 队列（`services/background_tasks.py`）、
逐章 L1 刷新（`novel_services/data/story_state.py`）、树对账（`services/summary/understanding.py`）。
它们的共同形状是同一条：**排任务那一刻**取凭据快照存进内存，**起跑那一刻**在新执行段里重绑它。

两条红线在这里钉死，因为它们在别处没有任何东西会提醒：
· **快照不落盘**：jobs 的 JSON 写在**作品目录**里，会跟着备份、同步、"发给朋友看看"走出去；
  `build_progress` 会被端点原样发给前端。凭据一旦跟着它们出去，就等于把登录态印在作品上。
· **没有快照就发不出去**：不兜底。留一个进程级兜底串，等于把刚删掉的 `AINOVEL_GATEWAY_TOKEN`
  从后门装回来（3c-1 的判据，这条链是它最容易失守的地方——后台任务"跑通"的诱惑最大）。

一条诚实的边界：`asyncio.create_task` 会把上下文拷贝给新任务，所以"从提交段排队"那条链
**即使不显式捕获也常常能用上**。因此这里的用例刻意在"起跑段与排它段无关"的场景上验
（`credential_segment("")` 里起跑、直接调 `_run_task`），把巧合和设计的差别逼出来。
"""

import asyncio
import json
from pathlib import Path

import pytest

from app.core import llm_config as llm_config_module
from app.core.gateway import (
    MissingEgressCredential,
    bind_credential,
    credential_segment,
    current_credential,
    reset_credential,
)
from app.core.llm_config import LLMConfig
from app.llm import factory
from app.novel_services.data import story_state
from app.services.background_tasks import BackgroundTask, BackgroundTaskManager
from app.services.summary import understanding

USER_TOKEN = "user-access-token-abcdef"
VENDOR_KEY = "vendor-secret-key"
GATEWAY_URL = "https://gw.example.com"

_MAPPING = {
    "test-flash": {
        "provider": "deepseek",
        "model": "vendor-model-id",
        "api_key": VENDOR_KEY,
        "base_url": "https://api.vendor.test/v1",
        "context_length": 100_000,
        "max_output_tokens": 8_000,
        "pricing": {"cache_hit_input": 0.02, "input": 1.0, "output": 2.0},
    },
}


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def clean_segment():
    """每个测试从"没有凭据"的执行段开始，并把绑定成对归还（同 3c-1 的理由：
    contextvar 不随测试结束自动干净，残留会让结果随运行顺序飘）。"""
    token = bind_credential("")
    try:
        yield
    finally:
        reset_credential(token)


@pytest.fixture(autouse=True)
def clean_background_state():
    """三条链都拿模块级 dict 当队列，不清零就是跨测试串状态"""
    def _reset():
        story_state._pending.clear()
        story_state._pending_task.clear()
        story_state._recorded_hash.clear()
        understanding.build_progress.clear()
        understanding._credentials.clear()
        understanding._running.clear()
        understanding._dirty.clear()
        understanding._debounce_handles.clear()
    _reset()
    yield
    _reset()


@pytest.fixture()
def desktop_role(monkeypatch: pytest.MonkeyPatch):
    """桌面角色 + 与本机 .env 无关的模型表 + 配好网关地址（凭据留给各测试自己给）。"""
    monkeypatch.setattr(LLMConfig, "MODEL_MAPPING", _MAPPING)
    monkeypatch.setattr(LLMConfig, "DEFAULT_MODEL", "test-flash")
    monkeypatch.setattr(llm_config_module, "ROLE", "desktop")
    monkeypatch.setattr(llm_config_module, "GATEWAY_URL", GATEWAY_URL)
    factory.reset_llm_providers()


@pytest.fixture()
def gateway_role(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(LLMConfig, "MODEL_MAPPING", _MAPPING)
    monkeypatch.setattr(LLMConfig, "DEFAULT_MODEL", "test-flash")
    monkeypatch.setattr(llm_config_module, "ROLE", "gateway")
    factory.reset_llm_providers()


# ═══════════════════════════════════════════════════════════
# A · jobs 队列（services/background_tasks.py）
# ═══════════════════════════════════════════════════════════


def _recording_handler(seen: list):
    async def handler(task):
        seen.append(current_credential())
        return {"ok": True}

    return handler


def test_a_job_carries_the_credential_captured_at_submit(tmp_path) -> None:
    """提交段结束后排队的 job，仍然带着提交那一刻的凭据。"""
    manager = BackgroundTaskManager()
    seen: list[str] = []

    async def scenario():
        token = bind_credential(USER_TOKEN)
        try:
            task_id = await manager.create_task(
                "chapter_audit", 1, _recording_handler(seen), project_path=tmp_path
            )
        finally:
            reset_credential(token)
        assert current_credential() == ""  # 归还干净了，下面这一轮拿到的不是"残留"
        await asyncio.sleep(0.05)
        return manager.tasks[task_id]

    task = run(scenario())
    assert seen == [USER_TOKEN]
    assert task.credential == USER_TOKEN
    assert task.status.value == "completed"


def test_the_runner_rebinds_the_snapshot_not_its_surroundings() -> None:
    """把"上下文拷贝的巧合"逼掉：在一个没有凭据的段里直接跑 `_run_task`。

    这一条是"入队捕获 / 执行重绑"真正的封条。若实现只在 `create_task` 那一刻靠拷贝继承，
    这里 handler 读到的就是空串——而队列换执行器（工作线程、重启后的补跑）时正是这个形状。
    """
    manager = BackgroundTaskManager()
    seen: list[str] = []
    task = BackgroundTask("job-1", "chapter_audit", 1)
    task.credential = USER_TOKEN

    async def scenario():
        assert current_credential() == ""
        await manager._run_task(task, _recording_handler(seen))

    run(scenario())
    assert seen == [USER_TOKEN]


def test_a_job_without_a_snapshot_fails_loudly_at_the_egress_point(desktop_role) -> None:
    """没有快照 ⇒ 到出网点必抛，且任务落成 failed + 说清该怎么办（不兜底、不静默）。"""
    manager = BackgroundTaskManager()

    async def handler(task):
        return factory.get_llm_provider()

    async def scenario():
        task = BackgroundTask("job-2", "index_build", 1)
        task.credential = ""
        await manager._run_task(task, handler)
        return task

    failed = run(scenario())
    assert failed.status.value == "failed"
    assert "凭据" in failed.error and "登录" in failed.error


def test_a_job_with_a_snapshot_egresses_only_through_the_gateway(desktop_role) -> None:
    """带快照的 job 拿到的是"网关地址 + 这份凭据"，厂商 key 一个字节都不许在实例上。"""
    manager = BackgroundTaskManager()
    captured: list = []

    async def handler(task):
        captured.append(factory.get_llm_provider())
        return "ok"

    async def scenario():
        task = BackgroundTask("job-3", "index_build", 1)
        task.credential = USER_TOKEN
        await manager._run_task(task, handler)
        return task

    done = run(scenario())
    assert done.status.value == "completed"
    provider = captured[0]
    assert provider.api_key == USER_TOKEN
    assert GATEWAY_URL in provider.base_url
    assert VENDOR_KEY not in (provider.api_key or "")


def test_a_gateway_side_job_needs_no_user_credential(gateway_role) -> None:
    """凭据是**桌面那条腿**的条件，不是全局闸门：网关侧无凭据照样解析出上游配置。"""
    manager = BackgroundTaskManager()

    async def handler(task):
        return factory.get_llm_provider()

    async def scenario():
        task = BackgroundTask("job-4", "index_build", 1)
        await manager._run_task(task, handler)
        return task

    done = run(scenario())
    assert done.status.value == "completed", done.error


def test_the_snapshot_never_reaches_the_job_json_on_disk(tmp_path) -> None:
    """jobs 的 JSON 落在作品目录里：快照不许跟着它出去（也不许出现在 API 响应里）。"""
    manager = BackgroundTaskManager()
    seen: list[str] = []

    async def scenario():
        token = bind_credential(USER_TOKEN)
        try:
            await manager.create_task(
                "chapter_audit", 1, _recording_handler(seen), project_path=tmp_path
            )
        finally:
            reset_credential(token)
        await asyncio.sleep(0.05)
        return [t.to_dict() for t in manager.tasks.values()]

    payloads = run(scenario())
    assert seen == [USER_TOKEN], "先确认这条确实带着凭据跑过，否则「没泄漏」是假的"
    assert "credential" not in payloads[0]
    assert USER_TOKEN not in json.dumps(payloads, ensure_ascii=False)

    written = list(tmp_path.rglob("*.json"))
    assert written, "jobs 应当落盘——这条验的不是它不落盘，是落的那份里没有凭据"
    for f in written:
        assert USER_TOKEN not in f.read_text(encoding="utf-8")


def test_a_restored_job_carries_nothing() -> None:
    """从盘上恢复的任务没有凭据，也不许从那份 JSON 里读出一个（哪怕有人塞了一个）。"""
    restored = BackgroundTask.from_dict(
        {
            "task_id": "job-5",
            "task_name": "index_build",
            "user_id": 1,
            "status": "pending",
            "credential": USER_TOKEN,
        }
    )
    assert restored.credential == ""


def test_the_egress_refusal_is_still_a_value_error() -> None:
    """拒绝类型换了名字，但原有的 `except ValueError`（工厂、清单、任务状态机）一律照旧。"""
    assert issubclass(MissingEgressCredential, ValueError)


# ═══════════════════════════════════════════════════════════
# B · 逐章 L1 刷新（novel_services/data/story_state.py）
# ═══════════════════════════════════════════════════════════


@pytest.fixture()
def llm_consuming_extractor(monkeypatch, desktop_role) -> list:
    """把 L1 提取换成"真的走一次出网点"的记录器，返回它看到的凭据序列。

    桩只替代 prompt 与解析那半圈；**拒绝来自被测代码**（`get_llm_provider` →
    `resolve_wire_config`）。`**kwargs` 是刻意的：`extract_chapter_l1` 的签名漂移归 L0-7 修，
    这里若照着当下某一侧的写法声明参数，就等于把错的那一半钉成对的。
    """
    from app.services.summary import unified_index_extractor as uie

    calls: list[str] = []

    async def fake_extract(self, **kwargs):
        calls.append(current_credential())
        provider = factory.get_llm_provider()
        return {"metadata": {"text_hash": "fake", "model": provider.model}}

    monkeypatch.setattr(uie.UnifiedIndexExtractor, "extract_chapter_l1", fake_extract)
    return calls


def _queue(tmp_path: Path, chapter_no: int, content: str, credential: str) -> str:
    key = story_state._pending_key(tmp_path, chapter_no)
    story_state._pending[key] = (content, credential)
    return key


def test_the_queued_refresh_carries_its_own_credential(tmp_path, llm_consuming_extractor) -> None:
    """正文与凭据同批入队：消费循环在没有凭据的段里起跑，也照样带着这一条自己的快照。

    真实形状是"上一轮循环还活着、这一轮的正文是新排的"——按队列取凭据才对得上身份。
    """
    key = _queue(tmp_path, 1, "第一章正文", USER_TOKEN)

    async def scenario():
        with credential_segment(""):
            await story_state._consume_pending(key)

    run(scenario())
    assert llm_consuming_extractor == [USER_TOKEN]
    assert key in story_state._recorded_hash, "刷上了就该记为已处理"


def test_a_credentialless_refresh_fails_loudly_and_retries_after_login(
    tmp_path, llm_consuming_extractor
) -> None:
    """没凭据那一轮：出网点拒绝 → notice 里看得见 → 不把正文记成"已处理"，登录后重存能跟上。

    这条同时封住三件各自都会"看起来没事"的事：`except Exception` 把失败收成一行 warning、
    界面上那句"后台正在补齐"成了假承诺、以及 hash 记账让重试永远跳过这一章。
    """
    from app.langgraph_agent import notices

    content = "同一份正文"
    key = _queue(tmp_path, 2, content, "")

    run(story_state._consume_pending(key))
    assert llm_consuming_extractor == [""]
    assert key not in story_state._recorded_hash

    notice_file = notices._notices_path(tmp_path)
    assert notice_file.exists(), "响亮失败要落到作者看得见的那条通道"
    lines = [json.loads(x) for x in notice_file.read_text(encoding="utf-8").splitlines() if x.strip()]
    blocked = [x for x in lines if x.get("op") == "index_blocked"]
    assert len(blocked) == 1
    assert "凭据" in blocked[0]["summary"] and "登录" in blocked[0]["summary"]

    # 作者重新登录后再存一次同样的正文：不能因为"内容没变"被跳过
    key2 = _queue(tmp_path, 2, content, USER_TOKEN)
    run(story_state._consume_pending(key2))
    assert llm_consuming_extractor == ["", USER_TOKEN]
    assert key2 in story_state._recorded_hash


# ═══════════════════════════════════════════════════════════
# C · 树对账（services/summary/understanding.py）
# ═══════════════════════════════════════════════════════════


def _recording_build(seen: list):
    async def fake_run(project_path, *, work_id, arc_size=10, max_concurrency=50):
        seen.append(current_credential())
        understanding.build_progress[work_id] = {
            "status": "completed", "progress": None, "error": None,
        }

    return fake_run


def test_a_debounced_build_rebinds_the_snapshot_at_start(tmp_path, monkeypatch) -> None:
    """起跑这一刻与排它那一刻无关：防抖定时器、脏标补跑都在这里重绑。"""
    seen: list[str] = []
    monkeypatch.setattr(understanding, "run_build", _recording_build(seen))
    understanding._credentials["w-1"] = USER_TOKEN

    async def scenario():
        with credential_segment(""):
            understanding._spawn("w-1", tmp_path, 10, 5)
            await asyncio.sleep(0.05)

    run(scenario())
    assert seen == [USER_TOKEN]


def test_ensure_understanding_captures_at_schedule_time(tmp_path, monkeypatch) -> None:
    """排这一轮的那一刻就定下身份：防抖窗口内后一次调用覆盖前一次。"""
    seen: list[str] = []
    monkeypatch.setattr(understanding, "run_build", _recording_build(seen))
    work_id = understanding._resolve_work_id(tmp_path)

    async def scenario():
        token = bind_credential(USER_TOKEN)
        try:
            understanding.ensure_understanding(tmp_path, reason="test", delay_s=0.01)
        finally:
            reset_credential(token)
        assert understanding._credentials[work_id] == USER_TOKEN
        await asyncio.sleep(0.2)

    run(scenario())
    assert seen == [USER_TOKEN]


def test_the_snapshot_stays_out_of_the_progress_dict(tmp_path, monkeypatch) -> None:
    """`build_progress` 会被端点原样发给前端：快照只许待在 `_credentials` 里。

    取样必须发生在**构建进行中**，不能等它跑完。这份进度字典会被终态整份覆盖，
    只看最后一份时，"building" 那一份里藏着凭据也能测成绿灯——G39 就是这么活下来的，
    而它恰好是这条链上唯一一处"会被发给别人"的状态。
    """
    from app.services.summary import l1_coverage

    work_id = understanding._resolve_work_id(tmp_path)
    samples: list[str] = []

    def spy(path):
        samples.append(
            json.dumps(understanding.build_progress.get(work_id, {}), ensure_ascii=False)
        )
        return []  # 空章节清单让这一轮正常失败，全程不碰 LLM

    monkeypatch.setattr(l1_coverage, "list_chapter_files", spy)

    async def scenario():
        with credential_segment(USER_TOKEN):
            await understanding.run_build(tmp_path, work_id=work_id)

    run(scenario())
    assert samples, "没取到样本就是没测到"
    assert understanding.build_progress[work_id]["status"] == "failed"
    for snapshot in samples + [json.dumps(understanding.build_progress, ensure_ascii=False)]:
        assert USER_TOKEN not in snapshot


# ═══════════════════════════════════════════════════════════
# D · 形状封条
# ═══════════════════════════════════════════════════════════

_START_POINTS = (
    "app/services/background_tasks.py",
    "app/novel_services/data/story_state.py",
    "app/services/summary/understanding.py",
)


def test_every_background_start_point_carries_the_credential_explicitly() -> None:
    """三个起跑点都得"入队捕获 + 执行重绑"两个动作都在，缺一处就有一条链靠巧合。

    行为测试在这三处杀不掉"删掉捕获"的变异（上下文拷贝会把缺口悄悄补上），所以用形状钉——
    与 3c-1 那条 `served_aliases` 的封条同一类：会漂的等价性，只能按形状要求。
    """
    root = Path(__file__).resolve().parents[1]
    for rel in _START_POINTS:
        src = (root / rel).read_text(encoding="utf-8")
        assert "current_credential()" in src, f"{rel} 没有入队时捕获"
        assert "credential_segment(" in src, f"{rel} 没有执行时重绑"

"""理解调度器（§6.5 T3）：单入口 ensure_understanding 的形状与各端口的接线

T3 翻案的是 F1（"导入只写文件，没有任何 L1/Ln 调度"）。这里钉两半：
· 调度器本身——防抖合并、单飞脏标补跑、人工入口拒绝叠跑、无事件循环不炸；
· 接线——open / import / 逐章保存 / 删章 四个入口各排到了一轮。

`run_build` 一律以桩替代：这里验的是**何时跑几轮**，不是构建本身
（构建的正确性由 test_ln_projection_baseline.py / test_ln_coverage.py 钉）。
"""

import asyncio
import io
import json
from pathlib import Path

import pytest
from fastapi import UploadFile

from app.services.summary import understanding


@pytest.fixture(autouse=True)
def _clean_state():
    """模块级状态（进度/防抖/单飞）在测试之间必须归零，否则串案"""
    def _reset():
        understanding.build_progress.clear()
        understanding._cancel_events.clear()
        understanding._debounce_handles.clear()
        understanding._credentials.clear()
        understanding._running.clear()
        understanding._dirty.clear()
    _reset()
    yield
    _reset()


@pytest.fixture
def recorder(monkeypatch):
    """把 run_build 换成记录器：calls 记 work_id，可选 on_first 在第一轮里做动作"""
    calls: list[str] = []
    state = {"on_first": None}

    async def fake_run(project_path, *, work_id, arc_size=10, max_concurrency=50):
        calls.append(work_id)
        understanding.build_progress[work_id] = {
            "status": "completed", "progress": None, "error": None,
        }
        if len(calls) == 1 and state["on_first"]:
            state["on_first"](project_path)

    monkeypatch.setattr(understanding, "run_build", fake_run)
    return {"calls": calls, "state": state}


def run(coro):
    return asyncio.run(coro)


# ==================== 调度器的形状 ====================


def test_debounce_merges_repeated_calls_into_one_run(tmp_path, recorder):
    """作者连续写三下 ⇒ 树只对账一轮。20s 窗口在测试里缩到 30ms，形状不变。"""
    async def scenario():
        understanding.ensure_understanding(tmp_path, delay_s=0.03)
        understanding.ensure_understanding(tmp_path, delay_s=0.03)
        understanding.ensure_understanding(tmp_path, delay_s=0.03)
        assert recorder["calls"] == [], "防抖窗口内不起跑"
        await asyncio.sleep(0.2)
        return list(recorder["calls"])

    calls = run(scenario())
    assert calls == [str(tmp_path)], "三次调用合并成一轮（work_id 读不出时以路径为键）"


def test_write_during_a_run_gets_a_follow_up_run(tmp_path, recorder):
    """构建期间又有写入 ⇒ 标脏、跑完自动补一轮。"正在构建"不许吞掉这次调用。"""
    def write_midflight(project_path):
        understanding.ensure_understanding(project_path, delay_s=0)

    recorder["state"]["on_first"] = write_midflight

    async def scenario():
        understanding.ensure_understanding(tmp_path, delay_s=0)
        for _ in range(50):
            await asyncio.sleep(0.01)
            if len(recorder["calls"]) >= 2:
                break
        return list(recorder["calls"])

    calls = run(scenario())
    assert len(calls) == 2, "脏标必须兑现成第二轮，否则运行期间的写入就丢了"


def test_start_build_rejects_when_a_run_is_in_flight(tmp_path, recorder):
    """人工入口（侧栏按钮）与自动调度语义相反：已在构建要**明确拒绝**，人要有确定的答案。"""
    understanding.build_progress[str(tmp_path)] = {"status": "building", "progress": None}
    with pytest.raises(understanding.AlreadyBuilding):
        understanding.start_build(tmp_path)
    assert recorder["calls"] == []


def test_cancel_reports_noop_when_nothing_runs(tmp_path):
    assert understanding.cancel_build(tmp_path)["result"] == "noop"


def test_ensure_understanding_without_loop_is_a_silent_noop(tmp_path):
    """脚本/回放环境没有事件循环：不炸、不排程。桌面服务永远有循环，不受影响。"""
    understanding.ensure_understanding(tmp_path, delay_s=0)  # 不在 asyncio.run 里调
    assert understanding._debounce_handles == {}
    assert understanding.build_progress == {}


# ==================== 四个入口的接线 ====================


def test_chapter_write_schedules_a_tree_pass(tmp_path, monkeypatch):
    """逐章保存（6 个写入方共用 schedule_auto_update）⇒ 顺手排一轮树对账。

    L1 的即时刷新与树对账是两个时钟：前者每章一次（快），后者带去抖（贵半档）。
    """
    from app.novel_services.data import story_state

    seen: list[tuple] = []
    monkeypatch.setattr(
        understanding, "ensure_understanding",
        lambda path, *, reason="", delay_s=None: seen.append((str(path), reason)),
    )

    async def stub_refresh(project_path, chapter_no, content):
        return None

    monkeypatch.setattr(story_state, "refresh_chapter_index", stub_refresh)

    async def scenario():
        story_state.schedule_auto_update(tmp_path, 7, "第七章正文")
        await asyncio.sleep(0.02)

    run(scenario())
    assert (str(tmp_path), "chapter_write:7") in seen


def test_open_project_endpoint_schedules_a_tree_pass(tmp_path, monkeypatch):
    """打开是"书从别处来"的总入口（入库/迁移/恢复最后都要走它）⇒ 打开即对账。"""
    import app.core.paths as paths_mod
    from app.api.endpoints import project as project_api
    from app.services.project.project_context import project_context
    from app.services.project.project_manager import ProjectManager

    root = tmp_path / "library"
    root.mkdir()
    monkeypatch.setattr(paths_mod, "PROJECTS_ROOT", str(root))

    book = root / "w1"
    assert ProjectManager.create_project(str(book), "w1", "测试书", "", force=True)

    seen: list[dict] = []
    monkeypatch.setattr(
        understanding, "ensure_understanding",
        lambda path, *, reason="", delay_s=None: seen.append(
            {"path": str(path), "reason": reason, "delay": delay_s}
        ),
    )
    monkeypatch.setattr(project_context, "open_project", lambda p: True)
    monkeypatch.setattr(project_context, "get_config", lambda: {"work_id": "w1", "work_name": "测试书"})
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)

    run(project_api.open_project(
        project_api.OpenProjectRequest(project_path=str(book)),
        db=None, current_user=None,
    ))
    assert seen == [{"path": str(book), "reason": "open", "delay": 0}]


def test_import_txt_endpoint_schedules_a_tree_pass(tmp_path, monkeypatch):
    """T1 钉的 F1 在这里翻案：导入不再停在"只写文件"——完成即排一轮理解。

    拆章与项目脚手架用桩替代（不是本测试的主题）；钉的是调度这一跳：
    reason="import"、delay=0（不阻塞导入返回），且完成消息如实告知在后台建理解。
    """
    import app.core.paths as paths_mod
    from app.api.endpoints import project as project_api
    from app.services.project import novel_splitter
    from app.services.project.project_context import project_context

    root = tmp_path / "library"
    root.mkdir()
    monkeypatch.setattr(paths_mod, "PROJECTS_ROOT", str(root))
    monkeypatch.setattr(
        novel_splitter, "split_by_candidates",
        lambda content, cands: [{"title": "第一章 开棺", "content": "雨夜。"}],
    )

    seen: list[dict] = []
    monkeypatch.setattr(
        understanding, "ensure_understanding",
        lambda path, *, reason="", delay_s=None: seen.append(
            {"path": str(path), "reason": reason, "delay": delay_s}
        ),
    )
    monkeypatch.setattr(project_context, "open_project", lambda p: True)
    monkeypatch.setattr(project_context, "get_config", lambda: {"work_id": "w1", "work_name": "测试书"})

    txt = io.BytesIO("第一章 开棺\n雨夜。".encode("utf-8"))
    file = UploadFile(filename="novel.txt", file=txt)

    async def drain():
        resp = await project_api.import_txt_file(
            file=file, work_name="测试书", author="",
            chapters=json.dumps([{"title": "第一章 开棺"}]),
            db=None, current_user=None,
        )
        return [chunk async for chunk in resp.body_iterator]

    events = run(drain())
    blob = "".join(events)
    assert seen and seen[0]["reason"] == "import" and seen[0]["delay"] == 0, (
        f"导入完成必须调度理解构建，实际 seen={seen}"
    )
    assert "正在后台建立理解" in blob, "终态要如实告知，别让作者以为导入完就是 AI 看完了"


def test_delete_chapter_schedules_a_tree_pass(tmp_path, monkeypatch):
    """删章改变成员集合 ⇒ 排一轮对账（清孤儿 + 重建受影响的弧）。"""
    from app.api.endpoints import project as project_api
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.project.project_context import project_context

    ChapterStore(tmp_path).create_many(
        (f"第{n}章", f"第{n}章正文。") for n in range(1, 3)
    )
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)

    seen: list[dict] = []
    monkeypatch.setattr(
        understanding, "ensure_understanding",
        lambda path, *, reason="", delay_s=None: seen.append(reason),
    )

    result = run(project_api.delete_chapter("chapter_00002"))
    assert result["success"] is True
    assert "chapter_delete" in seen

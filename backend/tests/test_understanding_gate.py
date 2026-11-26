"""§6.5 T5 覆盖度闸门：理解没跟上时，当着作者的面说一句（F6 闭合）。

判据原话："覆盖度不满时来续写请求：明示'已理解 x/y'，绝不静默缺上下文硬写
（判据复用 coverage API，需含 Ln 层）；缺索引时作者必看到一次明确告知（事件留痕，测试钉住）"。

三层各钉一段：
· 尺子（R）：`understanding.get_coverage`——L1 + 树两半合成，与构建器同口径；
  一章书不需要树；删掉一个单元后树尺子必须还能从盘上看出来。
· 闸门（G）：有缺口 ⇒ 事件流落一条 notice（留痕）+ 补排一轮 run_gate；
  齐了 ⇒ 零打扰；尺子本身读不出 ⇒ 放行（闸门不许把故障变成续写被卡）。
· 消费面（C）：index_coverage 段把树缺口说给模型（缺骨架≠没前情）；
  /coverage 端点带上 Ln 两字段；委派子运行不许重复播报（封条）。
"""

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from app.langgraph_agent.event_log import (
    EventType,
    SessionEventLog,
    set_current_event_log,
)
from app.langgraph_agent.nodes.agent_node import _understanding_gate
from app.prompt_registry.providers.builtin import index_coverage_section
from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.summary import understanding
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.ln_recursive_builder import LnRecursiveBuilder
from app.services.summary.storage_config import StorageConfig


def run(coro):
    return asyncio.run(coro)


# ==================== 真盘搭建 ====================


def _init_project(project: Path):
    """_validate_project_path 要求"是作品"：project.json 在 .novelai/config/"""
    cfg = StorageConfig.get_config_dir(project)
    (cfg / "project.json").write_text(
        json.dumps({"name": "验证书", "work_id": "gate_work"}), encoding="utf-8"
    )


def _write_chapter(project: Path, no: int) -> str:
    cid = format_id(no)
    ChapterManifest(project).register(no)
    (project / "chapters").mkdir(parents=True, exist_ok=True)
    (project / "chapters" / f"{cid}_第{no}章.md").write_text(
        f"# 第{no}章\n\n正文{no}。\n", encoding="utf-8"
    )
    return cid


def _write_fresh_l1(project: Path, cid: str) -> dict:
    """L1 落盘且 text_hash 与正文一致 ⇒ l1_coverage 判它可用。

    ⚠️ 措辞改过一次：原来这里写的是"mtime 也快路径成立"。快路径在 v1.0.9 之后要求**严格**早于
    （相等不是"旧"，是"不知道"，Windows runner 的 15.6 ms tick 会给出相等），所以这份夹具
    靠的不是时序，是**内容一致**——哈希对账那一条支路给的答案，因而在两台机器上同真。
    """
    body = next((project / "chapters").glob(f"{cid}_*.md")).read_text(encoding="utf-8")
    unit = {
        "unit_id": cid,
        "layer": "L1",
        "metadata": {
            "chapter_id": cid,
            "text_hash": hashlib.md5(body.encode("utf-8")).hexdigest(),
        },
        "tree_data": {"detailed_summary": f"{cid} 梗概"},
        "graph_data": {"nodes": [], "edges": []},
    }
    L1IndexStore(project).save_l1(unit)
    return unit


def _book(project: Path, chapter_nos, with_l1=True) -> list:
    _init_project(project)
    units = []
    for no in chapter_nos:
        cid = _write_chapter(project, no)
        if with_l1:
            units.append(_write_fresh_l1(project, cid))
    return units


def _build_tree(project: Path, l1_units: list):
    """真构建器 + 桩提取：盘上的树与 L1 指纹严丝合缝（覆盖度判"齐"的参照系）"""
    builder = LnRecursiveBuilder(project)

    async def fake_extract(source_units, source_layer, spec):
        return {
            "unit_id": spec.unit_id,
            "layer": spec.layer,
            "tree_data": {"summary": {"plot_flow": f"stub {spec.unit_id}"}},
        }

    builder._extract_single_unit = fake_extract
    run(builder.build_all_layers(l1_units))


@pytest.fixture(autouse=True)
def _clean_state():
    understanding.build_progress.clear()
    understanding._running.clear()
    understanding._dirty.clear()
    understanding._debounce_handles.clear()
    yield
    understanding.build_progress.clear()
    understanding._running.clear()
    understanding._dirty.clear()
    understanding._debounce_handles.clear()


def _patch_project(monkeypatch, project_path):
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "get_project_path", lambda: project_path)


# ==================== R：尺子 ====================


def test_fresh_12_chapter_book_needs_tree_reconcile(tmp_path, monkeypatch):
    """L1 全齐但树没对账 ⇒ 不算"已理解"——这正是 F6 说的"尺子只管 L1"漏掉的那半。"""
    _book(tmp_path, range(1, 13))
    _patch_project(monkeypatch, tmp_path)

    cov = understanding.get_coverage(tmp_path)
    assert cov.chapters_understood == cov.chapters_total == 12
    assert cov.tree_expected == 3, "12 章 ⇒ 2×L2 + 1×L3"
    assert cov.tree_fresh == 0
    assert not cov.complete
    assert "骨架" in cov.author_line()


def test_fully_reconciled_book_is_complete_and_quiet(tmp_path, monkeypatch):
    units = _book(tmp_path, range(1, 13))
    _build_tree(tmp_path, units)
    _patch_project(monkeypatch, tmp_path)

    cov = understanding.get_coverage(tmp_path)
    assert cov.complete, "L1 齐 + 树指纹全符 ⇒ 已理解"
    assert cov.tree_fresh == cov.tree_expected == 3
    assert index_coverage_section({}) == ""


def test_single_chapter_needs_no_tree(tmp_path):
    """一章书没有上层可建（plan 为空）——"齐"是它的天然状态，闸门不许拦第一本书。"""
    cid = _book(tmp_path, [1])[0]["unit_id"]
    assert cid
    cov = understanding.get_coverage(tmp_path)
    assert cov.tree_expected == 0
    assert cov.complete


def test_empty_project_is_complete(tmp_path):
    """一本还没写的书没有"缺前情"可言——闸门对新作者零打扰。"""
    _init_project(tmp_path)
    cov = understanding.get_coverage(tmp_path)
    assert cov.chapters_total == 0 and cov.complete


def test_missing_chapter_gaps_report_in_chapters(tmp_path):
    """3 章正文、0 章摘要：作者看到的必须是章数（心智单位是"这次 AI 干的活"，不是单元 id）。"""
    _book(tmp_path, range(1, 4), with_l1=False)

    cov = understanding.get_coverage(tmp_path)
    assert not cov.complete
    assert "已理解 0/3 章" in cov.author_line()


def test_deleted_unit_is_visible_again_from_disk(tmp_path):
    """对账齐后删掉一个 Ln 单元文件（构建中断/手滑都算）：树尺子还得能从盘上看出缺口——
    尺子读的必须是实况，不是上次构建的记忆。"""
    units = _book(tmp_path, range(1, 13))
    _build_tree(tmp_path, units)
    assert understanding.get_coverage(tmp_path).complete

    top_dir = StorageConfig.get_ln_index_dir(tmp_path) / "L3"
    victim = next(top_dir.glob("*.json"))
    victim.unlink()

    cov = understanding.get_coverage(tmp_path)
    assert not cov.complete
    assert cov.tree_fresh == 2 and cov.tree_expected == 3


# ==================== G：闸门 ====================


def _gate_with_log(tmp_path, project_for_ctx: Path):
    """跑一次闸门，返回事件流里落下的 notice 事件列表"""
    log = SessionEventLog(Path(tmp_path) / "ev.jsonl", "gate_session")
    set_current_event_log(log)

    async def go():
        await _understanding_gate()

    try:
        import app.langgraph_agent.run_context as rc

        rc._current_run_context.set(
            rc.AgentRunContext(session_id="gate_session", project_path=project_for_ctx)
        )
        run(go())
        return log.read_all()
    finally:
        rc._current_run_context.set(None)
        set_current_event_log(None)


def _notices(events):
    return [e for e in events if e["type"] == EventType.NOTICE]


def test_gate_lets_the_author_see_it_once(tmp_path, monkeypatch):
    """验收判据原文："缺索引时作者必看到一次明确告知（事件留痕）"。
    notice 走事件流车道 ⇒ 留痕、进投影、刷新后仍在。"""
    _book(tmp_path, range(1, 4), with_l1=False)
    monkeypatch.setattr(understanding, "ensure_understanding", lambda *a, **k: None)

    events = _gate_with_log(tmp_path, tmp_path)
    notices = _notices(events)
    assert len(notices) == 1, "有缺口必说一次"
    assert "已理解 0/3 章" in notices[0]["data"]["text"]
    assert notices[0]["data"]["kind"] == "info"


def test_gate_schedules_the_missing_round(tmp_path, monkeypatch):
    """第五个触发点：前四个（open/import/保存/删章）都是"书变了"触发，这里是"作者在等"——
    上一轮失败留下的缺口没有这次就永远不会自己好。排了任务，措辞里的"正在补齐"才是真话。"""
    _book(tmp_path, range(1, 4), with_l1=False)
    calls = []
    monkeypatch.setattr(
        understanding, "ensure_understanding",
        lambda path, **kw: calls.append(kw),
    )

    _gate_with_log(tmp_path, tmp_path)
    assert calls == [{"reason": "run_gate", "delay_s": 0}]


def test_gate_stays_quiet_when_understood(tmp_path, monkeypatch):
    units = _book(tmp_path, range(1, 13))
    _build_tree(tmp_path, units)
    calls = []
    monkeypatch.setattr(
        understanding, "ensure_understanding",
        lambda path, **kw: calls.append(kw),
    )

    events = _gate_with_log(tmp_path, tmp_path)
    assert _notices(events) == [], "齐了还播 = 狼来了，通知会贬值成噪音"
    assert calls == []


def test_broken_ruler_never_blocks_the_run(tmp_path, monkeypatch):
    """尺子读不出（盘坏了、权限炸了）⇒ 闸门放行本轮、不播假警报。
    闸门不许把自己的故障变成续写被卡——那是把辅助功能做成了单点。"""

    def boom(path):
        raise OSError("尺子读不出")

    monkeypatch.setattr(understanding, "get_coverage", boom)
    import app.langgraph_agent.run_context as rc

    rc._current_run_context.set(
        rc.AgentRunContext(session_id="s", project_path=tmp_path)
    )
    try:
        run(_understanding_gate())  # 不抛即通过
    finally:
        rc._current_run_context.set(None)


def test_delegated_child_runs_do_not_repeat_the_notice():
    """封条：委派子运行跳过闸门。父轮已经播过一次，每个子再喊一遍是噪音
    （§1 设计原则）；这条守卫只许在调用点，不许哪天"重构"进闸门内部把它丢了。"""
    src = (
        Path(__file__).resolve().parents[1]
        / "app/langgraph_agent/nodes/agent_node.py"
    ).read_text(encoding="utf-8")
    assert 'await _understanding_gate()' in src
    guard_at = src.index('await _understanding_gate()')
    window = src[max(0, guard_at - 400):guard_at]
    assert "delegated" in window, "闸门调用点丢了 delegated 守卫：子运行会重复播报"


# ==================== C：消费面 ====================


def test_section_tells_the_model_a_missing_skeleton_is_not_a_missing_story(
    tmp_path, monkeypatch
):
    """树没对上而 L1 齐：story_so_far 整段缺席是静默的，模型分不清
    "这书没有骨架"与"骨架在补"——不说清，它就编一段没有的前情。"""
    _book(tmp_path, range(1, 13))
    _patch_project(monkeypatch, tmp_path)

    text = index_coverage_section({})
    assert "## 全书骨架未齐" in text
    assert "不表示这本书没有前情" in text
    assert "3 个单元" in text
    assert "## 索引缺口" not in text, "L1 全齐时不许再播缺章清单"


def test_section_reports_chapter_gap_without_double_telling(tmp_path, monkeypatch):
    """缺章时树必然未齐——那是同一件事的两面。只播"先补 L1"一句，
    两段并列会让模型以为有两个独立的活要干（§1：减少认知负担）。

    形状要 10 章有 L1 而 2 章没有：树尺子确实拿着 1 个未对账的 L2 单元在报警——
    "骨架未齐"这句被章数缺口蕴含，才需要显式压掉。
    """
    _book(tmp_path, range(1, 13), with_l1=False)
    for no in range(1, 11):
        _write_fresh_l1(tmp_path, format_id(no))
    _patch_project(monkeypatch, tmp_path)

    text = index_coverage_section({})
    assert "## 索引缺口" in text
    assert "缺 2 章" in text
    assert "## 全书骨架未齐" not in text, "缺章场景不许把必然结果再报一遍"


def test_coverage_endpoint_carries_the_tree_layer(tmp_path):
    """判据复用 coverage API 且需含 Ln 层：侧栏与闸门读的是同一条目。
    直调端点协程（与仓内其余端点测试同一形态）——端点是薄壳，壳里不该有第二套判据。"""
    from app.api.endpoints import global_index

    _book(tmp_path, range(1, 13))

    body = run(global_index.get_index_coverage(project_path=str(tmp_path)))
    assert body.complete is False
    assert body.tree_expected == 3 and body.tree_fresh == 0

    units = [L1IndexStore(tmp_path).get_l1(format_id(no)) for no in range(1, 13)]
    _build_tree(tmp_path, units)
    body = run(global_index.get_index_coverage(project_path=str(tmp_path)))
    assert body.complete is True
    assert body.tree_fresh == 3

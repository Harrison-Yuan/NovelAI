"""变更流视图（§6.8）：这次任务"改了什么"，逐章净改动 diff。

第 6 步要把闸门从"一律待审"放宽成"干净章自动落盘"——待审卡消失后作者回看的
必须是内容，不是撤回计划。钉四件事：

1. **落点同源**：diff 的基准必须就是 `describe_task` 的 `landing_version`——
   作者看着 diff 决定要不要退，两边若不是同一份"动手之前"，看的就是别人的稿子。
2. **三种事实互不冒充**：改掉（diff）/ 新建（全文，不造假基线）/ 只压待审（处数，
   编辑器行内已有逐段对比，这里不渲染第二遍）。
3. **混入手改要摊开说**：落点之后有别的写入时，diff 里必然混着"不是这次任务的改动"，
   `overwritten_after` 不许为空着骗人。
4. **没得看就说什么没得看**：落点被淘汰 → baseline_missing；盘上就是落点 → unchanged；
   空 diff 永远带 reason，不冒充"没有变化"。

与全书改动总览（`/chapters/changes`，章级待审计数）的分工见 §6.8——这里答的是
任务（归属）视角的"改了什么"。
"""

import asyncio
import inspect

import pytest
from fastapi import HTTPException

from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.services.chapter import change_task
from app.services.chapter.change_task import describe_task, task_change_detail
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_text import body_of
from app.services.project.project_context import project_context

SESS = "sess_flow"
BEFORE = "作者原来的开头。\n\n这一段谁也没动过。"
AI_DRAFT = "AI 写的开头。\n\n这一段谁也没动过。"


def call(coro):
    return asyncio.run(coro)


def flow(project, turn):
    return task_change_detail(project, session_id=SESS, turn=turn)


def chapter_of(changes, chapter_no):
    hit = [c for c in changes if c.chapter_no == chapter_no]
    assert hit, f"视图里没有第{chapter_no}章：{[(c.chapter_no, c.kind) for c in changes]}"
    return hit[0]


@pytest.fixture
def book(tmp_path, monkeypatch):
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    for i in range(3):
        ChapterStore(tmp_path).create(f"第{i + 1}章", BEFORE)
    return tmp_path


def ai_rewrite(project, chapter_no, content, turn):
    sid, seq = turn
    ChapterStore(project).save_content(
        chapter_no, content, force_version=True,
        version_source="pre_accept", version_attribution=(sid, seq),
    )


# ==================== 1. 改掉：净改动 diff，落点与撤回同源 ====================


def test_modified_chapter_shows_net_diff(book):
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))

    change = chapter_of(flow(book, 1), 1)
    assert change.kind == "modified"
    assert "-作者原来的开头" in change.diff and "+AI 写的开头" in change.diff
    assert change.reason == ""
    assert change.stats == {"added": 1, "removed": 1}
    # H1 不许进 diff：两边都剥成正文再比，否则每章都会多一条假差异
    assert "第1章" not in change.diff


def test_diff_base_is_the_very_landing_rollback_would_use(book):
    """撤回要退的那一版，就是 diff 的另一头——两个消费者不许各有落点。"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ai_rewrite(book, 1, "AI 又改了一遍。\n\n这一段谁也没动过。", (SESS, 1))

    change = chapter_of(flow(book, 1), 1)
    report = describe_task(book, session_id=SESS, turn=1)
    impact = next(i for i in report.impacts if i.chapter_no == 1)
    assert change.base_version == impact.landing_version
    assert "-作者原来的开头" in change.diff, "两次改写 ⇒ diff 仍是动手前 vs 现在（净改动）"


# ==================== 2. 新建与待审：不造假、不重复渲染 ====================


def test_created_chapter_shows_whole_text_not_a_fake_diff(book):
    sid, seq = SESS, 2
    ChapterStore(book).create("第四章", "全新的一章。\n\n没有动手之前的版本。",
                              created_attribution=(sid, seq))

    change = chapter_of(flow(book, 2), 4)
    assert change.kind == "new_chapter"
    assert change.diff == "", "没有基线就不许造一条"
    assert change.base_version is None
    assert "全新的一章" in change.content
    assert change.stats["removed"] == 0


def test_pending_only_chapter_defers_to_inline_review(book):
    """磁盘一字未动：改的内容编辑器行内已逐段渲染，视图只报处数——
    同一份事实的第二种表示就是第二个产地。"""
    ChapterProposalStore(book).create(
        1, BEFORE, "AI 想改的开头。\n\n这一段谁也没动过。",
        source_tool="edit_file", session_id=SESS, turn_seq=3,
    )

    change = chapter_of(flow(book, 3), 1)
    assert change.kind == "pending"
    assert change.pending_count == 1
    assert change.diff == ""


# ==================== 3. 混入手改要摊开说 ====================


def test_hand_edit_after_the_task_is_declared_not_hidden(book):
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ChapterStore(book).save_content(1, "作者自己补的结尾。", force_version=True)

    change = chapter_of(flow(book, 1), 1)
    assert change.overwritten_after, "落点之后有手改，视图必须把它摊开"
    assert "作者自己补的结尾" in change.diff, "如实：净改动 diff 里混着作者后来的字"


# ==================== 4. 没得看就说什么没得看 ====================


def test_disk_back_at_landing_says_unchanged(book):
    """AI 改完、作者又把正文换回原样：盘上就是落点——这是"没有净改动"，
    不是"diff 加载失败"，reason 必须区分。"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ChapterStore(book).save_content(1, BEFORE, force_version=True)

    change = chapter_of(flow(book, 1), 1)
    assert change.kind == "modified"
    assert change.diff == "" and change.reason == "unchanged"


def test_missing_landing_snapshot_says_baseline_missing(book):
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    mgr = ChapterVersionManager(book)
    landing = next(
        v for v in mgr.list_versions("chapter_00001") if v.get("session_id") == SESS
    )
    (mgr._chapter_dir("chapter_00001") / landing["file"]).unlink()

    change = chapter_of(flow(book, 1), 1)
    assert change.diff == "" and change.reason == "baseline_missing"


def test_snapshot_vanishing_after_the_analysis_still_says_baseline_missing(book, monkeypatch):
    """第二条防线：`landing_readable` 判时快照还在、读基准时没了（FIFO 淘汰就发生
    在这个窗口）。判据层读不到文件 ⇒ baseline_missing，**不许把 None 递给正文比较**——
    视图炸了不要紧，紧的是端点把一次作者的回看变成 500。"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    real_describe = change_task.describe_task

    def describe_then_evict(path, **kw):
        report = real_describe(path, **kw)  # 这一次 readable=True，判据放行
        mgr = ChapterVersionManager(path)
        for v in mgr.list_versions("chapter_00001"):
            if v.get("session_id") == SESS:
                (mgr._chapter_dir("chapter_00001") / v["file"]).unlink()
        return report

    monkeypatch.setattr(change_task, "describe_task", describe_then_evict)

    change = chapter_of(flow(book, 1), 1)
    assert change.diff == "" and change.reason == "baseline_missing"


# ==================== 5. 端点与封条 ====================


def test_flow_endpoint_replies_per_chapter(book, monkeypatch):
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))

    body = call(flow_endpoint(SESS, 1))
    assert body["success"] is True
    kinds = {c["chapter_no"]: c["kind"] for c in body["chapters"]}
    assert kinds == {1: "modified"}
    assert "-作者原来的开头" in body["chapters"][0]["diff"]


def test_flow_endpoint_refuses_without_a_turn(book):
    """没有轮次就没有落点——diff 无从谈起，400 而不是"给你整个历史"。"""
    with pytest.raises(HTTPException) as exc:
        call(flow_endpoint(SESS, None))
    assert exc.value.status_code == 400


def flow_endpoint(session_id, turn):
    from app.api.endpoints import project as api

    return api.get_changes_flow(
        session_id=session_id, turn=turn, turns=None if turn else "0"
    )


def test_the_view_never_recomputes_a_landing_of_its_own():
    """封条：`task_change_detail` 只消费 `impact.landing_version`，
    不许从 task_versions 自己 min 出一个落点——那会长出撤回与 diff 各一套"动手之前"。"""
    src = inspect.getsource(task_change_detail)
    body = src.split('"""', 2)[2]
    assert "landing_version" in body
    assert "task_versions" not in body, "视图自己算了落点：去用 describe_task 的那个"
    assert change_task.ChapterChange is not None  # 分流只认 kind 一个字段


def test_zero_new_storage_on_disk(tmp_path, monkeypatch):
    """投影不许留下任何文件：跑一次视图后，作品目录里除既有结构外零新增（律一）。"""
    book = tmp_path
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: book)
    ChapterStore(book).create("第一章", BEFORE)
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))

    known = set()
    for fp in book.rglob("*"):
        known.add(str(fp.relative_to(book)))
    flow(book, 1)
    after = {str(fp.relative_to(book)) for fp in book.rglob("*")}
    assert after == known, f"读一次视图就写盘了：{after - known}"

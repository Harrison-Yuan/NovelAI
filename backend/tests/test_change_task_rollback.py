"""跨章/整任务撤回（P0b）—— 把「这次 AI 干的活」当成一个可整体撤回的单位。

覆盖 docs/creation-scenarios.md §6.2 的验收判据 1–8。核心是**落点规则**，
它建在一个反直觉的事实上：版本快照存的是这次写入**要覆盖掉的那一版**，
不是写完之后的那一版（`chapter_store.save_content` 先 `_backup` 后写盘）。

于是唯一正确的落点是 `min(version where 归属 == T)`，而"往回找第一个归属不等于 T 的版本"
是错的 —— 用 A-A-B 的例子验算：v1@A / v2@A / v3@B，后者命中 v3，
而 v3 的内容正是"A 全部完成之后"：**作者点了撤回、稿子一字未动、界面回报成功**。
`test_landing_rule_on_the_a_a_b_counterexample` 钉的就是这一条，
它必须同时证伪"退到 v3"这个错解（只断言"退到任务前"，两个错解都可能看起来对）。

四类"点了但没退"各有对应测试：
  退错格    → test_landing_rule_on_the_a_a_b_counterexample
  新建章漏退 → test_new_chapter_is_deleted_not_restored
  静默吃手改 → test_overlap_with_author_hand_edit_requires_confirmation
  老账退不掉 → test_unattributed_later_change_requires_confirmation_too
"""

import asyncio
import json

import pytest

from app.api.endpoints import project as api
from app.novel_services.data import story_state
from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.services.chapter import change_task
from app.services.chapter.change_task import (
    SOURCE_CREATED,
    attribution_of,
    describe_task,
)
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_text import body_of
from app.services.project.project_context import project_context

SESS = "sess_x"
BEFORE = "作者原来的开头。\n\n这一段谁也没动过。"
AI_DRAFT = "AI 写的开头。\n\n这一段谁也没动过。"
AI_DRAFT_2 = "AI 第二次改的开头。\n\n这一段谁也没动过。"
AUTHOR_FIX = "作者自己补的开头。\n\n这一段谁也没动过。"


def call(coro):
    return asyncio.run(coro)


def text_of(project, chapter_no):
    """读某一章现在盘上是什么（不含 H1，便于与快照正文直接比较）"""
    entry = ChapterStore(project)._entry_or_raise(chapter_no)
    return body_of(entry.path.read_text(encoding="utf-8"))


def versions(project, chapter_no):
    return ChapterVersionManager(project).list_versions(f"chapter_{chapter_no:05d}")


def ai_create(project, title, content, turn):
    """AI 在本轮新建一章（走 create 的 created_attribution 那条路）"""
    session_id, turn_seq = turn
    return ChapterStore(project).create(
        title, content, created_attribution=(session_id, turn_seq)
    )


def ai_rewrite(project, chapter_no, content, turn):
    """AI 在本轮改写已有章并落盘（采纳提案之后的形态：pre_accept 快照带归属）"""
    session_id, turn_seq = turn
    return ChapterStore(project).save_content(
        chapter_no,
        content,
        force_version=True,
        version_source="pre_accept",
        version_attribution=(session_id, turn_seq),
    )


def author_saves(project, chapter_no, content):
    """作者自己 ⌘S：留下快照，但**无归属**"""
    return ChapterStore(project).save_content(chapter_no, content, force_version=True)


def impact_of(report, chapter_no):
    hit = [i for i in report.impacts if i.chapter_no == chapter_no]
    assert hit, f"报告里没有第{chapter_no}章：{[(i.chapter_no, i.action) for i in report.impacts]}"
    return hit[0]


@pytest.fixture
def refreshes(monkeypatch):
    """拦住索引刷新的调度：它会在后台真起一次 LLM 提取。

    顺带留下"退了哪几章的正文"的记录 —— 判据 8 要验的正是这条边有没有接上。
    """
    seen: list = []
    monkeypatch.setattr(
        story_state,
        "schedule_auto_update",
        lambda project, chapter_no, content: seen.append(chapter_no),
    )
    return seen


@pytest.fixture
def book(tmp_path, monkeypatch, refreshes):
    """一本已有三章的书，三章正文相同，都没有任何版本历史。"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    for i in range(3):
        ChapterStore(tmp_path).create(f"第{i + 1}章", BEFORE)
    return tmp_path


# ==================== 归属判据 ====================


def test_turn_number_alone_is_not_enough_to_grant_ownership():
    """轮号只在会话内有意义：每条会话都有自己的第 3 轮

    若只比轮次，"撤回 sess_x 第 3 轮"会连带命中 sess_y 的第 3 轮 ——
    退掉别人整段稿子，而界面上看不出任何异常。
    """
    mine = {"version": 1, "source": "pre_accept", "session_id": "sess_x", "turn_seq": 3}
    rival = {"version": 2, "source": "pre_accept", "session_id": "sess_y", "turn_seq": 3}

    assert attribution_of(mine, "sess_x", [3]) == change_task.OWN
    assert attribution_of(rival, "sess_x", [3]) == change_task.FOREIGN


def test_snapshot_without_a_session_cannot_be_attributed():
    """只有轮号没有会话号 → 证不了归属，归入 UNOWNED 而不是当成自己的

    判据必须收紧在"证不了就不算"这一侧：宁可让作者多点一次确认，
    也不能把别人的改动当成自己的退掉。
    """
    partial = {"version": 1, "source": "pre_accept", "turn_seq": 3}

    assert attribution_of(partial, "sess_x", [3]) == change_task.UNOWNED


def test_author_hand_edit_snapshot_is_unowned():
    """作者的 manual_save 无归属 ⇒ 它是交叠保护的信号，不是任务的一部分"""
    assert attribution_of({"version": 4, "source": "manual_save"}, SESS, [1, 2]) == \
        change_task.UNOWNED


def test_untagged_snapshot_is_never_a_landing_point():
    """无归属的快照不能因为"它是最新一版"就被当成落点（判据 6 的另一半）"""
    assert attribution_of({"version": 9, "source": "manual_save"}, SESS, [1]) == change_task.UNOWNED


# ==================== 落点规则（判据 1）====================


def test_landing_rule_on_the_a_a_b_counterexample(book):
    """🔴 A 写两次、B 写一次 ⇒ 撤回 A 必须得到"A 动手之前"，且必须证伪"退到 v3"

    快照表（每条存的是被它覆盖掉的那一版）：
      v1@A = BEFORE（A 第一次写之前）
      v2@A = AI_DRAFT（A 第一次写之后）
      v3@B = AI_DRAFT_2（A 全部完成之后）
    错解"往回找第一个 tag≠A 的版本"会命中 v3，恢复它等于一个字都没退，还回报成功。
    """
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))                # → v1@轮1
    ai_rewrite(book, 1, AI_DRAFT_2, (SESS, 1))              # → v2@轮1
    rival = "B 任务改的开头。\n\n这一段谁也没动过。"
    ai_rewrite(book, 1, rival, (SESS, 2))                   # → v3@轮2
    mgr = ChapterVersionManager(book)

    report = describe_task(book, session_id=SESS, turn=1)
    impact = impact_of(report, 1)

    assert impact.task_versions == (1, 2)
    assert impact.landing_version == 1
    assert body_of(mgr.get_version_content(impact.chapter_id, 1)) == body_of(BEFORE)
    # 证伪错解：v3 装的正是"A 全部完成之后"（= A 第二次写的产物），退到它 = 什么都没退
    assert body_of(mgr.get_version_content(impact.chapter_id, 3)) == body_of(AI_DRAFT_2)
    assert impact.landing_source == "pre_accept"
    # v3 属于另一个轮次、叠在落点之上 ⇒ 默认要先确认（交叠保护），这里直接批准
    assert impact.needs_confirmation

    result = change_task.rollback_task(book, SESS, turn=1, confirm_overlap=True)

    assert text_of(book, 1) == body_of(BEFORE)
    assert text_of(book, 1) != body_of(AI_DRAFT_2), "退到 v3 等于什么都没退，却会回报成功"
    assert result.restored[0]["restored_version"] == 1


def test_multi_turn_rollback_lands_on_the_earliest_turn(book):
    """多轮一起退 = 取其中最小轮次的那条最早同标快照，不需要额外分支"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ai_rewrite(book, 1, AI_DRAFT_2, (SESS, 2))

    report = describe_task(book, session_id=SESS, turns=[2, 1])
    assert report.turn_seqs == (1, 2), "轮次要升序去重，否则同一份计划两次查询长得不一样"
    assert impact_of(report, 1).landing_version == 1

    change_task.rollback_task(book, SESS, turns=[1, 2])
    assert text_of(book, 1) == body_of(BEFORE)


def test_rollback_of_a_later_turn_keeps_the_earlier_one(book):
    """只退第 2 轮时，第 1 轮的成果必须还在（落点 = 第 2 轮动手之前 = 第 1 轮的产物）"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ai_rewrite(book, 1, AI_DRAFT_2, (SESS, 2))

    change_task.rollback_task(book, SESS, turn=2)

    assert text_of(book, 1) == body_of(AI_DRAFT)


# ==================== 新建章的分支（判据 2）====================


def test_new_chapter_is_deleted_not_restored(book):
    """🔴 created 快照绝不能当落点

    它存的是"创建出来的那一版"，与其他所有快照语义相反。拿它恢复会把 AI 的稿子
    原样写回去、章还在那儿、界面回报"已退回 v1" —— 比报错糟，因为看着像成功。
    """
    created = ai_create(book, "AI 新写的章", AI_DRAFT, (SESS, 1))

    report = describe_task(book, session_id=SESS, turn=1)
    impact = impact_of(report, created.chapter_no)

    assert impact.action == "delete"
    assert impact.landing_version is None
    assert impact.task_versions == (1,)
    assert versions(book, created.chapter_no)[0]["source"] == SOURCE_CREATED

    change_task.rollback_task(book, SESS, turn=1)

    assert ChapterStore(book).index.by_no(created.chapter_no) is None
    assert "AI 新写的章" not in [e.title for e in ChapterStore(book).index.entries()]


def test_rolling_back_a_created_chapter_clears_its_derived_too(book):
    """🔴 两条删章链合流：撤回任务这一条也必须把 L1 清掉，不再各清各的

    改造前清理住在 HTTP 端点的私有函数里，而这一条链只调 `store.delete` ——
    作者真书上那份 `chapter_00007.json` 就是这么留下的（`docs/impact-surface.md` §三）。
    读侧那道在册过滤能兜住账本，但兜不住"盘上躺着一份会被别处读到的残留"，
    所以判据要钉在盘上：**撤回之后那份 L1 必须不存在**。
    """
    from app.services.summary.storage_config import StorageConfig

    created = ai_create(book, "AI 新写的章", AI_DRAFT, (SESS, 1))
    l1 = StorageConfig.get_l1_index_file(book, created.chapter_id)
    l1.parent.mkdir(parents=True, exist_ok=True)
    l1.write_text(json.dumps({"unit_id": created.chapter_id}), encoding="utf-8")

    change_task.rollback_task(book, SESS, turn=1)

    assert l1.exists() is False, "撤回链没清派生：两条链又有两种结局，残留会被别处读成事实"


def test_created_then_rewritten_in_same_task_still_deletes(book):
    """本轮建章、本轮又改了一次 → 仍然要删章

    盘上有两条同标快照：v1@created、v2@pre_accept。按"取最小版本恢复"会恢复 v1
    = AI 自己的初稿，章还留在书里 —— 正是"点了但没退"。
    """
    created = ai_create(book, "AI 新写的章", AI_DRAFT, (SESS, 1))
    ai_rewrite(book, created.chapter_no, AI_DRAFT_2, (SESS, 1))

    report = describe_task(book, session_id=SESS, turn=1)
    impact = impact_of(report, created.chapter_no)

    assert impact.action == "delete", "created 与改写快照同时存在时必须走删章分支"
    assert impact.task_versions == (1, 2)

    change_task.rollback_task(book, SESS, turn=1)
    assert ChapterStore(book).index.by_no(created.chapter_no) is None


def test_create_without_attribution_leaves_the_chapter_alone(book):
    """作者手建 / 批量导入的章没有归属 ⇒ 不属于任何任务，撤回不许碰它"""
    mine = ChapterStore(book).create("作者自己开的章", "作者写的内容。")

    report = describe_task(book, session_id=SESS, turn=1)

    assert all(i.chapter_no != mine.chapter_no for i in report.touched)
    change_task.rollback_task(book, SESS, turn=1)
    assert ChapterStore(book).index.by_no(mine.chapter_no) is not None


def test_chapter_created_by_an_earlier_task_survives_a_later_rollback(book):
    """第 1 轮建的章、第 2 轮改过 ⇒ 只退第 2 轮时章必须留着，内容退到第 1 轮的产物"""
    created = ai_create(book, "第1轮的章", AI_DRAFT, (SESS, 1))
    ai_rewrite(book, created.chapter_no, AI_DRAFT_2, (SESS, 2))

    change_task.rollback_task(book, SESS, turn=2)

    entry = ChapterStore(book).index.by_no(created.chapter_no)
    assert entry is not None, "第 2 轮的撤回把第 1 轮建的章删掉了"
    assert body_of(entry.path.read_text(encoding="utf-8")) == body_of(AI_DRAFT)


def test_deleting_a_hand_edited_new_chapter_needs_confirmation(book):
    """AI 建的章作者后来自己又改过 ⇒ 删章会连他的手改一起丢，必须先问"""
    created = ai_create(book, "AI 建的章", AI_DRAFT, (SESS, 1))
    author_saves(book, created.chapter_no, AUTHOR_FIX)

    report = describe_task(book, session_id=SESS, turn=1)
    impact = impact_of(report, created.chapter_no)

    assert impact.action == "delete"
    assert impact.unowned_after_landing == (2,)
    assert impact.needs_confirmation

    result = change_task.rollback_task(book, SESS, turn=1)
    assert result.deleted == []
    assert ChapterStore(book).index.by_no(created.chapter_no) is not None

    change_task.rollback_task(book, SESS, turn=1, confirm_overlap=True)
    assert ChapterStore(book).index.by_no(created.chapter_no) is None


# ==================== 整任务：跨章不遗漏（判据 2、7）====================


def test_six_chapter_task_rolls_back_in_one_click(book, refreshes):
    """一轮任务：3 章新建 + 2 章改写并采纳 ⇒ 点一次，3 章消失、2 章回到任务前"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ai_rewrite(book, 2, AI_DRAFT, (SESS, 1))
    added = [ai_create(book, f"新增{no}", AI_DRAFT, (SESS, 1)).chapter_no for no in (4, 5, 6)]

    result = change_task.rollback_task(book, SESS, turn=1)

    assert sorted(result.deleted) == ["chapter_00004", "chapter_00005", "chapter_00006"]
    assert {r["chapter_id"] for r in result.restored} == {"chapter_00001", "chapter_00002"}
    for no in added:
        assert ChapterStore(book).index.by_no(no) is None
    for no in (1, 2):
        assert text_of(book, no) == body_of(BEFORE), f"第{no}章没退到任务之前"
    assert result.note == "", f"全退干净时不该有补充说明：{result.note}"
    assert not result.unconfirmed and not result.blocked


def test_every_touched_chapter_appears_in_the_report(book):
    """跨章查询遍历的是版本库：藏在第 3 章的改动不会被前两章挡住"""
    ai_rewrite(book, 3, AI_DRAFT, (SESS, 1))
    ai_create(book, "新章", AI_DRAFT, (SESS, 1))

    report = describe_task(book, session_id=SESS, turn=1)

    assert [i.chapter_no for i in report.touched] == [3, 4]
    assert [i.action for i in report.touched] == ["restore", "delete"]


def test_untouched_chapters_are_not_listed(book):
    """两百章全铺出来不叫任务卡：没被这个任务碰过的章一条都不出现"""
    ai_rewrite(book, 2, AI_DRAFT, (SESS, 1))

    report = describe_task(book, session_id=SESS, turn=1)

    assert [i.chapter_id for i in report.impacts] == ["chapter_00002"]


# ==================== 交叠保护（判据 3）====================


def test_overlap_with_author_hand_edit_requires_confirmation(book):
    """AI 两次写入之间作者手改过 ⇒ 不许静默覆盖，必须先让作者看 diff"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    author_saves(book, 1, AUTHOR_FIX)          # 作者自己动过手（无归属快照）
    ai_rewrite(book, 1, AI_DRAFT_2, (SESS, 1))

    report = describe_task(book, session_id=SESS, turn=1)
    impact = impact_of(report, 1)

    assert impact.landing_version == 1
    assert impact.unowned_after_landing == (2,), "落点之后那份无标快照就是作者的手改"
    assert impact.needs_confirmation

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.unconfirmed == ["chapter_00001"]
    assert text_of(book, 1) == body_of(AI_DRAFT_2), "未确认却退了盘 = 抹掉了作者的手改"
    assert "无法归属" in result.note and "未退" in result.note


def test_unattributed_later_change_requires_confirmation_too(book):
    """判据 6：P0a 之前留下的无标快照走同一条路 —— 如实报，绝不静默成功"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    meta = versions(book, 1)[0]
    author_saves(book, 1, AUTHOR_FIX)          # 与老数据同形：有快照、无标
    ai_rewrite(book, 1, AI_DRAFT_2, (SESS, 1))

    impact = impact_of(describe_task(book, session_id=SESS, turn=1), 1)

    assert impact.needs_confirmation and meta["version"] == 1
    assert "无法归属" in change_task.rollback_task(book, SESS, turn=1).note


def test_confirmed_overlap_rolls_back_and_keeps_versions_readable(book):
    """作者看过 diff 并同意一起退 ⇒ 真的退，而他那一版仍在历史里读得回来（判据 4）"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    author_saves(book, 1, AUTHOR_FIX)
    ai_rewrite(book, 1, AI_DRAFT_2, (SESS, 1))
    mgr = ChapterVersionManager(book)

    result = change_task.rollback_task(book, SESS, turn=1, confirm_overlap=True)

    assert text_of(book, 1) == body_of(BEFORE)
    assert result.restored[0]["saved_current_version"] == 4, "退回前的当前稿要存成 pre_rollback"
    # v3 存的才是作者那一稿：每条快照装的都是"被这一次写入覆盖掉的正文"，
    # 所以作者写进去的字要等他**下一次**被覆盖时才进历史 —— 差一版是这套语义的常态
    assert [v["source"] for v in versions(book, 1)] == [
        "pre_accept", "manual_save", "pre_accept", "pre_rollback",
    ]
    assert body_of(mgr.get_version_content("chapter_00001", 3)) == body_of(AUTHOR_FIX)
    assert [v["version"] for v in versions(book, 1)] == [1, 2, 3, 4], "撤回不许删档"


def test_a_later_foreign_task_on_the_same_chapter_also_needs_confirmation(book):
    """两个任务叠在同一章上：退早的那次会连带抹掉晚的那次 ⇒ 也要先问"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ai_rewrite(book, 1, "另一个任务的改动。\n\n这一段谁也没动过。", (SESS, 2))

    impact = impact_of(describe_task(book, session_id=SESS, turn=1), 1)

    assert impact.foreign_after_landing == (2,)
    assert impact.needs_confirmation


def test_pinned_version_after_landing_is_noted_but_does_not_block(book):
    """期间作者定过稿：不阻塞撤回（那一版被钉住、退完照样读得回来），但要报得出来"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ChapterVersionManager(book).finalize("chapter_00001", f"# 第1章\n\n{AI_DRAFT}", "送审版")
    ai_rewrite(book, 1, AI_DRAFT_2, (SESS, 1))

    impact = impact_of(describe_task(book, session_id=SESS, turn=1), 1)

    assert impact.pinned_after_landing == (2,)
    assert not impact.needs_confirmation


def test_landing_version_being_pinned_is_not_an_overlap(book):
    """作者把**任务前那一版**钉成定稿 ⇒ 落点正是他定过稿的那一版，这是好消息不是冲突

    `pinned_after_landing` 判的是"落点之后还有定稿被越过"，把落点自己算进去会把
    一句"退到你定过稿的那一版"说成"期间有定稿，请谨慎" —— 措辞一歪，作者就不敢点了。
    """
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ChapterVersionManager(book).annotate("chapter_00001", 1, pinned=True, label="任务前定稿")

    impact = impact_of(describe_task(book, session_id=SESS, turn=1), 1)

    assert impact.landing_version == 1
    assert impact.pinned_after_landing == ()
    assert not impact.needs_confirmation


def test_rollback_snapshot_itself_does_not_trigger_confirmation(book):
    """上一次撤回留下的 pre_rollback 不算"作者动过手"

    它装的是任务自己的产物。把它算进交叠判据，第二次点击就会要求确认 ——
    幂等判据（连点两次不报错）当场失效。
    """
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))

    assert change_task.rollback_task(book, SESS, turn=1).unconfirmed == []
    assert change_task.rollback_task(book, SESS, turn=1).unconfirmed == []


# ==================== 幂等与不删档（判据 4、5）====================


def test_clicking_twice_is_a_no_op_without_new_versions(book):
    """连点两次：不报错、不产生额外版本、结果一致"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))

    first = change_task.rollback_task(book, SESS, turn=1)
    after_first = versions(book, 1)
    second = change_task.rollback_task(book, SESS, turn=1)

    assert [r["chapter_id"] for r in first.restored] == ["chapter_00001"]
    assert first.restored[0]["saved_current_version"] == 2
    assert second.restored == []
    assert second.skipped_unchanged == ["chapter_00001"]
    assert versions(book, 1) == after_first, "第二次点击产生了额外快照"
    assert text_of(book, 1) == body_of(BEFORE)


def test_clicking_twice_on_a_created_chapter_does_not_error(book):
    """新建章删过一次，第二次点撤回不该报"章节不存在"""
    ai_create(book, "AI 的章", AI_DRAFT, (SESS, 1))

    change_task.rollback_task(book, SESS, turn=1)
    second = change_task.rollback_task(book, SESS, turn=1)

    assert second.deleted == [] and second.blocked == []
    assert second.unconfirmed == []


def test_describe_task_writes_nothing(book):
    """纯读投影：查十次和查一次，盘上一个字节都不该变（律一：不许被直接写）"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    before = json.dumps(versions(book, 1), sort_keys=True)
    files = {p.name: p.read_text(encoding="utf-8") for p in (book / "chapters").iterdir()}

    describe_task(book, session_id=SESS, turn=1)
    describe_task(book, session_id=SESS, turn=1)

    assert json.dumps(versions(book, 1), sort_keys=True) == before
    assert {p.name: p.read_text(encoding="utf-8") for p in (book / "chapters").iterdir()} == files


def test_two_queries_return_the_same_plan(book):
    """同一份事实两次查询必须给出同一份计划：投影是幂等的"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ai_create(book, "AI 的章", AI_DRAFT, (SESS, 1))

    a = describe_task(book, session_id=SESS, turn=1).to_dict()
    b = describe_task(book, session_id=SESS, turn=1).to_dict()
    a.pop("generated_at")
    b.pop("generated_at")

    assert a == b


def test_rollback_without_turns_is_refused(book):
    """空轮次必须拒：拿 0 或 [] 去匹配会把"没有归属"当成一个真任务"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))

    with pytest.raises(ValueError):
        describe_task(book, session_id=SESS)
    with pytest.raises(ValueError):
        describe_task(book, session_id=SESS, turns=[0])
    with pytest.raises(ValueError):
        change_task.rollback_task(book, SESS, turns=[])


# ==================== 未处置账目（原"待审提案"） ====================


def seed_account(project, chapter_no, landed_body, turn, source_tool="edit_file"):
    """AI 把这一章**落盘成了** `landed_body`，并留下一条未处置账目。

    2026-11-10 语义翻面：旧的夹具叫 `seed_proposal`，只登记提案、磁盘一字不动 ——
    那今天造出来的是一条描述"盘上不存在的状态"的假账，用例会被它骗（`action` 会是
    `pending_only`，撤回只剩销账、退不动正文）。新语义是**落盘与记账同时发生**，
    所以这里两半都做：先按 AI 那一次写入落盘并留归属快照，再让记账入口记这条账
    （`record_landed_change` 的参数顺序是"改前 → 改后"，与旧的 `create` 相反）。
    """
    store = ChapterProposalStore(project)
    session_id, turn_seq = turn
    prev_body = text_of(project, chapter_no)
    if landed_body != prev_body:
        ChapterStore(project).save_content(
            chapter_no, landed_body, force_version=True,
            version_source="pre_accept", version_attribution=(session_id, turn_seq),
        )
    proposal = store.record_landed_change(
        chapter_no, prev_body=prev_body, landed_body=landed_body,
        source_tool=source_tool, session_id=session_id, turn_seq=turn_seq,
    )
    assert proposal is not None, "夹具没能产出账目（改前与改后一模一样？）"
    return proposal.id


def test_landed_change_rolls_back_the_text_and_drops_its_accounts(book):
    """🔴 新语义的常态：这一章**既已落盘又有未处置账** ⇒ 一次撤回做两件事。

    旧用例叫 `test_pending_only_chapter_loses_its_proposals_but_not_its_text`，
    断的是"磁盘不动、只清待审项"——那是翻面前的形状。今天账目本身就代表改动已经生效，
    所以撤回必须把正文退回本轮动手之前，并把这些账记成已拒（不再需要作者逐处处置）。
    """
    pid = seed_account(book, 1, "AI 想改成的样子。\n\n这一段谁也没动过。", (SESS, 1))

    impact = impact_of(describe_task(book, session_id=SESS, turn=1), 1)
    assert impact.action == "restore", "已经落盘的改动才有落点可退"
    assert impact.pending_proposals == (pid,)
    assert impact.will_change_disk is True
    assert text_of(book, 1) != body_of(BEFORE), "改动此刻就在盘上"

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.dropped_proposals == [pid]
    assert text_of(book, 1) == body_of(BEFORE)
    assert ChapterProposalStore(book).list_pending(1) == []
    assert len(ChapterProposalStore(book).list_rejected(1)) == 1, "处置过要留痕，否则下一轮重提"


def test_discard_task_only_touches_its_own_accounts(book):
    """别的轮次的、以及打标之前那几份无主的账目一处都不能少（这个入口只动账，不动正文）"""
    mine = seed_account(book, 1, "本次任务的改动。\n\n这一段谁也没动过。", (SESS, 1))
    rival = seed_account(book, 1, "本次任务的改动。\n\n别的轮次改的那一段。", (SESS, 9))
    legacy = seed_account(book, 2, "老改动。\n\n这一段谁也没动过。", (None, None))

    result = change_task.discard_task_proposals(book, SESS, turn=1)

    assert result["dropped"] == [mine]
    assert result["kept"] == 1
    assert [p.id for p in ChapterProposalStore(book).list_pending(1)] == [rival]
    assert [p.id for p in ChapterProposalStore(book).list_pending(2)] == [legacy]
    assert text_of(book, 1) == body_of("本次任务的改动。\n\n别的轮次改的那一段。"), \
        "只丢账不退稿：正文一个字都不该动"


def test_unconfirmed_chapter_keeps_its_accounts(book):
    """🔴 作者还没决定要不要退这一章时，不许先把他手上的账销掉

    新语义下这些账目描述的是**已经在盘上生效**的改动。先销账就等于把那几处从
    "看得见、能逐处退回"变成"已经生效但账上查无此事"—— 撤回不该造出一次静默生效。
    """
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    author_saves(book, 1, AUTHOR_FIX)
    ai_rewrite(book, 1, AI_DRAFT_2, (SESS, 1))
    pid = seed_account(book, 1, "还悬着的第三处改动。\n\n这一段谁也没动过。", (SESS, 1))

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.unconfirmed == ["chapter_00001"]
    assert result.dropped_proposals == []
    assert [p.id for p in ChapterProposalStore(book).list_pending(1)] == [pid]


def test_deleting_a_created_chapter_also_drops_its_accounts(book):
    """本轮建的章又被改了一次 ⇒ 删章时那份账要一起走，别留幽灵角标"""
    created = ai_create(book, "AI 的章", AI_DRAFT, (SESS, 1))
    pid = seed_account(book, created.chapter_no, "想再改一处。\n\n再补一段。", (SESS, 1))

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.deleted == ["chapter_00004"]
    assert result.dropped_proposals == [pid]
    assert ChapterProposalStore(book).list_all_pending() == []


def test_attribution_survives_hunk_pruning(book):
    """回收退不回去的改动时会改写账目，归属必须跟着走

    漏传一次 = 每回收一次就悄悄洗掉一次任务的痕迹，那处改动从此无法整体撤回。
    """
    three = "第一段原话。\n\n第二段原话。\n\n第三段原话。"
    ChapterStore(book).save_content(1, three)
    # 第 1 轮一次落盘两处改动（一份账、两处各自可退的那个形状）
    seed_account(book, 1, "AI 改了第一段。\n\nAI 改了第二段。\n\n第三段原话。", (SESS, 1))
    # 作者把 AI 改过的第一段整段重写了：那一处再也退不回去（AI 那版字已经不在了），
    # 而第二段仍是盘上的文字，必须还挂着等作者处置
    ChapterStore(book).save_content(
        1, "作者重写的第一段。\n\nAI 改了第二段。\n\n第三段原话。", force_version=True
    )
    # 第 2 轮改的是第三段 —— 记账入口顺手回收上一份账里落不了地的那一处
    seed_account(
        book, 1, "作者重写的第一段。\n\nAI 改了第二段。\n\n第三段又变了。", (SESS, 2)
    )

    survivors = [p for p in ChapterProposalStore(book).list_all_pending() if p.turn_seq == 1]
    assert len(survivors) == 1, f"该被摘掉一处的提案不见了：{[(p.id, p.turn_seq) for p in ChapterProposalStore(book).list_all_pending()]}"
    assert survivors[0].session_id == SESS
    assert len(survivors[0].hunks) == 1
    assert survivors[0].hunks[0].old == ("AI 改了第二段。",), "留下的必须是还没被作者动过的那一处"


# ==================== 已知边界与故障 ====================


def test_a_session_that_never_ran_changes_nothing(book):
    """查一个不存在的任务：既不该匹配上任何快照，也不该动任何文件"""
    author_saves(book, 1, AI_DRAFT)
    author_saves(book, 1, AUTHOR_FIX)

    report = describe_task(book, session_id="sess_never_ran", turn=1)

    assert report.touched == ()
    result = change_task.rollback_task(book, "sess_never_ran", turn=1)
    assert result.note == "" and not result.deleted and not result.restored
    assert text_of(book, 1) == body_of(AUTHOR_FIX)


def test_missing_landing_snapshot_blocks_the_whole_rollback(book, refreshes):
    """落点快照文件丢了 ⇒ 如实报错并整体不动，绝不"能退几章退几章"后回报成功"""
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ai_rewrite(book, 2, AI_DRAFT, (SESS, 1))
    mgr = ChapterVersionManager(book)
    gone = mgr._chapter_dir("chapter_00001") / versions(book, 1)[0]["file"]
    gone.unlink()

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.blocked == ["chapter_00001"]
    assert result.restored == [] and result.deleted == [] and refreshes == []
    assert "落点快照已丢失" in result.note
    assert text_of(book, 2) == body_of(AI_DRAFT), "一次撤回要么整体做，要么整体不做"


def test_projection_refresh_failure_is_reported_not_swallowed(book, monkeypatch):
    """索引刷新失败不能把撤回弄失败，但必须留下看得见的痕迹（账本会缺这一章）"""
    def boom(*a, **kw):
        raise RuntimeError("LLM 不可用")

    monkeypatch.setattr(story_state, "schedule_auto_update", boom)
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))

    result = change_task.rollback_task(book, SESS, turn=1)

    assert text_of(book, 1) == body_of(BEFORE), "刷新失败不该让稿子退不回来"
    assert result.projection_refresh_failed == ["chapter_00001"]
    assert "账本" in result.note


# ==================== 端点 ====================


def test_create_chapter_tool_tags_the_creation_snapshot(tmp_path, monkeypatch, refreshes):
    """工具层必须真的把归属递进 create：这一条不通，整任务撤回就看不见新章

    上面所有用例都直接调 ChapterStore.create(created_attribution=…)，
    那条参数与 `file_tools` 之间还有一次接线，接线漏了不会有任何报错 ——
    只会让"本轮新建的章"在任务卡上凭空消失，作者点了撤回它还在。
    """
    from app.tools.atomic import file_tools

    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_current_attribution", lambda: (SESS, 4))

    r = call(file_tools._create_chapter_fn(title="工具建的章", content="AI 写的第一段。"))

    assert r.success
    meta = versions(tmp_path, r.data["chapter_no"])[0]
    assert meta["source"] == SOURCE_CREATED
    assert (meta["session_id"], meta["turn_seq"]) == (SESS, 4)

    report = describe_task(tmp_path, session_id=SESS, turn=4)
    assert [i.action for i in report.touched] == ["delete"]


def test_create_chapter_outside_a_turn_records_nothing(tmp_path, monkeypatch, refreshes):
    """不在任何轮次里建章（作者手点"新建"、批量导入）：不产生快照，也不属于任何任务

    这一条与"没有归属就不写键"是同一取向：既然没有消费者，就别为每次手建多写一份全文。
    反过来说，只要建章发生在轮次里就**必须**留那一条 —— 否则任务看不见它，退不掉。
    """
    from app.tools.atomic import file_tools

    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_current_attribution", lambda: (None, None))

    r = call(file_tools._create_chapter_fn(title="作者手建的章", content="作者写的。"))

    assert r.success
    assert versions(tmp_path, r.data["chapter_no"]) == []
    assert describe_task(tmp_path, session_id=SESS, turn=4).touched == ()
    change_task.rollback_task(tmp_path, SESS, turn=4)
    assert ChapterStore(tmp_path).index.by_no(r.data["chapter_no"]) is not None


def test_endpoints_shape_and_effect(book):
    ai_rewrite(book, 1, AI_DRAFT, (SESS, 1))
    ai_create(book, "AI 的章", AI_DRAFT, (SESS, 1))

    res = call(api.get_changes_by_task(session_id=SESS, turn=1))
    assert res["success"] and res["session_id"] == SESS and res["turn_seqs"] == [1]
    assert res["summary"]["to_delete"] == 1 and res["summary"]["to_restore"] == 1
    assert {c["action"] for c in res["chapters"]} == {"delete", "restore"}
    for chapter in res["chapters"]:
        assert "/" not in chapter["chapter_id"], "不暴露路径"

    rolled = call(api.post_rollback_task(api.TaskRollbackRequest(session_id=SESS, turns=[1])))
    assert rolled["deleted"] == ["chapter_00004"]
    assert rolled["restored"][0]["restored_version"] == 1

    again = call(api.get_changes_by_task(session_id=SESS, turn=1))
    assert again["summary"]["to_delete"] == 0 and again["summary"]["to_restore"] == 0


def test_endpoint_rejects_a_task_without_turns(book):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        call(api.get_changes_by_task(session_id=SESS))
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        call(api.get_changes_by_task(session_id=SESS, turns="1,abc"))
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        call(api.post_rollback_task(api.TaskRollbackRequest(session_id=SESS, turns=[0])))
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        call(api.post_discard_task_proposals(api.TaskScope(session_id=SESS, turns=[])))
    assert exc.value.status_code == 400

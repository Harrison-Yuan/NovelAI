"""拒绝要回告（R3 闭环）—— 「作者说不要」必须留下一件事实。

不闭环会怎样：闸门把 AI 的**写**扣住了（提案不落盘），却没有补偿作者**拒**的那一下。
原先的拒绝就是 `path.unlink()`，事实当场蒸发，模型下一轮重读那一章，看到的是磁盘原文
加零提示 —— 「我刚提的那处被拒了」和「我根本没提过」在盘上完全同形。于是它原地重提、
作者原地再拒。这个循环烧的是作者的点击和模型的轮次，而两边都以为是对方的问题。

补的是三条通路，**方向不同、缺一不可**：
  · 当场打断（闸门回执）—— 他还在写这一轮时就看得见
  · 读侧注解（`rejected_review_note`）—— 换个入口读那一章也兜得住
  · notice —— 他这一轮压根没去读那一章，下一轮开场白里照样知道

还有一条**刻意不做**的：不硬拦重提。作者随时可以改主意，替他挡掉同一处等于剥夺
他反悔的能力。留痕 + 告知就够。

测试形状说明：被拒记录与待审提案同住一个章目录、靠文件名前缀分家，
所以每个用例都要**同时**断言两边（只数一边看不出串台）。
"""

import asyncio
import importlib
from types import SimpleNamespace

import pytest

from app.api.endpoints import project as api
from app.langgraph_agent import notices
from app.services.chapter import change_task
from app.services.chapter.chapter_proposal import (
    MAX_REJECTED_PER_CHAPTER,
    PENDING_PREFIX,
    REJECTED_PREFIX,
    ChapterProposalStore,
    note_rejection,
    rejected_review_note,
)
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_text import body_of, render
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools

SESS = "sess_r3"
CID = "chapter_00001"
CHAPTER_REL = "chapters/chapter_00001_开局.md"
BODY = "他推开门，走进雨里。\n\n风很大，他裹紧了外套。"
AI_NEW = "他推开门，走进雨里。\n\n风很大，他攥紧了伞柄。"
ORIGINAL = render("开局", BODY)
AI_DRAFT_1 = "AI 写的开头。\n\n这一段谁也没动过。"
AUTHOR_TEXT = "作者自己补的开头。\n\n这一段谁也没动过。"


def call(coro):
    return asyncio.run(coro)


def prefixes(project, chapter_no):
    """这一章目录里各类记录的数量：{'prop': n, 'rej': m}

    直接数前缀而不是数 store 的返回值 —— 台账与视图若各错各的，只比返回值比不出来。
    """
    d = project / ".novelai" / "proposals" / f"chapter_{chapter_no:05d}"
    out = {"prop": 0, "rej": 0}
    if not d.is_dir():
        return out
    for p in d.iterdir():
        if p.name.startswith(PENDING_PREFIX):
            out["prop"] += 1
        elif p.name.startswith(REJECTED_PREFIX):
            out["rej"] += 1
    return out


def propose(project, chapter_no=1, old_body=BODY, new_body=AI_NEW, turn=(SESS, 1)):
    """直接往提案库放一份待审改动（不经闸门），夹具本身必须验活"""
    proposal = ChapterProposalStore(project).create(
        chapter_no,
        old_body,
        new_body,
        source_tool="edit_file",
        session_id=turn[0],
        turn_seq=turn[1],
    )
    assert proposal is not None and proposal.hunks, "夹具没能产出提案"
    return proposal


def edit(**kwargs):
    return asyncio.run(file_tools._edit_file_fn(**kwargs))


@pytest.fixture
def clock(monkeypatch):
    """单调递增的假钟。

    台账按 `rejected_at` 排序并据此裁剪，用真实 `time.time()` 时同一毫秒内的多次拒绝
    会撞成同一个数，"谁最旧"就变成随机的 —— 测出来的通过与否取决于机器速度。
    """
    import itertools

    import app.services.chapter.chapter_proposal as cp

    counter = itertools.count(1)
    monkeypatch.setattr(cp.time, "time", lambda: float(next(counter)))
    return counter


@pytest.fixture
def book(tmp_path, monkeypatch):
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    # 撤回会调度索引刷新，那一步在测试里会真起 LLM 提取；这里不关心它的结果
    from app.novel_services.data import story_state

    monkeypatch.setattr(
        story_state, "schedule_auto_update", lambda project, chapter_no, content: None
    )
    (tmp_path / "chapters").mkdir(parents=True)
    ChapterStore(tmp_path).create("开局", BODY)
    return tmp_path


# ==================== 台账本身 ====================


def test_rejection_leaves_a_record_and_clears_the_pending_one(book):
    """拒一次的净效果：待审少一份、被拒多一条，两个数同时动才算留痕"""
    p = propose(book)

    rejected, remaining = ChapterProposalStore(book).reject(1, p.id)

    assert rejected == 1 and remaining == 0
    assert ChapterProposalStore(book).list_pending(1) == []
    records = ChapterProposalStore(book).list_rejected(1)
    assert [r.id for r in records] == [p.id]
    assert records[0].rejected_at, "没有时刻就无法比较哪一次更近"
    assert prefixes(book, 1) == {"prop": 0, "rej": 1}


def test_pending_and_rejected_do_not_bleed_into_each_other(book):
    """前缀分家：待审的读不到被拒的，反之亦然。串台的后果是把拒掉的当成还等人点头"""
    a = propose(book)
    b = propose(book, new_body="他推开门，走进雨里。\n\n风很大，他把外套脱了。")
    ChapterProposalStore(book).reject(1, a.id)

    store = ChapterProposalStore(book)
    assert [p.id for p in store.list_pending(1)] == [b.id]
    assert [p.id for p in store.list_rejected(1)] == [a.id]
    assert store.count_pending_by_chapter() == {CID: 1}
    assert prefixes(book, 1) == {"prop": 1, "rej": 1}


def test_rejection_keeps_the_proposal_content_and_attribution(book):
    """记录里必须还认得出拒的是哪一处、属于哪次任务 —— 只留个章号等于没留"""
    p = propose(book)

    ChapterProposalStore(book).reject(1, p.id)

    record = ChapterProposalStore(book).list_rejected(1)[0]
    assert [h.id for h in record.hunks] == [h.id for h in p.hunks]
    assert record.session_id == SESS and record.turn_seq == 1
    assert record.is_rejected


def test_rejecting_one_hunk_records_only_that_one(book):
    """单处拒绝：记那一处，另两处照旧待审 —— 不许顺手把整份作废"""
    old3 = "第一段原话。\n\n第二段原话。\n\n第三段原话。"
    p = propose(
        book, old_body=old3,
        new_body="第一段换了。\n\n第二段换了。\n\n第三段换了。",
    )
    assert len(p.hunks) == 3

    rejected, remaining = ChapterProposalStore(book).reject(1, p.id, [p.hunks[1].id])

    assert rejected == 1 and remaining == 1
    record = ChapterProposalStore(book).list_rejected(1)[0]
    assert [h.id for h in record.hunks] == [p.hunks[1].id], "只该记作者点掉的那一处"
    left = ChapterProposalStore(book).get(1, p.id)
    assert [h.id for h in left.hunks] == [p.hunks[0].id, p.hunks[2].id]
    assert left.turn_seq == 1, "改写剩下的那一份时归属必须跟着走"


def test_same_hunk_rejected_twice_keeps_the_latest_timestamp(book, monkeypatch):
    """同一处被拒两次 ⇒ 台账上是**一个**条目、时间是最近那次。

    模型该当回事的是最新一句不要；而计成两条会让读侧注解报出 2 处，
    实际上盘上只有一处别重提。
    """
    import itertools

    import app.services.chapter.chapter_proposal as cp

    # 单调递增的钟：判的是"哪一次更近"，用真实时间戳会撞成同一个数而测不出反例
    counter = itertools.count(1)
    monkeypatch.setattr(cp.time, "time", lambda: float(next(counter)))

    first = propose(book)
    ChapterProposalStore(book).reject(1, first.id)
    second = propose(book)
    ChapterProposalStore(book).reject(1, second.id)

    records = ChapterProposalStore(book).list_rejected(1)
    assert len(records) == 2, "两份历史都还在盘上：这是台账，不是回收站"
    hid = first.hunks[0].id
    ids = ChapterProposalStore(book).rejected_hunk_ids(1)
    assert list(ids) == [hid], "同一处改动在台账上是一个条目，不是两个"
    assert ids[hid] == max(r.rejected_at for r in records)


def test_rejected_ledger_is_capped_per_chapter(book):
    """台账是提示不是审计日志：只留最近 N 条，超了从最旧丢"""
    store = ChapterProposalStore(book)
    for i in range(MAX_REJECTED_PER_CHAPTER + 5):
        p = propose(book, new_body=f"他推开门，走进雨里。\n\n风很大，第{i}次改法。")
        store.reject(1, p.id)

    records = store.list_rejected(1)
    assert len(records) == MAX_REJECTED_PER_CHAPTER
    assert f"第{MAX_REJECTED_PER_CHAPTER + 4}次改法" in records[-1].hunks[0].new[0]
    assert prefixes(book, 1)["rej"] == MAX_REJECTED_PER_CHAPTER, "盘上不许留孤儿文件"


def test_rejecting_an_unknown_proposal_records_nothing(book):
    rejected, remaining = ChapterProposalStore(book).reject(1, "prop_nope")

    assert rejected == 0 and remaining == 0
    assert ChapterProposalStore(book).list_rejected(1) == []
    assert prefixes(book, 1) == {"prop": 0, "rej": 0}


def test_a_corrupt_rejection_file_never_hides_the_rest(book):
    """一条坏记录不能带走整本台账：与待审侧同一口径（跳过并告警）。"""
    store = ChapterProposalStore(book)
    good = propose(book)
    store.reject(1, good.id)
    bad = next(p for p in (book / ".novelai" / "proposals" / CID).iterdir()
               if p.name.startswith(REJECTED_PREFIX))
    bad.write_text("{ 这不是 json", encoding="utf-8")
    propose(book, new_body="他推开门，走进雨里。\n\n风很大，另改一处。")
    newest = store.list_pending(1)[0]
    store.reject(1, newest.id)

    assert len(store.list_rejected(1)) == 1, "坏的那条跳过，好的那条必须还在"


# ==================== 回告通路 1：notice ====================


def test_note_rejection_lands_in_the_notice_log(book):
    """作者那一下点击不落在任何文件上 —— notice 是它唯一能让模型知道的路。"""
    note_rejection(book, 1, 3)

    records = notices.read_unconsumed_notices(book)
    assert len(records) == 1
    assert records[0]["op"] == "rejected"
    assert "3 处" in records[0]["summary"]
    assert "不要再提同一处" in records[0]["summary"]


def test_notice_names_a_path_the_model_can_actually_read(book):
    """路径必须是盘上真存在的那个文件名：给一个拼出来的名字，模型照读必然读不到，
    这条信息就会被它归进「这些通知不可信」那一堆。"""
    note_rejection(book, 1, 1)

    record = notices.read_unconsumed_notices(book)[0]
    assert record["path"] == CHAPTER_REL
    assert (book / record["path"]).is_file()


def test_notice_says_so_when_the_chapter_is_gone(book):
    """章已删（整体撤回路上就会遇到）：不许编一个假路径，也不许因此不发通知。"""
    ChapterStore(book).delete(1)

    note_rejection(book, 1, 2)

    record = notices.read_unconsumed_notices(book)[0]
    assert "文件已不在盘上" in record["path"]


def test_zero_rejections_says_nothing(book):
    """0 处还广播一条「作者拒绝了 0 处」，是把噪声当留痕。"""
    note_rejection(book, 1, 0)

    assert notices.read_unconsumed_notices(book) == []


def test_notice_failure_does_not_break_the_click(book, monkeypatch):
    """作者的点击已经生效了（提案确实摘掉），回告送不出去不该让端点回 500 ——
    但也不能装作什么都没发生。"""
    def boom(*a, **k):
        raise RuntimeError("磁盘只读")

    monkeypatch.setattr(notices, "append_notice", boom)

    note_rejection(book, 1, 2)  # 不抛即通过


# ==================== 回告通路 2：读侧注解 ====================


def test_read_note_names_the_count_and_tells_it_to_stop(book):
    p = propose(book)
    ChapterProposalStore(book).reject(1, p.id)

    note = rejected_review_note(book, 1, ORIGINAL)

    assert "已被作者拒绝" in note
    assert "1 处" in note
    assert "不要再提同一处" in note


def test_read_note_is_quiet_without_rejections(book):
    assert rejected_review_note(book, 1, ORIGINAL) == ""
    assert rejected_review_note(book, None, ORIGINAL) == ""


def test_read_note_does_not_recite_the_rejected_words(book):
    """被拒的措辞是作者明确不要的东西，把它原样送回上下文等于再递一次。"""
    p = propose(book)
    ChapterProposalStore(book).reject(1, p.id)

    note = rejected_review_note(book, 1, ORIGINAL)

    assert "他攥紧了伞柄" not in note, "只许报处数，不许复述被拒内容"


def test_read_note_expires_when_the_author_rewrote_that_paragraph(book):
    """作者后来把那段自己重写掉了 ⇒ 那一处永远落不了地，继续 nag 一句不存在的事实
    只会把注意力往错方向带。判据沿用 applicable_hunks，台账因此**自动过期**，
    不需要另设 TTL。"""
    p = propose(book)
    ChapterProposalStore(book).reject(1, p.id)
    assert rejected_review_note(book, 1, ORIGINAL), "夹具必须先证明注解出现过"

    rewritten = render("开局", "他推开门，走进雨里。\n\n风很大，他自己换了个说法。")

    assert rejected_review_note(book, 1, rewritten) == ""


def test_read_note_counts_places_not_ledger_rows(book):
    """同一处被拒两次，作者看到的还是 1 处 —— 报的是盘上有几处别重提，不是台账行数"""
    store = ChapterProposalStore(book)
    first = propose(book)
    store.reject(1, first.id)
    second = propose(book)
    store.reject(1, second.id)

    note = rejected_review_note(book, 1, ORIGINAL)

    assert "1 处" in note and "2 处" not in note


def test_read_file_carries_the_rejection_note(book):
    """注解必须真的挂在读路径上 —— 模型不会去查台账，它只读那一章。"""
    p = propose(book)
    ChapterProposalStore(book).reject(1, p.id)

    res = asyncio.run(file_tools._read_file_fn(file_path=CHAPTER_REL))

    assert "已被作者拒绝" in res.message
    assert res.data["content"], "注入只碰 message，正文仍是磁盘上那份"
    assert "他攥紧了伞柄" not in res.data["content"]


# ==================== 回告通路 3：闸门当场打断 ====================


def test_resubmitting_a_rejected_hunk_interrupts_right_there(book):
    """读侧那句是兜底，这一句才是正面打断：模型只有在提交成功的这一刻看得见
    被拒记录，才会当场换方向，而不是又花一轮读回来才想起来。"""
    first = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    call(api.post_chapter_proposal_reject(
        api.ProposalRejectRequest(chapter_id=CID, proposal_id=first.data["proposal_id"])
    ))

    again = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    assert again.success, "不硬拦：作者随时可以改主意，替他挡掉是夺他的反悔权"
    assert again.data["proposal_id"] != first.data["proposal_id"]
    assert "已经拒绝过" in again.message
    assert "说明理由问他要不要" in again.message


def test_a_different_wording_of_the_same_paragraph_is_not_a_repeat(book):
    """判据是 hunk.id（内容派生）⇒ 换个改法重写同一段**不算**重提。
    误伤的代价是让模型以为作者连自己没提过的东西都拒过。"""
    first = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    call(api.post_chapter_proposal_reject(
        api.ProposalRejectRequest(chapter_id=CID, proposal_id=first.data["proposal_id"])
    ))

    other = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他披上了雨衣")

    assert "已经拒绝过" not in other.message


def test_first_time_through_says_nothing_about_rejections(book):
    assert "已经拒绝过" not in edit(
        file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄"
    ).message


# ==================== 每个拒绝入口都得留痕（同一句话的多个产地） ====================


def test_reject_all_sends_one_notice_for_the_whole_chapter(book):
    """正文里那块「全撤回」：三份提案五个动作，但回告只有**一条**。

    逐份循环调 reject 会把一句话说成三条几乎一样的通知，正好灌满模型下一轮的
    注入额度（MAX_INJECT）—— 这个入口存在的意义就是把收尾收在一处。
    """
    store = ChapterProposalStore(book)
    ids = [
        propose(book, new_body=f"他推开门，走进雨里。\n\n风很大，改法{i}。").id
        for i in range(3)
    ]

    res = call(api.post_chapter_proposals_reject_all(
        api.ChapterScopeRequest(chapter_id=CID)
    ))

    assert res["proposals"] == 3 and res["rejected"] == 3
    assert store.list_pending(1) == []
    assert [r.id for r in sorted(store.list_rejected(1), key=lambda p: p.id)] == sorted(ids)
    sent = notices.read_unconsumed_notices(book)
    assert len(sent) == 1, f"一条按章的回告，实际发了 {len(sent)} 条：{sent}"
    assert "3 处" in sent[0]["summary"]


def test_reject_all_on_a_clean_chapter_says_nothing_and_writes_nothing(book):
    res = call(api.post_chapter_proposals_reject_all(
        api.ChapterScopeRequest(chapter_id=CID)
    ))

    assert res == {"success": True, "rejected": 0, "proposals": 0}
    assert ChapterProposalStore(book).list_rejected(1) == []
    assert notices.read_unconsumed_notices(book) == []
    assert body_of((book / CHAPTER_REL).read_text(encoding="utf-8")) == BODY


def test_reject_all_leaves_other_chapters_alone(book):
    """射程只到本章：别的章压着的待审改动与这次点击无关。"""
    ChapterStore(book).create("雨夜", BODY)
    mine = propose(book, 1).id
    theirs = propose(book, 2).id

    call(api.post_chapter_proposals_reject_all(
        api.ChapterScopeRequest(chapter_id=CID)
    ))

    store = ChapterProposalStore(book)
    assert store.list_pending(1) == []
    assert [p.id for p in store.list_pending(2)] == [theirs]
    assert store.list_rejected(2) == []
    assert [p.id for p in store.list_rejected(1)] == [mine]


def test_endpoint_reject_records_and_notifies(book):
    pid = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套",
               new_string="他攥紧了伞柄").data["proposal_id"]

    res = call(api.post_chapter_proposal_reject(
        api.ProposalRejectRequest(chapter_id=CID, proposal_id=pid)
    ))

    assert res["rejected"] == 1 and res["remaining"] == 0
    assert len(ChapterProposalStore(book).list_rejected(1)) == 1
    assert [n["op"] for n in notices.read_unconsumed_notices(book)] == ["rejected"]


def test_endpoint_drop_hunk_records_and_notifies(book):
    """✕ 与整份拒绝是同一个动作的两种范围，留痕不能只做体面那一个。"""
    pr = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])
    one = ChapterProposalStore(book).get(1, pr.data["proposal_id"]).hunks[0]

    call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
        chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_id=one.id
    )))

    records = ChapterProposalStore(book).list_rejected(1)
    assert [h.id for r in records for h in r.hunks] == [one.id]
    assert len(ChapterProposalStore(book).list_pending(1)) == 1, "另两处照旧待审"
    assert [n["op"] for n in notices.read_unconsumed_notices(book)] == ["rejected"]


def test_task_wide_discard_records_every_chapter_once(book):
    """整批「全不要」与逐处点 ✕ 是同一件事，同样必须留痕；
    而 notice 按章发 —— 连撤两章不该在下一轮上下文里灌进两条几乎一样的话。"""
    ChapterStore(book).create("雨夜", BODY)
    mine1 = propose(book, 1, turn=(SESS, 1)).id
    mine2 = propose(book, 2, turn=(SESS, 1)).id
    rival = propose(book, 1, new_body="他推开门，走进雨里。\n\n风很大，别的轮次改的。",
                    turn=(SESS, 9)).id

    res = change_task.discard_task_proposals(book, SESS, turn=1)

    assert sorted(res["dropped"]) == sorted([mine1, mine2])
    assert res["hunks"] == 2
    assert [p.id for p in ChapterProposalStore(book).list_all_pending()] == [rival]
    assert len(ChapterProposalStore(book).list_rejected(1)) == 1
    assert len(ChapterProposalStore(book).list_rejected(2)) == 1
    sent = notices.read_unconsumed_notices(book)
    assert len(sent) == 2, f"notice 按章发，一章一条：{sent}"
    assert all(n["op"] == "rejected" for n in sent)
    assert {n["path"] for n in sent} == {CHAPTER_REL, "chapters/chapter_00002_雨夜.md"}


def test_restore_branch_records_rejections_and_notifies(book):
    """改写过又撤的路径：待审项要留痕，因为它改的正文还在盘上、下一轮还读得到。"""
    ai_rewrite_1 = "AI 写的开头。\n\n这一段谁也没动过。"
    ChapterStore(book).save_content(
        1, ai_rewrite_1, force_version=True, version_source="pre_accept",
        version_attribution=(SESS, 1),
    )
    pid = propose(book, old_body=ai_rewrite_1,
                  new_body="AI 还想再改一次。\n\n这一段谁也没动过。",
                  turn=(SESS, 1)).id

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.dropped_proposals == [pid]
    assert len(ChapterProposalStore(book).list_rejected(1)) == 1
    # 整批撤回只发**一条** `rolled_back`，被拒的处数并进它，不再逐章发 `rejected`
    sent = notices.read_unconsumed_notices(book)
    assert [n["op"] for n in sent] == ["rolled_back"], f"{sent}"
    assert "1 处" in sent[0]["summary"] and "拒" in sent[0]["summary"]


def test_deleting_a_created_chapter_records_no_rejection_but_still_counts(book):
    """章已经不存在了，「别再提这一处」是给谁看的？所以 delete 分支**不写**被拒记录。
    但份数照样如实报出去，否则作者看到「丢弃 0 处」会以为那几处还留着。"""
    created = ChapterStore(book).create(
        "AI 的章", BODY, created_attribution=(SESS, 1)
    )
    pid = propose(book, created.chapter_no, old_body=BODY,
                  new_body="AI 想再改一处。\n\n再补一段。", turn=(SESS, 1)).id

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.deleted == [f"chapter_{created.chapter_no:05d}"]
    assert result.dropped_proposals == [pid]
    assert ChapterProposalStore(book).list_all_pending() == []
    assert prefixes(book, created.chapter_no) == {"prop": 0, "rej": 0}, \
        "删掉的章不留被拒记录，也不留任何待审文件"
    # 章没了 ⇒ 那条「该轮还留有 N 处待审被拒」的从句不该出现：它讲的是台账里
    # 的记录，而台账已经被 purge 清干净了，留着就是在断言一件撑不住的事实。
    sent = notices.read_unconsumed_notices(book)
    assert [n["op"] for n in sent] == ["rolled_back"], "撤回本身照样要回告"
    assert "处" not in sent[0]["summary"], f"不该报被拒处数：{sent[0]['summary']}"


def test_unconfirmed_chapter_records_nothing_at_all(book):
    """作者还没决定要不要退这一章 ⇒ 待审项、台账、notice 三样都不许动。
    在还没点头之前就替他拒掉，比不撤更糟。"""
    ChapterStore(book).save_content(
        1, AI_DRAFT_1, force_version=True, version_source="pre_accept",
        version_attribution=(SESS, 1),
    )
    ChapterStore(book).save_content(1, AUTHOR_TEXT, force_version=True)
    pid = propose(book, old_body=AUTHOR_TEXT,
                  new_body="AI 还想改。\n\n这一段谁也没动过。", turn=(SESS, 1)).id

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.unconfirmed == [CID]
    assert result.dropped_proposals == []
    assert [p.id for p in ChapterProposalStore(book).list_all_pending()] == [pid]
    assert ChapterProposalStore(book).list_rejected(1) == []
    assert notices.read_unconsumed_notices(book) == []


AI_DRAFT_1 = "AI 写的开头。\n\n这一段谁也没动过。"
AUTHOR_TEXT = "作者自己补的开头。\n\n这一段谁也没动过。"


# ==================== 删章清目录（幽灵计数） ====================


def test_deleting_a_chapter_clears_its_whole_proposal_dir(book):
    """编号永不复用 ⇒ 删掉的章再没有界面能打开它。目录留在盘上就是
    「角标挂着、点进去是空的」，而且再也清不掉。"""
    propose(book)
    p2 = propose(book, new_body="他推开门，走进雨里。\n\n风很大，他把外套脱了。")
    ChapterProposalStore(book).reject(1, p2.id)
    assert prefixes(book, 1) == {"prop": 1, "rej": 1}

    ChapterStore(book).delete(1)

    store = ChapterProposalStore(book)
    assert store.list_pending(1) == [] and store.list_rejected(1) == []
    assert store.count_pending_by_chapter() == {}, "全书总览不许留下无人能处理的角标"
    assert not (book / ".novelai" / "proposals" / CID).exists()


def test_purge_is_quiet_for_a_chapter_that_never_had_any(book):
    """没有目录时返回 False 而不是造一个空目录出来。"""
    assert ChapterProposalStore(book).purge_chapter(1) is False
    assert not (book / ".novelai" / "proposals" / CID).exists()


# ==================== task_done 的措辞 ====================


def tc(name, **kw):
    return {"name": name, "success": True, **kw}


def test_summarize_counts_a_gated_write_as_pending_not_landed():
    from app.langgraph_agent.nodes.agent_node import summarize_turn_writes

    assert summarize_turn_writes([tc("write_file", gated=True)]) == {"gated": 1, "written": 0}
    assert summarize_turn_writes([tc("write_file", gated=False)]) == {"gated": 0, "written": 1}
    assert summarize_turn_writes([
        tc("edit_file", gated=True), tc("edit_file", gated=False),
    ]) == {"gated": 1, "written": 1}


def test_summarize_ignores_reads_and_failures():
    """读文件既没写盘也没提提案；失败的那一次两种下落都不算。
    把 read_file 数进来会让「本轮 3 次全部待审」变成一句假话。"""
    from app.langgraph_agent.nodes.agent_node import summarize_turn_writes

    assert summarize_turn_writes([
        tc("read_file"), tc("grep"), tc("glob"),
    ]) == {"gated": 0, "written": 0}
    assert summarize_turn_writes([
        {"name": "write_file", "success": False, "gated": True},
    ]) == {"gated": 0, "written": 0}


def test_write_tool_without_a_gated_key_is_counted_as_landed():
    """缺键按没被扣算：这条判据只在闸门命中时才需要为真，
    默认成待审会让每一个非章节写入都谎报一次稿子没动。"""
    from app.langgraph_agent.nodes.agent_node import summarize_turn_writes

    assert summarize_turn_writes([tc("create_chapter")]) == {"gated": 0, "written": 1}


def _resp(content="", tool_calls=None):
    return SimpleNamespace(
        content=content, finish_reason="stop", tool_calls=tool_calls,
        reasoning_content="",
    )


class _ScriptedLLM:
    def __init__(self, script):
        self._script = list(script)

    async def stream_chat_with_tools(self, messages=None, tools=None, result=None, **kwargs):
        resp = self._script.pop(0) if self._script else _resp(content="收尾")
        if result is not None:
            result.fill(resp)
        if resp.content:
            yield "#content" + resp.content

    async def chat(self, *args, **kwargs):
        return SimpleNamespace(content="")


def run_turn_with(project, monkeypatch, script, user_input="干活"):
    """按脚本驱动**真实的一整个回合**（agent_node 主循环 + 真实工具），返回收尾正文。

    这三条判据（闸门旗标 → tool_calls_log → task_done 措辞）分散在三个函数里，
    任何一处单独写个假账都能骗过单元级断言，所以这里只能整回合跑。
    """
    from app.langgraph_agent.run_context import AgentRunContext
    from app.langgraph_agent.state import create_initial_state, NovelContext
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    an = importlib.import_module("app.langgraph_agent.nodes.agent_node")
    auto_load_tools()
    assert get_tool_registry()._tools, "工具没装填，这一整组断言就成了恒真"

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM(script))

    async def go():
        async with AgentRunContext(session_id=SESS, project_path=project):
            state = create_initial_state(
                user_input=user_input, user_id="u", session_id=SESS,
                context=NovelContext(user_id="u"),
            )
            return await an.agent_node(state, None)

    return asyncio.run(go())["core"].get("final_output", "")


def test_pending_only_turn_cannot_declare_task_done_plainly(book, monkeypatch):
    """🔴 整条链最容易骗人的一处：task_done 的产物校验只看「章节文件存在且非空」，
    而**提案根本不写盘** —— 文件当然存在且非空。于是校验放它过了，模型理直气壮
    宣布任务完成，作者的稿子一个字没变。

    这里走真实一回合：一次 edit_file 被闸门扣住 → 模型宣布完成 → 收尾必须带一行实话。
    """
    answer = run_turn_with(book, monkeypatch, [
        _resp("我把结尾那句改得更有力了", [
            SimpleNamespace(id="c1", name="edit_file", arguments={
                "file_path": CHAPTER_REL,
                "old_string": "他裹紧了外套",
                "new_string": "他攥紧了伞柄",
            }),
        ]),
        _resp("第1章已按你的要求改好，任务完成。", [
            SimpleNamespace(id="c2", name="task_done", arguments={}),
        ]),
    ])

    assert "全部停在待审" in answer, "任务完成那四个字不许在稿子没变时被单独读到"
    assert "一个字都没有改变" in answer
    assert (book / CHAPTER_REL).read_text(encoding="utf-8") == ORIGINAL
    assert len(ChapterProposalStore(book).list_pending(1)) == 1


def test_a_real_write_still_gets_a_clean_task_done(book, monkeypatch):
    """反向也要锁：真落盘的一轮不许被系统补记污染，否则这条提示几天就会被当成噪声忽略。"""
    answer = run_turn_with(book, monkeypatch, [
        _resp("新建一章", [
            SimpleNamespace(id="c1", name="create_chapter", arguments={
                "title": "雨夜", "content": "新章正文一段。",
            }),
        ]),
        _resp("第二章已经建好了，任务完成。", [
            SimpleNamespace(id="c2", name="task_done", arguments={}),
        ]),
    ])

    assert "全部停在待审" not in answer
    assert "新章正文一段。" in (book / "chapters" / "chapter_00002_雨夜.md").read_text(
        encoding="utf-8"
    )


def test_a_mixed_turn_does_not_claim_everything_is_pending(book, monkeypatch):
    """一部分真的落盘、一部分停在待审 ⇒ 那句"全部停在待审"就是假话。
    一句说错的诚实话比没有这句话更糟：作者从此不信任何一行系统补记。"""
    answer = run_turn_with(book, monkeypatch, [
        _resp("先新建一章", [
            SimpleNamespace(id="c1", name="create_chapter", arguments={
                "title": "雨夜", "content": "新章正文一段。",
            }),
        ]),
        _resp("再改一句旧章", [
            SimpleNamespace(id="c2", name="edit_file", arguments={
                "file_path": CHAPTER_REL,
                "old_string": "他裹紧了外套",
                "new_string": "他攥紧了伞柄",
            }),
        ]),
        _resp("都处理好了，任务完成。", [
            SimpleNamespace(id="c3", name="task_done", arguments={}),
        ]),
    ])

    assert "全部停在待审" not in answer
    assert "新章正文一段。" in (book / "chapters" / "chapter_00002_雨夜.md").read_text(
        encoding="utf-8"
    ), "这一轮确实往盘上写了东西"


def test_the_gate_has_exactly_one_producer():
    """封条：闸门判据（"这一次写入被扣成待审了"）在 agent_node 里只能算一次。
    两处各判一次，迟早出现「日志说没扣、行为说扣了」的分歧 ——
    与本轮在根治的「同一事实两份来源」是同一个病灶。

    数的是**赋值里真的读了判据材料**的那些（`proposal_id` / `PROPOSAL_MARKER`），
    不是数变量名：`summarize_turn_writes` 里那个同名计数器读的是已经算好的旗标，
    它恰恰是"只有一处产地"这句话要保护的东西。
    """
    import ast
    import sys
    from pathlib import Path

    importlib.import_module("app.langgraph_agent.nodes.agent_node")
    # 不能 `import ... .agent_node as m` 拿模块：nodes/__init__ 把同名属性重绑成了那个
    # 函数（test_agent_failure_path 里有同款注释），只能从 sys.modules 取真模块。
    path = Path(sys.modules["app.langgraph_agent.nodes.agent_node"].__file__)
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    producers = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(t, ast.Name) and t.id == "gated" for t in node.targets
        )
        and any(
            k in (ast.get_source_segment(src, node.value) or "")
            for k in ("proposal_id", "PROPOSAL_MARKER")
        )
    ]
    assert len(producers) == 1, f"闸门判据有 {len(producers)} 处产地：{producers}"

"""退回要回告（R3 闭环）—— 「作者把这些处换回了原文」必须留下一件事实。

⚠️ 2026-11-10 语义翻面：触发者从"作者拒绝一份从未生效的提案"变成"**作者退回已经生效的改动**"。
机制本身依然有价值，而且理由更硬了：一次退回与"AI 根本没提过"在磁盘上**仍然**完全同形
（都是原文），不回告的话模型下一轮只会原地再改一遍、作者原地再退一次 —— 烧的是作者的点击
和模型的轮次，而两边都以为是对方的问题。

补的是**两条**通路，方向不同、缺一不可：
  · 读侧注解（`rejected_review_note`）—— 换个入口读那一章也兜得住
  · notice —— 他这一轮压根没去读那一章，下一轮开场白里照样知道

**删掉的第三条通路**（旧文件里的"回告通路 3：闸门当场打断"，三条用例
`test_resubmitting_a_rejected_hunk_interrupts_right_there` /
`test_a_different_wording_of_the_same_paragraph_is_not_a_repeat` /
`test_first_time_through_says_nothing_about_rejections`）：闸门没了 ⇒ 回执只剩一句
"✅ 已编辑" ⇒ **没有任何那一刻**能让模型当场读到"这一处作者退过"。新语义下也不再需要那个
能力：AI 写回去的东西照样落盘、照样记一条账，作者当场就能再退一次并且看得见它 ——
"让模型在提交成功的这一刻知道这处被拒过"买的是"别白写"，而今天没有一次写入是白的。
判据方向也换了：旧注解那句"被拒改动的那段原话还在正文里"在新语义下正好说反，
现在问的是 `reverted_change_is_live`（AI 那一版已不在正文里、且原文又回来了）。
⚠️ **那段论证漏了一件事，2026-12-01 由本文件末尾那一组补上**（`ARCHITECTURE.md` N67）：
它只问"这次写入白不白"，没问"谁知道这是第几遍"。而读侧那三处信号（本文件的
`rejected_review_note`、台账段、审阅总览）判的都是**退回仍然生效** ——
重提恰恰把 AI 那一版写回正文，让那条判据当场变假 ⇒ **最该响的那一刻三处一起静音**。
所以通路 3 以**非拦截**的形状回来了：`revert_recurrence_note` 挂在写正文回执尾部。

还有一条**刻意不做**的，今天仍然成立：不硬拦重提。作者随时可以改主意，
替他挡掉同一处等于剥夺他反悔的能力。留痕 + 当场告知就够。

测试形状说明：被拒记录与未处置账目同住一个章目录、靠文件名前缀分家，所以每个用例都要
**同时**断言两边（只数一边看不出串台）。夹具 `land()` 必须**先写盘再记账** —— 只记账不写盘
造的是一条指向"盘上不存在的内容"的假账，本文件的断言全走在读侧判据上（读的就是此刻盘上的
正文），假账会在读的那一刻被摘光。
"""

import asyncio
import importlib
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.api.endpoints import project as api
from app.langgraph_agent import notices
from app.services.chapter import change_task
from app.services.chapter.chapter_proposal import (
    INVALIDATED_PREFIX,
    MAX_REJECTED_PER_CHAPTER,
    PENDING_PREFIX,
    REJECTED_PREFIX,
    ChapterProposalStore,
    hunk_is_applicable,
    note_rejection,
    pending_review_note,
    rejected_review_note,
    revert_recurrence_note,
    reverted_change_is_live,
)
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_text import body_of, render
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools

SESS = "sess_r3"
CID = "chapter_00001"
CHAPTER_REL = "chapters/chapter_00001_开局.md"

P1 = "他推开门，走进雨里。"
P2 = "风很大，他裹紧了外套。"
P3 = "石棺内侧刻着一行不该存在的字。"
P4 = "他没有回头看。"
BODY = f"{P1}\n\n{P2}\n\n{P3}\n\n{P4}"
ORIGINAL = render("开局", BODY)

A1 = "他侧身让开，门轴响得刺耳。"
A2 = "风很大，他攥紧了伞柄。"
A3 = "棺盖上贴着一枚崭新的封条。"
A4 = "他一次也没有回头看。"
AI_NEW = f"{P1}\n\n{A2}\n\n{P3}\n\n{P4}"          # 只改第二段 ⇒ 一份账、一处
AI_HEAD = f"{A1}\n\n{P2}\n\n{P3}\n\n{P4}"         # 只改第一段
AI_TWO = f"{A1}\n\n{A2}\n\n{P3}\n\n{P4}"          # 改前两段 ⇒ 一份账、两处
AI_THREE = f"{A1}\n\n{A2}\n\n{A3}\n\n{P4}"        # 改前三段 ⇒ 一份账、三处

AI_DRAFT_1 = "AI 写的开头。\n\n这一段谁也没动过。"
AI_DRAFT_2 = "AI 后来又想改的开头。\n\n这一段谁也没动过。"
AUTHOR_TEXT = "作者自己补的开头。\n\n这一段谁也没动过。"


def call(coro):
    return asyncio.run(coro)


def prefixes(project, chapter_no):
    """这一章目录里各类记录的数量：{'prop': n, 'rej': m, 'inv': k}

    直接数前缀而不是数 store 的返回值 —— 台账与视图若各错各的，只比返回值比不出来。
    三类都必须数：漏掉 `inv_` 之后，一个多出来的失效记录在这些断言里是**隐身**的，
    而那正是本文件那条串台判据要去抓的东西。
    """
    d = project / ".novelai" / "proposals" / f"chapter_{chapter_no:05d}"
    out = {"prop": 0, "rej": 0, "inv": 0}
    if not d.is_dir():
        return out
    for p in d.iterdir():
        if p.name.startswith(PENDING_PREFIX):
            out["prop"] += 1
        elif p.name.startswith(REJECTED_PREFIX):
            out["rej"] += 1
        elif p.name.startswith(INVALIDATED_PREFIX):
            out["inv"] += 1
    return out


def text_of(project, chapter_no) -> str:
    """这一章此刻在盘上的正文（不含 H1）—— 所有判据读的就是它。"""
    entry = ChapterStore(project).index.by_no(chapter_no)
    assert entry is not None, f"第{chapter_no}章不在盘上"
    return body_of(entry.path.read_text(encoding="utf-8"))


def land(project, landed_body, chapter_no=1, turn=(SESS, 1), source_tool="edit_file"):
    """AI 把这一章**真的落盘成了** `landed_body`，并留下一条未处置账目。

    先写盘、再记账 —— 生产代码就是这个顺序（`file_tools._note_chapter_change` 挂在
    `os.replace` 之后）。快照带上归属（哪条会话第几轮），任务级撤回才认得出这一笔。
    """
    session_id, turn_seq = turn
    prev_body = text_of(project, chapter_no)
    if landed_body != prev_body:
        ChapterStore(project).save_content(
            chapter_no, landed_body, force_version=True,
            version_source="pre_edit_backup",
            version_attribution=(session_id, turn_seq),
        )
    proposal = ChapterProposalStore(project).record_landed_change(
        chapter_no,
        prev_body=prev_body,
        landed_body=landed_body,
        source_tool=source_tool,
        session_id=session_id,
        turn_seq=turn_seq,
    )
    assert proposal is not None and proposal.hunks, "夹具没能产出一条账目（改前改后一模一样？）"
    return proposal


def revert(project, proposal_id, chapter_no=1, hunk_ids=None):
    """作者点「退回」：`POST /chapter/proposals/apply`（唯一会写盘的处置入口）。"""
    return call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
        chapter_id=f"chapter_{chapter_no:05d}", proposal_id=proposal_id,
        hunk_ids=hunk_ids,
    )))


def revert_whole(project, proposal_id, chapter_no=1):
    """作者点「退回整份」：`POST /chapter/proposals/reject`（同样真的写盘）。"""
    return call(api.post_chapter_proposal_reject(api.ProposalRejectRequest(
        chapter_id=f"chapter_{chapter_no:05d}", proposal_id=proposal_id,
    )))


@pytest.fixture
def clock(monkeypatch):
    """单调递增的假钟。

    台账按 `rejected_at` 排序并据此裁剪，用真实 `time.time()` 时同一毫秒内的多次退回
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
    # 退回会调度索引刷新，那一步在测试里会真起 LLM 提取；这里不关心它的结果
    from app.novel_services.data import story_state

    monkeypatch.setattr(
        story_state, "schedule_auto_update", lambda project, chapter_no, content: None
    )
    (tmp_path / "chapters").mkdir(parents=True)
    ChapterStore(tmp_path).create("开局", BODY)
    return tmp_path


# ==================== 台账本身 ====================


def test_reverting_leaves_a_record_clears_the_account_and_the_disk(book):
    """退一次的净效果：账少一份、被拒多一条，**而且正文真的换回了原文**。

    旧语义只需要前两个数同时动就算留痕（磁盘本来就没动过）。今天三个都得动：
    只销账不退稿 = 界面写着"已拒绝"而稿子里满是作者刚说不要的那版文字。
    """
    p = land(book, AI_NEW)

    res = revert_whole(book, p.id)

    assert res["rejected"] == 1 and res["remaining"] == 0
    store = ChapterProposalStore(book)
    assert store.list_pending(1) == []
    records = store.list_rejected(1)
    assert [r.id for r in records] == [p.id]
    assert records[0].rejected_at, "没有时刻就无法比较哪一次更近"
    assert prefixes(book, 1) == {"prop": 0, "rej": 1, "inv": 0}
    assert text_of(book, 1) == BODY, "退回之后盘上必须就是作者原来那一版"


def test_pending_and_rejected_do_not_bleed_into_each_other(book):
    """前缀分家：未处置的读不到被退的，反之亦然。串台的后果是把退掉的当成还等人处置。

    2026-12-01 起这条要盖三类：`inv_` 混进 `prop_` 比前两类的串台更阴 —— 那处改动
    早就退不回去了，却还占着作者界面一个点了没反应的角标。
    """
    a = land(book, AI_NEW)
    revert_whole(book, a.id)
    b = land(book, f"{P1}\n\n风很大，他把外套脱了。\n\n{P3}\n\n{P4}")
    c = land(book, f"{P1}\n\n{A3}\n\n{P3}\n\n{P4}")      # 把 b 那段整段盖掉 ⇒ b 那处失效

    store = ChapterProposalStore(book)
    assert [p.id for p in store.list_pending(1)] == [c.id]
    assert [p.id for p in store.list_rejected(1)] == [a.id]
    assert [r.proposal_id for r in store.list_invalidated(1)] == [b.id]
    assert store.count_pending_by_chapter() == {CID: 1}
    assert prefixes(book, 1) == {"prop": 1, "rej": 1, "inv": 1}


def test_rejection_keeps_the_account_content_and_attribution(book):
    """记录里必须还认得出退的是哪一处、属于哪次任务 —— 只留个章号等于没留"""
    p = land(book, AI_NEW)

    revert_whole(book, p.id)

    record = ChapterProposalStore(book).list_rejected(1)[0]
    assert [h.id for h in record.hunks] == [h.id for h in p.hunks]
    assert record.hunks[0].old == (A2,), "记的就是被退掉的那一版（AI 的字）"
    assert record.session_id == SESS and record.turn_seq == 1
    assert record.is_rejected


def test_reverting_one_hunk_records_only_that_one(book):
    """单处退回：记那一处，另两处照旧挂着 —— 不许顺手把整份作废"""
    p = land(book, AI_THREE)
    assert len(p.hunks) == 3

    res = revert(book, p.id, hunk_ids=[p.hunks[1].id])

    assert res["applied"] == 1 and res["remaining"] == 1
    record = ChapterProposalStore(book).list_rejected(1)[0]
    assert [h.id for h in record.hunks] == [p.hunks[1].id], "只该记作者点退的那一处"
    left = ChapterProposalStore(book).get(1, p.id)
    assert [h.id for h in left.hunks] == [p.hunks[0].id, p.hunks[2].id]
    assert left.turn_seq == 1, "改写剩下的那一份时归属必须跟着走"


def test_the_same_hunk_reverted_twice_stays_two_rows_of_history(book, clock):
    """同一处被退两遍 ⇒ 台账上是**两条**历史，时间是各自的（这是台账，不是回收站）。

    旧语义里"重提"要绕过闸门才发生；新语义下它就是 R3 那个循环本身：作者退完，AI 不听，
    把同一版又写回正文（照样落盘、照样记一条新账），作者再退一次。
    读侧只报**处数**而不是行数，见 `test_read_note_counts_places_not_ledger_rows`。
    """
    first = land(book, AI_NEW)
    revert_whole(book, first.id)
    second = land(book, AI_NEW)
    revert_whole(book, second.id)

    records = ChapterProposalStore(book).list_rejected(1)
    assert len(records) == 2, "两份历史都必须在盘上：裁剪只看新旧，不看是不是同一处"
    assert first.hunks[0].id == second.hunks[0].id, "内容算出的 id：同一处改动就是同一个身份"
    assert [r.rejected_at for r in records] == sorted(r.rejected_at for r in records)
    assert records[-1].rejected_at == max(r.rejected_at for r in records)


def test_rejected_ledger_is_capped_per_chapter(book, clock):
    """台账是提示不是审计日志：只留最近 N 条，超了从最旧丢"""
    store = ChapterProposalStore(book)
    for i in range(MAX_REJECTED_PER_CHAPTER + 5):
        p = land(book, f"{P1}\n\n风很大，第{i}次改法。\n\n{P3}\n\n{P4}")
        revert_whole(book, p.id)

    records = store.list_rejected(1)
    assert len(records) == MAX_REJECTED_PER_CHAPTER
    assert f"第{MAX_REJECTED_PER_CHAPTER + 4}次改法" in records[-1].hunks[0].old[0], \
        "`old` 装的才是 AI 那一版（退回目标在 `new`）"
    assert prefixes(book, 1)["rej"] == MAX_REJECTED_PER_CHAPTER, "盘上不许留孤儿文件"


def test_reverting_an_unknown_account_records_nothing(book):
    rejected, remaining = ChapterProposalStore(book).reject(1, "prop_nope")

    assert rejected == 0 and remaining == 0
    assert ChapterProposalStore(book).list_rejected(1) == []
    assert prefixes(book, 1) == {"prop": 0, "rej": 0, "inv": 0}


def test_a_corrupt_rejection_file_never_hides_the_rest(book):
    """一条坏记录不能带走整本台账：与未处置侧同一口径（跳过并告警）。"""
    store = ChapterProposalStore(book)
    good = land(book, AI_NEW)
    revert_whole(book, good.id)
    bad = next(p for p in (book / ".novelai" / "proposals" / CID).iterdir()
               if p.name.startswith(REJECTED_PREFIX))
    bad.write_text("{ 这不是 json", encoding="utf-8")
    newest = land(book, AI_HEAD)
    revert_whole(book, newest.id)

    assert len(store.list_rejected(1)) == 1, "坏的那条跳过，好的那条必须还在"


# ==================== 回告通路 1：notice ====================


def test_note_rejection_lands_in_the_notice_log(book):
    """作者那一下点击不落在任何文件上 —— notice 是它唯一能让模型知道的路。"""
    note_rejection(book, 1, 3)

    records = notices.read_unconsumed_notices(book)
    assert len(records) == 1
    assert records[0]["op"] == "rejected", "键名是既有的事件契约，本轮只改含义不改名"
    assert "3 处" in records[0]["summary"]
    assert "不要再把它们改回去" in records[0]["summary"]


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
    """0 处还广播一条「作者退回了 0 处」，是把噪声当留痕。"""
    note_rejection(book, 1, 0)

    assert notices.read_unconsumed_notices(book) == []


def test_notice_failure_does_not_break_the_click(book, monkeypatch):
    """作者的点击已经生效了（正文已换回原文），回告送不出去不该让端点回 500 ——
    但也不能装作什么都没发生。"""
    def boom(*a, **k):
        raise RuntimeError("磁盘只读")

    monkeypatch.setattr(notices, "append_notice", boom)

    note_rejection(book, 1, 2)  # 不抛即通过


# ==================== 回告通路 2：读侧注解 ====================


def test_the_note_is_loud_the_moment_the_author_reverts(book):
    """🔴 判据方向的第一面：作者**刚刚**退完的那一刻，注解必须还在 nag。

    旧判据用的是 `applicable_hunks`（"现文还能不能在正文里定位"）。被退掉的那一处恰好
    再也定位不上 —— 沿用它会在最该提醒模型"这一处作者已经退了"的那一刻闭嘴。
    新判据 `reverted_change_is_live` 问的是退回**发生过没有**：AI 那一版已不在正文里，
    且原文又回来了。
    """
    p = land(book, AI_NEW)

    revert_whole(book, p.id)

    note = rejected_review_note(book, 1, ORIGINAL)
    assert "已被作者撤销原文" in note, "措辞说的是正文已被换回去，不是旧那句「已被作者拒绝」"
    assert "1 处" in note and "不要再把它们改回去" in note
    assert hunk_is_applicable(p.hunks[0], BODY) is False, "旧判据在这里恰好判成过期"
    assert reverted_change_is_live(p.hunks[0], BODY) is True


def test_the_note_goes_quiet_when_the_ai_writes_that_version_back(book):
    """🔴 判据方向的反面：AI 又把那一版写回正文 ⇒ 那一笔"作者退过"不再算账。

    盘上此刻躺着的就是 AI 那一版，"别再把它改回去"讲的是一件正文里不存在的事实；
    而它已经改头换面成**一条新的未处置账目**（该说的是那句"作者还没处置"）。
    """
    p = land(book, AI_NEW)
    revert_whole(book, p.id)
    assert rejected_review_note(book, 1, ORIGINAL), "夹具必须先证明 nag 出现过"

    again = land(book, AI_NEW)

    assert rejected_review_note(book, 1, render("开局", AI_NEW)) == ""
    assert "1 份" in pending_review_note(book, 1, render("开局", AI_NEW)), \
        "同一处改动换了身份：从「作者已退回」变成「作者尚未处置」"
    assert again.hunks[0].id == p.hunks[0].id, "id 认内容不认来历：这就是那一处"


def test_read_note_is_quiet_without_rejections(book):
    assert rejected_review_note(book, 1, ORIGINAL) == ""
    assert rejected_review_note(book, None, ORIGINAL) == ""


def test_read_note_does_not_recite_the_reverted_words(book):
    """被退回的措辞是 AI 写的、作者明确不要的东西，把它原样送回上下文等于再递一次。"""
    p = land(book, AI_NEW)
    revert_whole(book, p.id)

    note = rejected_review_note(book, 1, ORIGINAL)

    assert A2.split("，")[1] not in note, "只许报处数，不许复述被退回的内容"
    assert p.hunks[0].old[0] not in note


def test_read_note_expires_when_the_author_rewrote_that_paragraph(book):
    """作者后来把那段自己整个重写掉了 ⇒ 两侧都不在正文里，继续 nag 一句不存在的事实
    只会把注意力往错方向带。`reverted_change_is_live` 顺带让台账**自动过期**，
    不需要另设 TTL（旧版这里沿用 `applicable_hunks`，方向恰好相反）。"""
    p = land(book, AI_NEW)
    revert_whole(book, p.id)
    assert rejected_review_note(book, 1, ORIGINAL), "夹具必须先证明注解出现过"

    rewritten = render("开局", f"{P1}\n\n风很大，他自己换了个说法。\n\n{P3}\n\n{P4}")

    assert rejected_review_note(book, 1, rewritten) == ""


def test_read_note_counts_places_not_ledger_rows(book):
    """同一处被退两次，作者看到的还是 1 处 —— 报的是盘上有几处别再去动，不是台账行数"""
    first = land(book, AI_NEW)
    revert_whole(book, first.id)
    second = land(book, AI_NEW)
    revert_whole(book, second.id)

    note = rejected_review_note(book, 1, ORIGINAL)

    assert "1 处" in note and "2 处" not in note


def test_read_file_carries_the_rejection_note(book):
    """注解必须真的挂在读路径上 —— 模型不会去查台账，它只读那一章。"""
    p = land(book, AI_NEW)
    revert_whole(book, p.id)

    res = asyncio.run(file_tools._read_file_fn(file_path=CHAPTER_REL))

    assert "已被作者撤销原文" in res.message
    assert res.data["content"], "注入只碰 message，正文仍是磁盘上那份"
    assert A2 not in res.data["content"], "退回之后盘上就是原文，AI 那一版不该还留着"


# ==================== 每个退回入口都得留痕（同一句话的多个产地） ====================


def test_reject_all_sends_one_notice_for_the_whole_chapter(book):
    """正文顶栏那块「全部撤销」：三份账五个动作，但回告只有**一条**。

    逐份循环调 reject 会把一句话说成三条几乎一样的通知，正好灌满模型下一轮的
    注入额度（MAX_INJECT）—— 这个入口存在的意义就是把收尾收在一处。
    """
    store = ChapterProposalStore(book)
    ids = [
        land(book, landed).id
        for landed in (AI_HEAD, AI_TWO, AI_THREE)      # 三处改动落在三个不同段落上
    ]

    res = call(api.post_chapter_proposals_reject_all(api.ChapterScopeRequest(chapter_id=CID)))

    assert res["proposals"] == 3 and res["rejected"] == 3
    assert res["blocked"] == 0 and res["remaining"] == 0, "三处都退得回去，没有一份卡住"
    assert store.list_pending(1) == []
    assert [r.id for r in sorted(store.list_rejected(1), key=lambda p: p.id)] == sorted(ids)
    assert text_of(book, 1) == BODY, "「全撤回」必须真的把稿子退回原文，不是只清账"
    sent = notices.read_unconsumed_notices(book)
    assert len(sent) == 1, f"一条按章的回告，实际发了 {len(sent)} 条：{sent}"
    assert "3 处" in sent[0]["summary"]


def test_reject_all_on_a_clean_chapter_says_nothing_and_writes_nothing(book):
    res = call(api.post_chapter_proposals_reject_all(
        api.ChapterScopeRequest(chapter_id=CID)
    ))

    assert res == {
        "success": True, "rejected": 0, "proposals": 0, "blocked": 0, "remaining": 0,
        "message": "这一章没有未处置的改动，正文一个字没动。",
    }
    assert ChapterProposalStore(book).list_rejected(1) == []
    assert notices.read_unconsumed_notices(book) == []
    assert text_of(book, 1) == BODY


def test_reject_all_leaves_other_chapters_alone(book):
    """射程只到本章：别的章压着的未处置改动与这次点击无关。"""
    ChapterStore(book).create("雨夜", BODY)
    mine = land(book, AI_NEW, 1).id
    theirs = land(book, AI_NEW, 2).id

    call(api.post_chapter_proposals_reject_all(api.ChapterScopeRequest(chapter_id=CID)))

    store = ChapterProposalStore(book)
    assert store.list_pending(1) == []
    assert [p.id for p in store.list_pending(2)] == [theirs]
    assert store.list_rejected(2) == []
    assert [p.id for p in store.list_rejected(1)] == [mine]
    assert text_of(book, 2) == AI_NEW, "第 2 章的正文一个字都不许被这次点击动到"


def test_endpoint_reject_records_and_notifies(book):
    p = land(book, AI_NEW)

    res = call(api.post_chapter_proposal_reject(
        api.ProposalRejectRequest(chapter_id=CID, proposal_id=p.id)
    ))

    assert res["rejected"] == 1 and res["remaining"] == 0
    assert len(ChapterProposalStore(book).list_rejected(1)) == 1
    assert [n["op"] for n in notices.read_unconsumed_notices(book)] == ["rejected"]


def test_accepting_a_hunk_records_no_rejection_and_sends_no_notice(book):
    """「收下」（`drop-hunk`）**既不写正文、也不记被拒台账、也不发 notice**。

    这条必须有专门用例：旧实现把 drop-hunk 顺手记一笔 reject，于是模型下一轮读到
    "这一处作者不要"，而作者刚刚说的是"要"—— 方向完全相反的谎。更糟的是它会主动去把
    作者刚收下的文字再改一遍，那一次动手的是它，不是作者的点击。
    """
    p = land(book, AI_TWO)
    first, second = p.hunks
    before = text_of(book, 1)

    res = call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
        chapter_id=CID, proposal_id=p.id, hunk_id=first.id
    )))

    assert res["remaining"] == 1
    assert text_of(book, 1) == before, "收下 = 认可现文，正文一个字都不该动"
    assert ChapterProposalStore(book).list_rejected(1) == [], "台账一个字都不许写"
    assert prefixes(book, 1) == {"prop": 1, "rej": 0, "inv": 0}
    assert notices.read_unconsumed_notices(book) == []
    assert rejected_review_note(book, 1, render("开局", before)) == ""
    left = ChapterProposalStore(book).get(1, p.id)
    assert [h.id for h in left.hunks] == [second.id], "另一处照旧等作者处置"


def test_task_wide_discard_records_every_chapter_once(book):
    """整批「不必再逐处过问」与逐处点 ✓ 是同一件事，同样必须留痕；
    而 notice 按章发 —— 连撤两章不该在下一轮上下文里灌进两条几乎一样的话。

    ⚠️ 这个入口**只丢账不退稿**（`discard_task_proposals` 的文档就这么写的）：正文留在
    AI 那一版，作者想连稿子一起要回去走的是 `rollback_task`（下面那条用例）。
    """
    ChapterStore(book).create("雨夜", BODY)
    mine1 = land(book, AI_NEW, 1, turn=(SESS, 1)).id
    mine2 = land(book, AI_NEW, 2, turn=(SESS, 1)).id
    rival = land(book, f"{P1}\n\n{A2}\n\n{P3}\n\n{A4}", 1, turn=(SESS, 9)).id

    res = change_task.discard_task_proposals(book, SESS, turn=1)

    assert sorted(res["dropped"]) == sorted([mine1, mine2])
    assert res["hunks"] == 2
    assert [p.id for p in ChapterProposalStore(book).list_all_pending()] == [rival]
    assert len(ChapterProposalStore(book).list_rejected(1)) == 1
    assert len(ChapterProposalStore(book).list_rejected(2)) == 1
    assert A2 in text_of(book, 1), "只丢账：这一轮的改动仍留在正文里（作者整批认下了）"
    sent = notices.read_unconsumed_notices(book)
    assert len(sent) == 2, f"notice 按章发，一章一条：{sent}"
    assert all(n["op"] == "rejected" for n in sent)
    assert {n["path"] for n in sent} == {CHAPTER_REL, "chapters/chapter_00002_雨夜.md"}


def test_rollback_branch_records_rejections_and_notifies(book):
    """撤回整轮：正文退回落点，本任务留下的账目**也要留痕**（它们描述的稿子已不在盘上）。"""
    pid = land(book, AI_NEW, turn=(SESS, 1)).id

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.dropped_proposals == [pid]
    assert len(ChapterProposalStore(book).list_rejected(1)) == 1
    assert text_of(book, 1) == BODY, "撤回必须真的把稿子退回来"
    # 整批撤回只发**一条** `rolled_back`，被拒的处数并进它，不再逐章发 `rejected`
    sent = notices.read_unconsumed_notices(book)
    assert [n["op"] for n in sent] == ["rolled_back"], f"{sent}"
    assert "1 处" in sent[0]["summary"] and "拒" in sent[0]["summary"]


def test_deleting_a_created_chapter_records_no_rejection_but_still_counts(book):
    """章已经不存在了，「别再提这一处」是给谁看的？所以 delete 分支**不写**被拒记录。
    但份数照样如实报出去，否则作者看到「丢弃 0 处」会以为那几处还留着。"""
    created = ChapterStore(book).create("AI 的章", BODY, created_attribution=(SESS, 1))
    pid = land(book, AI_HEAD, created.chapter_no, turn=(SESS, 1)).id

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.deleted == [f"chapter_{created.chapter_no:05d}"]
    assert result.dropped_proposals == [pid]
    assert ChapterProposalStore(book).list_all_pending() == []
    assert prefixes(book, created.chapter_no) == {"prop": 0, "rej": 0, "inv": 0}, \
        "删掉的章不留被拒记录，也不留任何未处置文件"
    # 章没了 ⇒ 那条「该轮还留有 N 处尚未处置已被拒」的从句不该出现：它讲的是台账里
    # 的记录，而台账已经被 purge 清干净了，留着就是在断言一件撑不住的事实。
    sent = notices.read_unconsumed_notices(book)
    assert [n["op"] for n in sent] == ["rolled_back"], "撤回本身照样要回告"
    assert "处" not in sent[0]["summary"], f"不该报被拒处数：{sent[0]['summary']}"


def test_unconfirmed_chapter_records_nothing_at_all(book):
    """作者还没决定要不要退这一章 ⇒ 未处置账、台账、notice 三样都不许动。
    在还没点头之前就替他处置掉，比不撤更糟（那几处改动会从此"已生效但账上查无此事"）。"""
    land(book, AI_DRAFT_1, turn=(SESS, 1))
    ChapterStore(book).save_content(1, AUTHOR_TEXT, force_version=True)   # 作者的手改：无归属
    pid = land(book, AI_DRAFT_2, turn=(SESS, 1)).id

    result = change_task.rollback_task(book, SESS, turn=1)

    assert result.unconfirmed == [CID]
    assert result.dropped_proposals == []
    assert [p.id for p in ChapterProposalStore(book).list_all_pending()] == [pid]
    assert ChapterProposalStore(book).list_rejected(1) == []
    assert notices.read_unconsumed_notices(book) == []
    assert text_of(book, 1) == AI_DRAFT_2, "没点头的章一个字都不许动"


# ==================== 删章清目录（幽灵计数） ====================


def test_deleting_a_chapter_clears_its_whole_dir(book):
    """编号永不复用 ⇒ 删掉的章再没有界面能打开它。目录留在盘上就是
    「角标挂着、点进去是空的」，而且再也清不掉。"""
    land(book, AI_HEAD)
    p2 = land(book, AI_TWO)
    revert_whole(book, p2.id)
    assert prefixes(book, 1) == {"prop": 1, "rej": 1, "inv": 0}

    ChapterStore(book).delete(1)

    store = ChapterProposalStore(book)
    assert store.list_pending(1) == [] and store.list_rejected(1) == []
    assert store.count_pending_by_chapter() == {}, "全书总览不许留下无人能处理的角标"
    assert not (book / ".novelai" / "proposals" / CID).exists()


def test_purge_is_quiet_for_a_chapter_that_never_had_any(book):
    """没有目录时返回 False 而不是造一个空目录出来。"""
    assert ChapterProposalStore(book).purge_chapter(1) is False
    assert not (book / ".novelai" / "proposals" / CID).exists()


# ==================== task_done 的收尾 ====================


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

    落盘 → 记账 → task_done 收尾这三段分散在三个函数里，任何一处单独写个假账都能骗过
    单元级断言，所以这里只能整回合跑。
    """
    from app.langgraph_agent.run_context import AgentRunContext
    from app.langgraph_agent.state import create_initial_state, NovelContext
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    an = importlib.import_module("app.langgraph_agent.nodes.agent_node")
    auto_load_tools()
    assert get_tool_registry()._tools, "工具没装填，这一组断言就成了恒真"

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM(script))

    async def go():
        async with AgentRunContext(session_id=SESS, project_path=project):
            state = create_initial_state(
                user_input=user_input, user_id="u", session_id=SESS,
                context=NovelContext(user_id="u"),
            )
            return await an.agent_node(state, None)

    return asyncio.run(go())["core"].get("final_output", "")


def test_a_landed_turn_never_has_to_confess_that_nothing_was_written(book, monkeypatch):
    """🔴 翻面之后收尾那句"全部停在待审"再也没有可以触发的地方。

    旧语义在这里钉的是：一次被闸门扣住的 `edit_file` 之后 task_done 照样过产物校验
    （**提案根本不写盘**，文件当然存在且非空），模型理直气壮宣布完成而稿子一个字没变，
    系统必须在底下补一行实话。今天成功的写入就是落盘的写入 ⇒ 那句补记若还冒出来，
    它就是对着已经改好的稿子说谎 —— 一句说错的诚实话比没有这句话更糟。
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

    assert "全部停在待审" not in answer, "稿子已经改了，不许再说它一个字没变"
    assert A2 in text_of(book, 1), "改动必须真的在盘上"
    assert len(ChapterProposalStore(book).list_pending(1)) == 1, "落盘的同一刻账也记上了"


# ==================== 封条（断言方向已反转） ====================


# 闸门那一族的判据名，**拆开写**：这条封条要在源码里搜它们。
# 拼字符串不是障眼法 —— 它让"全仓零命中"这件事连同这份测试文件一起成立。
_GATE_NAMES = ("_review" + "_gate", "pending" + "_approval", "proposal_landing" + "_tool")


def test_no_interception_gate_exists_anywhere():
    """封条的方向反了：原来钉"闸门判据只有一处产地"，现在钉**全仓不存在任何拦截式判据**。

    旧命题（"AI 认为这次可以不告诉作者"这件事只有一个产地）在新语义下毫无意义：那项**能力
    本身**被废除了。改动照常落盘 + 必然记账之后，任何一处"这次写入先扣住不写"的判据都是
    翻面的回潮 —— 它的效果不是报错，而是某一章的改动悄悄不进账，作者看不见、撤回也看不见。
    所以该钉的是根本不许有产地：谁把它加回来（哪怕只加在一处、写得再干净），这条就红。

    顺带把已经删干净的方法/常量按名字逐个点名（`store.reject_all` 这类"端点自己逐份走
    统一收尾"之外的第二条收尾路径，留着就是同一个事实长出两个主人）。
    """
    app_root = Path(__file__).resolve().parents[1] / "app"

    hits = []
    for module in sorted(app_root.rglob("*.py")):
        text = module.read_text(encoding="utf-8")
        for name in _GATE_NAMES:
            if name in text:
                hits.append(f"{module.relative_to(app_root)}:{name}")
    assert not hits, f"拦截式闸门又长回来了（生产代码里查得到它的名字）：{hits}"

    for name in _GATE_NAMES:
        assert not hasattr(file_tools, name), f"工具层又导出了闸门：{name}"

    import app.services.chapter.chapter_proposal as cp

    assert not hasattr(ChapterProposalStore, "reject_all"), \
        "整章退回由端点逐份走统一收尾，账本层不该再有一个主人"
    assert not hasattr(ChapterProposalStore, "create"), \
        "`create`（登记不落盘的提案）已改名成 `record_landed_change`：留着旧名就是留着旧语义"
    assert not hasattr(cp, "MAX_PENDING_PER_CHAPTER"), "记账不许因超限丢弃"
    assert not hasattr(cp, "unmerged_review_note"), \
        "「待审提案尚未写入正文、检索覆盖不到」在新语义下是谎话"


# ==================== 通路 3 的非拦截版：重提那一刻，写回执必须响 ====================
#
# 本文件开头删掉的那条"闸门当场打断"买的是一件事（别白写），那条确实随着闸门作废了。
# 这一组补的是**另一件**它没覆盖的事：重提的那一刻，读侧那三处信号恰好全部静音 ——
# 因为它们的判据是"退回仍然生效"，而"把 AI 那一版又写回去"正好让它不再生效。
# 仍然**不拦**（作者随时可以改主意），只是不许在那个时刻装安静。


def test_a_resubmitted_hunk_is_named_on_the_write_receipt(book):
    """落盘 → 作者退回 → 再落同一处 ⇒ 第二次的账必须被认成"正是作者退过的那一处"。"""
    p = land(book, AI_NEW)
    revert_whole(book, p.id)
    assert text_of(book, 1) == BODY

    again = land(book, AI_NEW)
    note = revert_recurrence_note(book, 1, again)
    assert "逐字相同" in note and "1 处" in note, note
    assert "还没谈定" in note, note
    assert A2 not in note, "不寄被退回的文字 —— 那正是作者说不要的，再递一次就是再犯一次"


def test_the_recurrence_note_does_not_use_the_liveness_ruler(book):
    """本口的核心判据：这一刻 `rejected_review_note` 恰好是空的，而这一句必须响。

    两把尺子回答的不是一个问题 —— live 问"退回还成立吗"（重提后不成立），
    recurrence 问"你刚写的是不是作者退过的那一处"（重提后恰恰成立）。
    把它们并成一把，这个函数就退化回它要补的那个洞，而那正是 R3 的原样复发。
    """
    p = land(book, AI_NEW)
    revert_whole(book, p.id)
    again = land(book, AI_NEW)

    assert rejected_review_note(book, 1, render("开局", text_of(book, 1))) == "", (
        "前置条件不成立：读侧注解在重提这一刻并不静音，那本口补的就不是那个洞"
    )
    assert revert_recurrence_note(book, 1, again), "读侧静音而写侧也静音 = 没人知道这是第几遍"


def test_a_different_wording_of_the_same_paragraph_says_nothing(book):
    """改了两个字的重犯**不许**报。判据是内容哈希 ⇒ 这个数是**下界**，宁可漏报不误报。

    误报一次的代价不是啰嗦，是这句以后没人信 —— 包括作者。
    """
    p = land(book, AI_NEW)
    revert_whole(book, p.id)

    near_miss = land(book, f"{P1}\n\n风很大，他攥住了伞柄。\n\n{P3}\n\n{P4}")
    assert revert_recurrence_note(book, 1, near_miss) == ""


def test_the_repeat_says_how_many_times_it_has_been_back(book, clock):
    """同一处退过两遍 ⇒ 那句要说出遍数。这正是台账段刻意去重掉的那个信息。"""
    a = land(book, AI_NEW)
    revert_whole(book, a.id)
    b = land(book, AI_NEW)
    revert_whole(book, b.id)
    c = land(book, AI_NEW)

    assert len(ChapterProposalStore(book).list_rejected(1)) == 2, "前置条件：退了两次"
    note = revert_recurrence_note(book, 1, c)
    assert "退回过 **2** 次" in note and "第 3 遍" in note, note


def test_first_time_through_says_nothing_about_rejections(book):
    """没退过 ⇒ 空串（这句话常驻写正文的每一次，稳态必须一分钱不占）。"""
    p = land(book, AI_NEW)
    assert revert_recurrence_note(book, 1, p) == ""
    assert revert_recurrence_note(book, None, p) == ""
    assert revert_recurrence_note(book, 1, None) == ""
    assert revert_recurrence_note(book, 1, replace(p, hunks=())) == ""


def test_both_write_exits_carry_the_note_before_the_loading_reminder(book, monkeypatch):
    """走真工具而不是只调函数：四条出口里那两条写正文的都得带上这句，
    且排在装载提醒**之前**（那条回执的尾巴属于装载提醒，是 §E6 的契约）。"""
    monkeypatch.setattr(file_tools, "_craft_loading_reminder", lambda *a, **k: "«装载»")
    p = land(book, AI_NEW)
    revert_whole(book, p.id)

    edited = call(file_tools._edit_file_fn(CHAPTER_REL, P2, A2))
    assert edited.success and "逐字相同" in edited.message, edited.message
    assert "«装载»" in edited.message and edited.message.index("逐字相同") < edited.message.index("«装载»")

    # 再退一次才轮到另一条出口：同一份内容连着写两遍**不算一次改动**（`old_body == new_body`
    # 直接返回空），所以拿第一次的结果去验 `write_file` 会验出一条假阴性。
    second = ChapterProposalStore(book).list_pending(1)[0]
    revert_whole(book, second.id)
    assert text_of(book, 1) == BODY

    overwritten = call(file_tools._write_file_fn(CHAPTER_REL, render("开局", AI_NEW)))
    assert overwritten.success and "逐字相同" in overwritten.message, overwritten.message
    assert overwritten.message.index("逐字相同") < overwritten.message.index("«装载»")


def test_a_repeat_with_a_changed_neighbour_is_not_reported(book):
    """**申报性判据**（钉住当前这把尺子的漏报形状，不是夸它）：
    同一处重犯，但**邻段也改了** ⇒ 认不出来。

    现跑：`Hunk.id = sha256([old, new, after])`，而 `after` 装的是**前一段**的文字
    （`compute_hunks(AI_TWO, BODY)` 里第 2 段那条的 `after` 是改过的第 1 段）⇒ 邻段一动，
    同一处的号就换了。方向是**宁可漏报不误报**，但要知道漏在哪：谁将来把判据换成
    相似度，这条测试与 `revert_recurrence_note` 那句"下界"必须一起改。
    """
    p = land(book, AI_NEW)
    revert_whole(book, p.id)

    both = land(book, AI_TWO)                      # 第 1 段也改了 ⇒ 第 2 段换了号
    rejected_ids = {h.id for r in ChapterProposalStore(book).list_rejected(1) for h in r.hunks}
    assert not ({h.id for h in both.hunks} & rejected_ids), (
        "前提变了：邻段一改仍能对上号，那这条申报就该改掉（连同函数里那句「下界」）"
    )
    assert revert_recurrence_note(book, 1, both) == ""


def test_a_broken_accounting_still_writes_and_stays_silent(book, monkeypatch):
    """记账本身炸了：正文照旧落盘（既成事实不许被一次附言推翻），那句附言安静地没有。

    这条钉的是新返回值的形状 —— `_note_chapter_change` 从 `None` 变成 `str` 之后，
    顺手把异常抛出去是最容易犯的改法，而它的代价是模型去重试一次根本没必要的整章覆盖。
    """
    p = land(book, AI_NEW)
    revert_whole(book, p.id)

    def boom(*_a, **_k):
        raise RuntimeError("账本写不进去")

    monkeypatch.setattr(ChapterProposalStore, "record_landed_change", boom)
    res = call(file_tools._edit_file_fn(CHAPTER_REL, P2, A2))

    assert res.success, "记账失败把一次正常的写入翻成了失败"
    assert text_of(book, 1) == f"{P1}\n\n{A2}\n\n{P3}\n\n{P4}", "改动必须真的落盘"
    assert "逐字相同" not in res.message, "算不出来时装懂，比不说更坏"


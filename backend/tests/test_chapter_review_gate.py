"""AI 改章节正文 ⇒ **当场落盘 + 记账**，以及四个处置端点的对外含义（2026-11-10 语义翻面）。

这个文件原来钉的是"审阅闸门"：AI 改已有章节必须停在待审状态、磁盘一字不动，直到作者点头。
那套闸门已经整体取消（理由见 `chapter_proposal.py` 模块头与 `docs/creation-scenarios.md`
§6.9 的第三次修订 —— 推迟写入让 AI 看不见自己刚改的东西，同一轮内必然断链）。今天只剩
两条规矩：

1. **AI 的每一次正文写入都直接成功**（回执是"✅ 已写入 / 已编辑"，没有任何"尚未生效"），
   并且**当场留下一条未处置账目**；账上的 hunk 是退回方向（`old` = 此刻盘上的字，
   `new` = 点退回会变回的原文）。
2. 处置端点的含义（**URL 一个都没改名**，命名债务登记在 `project.py` 那一节）：
   `apply` = 退回选中的那些处（唯一写盘的那一个）· `drop-hunk` = 收下（只销账，正文一字
   不动）· `reject` = 退回整份 · `reject-all` = 全撤回整章 · GET = 未处置账目 + 顺手回收
   "退不回去的"。

本文件因此从"拦不拦"改钉"落盘之后的射程与处置"：只改 H1 不记账、非章节文件不进这本账、
落盘与版本快照同批发生、失败的写入不造假账，以及端点的事务性（409 时一字未写）。
"改动是不是真的落到盘上"这条核心事实由 `tests/test_auto_landing.py` 钉，这里不重复。

**删掉的旧用例**（新语义下没有任何对应事实可钉，留着只是假装还在测）：
  · `test_title_only_change_survives_a_full_review_queue` —— 它钉的是"补 H1 不许被提案额度
    顶死"。额度（`MAX_PENDING_PER_CHAPTER`）连同超限抛错一起删了，没有额度就没有顶死。
  · `test_new_chapter_is_not_gated` —— 与 `test_auto_landing.py::test_new_chapter_is_not_recorded`
    逐字同命题（新建不记账），两处各说一套正是本轮在清的东西。
反转的旧用例（断言方向整条翻面，不是改个名字）：
  · `test_edit_existing_chapter_does_not_touch_disk` / `test_whole_chapter_rewrite_is_also_gated`
    → "磁盘仍是原文" 改成 "磁盘已经是新稿"。
  · `test_rejected_proposal_consumes_no_version_slot` → 被拦下的改动不存在了；今天必须钉的是
    反过来的那条：**每一次落盘都必须同批留下一版可回退的快照**。
  · `test_repeated_identical_edit_yields_one_proposal` → "重复提交合并成一份"已废除；改钉
    "第二次同样的编辑根本落不了盘，因此也造不出一条假账"。
  · `test_reject_leaves_chapter_untouched` → 磁盘回到原文这件事仍然成立，但理由从
    "根本没写"换成了"写回了原文"。
"""

import asyncio

import pytest
from fastapi import HTTPException

from app.api.endpoints import project as api
from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools

CID = "chapter_00001"
CHAPTER_REL = "chapters/chapter_00001_开局.md"
# 落盘形态由 chapter_text.render 决定：H1 + 空行 + 正文，结尾不补换行
ORIGINAL = "# 开局\n\n他推开门，走进雨里。\n\n风很大，他裹紧了外套。"
LANDED = "# 开局\n\n他推开门，走进雨里。\n\n风很大，他攥紧了伞柄。"


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一本已有一章正文的作品（闸门已取消：AI 的正文写入照常落盘，只多记一笔账）。"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)

    (tmp_path / "chapters").mkdir(parents=True)
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="他推开门，走进雨里。\n\n风很大，他裹紧了外套。"
    )))
    return tmp_path


def call(coro):
    return asyncio.run(coro)


def edit(**kwargs):
    return asyncio.run(file_tools._edit_file_fn(**kwargs))


def write(path: str, content: str):
    return asyncio.run(file_tools._write_file_fn(file_path=path, content=content))


def body(project) -> str:
    return (project / CHAPTER_REL).read_text(encoding="utf-8")


def accounts(project, chapter_no: int = 1):
    return ChapterProposalStore(project).list_pending(chapter_no)


def one_account(project, chapter_no: int = 1):
    """夹具用：这一次落盘必须真的记下账，否则后面每一条断言都在演空戏。"""
    pending = accounts(project, chapter_no)
    assert len(pending) == 1, f"改动落盘了却没留下一条账：{[(p.id, len(p.hunks)) for p in pending]}"
    return pending[0]


def edit_and_account(project):
    """改一处 → 真的落盘 → 拿到那一条账（夹具，省掉八行样板）。"""
    r = edit(
        file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄"
    )
    assert r.success, r.error
    return one_account(project)


# ==================== 写盘侧：落盘、记账，以及不该记账的三种情形 ====================


def test_edit_existing_chapter_lands_on_disk_and_leaves_an_account(book):
    """🔴 方向反转的那一条：磁盘**已经**是 AI 改后的那一版，账上留下一条未处置记录。

    旧语义在这里断的是 `body(book) == ORIGINAL`（改动被扣在提案文件里）。今天少一半都不对：
    只落盘不记账 = 静默改稿；只记账不落盘 = 翻面没做成，AI 对自己刚写的字失忆。
    """
    r = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    assert r.success
    assert r.message.startswith("✅ 已编辑"), f"闸门不再拦截，回执必须直接说成功：{r.message}"
    # 回执/数据里那套"待审提案"的键随闸门一起没了（前端不许再按它画一个"尚未生效"的条）
    assert "proposal_id" not in r.data and "hunk_count" not in r.data and "pending" not in r.data
    assert r.data["chapter_id"] == CID
    assert body(book) == LANDED, "改动没落盘 = 翻面没做成"

    proposal = one_account(book)
    assert proposal.source_tool == "edit_file"
    hunk = proposal.hunks[0]
    assert hunk.old == ("风很大，他攥紧了伞柄。",), "old 必须是此刻盘上的字（AI 改成的）"
    assert hunk.new == ("风很大，他裹紧了外套。",), "new 必须是退回目标（作者的原文）"


def test_whole_chapter_rewrite_lands_and_reports_success(book):
    """整章重写同样没有闸门：`write_file` 直接盖掉正文，回执是"✅ 已写入"。

    这里只补一条工具级事实（两条写盘路径各有一处记账埋点，`_write_file_fn` 这一条
    在 `test_auto_landing.py` 里钉的是账，这里钉的是**回执不许再自称未生效**）。
    """
    r = write(CHAPTER_REL, "# 开局\n\n全新的一章。\n")

    assert r.success
    assert r.message.startswith("✅ 已写入")
    assert "全新的一章" in body(book)
    assert len(accounts(book)) == 1


def test_non_chapter_file_is_not_recorded(book):
    """Agent 的账本（state/outline/notes）不是作品正文，不进这本账。"""
    r = write("notes.md", "# 随手记\n\n内容")

    assert r.success and r.message.startswith("✅ 已写入")
    assert (book / "notes.md").exists()
    assert ChapterProposalStore(book).list_all_pending() == [], \
        "非章节文件的改动挂进正文账本，作者会去找一章根本不存在的稿子"


def test_title_only_change_is_written_and_not_recorded(book):
    """只改 H1：照常有落盘，但**不记账** —— 动的是结构不是内容。

    正文一字没变却记一条"AI 改了稿子"，作者点开看的那一瞬就学会不信任这本账。
    标题的权威是 H1，改标题走 PUT /chapters/rename，永远不进这本账。
    """
    r = edit(file_path=CHAPTER_REL, old_string="# 开局", new_string="# 开局·修订")

    assert r.success
    assert "开局·修订" in body(book), "补标题这条护栏不许被扣住（旧闸门会原地打转）"
    assert body(book).split("\n\n", 1)[1] == ORIGINAL.split("\n\n", 1)[1], "正文一个字不许被顺带动到"
    assert accounts(book) == [], "正文没变就不该留下一条「AI 改了正文」的账"


def test_a_failed_edit_leaves_no_account(book):
    """记账挂在 `os.replace` **之后**：落不了盘的写入造不出账。

    同一次编辑再跑一遍，`old_string` 已经在盘上被换掉了 → 工具直接失败。这条假账比不记
    更糟：作者点开那一格看到的是自己的原话，而账上写着"AI 改过这里"。
    """
    args = dict(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    assert edit(**args).success

    again = edit(**args)

    assert not again.success, "同样的 old_string 第二次根本找不到，落不了盘"
    assert body(book) == LANDED, "失败的这一次不许动到盘上任何一个字"
    assert len(accounts(book)) == 1, "落盘失败的那一次不该多挂一条账"


def test_landing_and_version_snapshot_happen_in_the_same_batch(book):
    """每一次落盘都同批留下一版"被覆盖掉的那一版"（旧快照）—— 账本才能只存差异。

    旧语义在这里钉的是反过来的话："被拦下的改动不许吃掉版本名额"。今天没有"被拦下的改动"，
    该钉的是：改动既已生效，作者手里必须还剩一版能翻回去的稿子，否则"退回"只剩账没有纸。
    """
    before = ChapterVersionManager(book).list_versions(CID)

    edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    after = ChapterVersionManager(book).list_versions(CID)
    assert len(after) == len(before) + 1, "落盘了却没留快照 = 作者手上那一版无处可翻"
    snapshot = ChapterVersionManager(book).get_version_content(CID, int(after[-1]["version"]))
    assert snapshot == ORIGINAL, "快照存的是**被覆盖掉的那一版**，不是写完之后的那一版"


# ==================== 处置端点：列表 / 退回 / 收下 ====================


def test_list_returns_landed_and_original_against_current_body(book):
    edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    res = call(api.get_chapter_proposals(chapter_id=CID))

    assert [p["id"] for p in res["proposals"]] == [one_account(book).id]
    hunk = res["proposals"][0]["hunks"][0]
    # 视图层说人话：`landed` = 此刻正文里就是这几个字，`original` = 退回会变回的文字。
    # 存储层那一对 `old` / `new` 是退回方向，按字面读必然读反，所以这里刻意不再输出它们。
    assert "old" not in hunk and "new" not in hunk
    assert hunk["landed"] == ["风很大，他攥紧了伞柄。"]
    assert hunk["original"] == ["风很大，他裹紧了外套。"]
    assert hunk["kind"] == "replace", "kind 按「AI 干了什么」命名，不是按退回动作"
    # 返回里没有 conflict / locatable 这类"看得见却点不动"的字段：退不回去的在返回前就被摘走了
    assert set(res["proposals"][0]) == {"id", "source_tool", "created_at", "hunks"}
    assert set(hunk) == {"id", "kind", "landed", "original", "anchor", "added", "removed"}


def test_apply_reverts_the_change_to_the_original(book):
    """`POST /chapter/proposals/apply` 名字没改，做的却是**退回**：把正文换回原文。"""
    proposal = edit_and_account(book)

    res = call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal.id)
    ))

    assert res["applied"] == 1 and res["remaining"] == 0
    assert body(book) == ORIGINAL, "退回之后盘上必须就是作者原来那一版"
    assert accounts(book) == [], "账目已被消费：处置过的改动不该再要求作者处置一次"


def test_apply_preserves_title(book):
    """退回只动正文：标题的唯一权威是 H1，改它走 rename，账目不得从后门碰。"""
    r = edit(file_path=CHAPTER_REL, mode="insert",
             old_string="风很大，他裹紧了外套。", new_string="雨点开始砸在伞面上。")
    assert r.success, r.error
    proposal = one_account(book)

    call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal.id)
    ))

    assert body(book).startswith("# 开局\n\n")
    assert "雨点开始砸在伞面上" not in body(book)


def test_apply_subset_keeps_rest_unresolved(book):
    """退回其中一处：另一处必须还挂在同一份账上，而不是被顺手作废。"""
    r = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])
    assert r.success, r.error
    proposal = one_account(book)
    assert len(proposal.hunks) == 2, "一次落盘两处改动 = 一份账、两处"
    second = proposal.hunks[1]

    res = call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
        chapter_id=CID, proposal_id=proposal.id, hunk_ids=[second.id]
    )))

    text = body(book)
    assert "风很大，他裹紧了外套。" in text, "选中的那处该退回原文"
    assert "他侧身让开" in text, "没选的必须还是 AI 那一版 —— 一份账不是整章覆写"
    assert res["applied"] == 1 and res["remaining"] == 1

    left = ChapterProposalStore(book).get(1, proposal.id)
    assert [h.old for h in left.hunks] == [("他侧身让开，走进雨里。",)], \
        "剩下的那处（现文 = 盘上那几个字）必须还挂在账上"


def test_hunk_id_survives_its_neighbour_being_pruned(book):
    """这一整套按 id 寻址要买的东西：兄弟被摘掉之后序号前移，id 不动。

    一份两处。作者改掉第一处的**现文** → 那一处再也退不回去、被摘走，第二处的序号从 1
    变成 0。客户端若还按序号点，它点的是"第一处"，写进稿子的却是另一个动作 —— 作者批准
    了一件事，稿子里进去的是另一件事。id 认内容不认位置，所以错位不可能发生。
    """
    r = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])
    assert r.success, r.error
    proposal = one_account(book)
    survivor = proposal.hunks[1]

    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="他侧身让开，屋里一个人都没有。\n\n风很大，他攥紧了伞柄。"
    )))

    listed = call(api.get_chapter_proposals(chapter_id=CID))["proposals"][0]["hunks"]

    assert len(listed) == 1, "退不回去的那一处已摘走"
    assert listed[0]["id"] == survivor.id, "剩下那一处的 id 不许因为前移而变"

    applied = call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
        chapter_id=CID, proposal_id=proposal.id, hunk_ids=[listed[0]["id"]]
    )))

    text = body(book)
    assert applied["applied"] == 1
    assert "风很大，他裹紧了外套。" in text, "写的必须就是作者点的那一处（退回原文）"
    assert "他侧身让开，屋里一个人都没有。" in text, "作者自己那句必须原样留着"


def test_reapplying_a_gone_hunk_id_is_409_not_a_second_write(book):
    """拿一个已经不在这份账上的 id 再来一次 = 客户端那份列表旧了，整体不作处理。

    序号时代这件事要么被判成"越界 400"，要么更糟：悄悄落到别的处上。
    """
    r = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])
    assert r.success, r.error
    proposal = one_account(book)
    first, second = proposal.hunks

    call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
        chapter_id=CID, proposal_id=proposal.id, hunk_ids=[first.id]
    )))
    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id=proposal.id, hunk_ids=[first.id]
        )))

    assert exc.value.status_code == 409
    assert exc.value.detail["reason"] == "gone"
    assert exc.value.detail["hunk_ids"] == [first.id]
    assert "风很大，他攥紧了伞柄。" in body(book), "整体不作罢：另一处不许被顺带退回"
    left = ChapterProposalStore(book).get(1, proposal.id)
    assert [h.new for h in left.hunks] == [("风很大，他裹紧了外套。",)], "剩下那处照旧未处置"


def test_dropping_the_last_hunk_removes_the_account(book):
    """「收下」（`drop-hunk`）：账销掉，正文一个字都不动 —— 盘上留的就是作者要的那版。"""
    proposal = edit_and_account(book)
    only = proposal.hunks[0]

    res = call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
        chapter_id=CID, proposal_id=proposal.id, hunk_id=only.id
    )))

    assert res["remaining"] == 0
    assert ChapterProposalStore(book).get(1, proposal.id) is None
    assert body(book) == LANDED, "收下 = 认可 AI 那一版继续留在稿子里，不是把它写回去"


def test_drop_hunk_writes_nothing_and_keeps_the_rest(book):
    """✓ 与 ✕ 的分工：收下只从账上摘掉这一处，正文字节数都不该变。"""
    r = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])
    assert r.success, r.error
    proposal = one_account(book)
    first = proposal.hunks[0]
    before = body(book)

    call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
        chapter_id=CID, proposal_id=proposal.id, hunk_id=first.id
    )))

    assert body(book) == before
    left = ChapterProposalStore(book).get(1, proposal.id)
    assert len(left.hunks) == 1
    assert left.hunks[0].new == ("风很大，他裹紧了外套。",), "剩下的那处退回目标不许变"


def test_drop_unknown_hunk_id_is_409_gone(book):
    """id 不在账上 → 与退回同一口径的 409，让前端借这个码重拉一次界面。"""
    proposal = edit_and_account(book)

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
            chapter_id=CID, proposal_id=proposal.id, hunk_id="hdeadbeef01"
        )))

    assert exc.value.status_code == 409
    assert exc.value.detail["reason"] == "gone"
    assert ChapterProposalStore(book).get(1, proposal.id) is not None, \
        "什么也不该被摘走：那一处本来就不在这份账上"


def test_drop_hunk_unknown_proposal_is_404(book):
    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
            chapter_id=CID, proposal_id="prop_missing", hunk_id="hdeadbeef01"
        )))

    assert exc.value.status_code == 404


def test_revert_after_author_rewrote_that_paragraph_returns_409(book):
    """这是最要命的一条：作者在那一段又改了字，绝不能拿账目盖掉他的改动。"""
    proposal = edit_and_account(book)
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="他推开门，走进雨里。\n\n风很大，他自己 rewrote 了这句。"
    )))
    before = body(book)

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_apply(
            api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal.id)
        ))

    assert exc.value.status_code == 409
    assert exc.value.detail["reason"] == "conflict"
    assert body(book) == before, "退不回去时必须一个字都没写"


def test_irrevertible_account_is_recycled_not_punted_to_the_author(book):
    """作者把那一处的现文整个重写了：这份账由系统收走，而不是留个按钮等人清理。

    报出来换来的是：正文里点不动它，作者看到的只有一行"N 处退不回去"加一个按钮 ——
    等于要求他去处理自己根本看不见的东西。真正不许被无声吞掉的是**还退得回去**的账
    （见下面那条反向用例）；这里回收的是点退回必然 409 的记录，它对作者从来不是一个可选项。
    """
    proposal = edit_and_account(book)
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="整章被作者重写了一遍。"
    )))
    before = body(book)

    res = call(api.get_chapter_proposals(chapter_id=CID))

    assert res["proposals"] == [], "那一处的现文已被改掉的账不再返回"
    assert body(book) == before, "回收只删账目，作者手上的正文一个字不许动"
    assert ChapterProposalStore(book).get(1, proposal.id) is None, \
        "是真的从盘上收走，不是读的时候过滤掉"


def test_author_editing_a_different_paragraph_keeps_it_revertible(book):
    """判据只管那一处：作者重写的是**另一段**，这处改动必须还在、还点得动。

    这条钉的是曾经真实发生过的丢账：判据用整章指纹时，作者在这章任何别处敲一个字，
    下一次 GET 就把整份账当废料收走 —— 他从没看过这处改动，它却已经消失了，
    而且消失得没有任何记录。实测现场是作品《宇宙文明》的第二章待审提案。
    """
    proposal = edit_and_account(book)
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="他推开门，屋里一个人也没有。\n\n风很大，他攥紧了伞柄。"
    )))

    res = call(api.get_chapter_proposals(chapter_id=CID))

    assert [p["id"] for p in res["proposals"]] == [proposal.id], "账必须还在"
    applied = call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal.id)
    ))

    assert applied["applied"] == 1
    text = body(book)
    assert "他推开门，屋里一个人也没有。" in text, "作者自己写的那一段必须原样留着"
    assert "风很大，他裹紧了外套。" in text and "他攥紧了伞柄" not in text


def test_reject_reverts_the_whole_account_and_keeps_the_trace(book):
    """`reject`（退回整份）在新语义下**真的写盘**：只删记录 = 按钮白点、界面还说谎。"""
    proposal = edit_and_account(book)

    res = call(api.post_chapter_proposal_reject(
        api.ProposalRejectRequest(chapter_id=CID, proposal_id=proposal.id)
    ))

    assert res["remaining"] == 0 and res["rejected"] == 1
    assert body(book) == ORIGINAL, \
        "盘上回到原文这件事和旧语义一样成立，但理由从「根本没写」换成了「写回了原文」"
    assert ChapterProposalStore(book).list_rejected(1), "退回必须留痕（见 test_rejection_ledger）"


def test_apply_unknown_proposal_is_404(book):
    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id="prop_missing"
        )))

    assert exc.value.status_code == 404


def test_reject_twice_is_404(book):
    proposal = edit_and_account(book)
    req = api.ProposalRejectRequest(chapter_id=CID, proposal_id=proposal.id)
    call(api.post_chapter_proposal_reject(req))

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_reject(req))

    assert exc.value.status_code == 404, "这份账已经退过了，不存在第二次"


def test_revert_unknown_hunk_id_is_409_gone(book):
    proposal = edit_and_account(book)

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id=proposal.id, hunk_ids=["h0000000000"]
        )))

    assert exc.value.status_code == 409
    assert exc.value.detail["reason"] == "gone"
    assert body(book) == LANDED, "一个 id 认不出来就该整体收手，一个字都不写"


def test_bad_chapter_id_is_400(book):
    """文件名不是身份：带标题投影的那串一律拒。"""
    with pytest.raises(HTTPException) as exc:
        call(api.get_chapter_proposals(chapter_id="chapter_00001_开局"))

    assert exc.value.status_code == 400


def test_no_project_is_400_not_500(tmp_path, monkeypatch):
    """未打开项目必须是 400：前端"自动重开再重试一次"的自愈逻辑认这个信号。"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: False)

    with pytest.raises(HTTPException) as exc:
        call(api.get_chapter_proposals(chapter_id=CID))

    assert exc.value.status_code == 400

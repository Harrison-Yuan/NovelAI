"""审阅闸门与提案接口 —— "AI 改已有章节"必须停在待审状态，直到作者点头。

锁四件事：
1. 提案期间磁盘一字不动。这是整套体验的前提：老内容还在原处，"看到旧/新"才是
   事实对照而不是事后翻快照，"回退"才是"没发生"而不是反向覆写。
2. 该拦的才拦。新建章节、非章节文件、只改标题行 —— 三类都不该产出提案，
   否则 Agent 的正常写作流程会被自己堵死（补 H1 尤其会原地打转）。
3. 拒绝不占版本名额。备份必须发生在闸门之后，每章只有 10 个版本位，
   被拒的提案挤掉真实的手动保存历史是净损失。
4. 基线变了就报冲突而不是硬写。编辑器 3 秒防抖自动保存 + Agent 改盘并存，
   覆盖作者自己的改动是静默丢稿，这里唯一不可原谅的失败。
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


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一本已有一章正文的作品，审阅模式保持默认（开启）。"""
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


# ==================== 闸门：什么时候拦、什么时候放 ====================


def test_edit_existing_chapter_does_not_touch_disk(book):
    r = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    assert r.success
    assert r.data["proposal_id"]
    assert r.data["chapter_id"] == CID
    assert "尚未生效" in r.message, "回执必须明说没生效，否则模型会以为已经改好"
    assert body(book) == ORIGINAL


def test_whole_chapter_rewrite_is_also_gated(book):
    """整章重写比局部替换更需要人看 —— 一次 write_file 就能盖掉全章。"""
    r = write(CHAPTER_REL, "# 开局\n\n全新的一章。\n")

    assert r.success and r.data["proposal_id"]
    assert "全新的一章" not in body(book)


def test_review_off_writes_straight_through(book):
    call(api.post_review_mode(api.ReviewModeRequest(enabled=False)))

    r = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    assert r.success
    assert "proposal_id" not in (r.data or {})
    assert "他攥紧了伞柄" in body(book)


def test_new_chapter_is_not_gated(book):
    """新建没有基线，diff 会整篇是绿的；拦下来只会卡死写作流程。"""
    call(api.post_review_mode(api.ReviewModeRequest(enabled=True)))
    r = call(file_tools._create_chapter_fn(title="第二章", content="新章正文。"))

    assert r.success
    path = r.data["file_path"]
    assert "新章正文。" in (book / path).read_text(encoding="utf-8")
    assert ChapterProposalStore(book).list_pending(2) == []


def test_non_chapter_file_is_not_gated(book):
    """Agent 的账本（state/outline）不是作品，不该出现在审阅面板里。"""
    r = write("notes.md", "# 随手记\n\n内容")

    assert r.success and not r.data.get("proposal_id")
    assert (book / "notes.md").exists()


def test_title_only_change_is_written_not_proposed(book):
    """正文一字不差时放行：扣着不写会让"漏了 # 标题 → 用 edit_file 补"这条护栏死循环。"""
    r = edit(file_path=CHAPTER_REL, old_string="# 开局", new_string="# 开局·修订")

    assert r.success
    assert not r.data.get("proposal_id")
    assert "开局·修订" in body(book)


def test_rejected_proposal_consumes_no_version_slot(book):
    """被拦下的改动不得吃掉版本名额（每章只留 10 版）。"""
    before = len(ChapterVersionManager(book).list_versions(CID))

    edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    assert len(ChapterVersionManager(book).list_versions(CID)) == before


def test_repeated_identical_edit_yields_one_proposal(book):
    """模型在自检-修复循环里会重提同一处改动：必须收敛成一份，别堆满面板。"""
    args = dict(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    first, second = edit(**args), edit(**args)

    assert first.data["proposal_id"] == second.data["proposal_id"]
    assert len(ChapterProposalStore(book).list_pending(1)) == 1


def test_multi_mode_becomes_one_proposal_with_several_hunks(book):
    r = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])

    assert r.success
    proposal = ChapterProposalStore(book).get(1, r.data["proposal_id"])
    assert len(proposal.hunks) == 2


# ==================== 接口：列表 / 采纳 / 拒绝 ====================


def test_list_returns_hunks_against_current_body(book):
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    res = call(api.get_chapter_proposals(chapter_id=CID))

    assert res["review_enabled"] is True
    assert [p["id"] for p in res["proposals"]] == [pr.data["proposal_id"]]
    hunk = res["proposals"][0]["hunks"][0]
    assert hunk["old"] == ["风很大，他裹紧了外套。"]
    assert hunk["new"] == ["风很大，他攥紧了伞柄。"]
    assert res["proposals"][0]["conflict"] is None


def test_apply_writes_and_clears_proposal(book):
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    res = call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=pr.data["proposal_id"])
    ))

    assert res["applied"] == 1 and res["remaining"] == 0
    assert "他攥紧了伞柄" in body(book)
    assert "他裹紧了外套" not in body(book)
    assert call(api.get_chapter_proposals(chapter_id=CID))["proposals"] == []


def test_apply_preserves_title(book):
    """采纳只动正文：标题的唯一权威是 H1，改它走 rename，提案不得从后门碰。"""
    pr = edit(file_path=CHAPTER_REL, mode="insert",
              old_string="风很大，他裹紧了外套。", new_string="雨点开始砸在伞面上。")

    call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=pr.data["proposal_id"])
    ))

    assert body(book).startswith("# 开局\n\n")


def test_apply_subset_keeps_rest_pending(book):
    """采纳其中一处：另一处必须还挂着待审，而不是被顺手作废。"""
    pr = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])

    res = call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
        chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_indexes=[1]
    )))

    text = body(book)
    assert "他攥紧了伞柄" in text, "选中的那处该落盘"
    assert "他推开门" in text, "没选的必须还是原文 —— 提案不是整章覆写"
    assert res["applied"] == 1 and res["remaining"] == 1

    left = ChapterProposalStore(book).get(1, pr.data["proposal_id"])
    assert [h.old for h in left.hunks] == [("他推开门，走进雨里。",)], "剩下的那处要还在提案上"


def test_dropping_last_hunk_removes_proposal(book):
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    res = call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
        chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_index=0
    )))

    assert res["remaining"] == 0
    assert ChapterProposalStore(book).get(1, pr.data["proposal_id"]) is None
    assert body(book) == ORIGINAL, "放弃改动不写盘：它从来没进过文件"


def test_drop_hunk_does_not_write_anything(book):
    """✕ 与 ✓ 的分工：drop 只从提案上摘掉这一处，正文字节数都不该变。"""
    pr = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])
    before = body(book)

    call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
        chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_index=0
    )))

    assert body(book) == before
    left = ChapterProposalStore(book).get(1, pr.data["proposal_id"])
    assert len(left.hunks) == 1
    assert left.hunks[0].new == ("风很大，他攥紧了伞柄。",)


def test_drop_hunk_out_of_range_is_400(book):
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
            chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_index=5
        )))

    assert exc.value.status_code == 400


def test_drop_hunk_unknown_proposal_is_404(book):
    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
            chapter_id=CID, proposal_id="prop_missing", hunk_index=0
        )))

    assert exc.value.status_code == 404


def test_apply_after_author_edited_chapter_returns_409(book):
    """这是最要命的一条：作者自己改过之后，绝不能拿提案盖掉他的改动。"""
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="他推开门，走进雨里。\n\n风很大，他自己 rewrote 了这句。"
    )))
    before = body(book)

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id=pr.data["proposal_id"]
        )))

    assert exc.value.status_code == 409
    assert exc.value.detail["reason"] == "conflict"
    assert body(book) == before, "冲突时必须一个字都没写"


def test_conflicting_proposal_is_reported_not_hidden(book):
    edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="整章被作者重写了一遍。"
    )))

    res = call(api.get_chapter_proposals(chapter_id=CID))

    assert res["proposals"][0]["conflict"] is not None
    assert res["proposals"][0]["conflict"]["stale"] is True
    assert all(h["locatable"] is False for h in res["proposals"][0]["hunks"])


def test_reject_leaves_chapter_untouched(book):
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    res = call(api.post_chapter_proposal_reject(
        api.ProposalRejectRequest(chapter_id=CID, proposal_id=pr.data["proposal_id"])
    ))

    assert res["remaining"] == 0
    assert body(book) == ORIGINAL, "拒绝之后章节仍是原样 —— 回退不是反向覆写，是根本没写"


def test_apply_unknown_proposal_is_404(book):
    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id="prop_missing"
        )))

    assert exc.value.status_code == 404


def test_reject_twice_is_404(book):
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    req = api.ProposalRejectRequest(chapter_id=CID, proposal_id=pr.data["proposal_id"])
    call(api.post_chapter_proposal_reject(req))

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_reject(req))

    assert exc.value.status_code == 404


def test_apply_out_of_range_hunk_is_400(book):
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_indexes=[7]
        )))

    assert exc.value.status_code == 400


def test_bad_chapter_id_is_400(book):
    """文件名不是身份：带标题投影的那串一律拒。"""
    with pytest.raises(HTTPException) as exc:
        call(api.get_chapter_proposals(chapter_id="chapter_00001_开局"))

    assert exc.value.status_code == 400


# ==================== 审阅开关 ====================


def test_review_mode_roundtrip(book):
    assert call(api.get_review_mode())["enabled"] is True

    assert call(api.post_review_mode(api.ReviewModeRequest(enabled=False)))["enabled"] is False
    assert call(api.get_review_mode())["enabled"] is False

    call(api.post_review_mode(api.ReviewModeRequest(enabled=True)))

    assert call(api.get_review_mode())["enabled"] is True


def test_turning_review_off_keeps_existing_proposals(book):
    """关审阅不等于"把作者还没看的东西偷偷丢掉"。"""
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    call(api.post_review_mode(api.ReviewModeRequest(enabled=False)))

    assert [p["id"] for p in call(api.get_chapter_proposals(chapter_id=CID))["proposals"]] == \
        [pr.data["proposal_id"]]


def test_no_project_is_400_not_500(tmp_path, monkeypatch):
    """未打开项目必须是 400：前端"自动重开再重试一次"的自愈逻辑认这个信号。"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: False)

    with pytest.raises(HTTPException) as exc:
        call(api.get_chapter_proposals(chapter_id=CID))

    assert exc.value.status_code == 400

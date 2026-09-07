"""审阅闸门与提案接口 —— "AI 改已有章节"必须停在待审状态，直到作者点头。

锁四件事：
1. 提案期间磁盘一字不动。这是整套体验的前提：老内容还在原处，"看到旧/新"才是
   事实对照而不是事后翻快照，"回退"才是"没发生"而不是反向覆写。
2. 该拦的才拦。新建章节、非章节文件、只改标题行 —— 三类都不该产出提案，
   否则 Agent 的正常写作流程会被自己堵死（补 H1 尤其会原地打转）。
3. 拒绝不占版本名额。备份必须发生在闸门之后 —— 被拒的提案挤掉真实的手动保存历史
   是净损失（手改档的名额按时间衰减，见 chapter_version_manager）。
4. 那一处的原话已被改掉就不许硬写。编辑器 3 秒防抖自动保存 + Agent 改盘并存，
   覆盖作者自己的改动是静默丢稿，这里唯一不可原谅的失败 —— apply 直接 409 且一字不写，
   而那处永远不可能再生效的改动由系统在拉取时摘走，不外包给作者点按钮。
   反向同样要紧，而且曾经做错过：判据只管**那一处**，作者改在这章别处时，
   这份提案必须照旧摆在列表里、照旧点得动。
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
    """Agent 的账本（state/outline）不是作品，不该出现在待审提案里。"""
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
    # 返回里没有 conflict / locatable 这类"看得见却点不动"的字段：落不了地的在返回前
    # 就被摘走了，列出来的每一处都点得动。（用集合断言而不是 .get() is None ——
    #  字段还在、只是值为 null 的话，后者也一样通过，等于什么都没锁。）
    assert set(res["proposals"][0]) == {"id", "source_tool", "created_at", "hunks"}
    # 每一处带的是内容派生的 id，不是"第几处"：序号会在兄弟被摘掉后前移，把手就指错了
    assert set(hunk) == {"id", "kind", "old", "new", "anchor", "added", "removed"}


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
    second = ChapterProposalStore(book).get(1, pr.data["proposal_id"]).hunks[1]

    res = call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
        chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_ids=[second.id]
    )))

    text = body(book)
    assert "他攥紧了伞柄" in text, "选中的那处该落盘"
    assert "他推开门" in text, "没选的必须还是原文 —— 提案不是整章覆写"
    assert res["applied"] == 1 and res["remaining"] == 1

    left = ChapterProposalStore(book).get(1, pr.data["proposal_id"])
    assert [h.old for h in left.hunks] == [("他推开门，走进雨里。",)], "剩下的那处要还在提案上"


def test_hunk_id_survives_its_neighbour_being_pruned(book):
    """这一整套按 id 寻址要买的东西：兄弟被摘掉之后序号前移，id 不动。

    一份两处。作者改掉第一处的原文 → 那一处被摘走，第二处的序号从 1 变成 0。
    客户端若还按序号点，它点的是"第一处"，写进稿子的却是另一个动作 —— 作者批准了
    一件事，稿子里进去的是另一件事。id 认内容不认位置，所以错位不可能发生。
    """
    pr = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])
    survivor = ChapterProposalStore(book).get(1, pr.data["proposal_id"]).hunks[1]

    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="他推开门，屋里一个人都没有。\n\n风很大，他裹紧了外套。"
    )))

    listed = call(api.get_chapter_proposals(chapter_id=CID))["proposals"][0]["hunks"]

    assert len(listed) == 1, "被改掉原话的那一处已摘走"
    assert listed[0]["id"] == survivor.id, "剩下那一处的 id 不许因为前移而变"

    applied = call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
        chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_ids=[listed[0]["id"]]
    )))

    text = body(book)
    assert applied["applied"] == 1
    assert "风很大，他攥紧了伞柄。" in text, "写的必须就是作者点的那一处"
    assert "他推开门，屋里一个人都没有。" in text, "作者自己那句必须原样留着"


def test_reapplying_a_gone_hunk_id_is_409_not_a_second_write(book):
    """拿一个已经不存在的 id 再来一次 = 客户端那份列表旧了，整体不作处理。

    序号时代这件事要么被判成"越界 400"，要么更糟：悄悄落到别的处上。
    """
    pr = edit(file_path=CHAPTER_REL, mode="multi", replacements=[
        {"old_string": "他推开门", "new_string": "他侧身让开"},
        {"old_string": "他裹紧了外套", "new_string": "他攥紧了伞柄"},
    ])
    hunks = ChapterProposalStore(book).get(1, pr.data["proposal_id"]).hunks

    call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
        chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_ids=[hunks[0].id]
    )))
    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_ids=[hunks[0].id]
        )))

    assert exc.value.status_code == 409
    assert exc.value.detail["reason"] == "gone"
    assert exc.value.detail["hunk_ids"] == [hunks[0].id]
    assert "他攥紧了伞柄" not in body(book), "整体不作罢：不能顺手把另一处写进去"
    left = ChapterProposalStore(book).get(1, pr.data["proposal_id"])
    assert [h.new for h in left.hunks] == [("风很大，他攥紧了伞柄。",)], "剩下那处照旧待审"


def test_dropping_last_hunk_removes_proposal(book):
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    only = ChapterProposalStore(book).get(1, pr.data["proposal_id"]).hunks[0]

    res = call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
        chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_id=only.id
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
    first = ChapterProposalStore(book).get(1, pr.data["proposal_id"]).hunks[0]
    before = body(book)

    call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
        chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_id=first.id
    )))

    assert body(book) == before
    left = ChapterProposalStore(book).get(1, pr.data["proposal_id"])
    assert len(left.hunks) == 1
    assert left.hunks[0].new == ("风很大，他攥紧了伞柄。",)


def test_drop_unknown_hunk_id_is_409_gone(book):
    """id 不在提案上 → 与采纳同一口径的 409，让前端借这个码重拉一次界面。"""
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
            chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_id="hdeadbeef01"
        )))

    assert exc.value.status_code == 409
    assert exc.value.detail["reason"] == "gone"
    assert ChapterProposalStore(book).get(1, pr.data["proposal_id"]) is not None, \
        "什么也不该被摘走：那一处本来就不在这份提案上"


def test_drop_hunk_unknown_proposal_is_404(book):
    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_drop_hunk(api.ProposalDropHunkRequest(
            chapter_id=CID, proposal_id="prop_missing", hunk_id="hdeadbeef01"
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


def test_unapplicable_change_is_recycled_not_punted_to_the_author(book):
    """作者把那一处的原话本身改掉了：这份提案由系统收走，而不是留个按钮等人清理。

    报出来换来的是：正文里不渲染它（位置已经对不上），作者看到的只有一行"2 处已失效"
    加一个按钮 —— 等于要求他去处理自己根本看不见的东西；而它还继续占着
    MAX_PENDING_PER_CHAPTER 的额度，攒够就把整章审阅顶死。真正不许被无声吞掉的是
    **还能生效**的改动（见下面那条反向用例）；这里回收的是 apply 必然 409 的记录，
    它对作者从来不是一个可选项。
    """
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="整章被作者重写了一遍。"
    )))
    before = body(book)

    res = call(api.get_chapter_proposals(chapter_id=CID))

    assert res["proposals"] == [], "那一处已被改掉原话的提案不再返回"
    assert body(book) == before, "回收只删提案记录，作者手上的正文一个字不许动"
    assert ChapterProposalStore(book).get(1, pr.data["proposal_id"]) is None, \
        "是真的从盘上收走，不是读的时候过滤掉"


def test_author_editing_a_different_paragraph_keeps_it_adoptable(book):
    """判据只管那一处：作者重写的是**另一段**，这处改动必须还在、还点得动。

    这条钉的是曾经真实发生过的丢稿：判据用整章指纹时，作者在这章任何别处敲一个字，
    下一次 GET 就把整份提案当废料收走 —— 他从没看过这处改动，它却已经消失了，
    而且消失得没有任何记录。实测现场是作品《宇宙文明》的第二章待审提案。
    """
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="他推开门，屋里一个人也没有。\n\n风很大，他裹紧了外套。"
    )))

    res = call(api.get_chapter_proposals(chapter_id=CID))

    assert [p["id"] for p in res["proposals"]] == [pr.data["proposal_id"]], "提案必须还在"
    applied = call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=pr.data["proposal_id"])
    ))

    assert applied["applied"] == 1
    text = body(book)
    assert "他推开门，屋里一个人也没有。" in text, "作者自己写的那一段必须原样留着"
    assert "风很大，他攥紧了伞柄。" in text and "他裹紧了外套" not in text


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


def test_apply_unknown_hunk_id_is_409_gone(book):
    pr = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_proposal_apply(api.ProposalApplyRequest(
            chapter_id=CID, proposal_id=pr.data["proposal_id"], hunk_ids=["h0000000000"]
        )))

    assert exc.value.status_code == 409
    assert exc.value.detail["reason"] == "gone"
    assert body(book) == ORIGINAL, "一个 id 认不出来就该整体收手，一个字都不写"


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

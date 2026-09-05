"""全书改动总览 —— 作者侧那本"还有什么悬着、最近动过哪几章"的账。

同一本账系统原先只喂给模型（unmerged_review_note）。这个端点把它变成作者能看的
一屏，因此计数必须和读侧注解、和正文里那套内联审阅同源，否则三处会数出三个数。

锁三件事：
1. 只数**还能应用**的改动：作者已经改掉那一处原话的既不计、也不显示（它落地不了，
   摆出来只会多出一个作者清理不了的概念）。反过来，作者改在别处时一处都不能少报 ——
   判据只管那一处本身。
2. "最近有没有动过"取章节文件 mtime，不取快照时间 —— 快照存的是"被覆盖掉的那一版"。
3. 不相关的章不出现：两百章全铺出来不叫总览。
"""

import asyncio
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from app.api.endpoints import project as api
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.project.project_context import project_context

# 三段式正文：改头尾两段、中间那段不动，才会真的算成两处改动（挨着的改动会被并成一处）
BODY_ONE = "他推开门。\n\n风很大。\n\n雨落了下来。"
BODY_TWO = "她收起伞。\n\n风很大。\n\n灯亮了。"
EDITED_ONE = "他推开门，屋里没人。\n\n风很大。\n\n雨落了下来，冰凉。"
CID1 = "chapter_00001"
CID2 = "chapter_00002"
CID3 = "chapter_00003"


def call(coro):
    return asyncio.run(coro)


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    """三章的书，都没动过：章 1、章 2 是三段式，章 3 一句话。"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    for title in ("开局", "转折", "收束"):
        call(api.create_chapter(api.CreateChapterRequest(title=title)))
    for no, text in ((1, BODY_ONE), (2, BODY_TWO), (3, "第三章正文。")):
        call(api.save_chapter_content(api.SaveChapterRequest(
            chapter_id=f"chapter_0000{no}", content=text, force_version=True
        )))
    return tmp_path


def save(no, content):
    call(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=f"chapter_0000{no}", content=content, force_version=True
    )))


def seed_proposal(project, chapter_no, new_body, base_body=None):
    """直接往提案库里放改动（不经写入闸门，免得测试依赖工具层）。

    基线一律取**不含 H1 的正文**：闸门传的就是 body_of(old_content)。这里多留一行
    H1，算出来的改动就会带着那行标题，对着真实正文定位不上 —— 被摘干净、整套计数
    当场全变 0，而错误看起来像"功能没生效"。

    base_body 默认取该章当前正文：落不了地的提案在 create 里就会被摘掉，
    所以正常路径下造不出"悬着但无效"的改动。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_text import body_of

    body = base_body if base_body is not None else body_of(
        chapter_utils.read_chapter(project, chapter_no) or ""
    )
    proposal = ChapterProposalStore(project).create(chapter_no, body, new_body)
    assert proposal is not None and proposal.hunks, "夹具没能产出提案"
    return proposal


def kill_oldest_hunk(project, chapter_no, hunk_index=0):
    """把**最早那份**提案的第 N 处改成"原话已不在正文里"，返回改掉的处数。

    挑"最早一份"必须按 created_at，不能 sorted(glob)[0]：prop_ 后面是随机 hex，
    按文件名挑中哪一份全看运气 —— 这条测试以前就因此随机地通过/失败（一次
    pending_hunks_total 拿到 2 而不是 1，就是这么来的，当时误判成缓存污染）。

    这种混合状态经 create()/GET 都造不出来（落不了地的当场摘掉），只能直接改盘上的
    JSON。留着它是为了钉住**计数算法**：数的是"还落得了地的处数"，不是记录条数。
    """
    directory = project / ".novelai" / "proposals" / f"chapter_{chapter_no:05d}"
    loaded = [
        (json.loads(p.read_text(encoding="utf-8")), p)
        for p in directory.glob("prop_*.json")
    ]
    assert loaded, "这一章没有提案可改"
    raw, path = min(loaded, key=lambda item: (item[0]["created_at"], item[0]["id"]))
    assert raw["hunks"][hunk_index]["old"], "纯新增的 hunk 没有原话可抹"

    raw["hunks"][hunk_index]["old"] = ["这一句作者早就整段删掉了。"]
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return 1


def touch_long_ago(project, chapter_no):
    """把某一章正文文件的时间戳推到八天前。"""
    path = next((project / "chapters").glob(f"chapter_{chapter_no:05d}_*.md"))
    old = (datetime.now(timezone.utc) - timedelta(days=8)).timestamp()
    os.utime(path, (old, old))


def overview(project):
    res = call(api.get_chapter_changes())
    return {c["chapter_id"]: c for c in res["chapters"]}, res


class TestListsWhatIsStillPending:
    def test_head_and_tail_edits_count_as_two_hunks(self, shelf):
        seed_proposal(shelf, 1, EDITED_ONE)

        listed, _ = overview(shelf)

        entry = listed[CID1]
        assert entry["pending_proposals"] == 1
        assert entry["pending_hunks"] == 2, "改第一、第三段，中间那段没动 ⇒ 两处"
        assert entry["title"] == "开局" and entry["order"] == 1

    def test_the_total_is_the_sum_over_chapters(self, shelf):
        seed_proposal(shelf, 1, EDITED_ONE)
        seed_proposal(shelf, 2, "她收起伞。\n\n风很大。\n\n灯还亮着。")

        _, res = overview(shelf)

        assert res["pending_hunks_total"] == 3
        assert res["recent_days"] == 7

    def test_the_heaviest_chapter_sorts_first(self, shelf):
        seed_proposal(shelf, 2, "她收起伞。\n\n风很大。\n\n灯还亮着。")
        seed_proposal(shelf, 1, EDITED_ONE)

        _, res = overview(shelf)

        assert [c["chapter_id"] for c in res["chapters"]][:2] == [CID1, CID2], \
            "悬着多的在前，作者该先处理它"

    def test_a_chapter_with_nothing_to_show_is_left_out(self, shelf):
        assert CID3 in overview(shelf)[0], "刚写过 ⇒ 该在"

        touch_long_ago(shelf, 3)

        assert CID3 not in overview(shelf)[0]


class TestUnapplicableWorkIsNotCounted:
    def test_author_rewriting_the_whole_chapter_zeroes_its_pending_count(self, shelf):
        """作者把那一章整个重写了：那些改动再也落不了地，就不该继续报"有 2 处待审"。"""
        seed_proposal(shelf, 1, EDITED_ONE)
        save(1, "整章被作者重写了一遍。")

        listed, _ = overview(shelf)

        assert listed[CID1]["pending_hunks"] == 0
        assert listed[CID1]["pending_proposals"] == 0

    def test_author_editing_a_different_paragraph_keeps_every_change_counted(self, shelf):
        """这次 bug 在总览这一层的账：作者补的是**另一段**，三处改动一处都不能少报。

        判据用整章指纹时，这一章的计数会当场归零 —— 侧栏的角标也跟着消失，
        于是那两处 AI 改动既没人被提示去看，也再没有入口处理它们。
        """
        seed_proposal(shelf, 1, EDITED_ONE)

        save(1, BODY_ONE + "\n\n作者自己在末尾补了一段。")

        listed, res = overview(shelf)

        assert listed[CID1]["pending_hunks"] == 2, "改在别处不该把这章的待审账抹平"
        assert res["pending_hunks_total"] == 2

    def test_only_the_applicable_ones_are_counted_in_a_mixed_proposal(self, shelf):
        """计数算法本身：一份两处里有一处已被改掉原话 → 只数还落得了地的那几处。"""
        seed_proposal(shelf, 1, EDITED_ONE)                                # 首段、尾段各一处
        seed_proposal(shelf, 1, "他推开门。\n\n风很大。\n\n雨落了下来，冰凉。")   # 只改尾段一处
        kill_oldest_hunk(shelf, 1)

        listed, res = overview(shelf)

        assert listed[CID1]["pending_proposals"] == 2, "两份里都还剩能落地的改动"
        assert listed[CID1]["pending_hunks"] == 2, "三处里有一处已被改掉原话 ⇒ 数两处"
        assert res["pending_hunks_total"] == 2

    def test_no_stale_field_reaches_the_response(self, shelf):
        """失效不是作者要管理的概念 —— 一个字段都不给，免得长出一个"清理"入口。"""
        seed_proposal(shelf, 1, EDITED_ONE)
        kill_oldest_hunk(shelf, 1)

        _, res = overview(shelf)

        for entry in res["chapters"]:
            assert not any("stale" in key for key in entry)


class TestRecencyUsesTheChapterFile:
    def test_a_recently_written_chapter_shows_up_without_anything_pending(self, shelf):
        """作者问的是"我这阵子动了什么"，不只是"还有什么没处理"。"""
        listed, _ = overview(shelf)

        assert listed[CID1]["pending_hunks"] == 0
        assert listed[CID1]["updated_at"].endswith("Z")

    def test_an_idle_chapter_with_pending_work_still_shows_up(self, shelf):
        """悬着的比"最近动过"优先：八天没碰、还压着两处待确认，正是最该被看见的。"""
        seed_proposal(shelf, 3, "第三章正文，改过了。")
        touch_long_ago(shelf, 3)

        listed, _ = overview(shelf)

        assert listed[CID3]["pending_hunks"] == 1


class TestResponseShape:
    def test_no_absolute_paths_and_no_dead_keys(self, shelf):
        _, res = overview(shelf)

        assert set(res) == {"success", "pending_hunks_total", "recent_days", "chapters"}
        for entry in res["chapters"]:
            assert set(entry) == {
                "chapter_id", "order", "title",
                "pending_proposals", "pending_hunks", "updated_at",
            }
            assert "/" not in entry["chapter_id"]

    def test_unopened_project_is_a_400_not_a_500(self, tmp_path, monkeypatch):
        from fastapi import HTTPException

        monkeypatch.setattr(project_context, "is_project_open", lambda: False)
        monkeypatch.setattr(project_context, "get_project_path", lambda: None)

        with pytest.raises(HTTPException) as exc:
            call(api.get_chapter_changes())

        assert exc.value.status_code == 400

    def test_a_brand_new_empty_book_returns_an_empty_overview(self, tmp_path, monkeypatch):
        monkeypatch.setattr(project_context, "is_project_open", lambda: True)
        monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)

        res = call(api.get_chapter_changes())

        assert res["chapters"] == [] and res["pending_hunks_total"] == 0

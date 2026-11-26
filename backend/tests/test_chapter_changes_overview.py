"""全书改动总览 —— 作者侧那本"还有什么没处置、最近动过哪几章"的账。

⚠️ 2026-11-10 语义翻面：这本账数的不再是"还悬着等写入的改动"，而是**已经生效、作者还没逐处
收下或退回**的改动。响应键名（`pending_hunks` / `pending_hunks_total` / `pending_proposals`）
是前端契约，本轮不改名，读它们的人要按新含义读。

同一本账系统原先只喂给模型（旧 `unmerged_review_note` 那句"待审提案尚未写入正文、检索覆盖
不到" —— 那句话随翻面一起删了，它在今天是一句谎话）。这个端点把它变成作者能看的一屏，
因此计数必须和读侧注解、和正文里那套内联审阅**同源**，否则三处会数出三个数。

锁四件事：
1. 只数**还能退回**的改动：作者已经把那一处的现文改掉原话的既不计、也不显示（点退回必然
   409，摆出来只会多出一个作者清理不了的概念）。反过来，作者改在**别处**时一处都不能少报 ——
   判据只管那一处本身。这条是旧语义就立着的规矩，只是判据换了方向，值得重钉一次。
2. "最近有没有动过"取章节文件 mtime，不取快照时间 —— 快照存的是"被覆盖掉的那一版"。
3. 不相关的章不出现：两百章全铺出来不叫总览。
4. 2026-11-10 加的第二栏（`assets`：最近 AI 动过的**非正文物件**）——它是**只读的一栏**：
   条数**绝不进** `pending_hunks_total`（那一格现在是"等你逐处收下或退回的处数"，并进来
   就成了谎话），读不出就整块空着、**不许拦住正文那本账**。聚合本身的判据在
   `test_recent_asset_changes.py`，这里只钉这本账的两支**互不污染**。

夹具 `land_change()` 一律**先写盘再记账**：只登记不写盘造的是一条指向"盘上不存在的内容"的
假账，而这条读取路径按"此刻盘上的正文"回收（`pending_review_summary`），假账会在数之前被
摘光，整套计数当场全变 0，而错误看起来像"功能没生效"。
"""

import asyncio
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from app.api.endpoints import project as api
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.project.project_context import project_context

# 四段式正文：改头、尾两段、中间两段不动，才会真的算成两处改动（挨着的改动会被并成一处）
BODY_ONE = "他推开门。\n\n风很大。\n\n雨落了下来。\n\n灯还亮着。"
EDITED_ONE = "他推开门，屋里没人。\n\n风很大。\n\n雨落了下来，冰凉。\n\n灯还亮着。"
EDITED_ONE_MID = "他推开门，屋里没人。\n\n风很大，AI 也顺了中段。\n\n雨落了下来，冰凉。\n\n灯还亮着。"
BODY_TWO = "她收起伞。\n\n风很大。\n\n灯亮了。"
EDITED_TWO = "她收起伞。\n\n风很大。\n\n灯还亮着。"
CID1 = "chapter_00001"
CID2 = "chapter_00002"
CID3 = "chapter_00003"


def call(coro):
    return asyncio.run(coro)


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    """三章的书，都没动过：章 1、章 2 是四段/三段式，章 3 一句话。"""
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


def disk_body(project, chapter_no):
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_text import body_of

    return body_of(chapter_utils.read_chapter(project, chapter_no) or "")


def land_change(project, chapter_no, landed_body, source_tool="edit_file"):
    """AI 把这一章**落盘成了** `landed_body`，并留下一条未处置账目（不经工具层）。

    基线一律取**此刻盘上、不含 H1 的正文**：多留一行 H1，算出来的改动就会带着那行标题，
    对着真实正文定位不上 —— 被摘干净、整套计数当场全变 0。
    写盘在前、记账在后（与 `file_tools._note_chapter_change` 同一个顺序）：退不回去的账
    在记账那一刻就被回收，所以正常路径下根本造不出"挂着但无效"的改动 —— 那种状态只能
    靠 `kill_oldest_hunk` 直接改 JSON 来钉计数算法。
    """
    prev_body = disk_body(project, chapter_no)
    if landed_body != prev_body:
        save(chapter_no, landed_body)
    proposal = ChapterProposalStore(project).record_landed_change(
        chapter_no, prev_body=prev_body, landed_body=landed_body, source_tool=source_tool
    )
    assert proposal is not None and proposal.hunks, "夹具没能产出一条账目"
    return proposal


def kill_oldest_hunk(project, chapter_no, hunk_index=0):
    """把**最早那份**账的第 N 处的现文改成"正文里根本没有的那句"，返回改掉的处数。

    挑"最早一份"必须按 created_at，不能 sorted(glob)[0]：prop_ 后面是随机 hex，
    按文件名挑中哪一份全看运气 —— 这条测试以前就因此随机地通过/失败（一次
    pending_hunks_total 拿到 2 而不是 1，就是这么来的，当时误判成缓存污染）。

    这种混合状态经落盘 + 记账都造不出来（退不回去的当场被摘掉），只能直接改盘上的 JSON。
    留着它是为了钉住**计数算法**：数的是"还退得回去的处数"，不是记录条数。
    """
    directory = project / ".novelai" / "proposals" / f"chapter_{chapter_no:05d}"
    loaded = [
        (json.loads(p.read_text(encoding="utf-8")), p)
        for p in directory.glob("prop_*.json")
    ]
    assert loaded, "这一章没有账目可改"
    raw, path = min(loaded, key=lambda item: (item[0]["created_at"], item[0]["id"]))
    assert raw["hunks"][hunk_index]["old"], "AI 删掉的那一处没有现文可抹（`old` 为空）"

    raw["hunks"][hunk_index]["old"] = ["这一句作者早就整段删掉了。"]
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return 1


def touch_long_ago(project, chapter_no):
    """把某一章正文文件的时间戳推到八天前。"""
    path = next((project / "chapters").glob(f"chapter_{chapter_no:05d}_*.md"))
    old = (datetime.now(timezone.utc) - timedelta(days=8)).timestamp()
    os.utime(path, (old, old))


def note_asset_writes(project, rows):
    """往会话事件流里落几条「AI 改了非正文物件」的记录（`(相对路径, 处数)`），只造原料。

    不经工具层，是因为这里要钉的是**这本账的两支互不污染**，不是埋点本身
    （埋点与聚合那些判据在 `test_recent_asset_changes.py`，那里真走工具链）。
    时刻用裸本地串（与 `event_log.append` 真实落的那个形状一致），但**越靠前的那一组越新**：
    那一栏按"最后一次改动"倒序，测试要的先后必须由这里明说，而不是由落盘顺序碰运气。
    """
    events_dir = project / ".novelai" / "agent" / "events"
    events_dir.mkdir(parents=True, exist_ok=True)
    lines, seq = [], 0
    for index, (path, times) in enumerate(rows):
        stamp = (datetime.now() - timedelta(minutes=index)).isoformat()
        for _ in range(times):
            seq += 1
            lines.append(json.dumps({
                "seq": seq, "ts": stamp, "type": "nonchapter/write",
                "data": {"path": path, "tool": "write_file", "operation": "",
                         "baseline": "", "turn": 1, "step": seq},
            }, ensure_ascii=False))
    (events_dir / "sess_overview.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def overview(project):
    res = call(api.get_chapter_changes())
    return {c["chapter_id"]: c for c in res["chapters"]}, res


class TestListsWhatIsStillUnresolved:
    def test_head_and_tail_edits_count_as_two_hunks(self, shelf):
        land_change(shelf, 1, EDITED_ONE)

        listed, _ = overview(shelf)

        entry = listed[CID1]
        assert entry["pending_proposals"] == 1
        assert entry["pending_hunks"] == 2, "改第一、第三段，中间两段没动 ⇒ 两处"
        assert entry["title"] == "开局" and entry["order"] == 1

    def test_the_total_is_the_sum_over_chapters(self, shelf):
        land_change(shelf, 1, EDITED_ONE)
        land_change(shelf, 2, EDITED_TWO)

        _, res = overview(shelf)

        assert res["pending_hunks_total"] == 3
        assert res["recent_days"] == 7

    def test_the_heaviest_chapter_sorts_first(self, shelf):
        land_change(shelf, 2, EDITED_TWO)
        land_change(shelf, 1, EDITED_ONE)

        _, res = overview(shelf)

        assert [c["chapter_id"] for c in res["chapters"]][:2] == [CID1, CID2], \
            "没处置多的在前，作者该先处理它"

    def test_a_chapter_with_nothing_to_show_is_left_out(self, shelf):
        assert CID3 in overview(shelf)[0], "刚写过 ⇒ 该在"

        touch_long_ago(shelf, 3)

        assert CID3 not in overview(shelf)[0]


class TestChangesThatCannotBeRevertedAreNotCounted:
    def test_author_rewriting_the_whole_chapter_zeroes_its_pending_count(self, shelf):
        """作者把那一章整个重写了：那些改动再也退不回去，就不该继续报"有 2 处待处置"。"""
        land_change(shelf, 1, EDITED_ONE)
        save(1, "整章被作者重写了一遍。")

        listed, _ = overview(shelf)

        assert listed[CID1]["pending_hunks"] == 0
        assert listed[CID1]["pending_proposals"] == 0

    def test_author_editing_a_different_paragraph_keeps_every_change_counted(self, shelf):
        """这次 bug 在总览这一层的账：作者补的是**另一段**，两处改动一处都不能少报。

        判据用整章指纹时，这一章的计数会当场归零 —— 侧栏的角标也跟着消失，
        于是那两处 AI 改动既没人被提示去看，也再没有入口处理它们。
        """
        land_change(shelf, 1, EDITED_ONE)

        save(1, f"{EDITED_ONE}\n\n作者自己在末尾补了一段。")

        listed, res = overview(shelf)

        assert listed[CID1]["pending_hunks"] == 2, "改在别处不该把这章的账抹平"
        assert res["pending_hunks_total"] == 2

    def test_the_author_rewriting_one_paragraph_prunes_just_that_one(self, shelf):
        """🔴 新判据（方向与旧语义相反）的那一面：作者把**那一处**自己重写了。

        AI 落盘时写进去的那几个字已经不在正文里 ⇒ 这一处再也退不回去（点下去必然 409）：
        既不许计入全书计数，也要在作者下一次拉这一章时被真的摘走。
        与上面那条是一对：改在别处一处都不能少报，改在这一处一处都不能多报。
        """
        proposal = land_change(shelf, 1, EDITED_ONE)            # 头段、第三段各一处
        rewrote_head = "他推开门，门槛绊了他一下。\n\n风很大。\n\n雨落了下来，冰凉。\n\n灯还亮着。"

        save(1, rewrote_head)

        listed, res = overview(shelf)
        assert listed[CID1]["pending_hunks"] == 1, "被作者重写掉的那一处不许继续计数"
        assert res["pending_hunks_total"] == 1

        # 总览只数不删；真正的摘走发生在作者拉这一章的时候，而且只摘那一处
        hunks = call(api.get_chapter_proposals(chapter_id=CID1))["proposals"][0]["hunks"]
        assert [h["id"] for h in hunks] == [proposal.hunks[1].id]
        assert hunks[0]["landed"] == ["雨落了下来，冰凉。"], "留下的必须是还没被作者动过的那一处"
        assert disk_body(shelf, 1) == rewrote_head, "摘走一处 = 只删账目，正文一个字不许动"
        assert overview(shelf)[0][CID1]["pending_hunks"] == 1, "账摘干净之后计数仍然只数那一处"

    def test_only_the_revertible_ones_are_counted_in_a_mixed_proposal(self, shelf):
        """计数算法本身：两份账三处里有一处已被改掉现文 → 只数还退得回去的那两处。"""
        land_change(shelf, 1, EDITED_ONE)             # 头段、第三段各一处
        land_change(shelf, 1, EDITED_ONE_MID)         # 中段另改一处（不碰前两处的现文）
        first, second = ChapterProposalStore(shelf).list_pending(1)
        assert (len(first.hunks), len(second.hunks)) == (2, 1), "两份账共三处"
        assert first.created_at < second.created_at, \
            "'最早那份'按时间分得出新旧，否则 `kill_oldest_hunk` 挑中谁全看运气"
        kill_oldest_hunk(shelf, 1)

        listed, res = overview(shelf)

        assert listed[CID1]["pending_proposals"] == 2, "两份里都还剩退得回去的改动"
        assert listed[CID1]["pending_hunks"] == 2, "三处里有一处已被改掉现文 ⇒ 数两处"
        assert res["pending_hunks_total"] == 2

    def test_no_stale_field_reaches_the_response(self, shelf):
        """退不回去不是作者要管理的概念 —— 一个字段都不给，免得长出一个"清理"入口。"""
        land_change(shelf, 1, EDITED_ONE)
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
        """没处置的比"最近动过"优先：八天没碰、还压着两处待退回，正是最该被看见的。"""
        land_change(shelf, 3, "第三章正文，AI 改过了。")
        touch_long_ago(shelf, 3)

        listed, _ = overview(shelf)

        assert listed[CID3]["pending_hunks"] == 1


class TestResponseShape:
    def test_no_absolute_paths_and_no_dead_keys(self, shelf):
        _, res = overview(shelf)

        assert set(res) == {
            "success", "pending_hunks_total", "recent_days", "chapters", "assets",
        }
        for entry in res["chapters"]:
            assert set(entry) == {
                "chapter_id", "order", "title",
                "pending_proposals", "pending_hunks", "updated_at",
            }
            assert "/" not in entry["chapter_id"]
        for row in res["assets"]:
            assert set(row) == {"path", "label", "writes", "last_at"}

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
        assert res["assets"] == [], "空的那一栏也是一句人话（最近没动过），不是缺键、不是错误"


class TestTheTwoLanesNeverMix:
    """正文那本账（可逐处处置）与地基文件那一栏（只读）之间的**隔离**。

    两支共用一个端点、一个窗口，但数的是两件不同的事。最容易被悄悄改坏的正是这条边界：
    有人"顺手"把那一栏的条数加进角标那个数，作者就会看到一个他处置不了的数字，
    而那个数字本来唯一的用处是告诉他"有几处还等你表态"。
    """

    def test_asset_writes_never_enter_the_pending_total(self, shelf):
        land_change(shelf, 1, EDITED_ONE)                # 正文：两处未处置
        note_asset_writes(shelf, [
            (".novelai/world_bible/outline.json", 3),
            (".novelai/world_bible/characters.json", 1),
        ])

        _, res = overview(shelf)

        assert res["pending_hunks_total"] == 2, "正文两处；地基那四处一处都不许并进来"
        assert [(r["label"], r["writes"]) for r in res["assets"]] == [("大纲", 3), ("角色", 1)]

    def test_the_chapter_order_still_follows_the_pending_count(self, shelf):
        """排序判据也没被那一栏污染：仍是"未处置多的在前，同样多的按章序"。"""
        land_change(shelf, 2, EDITED_TWO)                 # 章 2 一处
        note_asset_writes(shelf, [(".novelai/world_bible/outline.json", 9)])

        _, res = overview(shelf)

        assert [c["chapter_id"] for c in res["chapters"]] == [CID2, CID1, CID3], (
            "地基那一栏有九处也不该把哪一章顶到前面 —— 它不参与正文这本账的排序"
        )
        assert res["assets"][0]["writes"] == 9

    def test_a_broken_asset_column_never_blocks_the_chapter_account(self, shelf, monkeypatch):
        """这一栏是提示，正文那本才是权威账本：提示读不出 = 整块空着，正文照常返回。"""
        from app.services.world_bible import changes as asset_projection

        land_change(shelf, 2, EDITED_TWO)

        def boom(*_args, **_kwargs):
            raise RuntimeError("事件流读不动")

        monkeypatch.setattr(asset_projection, "describe_recent_asset_changes", boom)

        listed, res = overview(shelf)

        assert res["success"] and res["pending_hunks_total"] == 1
        assert listed[CID2]["pending_hunks"] == 1
        assert res["assets"] == []

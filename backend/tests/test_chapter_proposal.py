"""章节改动账本 —— hunk 引擎与存储层契约测试。

⚠️ 2026-11-10 语义翻面：AI 的正文改动**当场落盘**，这本账记的是"已生效、作者尚未处置"。
本文件只钉账本的两层底座：**纯算法**（`compute_hunks` / `apply_hunks` / 段落定位）与
**存储**（`record_landed_change` / `prune_unapplicable` / `proposal_view`）。
真的写盘路径由 `tests/test_auto_landing.py` 钉，处置端点的对外含义由
`tests/test_chapter_review_gate.py` 钉 —— 这里不重复那两条。

锁五件事：
1. hunk 引擎是**方向无关**的：`compute_hunks(a, b)` 产出的 hunk 打上去把 a 变成 b。
   账本用的是 `compute_hunks(现正文, 原文)`，于是同一套定位/拼装产出的动作就叫"退回"。
   ⇒ 引擎用例里 `old`/`new` 只是 diff 的两端；**存储层用例里的 `old` 是此刻盘上的字、
   `new` 是退回之后会变回的原文**，别把两种读法混起来。
2. 锚点是段落文本而不是行号 —— 处置了前面的改动，后面的必须还能正确落位；
   同一句话在章里出现两遍时，第二处不能被拉回第一处的位置。
3. 未被触碰的区间逐字节原样 —— 退回一处不得顺带重排全章空行
   （那会让 text_hash 变化、索引判 stale、L1 全量重提取）。
4. 定位失败时拒写而不是硬写 —— 新语义读作"某一处的**现文**已被作者改掉 ⇒ 退不回去"：
   宁可摘掉这一处，也不能覆盖作者自己的字。而"退不回去"只算**那一处本身**，
   作者改在这章别处不算（曾经用整章指纹当判据，把一堆完全能退回的改动当垃圾回收了）。
5. **记账发生在落盘之后**，所以本文件的夹具一律先把 `landed_body` 真写进章节文件
   再记账（`land()`）。只登记不写盘的造法是错的：那是一条指向"盘上不存在的内容"的
   假账，任何走 `prune_unapplicable` 的读取路径都会当场把它摘掉，用例会以
   "账目莫名消失"的形式失败，而不是以"夹具写错了"的形式失败。
"""

import json
from pathlib import Path

import pytest

from app.services.chapter.chapter_proposal import (
    INVALIDATED_BEFORE,
    INVALIDATED_BY_WRITE,
    INVALIDATED_PREFIX,
    INVALIDATED_UNKNOWN,
    ChapterProposalStore,
    Hunk,
    InvalidatedLanding,
    LocateError,
    Proposal,
    applicable_hunks,
    apply_hunks,
    compute_hunks,
    hunk_is_applicable,
    proposal_view,
)
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_text import body_of

PROP_SUBPATH = Path(".novelai") / "proposals"


# ==================== hunk 引擎 ====================


def test_replace_single_paragraph_roundtrip():
    old = "第一段。\n\n第二段。\n\n第三段。"
    new = "第一段。\n\n第二段改写。\n\n第三段。"

    hunks = compute_hunks(old, new)

    assert len(hunks) == 1, "只改一段就该只有一个 hunk"
    assert hunks[0].old == ("第二段。",)
    assert hunks[0].new == ("第二段改写。",)
    assert apply_hunks(old, hunks) == new


def test_no_change_yields_no_hunks():
    assert compute_hunks("同样的一段。", "同样的一段。") == []


def test_insertion_uses_after_anchor():
    old = "开头。\n\n结尾。"
    new = "开头。\n\n中间。\n\n结尾。"

    hunks = compute_hunks(old, new)

    assert len(hunks) == 1
    assert hunks[0].kind == "insert"
    assert hunks[0].old == ()
    assert hunks[0].after == "开头。", "纯插入必须记住自己紧跟在哪一段之后"
    assert apply_hunks(old, hunks) == new


def test_deletion_leaves_no_blank_gap():
    old = "开头。\n\n删掉我。\n\n结尾。"
    new = "开头。\n\n结尾。"

    hunks = compute_hunks(old, new)

    assert hunks[0].kind == "delete"
    assert apply_hunks(old, hunks) == new


def test_append_at_chapter_end():
    """续写：锚点是最后一段，插入点后面只剩收尾换行。"""
    for old, new in (
        ("第一段。\n\n第二段。", "第一段。\n\n第二段。\n\n续上一句。"),
        ("第一段。\n\n第二段。\n", "第一段。\n\n第二段。\n\n续上一句。\n"),
        ("", "凭空开新的一章。"),
    ):
        hunks = compute_hunks(old, new)
        assert hunks, f"{old!r} → {new!r} 应产出改动"
        assert apply_hunks(old, hunks) == new


def test_insert_at_chapter_start():
    old = "第二段。"
    new = "第一段。\n\n第二段。"

    hunks = compute_hunks(old, new)

    assert hunks[0].after is None, "开头插入没有前置段可锚"
    assert apply_hunks(old, hunks) == new


def test_untouched_region_preserved_byte_for_byte():
    """未被触碰的段落连空行数目都不许改：重排空行 = 全章 text_hash 跳变。"""
    old = "甲。\n\n\n\n乙。\n\n    \n丙。\n\n丁。"  # 故意留着多余空行与-only-空白行
    new = old.replace("乙。", "乙改。")

    out = apply_hunks(old, compute_hunks(old, new))

    assert out == new
    assert "\n\n\n\n甲" not in out  # 甲之前的多余空行原样保留
    assert "甲。\n\n\n\n乙改。" in out


def test_duplicate_paragraphs_do_not_collide():
    """同一句出现两遍，只改第二遍：处置后不能改到第一遍头上。"""
    old = "重复。\n\n上下文A。\n\n重复。\n\n上下文B。"
    new = "重复。\n\n上下文A。\n\n重复改。\n\n上下文B。"

    hunks = compute_hunks(old, new)

    out = apply_hunks(old, hunks)

    assert out == new
    assert out.count("重复改。") == 1


def test_applying_a_subset_of_hunks_does_not_shift_the_others():
    """只动第 1、3 处：第 2 处被跳过后不该漂移错位（逐处「收下 / 退回」的底座）。"""
    old = "一。\n\n二。\n\n三。\n\n四。"
    new = "一变。\n\n二变。\n\n三变。\n\n四。"

    hunks = compute_hunks(old, new)
    assert len(hunks) == 3

    selected = [hunks[0], hunks[2]]
    out = apply_hunks(old, selected)

    assert out == "一变。\n\n二。\n\n三变。\n\n四。"


def test_stacked_accounts_revert_independently():
    """账 A 退回之后，账 B 仍可定位（段落文本锚点不受行号漂移影响）。"""
    base = "一。\n\n二。\n\n三。"
    h_a = compute_hunks(base, "一变。\n\n二。\n\n三。")
    h_b = compute_hunks(base, "一。\n\n二。\n\n三变。")

    after_a = apply_hunks(base, h_a)
    after_b = apply_hunks(after_a, h_b)

    assert after_b == "一变。\n\n二。\n\n三变。"


def test_locate_failure_raises_not_silent_write():
    """那一处的现文已不在正文里 ⇒ 抛错，绝不硬写（作者的字不能被一次退回盖掉）。"""
    hunks = compute_hunks("一。\n\n二。", "一。\n\n改变。")
    moved_on = "一。\n\n二已经被用户自己删了。"

    with pytest.raises(LocateError):
        apply_hunks(moved_on, hunks)


def test_title_change_produces_no_body_hunks():
    """改标题走 rename：账本只看正文，H1 变化不得混进改动（否则会从后门改标题）。"""
    old = body_of("# 旧题\n\n正文。")
    new = body_of("# 新题\n\n正文。")

    assert compute_hunks(old, new) == []


# ==================== 存储 ====================


def make_chapter(root, chapter_no, body, title=None):
    """在盘上真建一章。编号按调用顺序发，所以多章时要按章号从小到大建。"""
    return ChapterStore(root).create(title or f"第{chapter_no}章", body)


def disk_body(root, chapter_no):
    entry = ChapterStore(root).index.by_no(chapter_no)
    assert entry is not None, f"第{chapter_no}章不在盘上（夹具漏了 make_chapter）"
    return body_of(entry.path.read_text(encoding="utf-8"))


def land(root, chapter_no, landed_body, prev_body=None, **kwargs):
    """AI 把这一章**落盘成了** `landed_body`，并留下一条未处置账目。

    顺序与生产代码一致（`file_tools._note_chapter_change` 挂在 `os.replace` 之后）：
    先写盘、再记账。`prev_body` 默认取此刻盘上的正文 —— 那正是工具读到的"改前那一版"。
    """
    store = ChapterProposalStore(root)
    prev = disk_body(root, chapter_no) if prev_body is None else prev_body
    if landed_body != prev:
        ChapterStore(root).save_content(chapter_no, landed_body)
    kwargs.setdefault("source_tool", "edit_file")
    return store.record_landed_change(
        chapter_no, prev_body=prev, landed_body=landed_body, **kwargs
    )


def test_record_landed_change_persists_and_lists(tmp_path):
    make_chapter(tmp_path, 1, "一。\n\n二。")

    prop = land(tmp_path, 1, "一。\n\n二变。", source_tool="edit_file")

    assert prop is not None
    store = ChapterProposalStore(tmp_path)
    pending = store.list_pending(1)
    assert [p.id for p in pending] == [prop.id]
    assert store.get(1, prop.id).source_tool == "edit_file"
    assert (tmp_path / PROP_SUBPATH / "chapter_00001" / f"{prop.id}.json").exists()
    # 方向（最危险的一条）：`old` 是此刻盘上的字，`new` 是点退回会变回的原文
    assert (prop.hunks[0].old, prop.hunks[0].new) == ((("二变。",), ("二。",)))


def test_writing_the_same_version_again_leaves_one_account(tmp_path):
    """模型把同一版再写一遍 ⇒ 盘上没变 → `prev_body == landed_body` → hunks 空 → 不记账。

    旧语义在这里靠"重复提交合并成一份"收敛；改动既然已经落盘，空转本身就收敛，
    不需要再拿指纹去猜它是不是在绕圈子。
    """
    make_chapter(tmp_path, 1, "一。\n\n二。")

    first = land(tmp_path, 1, "一。\n\n二变。")
    second = land(tmp_path, 1, "一。\n\n二变。")

    assert second is None, "一字未改的重写不该再挂一条账"
    assert [p.id for p in ChapterProposalStore(tmp_path).list_pending(1)] == [first.id]


def test_identical_body_records_nothing(tmp_path):
    store = ChapterProposalStore(tmp_path)

    assert store.record_landed_change(
        1, prev_body="一。\n\n二。", landed_body="一。\n\n二。"
    ) is None
    assert store.list_pending(1) == []


def test_unresolved_accounts_are_never_dropped_for_being_many(tmp_path):
    """记账**没有上限**（旧 `MAX_PENDING_PER_CHAPTER` 连同"超限就抛错"一起删了）。

    超限丢弃在新语义下不是"少一条提示"，是系统自己造出一个"AI 改了而账上查无此事"的洞 ——
    那正是这本账存在的理由的反面。堆叠的压力由界面折叠解决，不靠削账本。
    """
    originals = [f"第{i}段原话。" for i in range(25)]
    make_chapter(tmp_path, 1, "\n\n".join(originals))

    current = list(originals)
    for i in range(25):
        current[i] = f"第{i}段AI改过。"
        assert land(tmp_path, 1, "\n\n".join(current)) is not None, f"第{i}次落盘没记上账"

    pending = ChapterProposalStore(tmp_path).list_pending(1)
    assert len(pending) == 25, "一条都不许因为「太多」被丢掉"
    assert sum(len(p.hunks) for p in pending) == 25


def test_recording_a_new_landing_recycles_accounts_that_cannot_be_reverted(tmp_path):
    """写新账之前先回收"退不回去"的旧账。

    旧语义收它的理由是"它们会把额度顶死"—— 额度已经没有了，今天的理由更硬：
    一条点退回必然 409 的记录继续占着读侧计数，作者会对着一个反复点击、永远没反应的
    工具条以为界面坏了。
    """
    make_chapter(tmp_path, 1, "旧正文。")
    store = ChapterProposalStore(tmp_path)

    dead = land(tmp_path, 1, "旧正文改。")
    alive = land(tmp_path, 1, "新正文改。")

    assert store.get(1, dead.id) is None, "AI 那一版已被后来的落盘盖掉，退不回去了"
    assert [p.id for p in store.list_pending(1)] == [alive.id]
    assert (alive.hunks[0].old, alive.hunks[0].new) == (("新正文改。",), ("旧正文改。",))


def test_delete_is_recycling_not_the_author_saying_no(tmp_path):
    """`delete` 只把账摘掉（失效回收用它），作者的"退回"必须留痕 —— 两者的分界。

    少了留痕，一次退回与"AI 根本没提过"在磁盘上完全同形，模型下一轮必然原样再改一遍。
    """
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    prop = land(tmp_path, 1, "一。\n\n二变。")

    assert store.delete(1, prop.id) is True
    assert store.get(1, prop.id) is None
    assert store.list_rejected(1) == [], "回收不是作者表过态，不该写成 `rej_`"
    assert store.delete(1, prop.id) is False, "重复删除不是错误，但也不能报成功删了东西"


def test_corrupt_file_skipped_not_fatal(tmp_path):
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    good = land(tmp_path, 1, "一。\n\n二变。")
    bad = tmp_path / PROP_SUBPATH / "chapter_00001" / "prop_broken.json"
    bad.write_text("{ 这不是 JSON", encoding="utf-8")

    pending = store.list_pending(1)

    assert [p.id for p in pending] == [good.id]


def test_count_pending_by_chapter(tmp_path):
    make_chapter(tmp_path, 1, "一。\n\n二。")
    make_chapter(tmp_path, 2, "三。")
    store = ChapterProposalStore(tmp_path)
    # 同一章两份账要落在**不同段落**上：同一处被第二次落盘盖掉之后，第一份就退不回去了
    land(tmp_path, 1, "一变。\n\n二。")
    land(tmp_path, 1, "一变。\n\n二变。")
    land(tmp_path, 2, "三变。")

    assert store.count_pending_by_chapter() == {"chapter_00001": 2, "chapter_00002": 1}


def test_count_pending_ignores_stray_dirs(tmp_path):
    """.novelai/proposals 下混进非章节目录时不得崩，也不得报出幽灵计数。"""
    root = tmp_path / PROP_SUBPATH / "not_a_chapter"
    root.mkdir(parents=True)
    (root / "prop_x.json").write_text("{}", encoding="utf-8")

    assert ChapterProposalStore(tmp_path).count_pending_by_chapter() == {}


def test_get_rejects_id_filename_mismatch(tmp_path):
    """内容与文件名不一致时认目录里那个 id：否则前端拿到一条点不动的账。"""
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    prop = land(tmp_path, 1, "一。\n\n二变。")
    path = tmp_path / PROP_SUBPATH / "chapter_00001" / f"{prop.id}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["id"] = "prop_other"
    path.write_text(json.dumps(raw), encoding="utf-8")

    assert store.get(1, prop.id) is None


def test_proposal_survives_roundtrip(tmp_path):
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    prop = land(tmp_path, 1, "一变。\n\n二。\n\n新增。")

    got = store.get(1, prop.id)

    assert got.hunks == prop.hunks
    assert len(prop.hunks) == 2, "改写一处 + 删掉一段 ⇒ 两处各自可退"


# ==================== 生效性判据与展示 ====================


def one_proposal(hunks):
    return Proposal(
        id="prop_t", chapter_no=1, hunks=tuple(hunks),
        source_tool="edit_file", created_at=0,
    )


def test_hunk_id_recognises_the_change_not_its_position():
    """id 是"哪一处改动"的答案，而且这个答案不受它是第几处影响。"""
    a = Hunk(old=("二变。",), new=("二。",), after="一。")
    twin = Hunk(old=("二变。",), new=("二。",), after="一。")
    elsewhere = Hunk(old=("二变。",), new=("二。",), after="另一段。")

    assert a.id == twin.id, "同样的改动就是同一个身份 —— 摘掉旁边的兄弟也不会改名"
    assert a.id != elsewhere.id, "发生的地方不同就是两件事"
    assert a.id.startswith("h") and len(a.id) == 11


def test_view_names_the_two_sides_by_what_the_author_sees():
    """视图层用说人话的键钉死方向：`landed` = 此刻正文里的字，`original` = 退回会变回的。

    存储层那一对 `old` / `new` 是**退回方向**，按字面读必然读反，所以这里刻意不再输出它们
    （断言用集合而不是 `.get() is None` —— 键还在、只是值为 null 的话后者也一样通过）。
    """
    # AI 把「二。」改成了「二变。」⇒ 账上的 hunk 是反的：old 装现文
    view = proposal_view(one_proposal([Hunk(old=("二变。",), new=("二。",), after="一。")]))

    assert list(view[0]) == ["id", "kind", "landed", "original", "anchor", "added", "removed"]
    assert view[0]["landed"] == ["二变。"] and view[0]["original"] == ["二。"]
    assert view[0]["kind"] == "replace"


def test_view_kind_is_named_by_what_the_ai_did_not_by_the_revert():
    """`Hunk.kind` 说的是**动作**（退回要干什么），视图层的 `kind` 说的是 AI 干了什么。

    两侧恰好相反，混用的后果是界面告诉作者"AI 删了这段"而作者看到的是自己多了几段字。
    `added` / `removed` 同理按"原文 → 现文"算：`+` 必须是作者新看到的字。
    """
    ai_added = one_proposal([Hunk(old=("AI 新增的一段。",), new=(), after="一。")])
    ai_deleted = one_proposal([Hunk(old=(), new=("作者原来那段。",), after="一。")])

    added = proposal_view(ai_added)[0]
    deleted = proposal_view(ai_deleted)[0]

    assert ai_added.hunks[0].kind == "delete", "存储层说的是动作：退回 = 把现文删掉"
    assert added["kind"] == "insert" and added["added"] == 1 and added["removed"] == 0
    assert ai_deleted.hunks[0].kind == "insert", "退回要把原文插回来"
    assert deleted["kind"] == "delete" and deleted["added"] == 0 and deleted["removed"] == 1


def test_author_editing_another_paragraph_does_not_make_a_change_irrevertible():
    """这次修掉的 bug（判据只管那一处）。

    作者在这章**别处**改了字：整章指纹变了，可这一处 AI 写进去的字还原封不动躺在正文里，
    点退回打得上。以前用整章指纹当判据，这种账会被当场回收 —— 作者还没看过的改动就这么
    没了（实测作品里的第二章就是这份状态）。
    """
    hunk = Hunk(old=("二变。",), new=("二。",), after="一。")

    body_after_other_edit = "一。\n\n二变。\n\n第三段被作者整段重写了。"

    assert hunk_is_applicable(hunk, body_after_other_edit) is True
    assert applicable_hunks(one_proposal([hunk]), body_after_other_edit) == [hunk]


def test_only_rewriting_that_very_paragraph_makes_it_irrevertible():
    hunk = Hunk(old=("二变。",), new=("二。",), after="一。")

    assert hunk_is_applicable(hunk, "一。\n\n二被作者换成了别的话。") is False


def test_prune_drops_the_irrevertible_hunk_and_keeps_the_revertible_ones(tmp_path):
    """判据落在「处」上，不落在「份」上：一份两处，坏一处不该连累另一处。"""
    make_chapter(tmp_path, 1, "一。\n\n二。\n\n三。")
    store = ChapterProposalStore(tmp_path)
    prop = land(tmp_path, 1, "一变。\n\n二变。\n\n三。")
    assert len(prop.hunks) == 2, "改第一、第二段各一处 ⇒ 两处（相邻等长改写会被逐段拆开）"

    # 作者把**第一处那一段**又整个重写了：那一处再也退不回去，另一处还退得回去
    dropped, pruned = store.prune_unapplicable(1, "一被作者改写了。\n\n二变。\n\n三。")

    assert (dropped, pruned) == (0, 1)
    kept = store.get(1, prop.id)
    assert [(h.old, h.new) for h in kept.hunks] == [(("二变。",), ("二。",))]
    # 剩下那一处退回去 = 只把第二段换回原文，作者自己写的第一段一个字不许动
    assert apply_hunks("一被作者改写了。\n\n二变。\n\n三。", kept.hunks) == (
        "一被作者改写了。\n\n二。\n\n三。"
    )

    # 连最后一处的现文也被改掉时，这份账才真的没东西可留
    dropped, pruned = store.prune_unapplicable(
        1, "一被作者改写了。\n\n二被作者改写了。\n\n三。"
    )

    assert (dropped, pruned) == (1, 1)
    assert store.list_pending(1) == []


# ============ 失效留痕（`inv_`）：摘账那一刻是唯一的取证现场（2026-12-01） ============


def _inv_names(root, chapter_no=1):
    d = root / PROP_SUBPATH / f"chapter_{chapter_no:05d}"
    return sorted(p.name for p in d.iterdir() if p.name.startswith(INVALIDATED_PREFIX))


def test_pruning_a_hunk_leaves_a_record_carrying_what_cannot_be_recomputed(tmp_path):
    """摘掉一处 = 抹掉一条证据。留痕必须带走**那一刻之后再也算不回来**的几样。

    为什么不存正文而存量（`ai_chars` / `base_chars`）：AI 那一版从这一刻起已经不在盘上，
    任何后来者都算不回它的长度；而把作者已经不要的文字再存一份，与本模块
    「不寄被退回的文字」那条纪律正好相反。身份交给 `hunk_id`（内容哈希）指认。
    """
    make_chapter(tmp_path, 1, "一。\n\n二。\n\n三。")
    store = ChapterProposalStore(tmp_path)
    prop = land(tmp_path, 1, "一变。\n\n二变。\n\n三。")
    assert len(prop.hunks) == 2

    # 作者把第一段整段重写（没点任何按钮），下一次落盘时两处都退不回去了
    store.prune_unapplicable(1, "一被作者改写了。\n\n二被作者改写了。\n\n三。")

    names = _inv_names(tmp_path)
    assert len(names) == 2, f"一处一条：{names}"
    records = store.list_invalidated(1)
    assert [r.hunk_id for r in records] == [prop.hunks[0].id, prop.hunks[1].id], (
        "身份必须是内容哈希本身，不是序号"
    )
    assert records[0].proposal_id == prop.id and records[0].source_tool == "edit_file"
    assert records[0].ai_chars == len("一变。") and records[0].base_chars == len("一。")
    assert records[0].created_at == prop.created_at, "created_at 是 AI 落盘那一刻"
    assert records[0].invalidated_at >= records[0].created_at

    # 摘完账就没有了：这条记录是"这一处曾经落过盘"唯一的残留
    assert store.list_pending(1) == []
    assert store.count_pending_by_chapter() == {}, "已失效的账不许继续占着作者界面的角标"


def test_without_a_baseline_the_bucket_is_unknown_instead_of_a_guess(tmp_path):
    """没传 `previous_body` 就记「无对照」。猜一个方向比承认不知道更贵。

    拿 `current_body` 自己当基线会把"AI 连续改写同一章"整批数成作者动过手 ——
    而这条读数存在的全部理由，恰恰是分清「作者的手」与「模型的手」。
    """
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    land(tmp_path, 1, "一变。\n\n二。")

    store.prune_unapplicable(1, "二变。\n\n三。")

    records = store.list_invalidated(1)
    assert len(records) == 1
    assert records[0].invalidated_by == INVALIDATED_UNKNOWN, "不许把没对照的算成任何一档真话"


def test_the_write_that_covered_it_up_is_attributed_to_the_write_not_the_author(tmp_path):
    """AI 上一版被 AI 这一版盖掉 ⇒ `this_write`。这条读数一旦数错，整个失去意义。

    `prune_unapplicable` 唯一的调用点比的就是「刚写进去的那版」，两种情形走同一段
    摘账代码；能分开的只有 `previous_body`（这次写入之前那一版）—— 它在不在那一版里，
    就是「这次盖的」与「早就没了」的分界。判据仍是同一个 `hunk_is_applicable`，
    只是换了份正文，所以这里不会有第二把尺子。
    """
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    land(tmp_path, 1, "一变。\n\n二。")

    store.prune_unapplicable(
        1, "二变。\n\n三。",
        previous_body="一变。\n\n二。",
        found_session_id="sess_x", found_turn_seq=7,
    )

    records = store.list_invalidated(1)
    assert [r.invalidated_by for r in records] == [INVALIDATED_BY_WRITE]
    assert records[0].found_session_id == "sess_x" and records[0].found_turn_seq == 7, (
        "记的是**发现它的那次写入**，不是动过那一段的人 —— 所以字段名带 found_"
    )


def test_an_author_edit_of_that_very_paragraph_is_attributed_to_the_author(tmp_path):
    """作者自己改掉那一段（一个按钮都没点）⇒ `before_this_write`。这是这条读数的正主。"""
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    land(tmp_path, 1, "一变。\n\n二。")

    # 作者手改那一段（编辑器落盘，不经过提案层，所以它不会留下任何一条"表态"）
    ChapterStore(tmp_path).save_content(1, "作者自己写的一段。\n\n二。")
    store.prune_unapplicable(
        1, "作者自己写的一段。\n\n三。",
        previous_body="作者自己写的一段。\n\n二。",
    )

    records = store.list_invalidated(1)
    assert [r.invalidated_by for r in records] == [INVALIDATED_BEFORE]


def test_the_three_prefixes_do_not_fall_into_each_other(tmp_path):
    """`prop_` / `rej_` / `inv_` 同住一个目录：各认各的前缀，串一类就换了一种谎。

    `inv_` 混进 `prop_` 的后果最阴：那处改动早就退不回去了，却还在作者界面上挂着
    一个点了没反应的角标（与 `test_rejection_ledger` 那条"把拒掉的当成还等人点头"同族）。
    """
    make_chapter(tmp_path, 1, "一。\n\n二。\n\n三。")
    store = ChapterProposalStore(tmp_path)
    first = land(tmp_path, 1, "一变。\n\n二。\n\n三。")
    assert store.reject(1, first.id)[0] == 1                      # → rej_
    second = land(tmp_path, 1, "一变。\n\n二变。\n\n三。")          # → prop_

    ChapterStore(tmp_path).save_content(1, "四。\n\n五。\n\n三。")
    store.prune_unapplicable(1, "四。\n\n五。\n\n三。",
                             previous_body="四。\n\n五。\n\n三。")  # → inv_

    d = tmp_path / PROP_SUBPATH / "chapter_00001"
    kinds = {"prop": 0, "rej": 0, "inv": 0}
    for p in d.iterdir():
        for prefix in kinds:
            if p.name.startswith(prefix + "_"):
                kinds[prefix] += 1
    assert kinds == {"prop": 0, "rej": 1, "inv": 1}, f"盘上的三类各数各的：{kinds}"

    assert store.list_pending(1) == []
    assert [p.id for p in store.list_rejected(1)] == [first.id], "被拒的读不到失效记录"
    assert [r.proposal_id for r in store.list_invalidated(1)] == [second.id], (
        "失效的读不到被拒的记录"
    )
    assert store.count_pending_by_chapter() == {}


def test_a_corrupt_invalidation_file_never_hides_the_rest(tmp_path):
    """与未处置侧、被拒侧同一口径：坏的一条跳过并告警，不许带走整本账。"""
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    land(tmp_path, 1, "一变。\n\n二。")
    store.prune_unapplicable(1, "二变。\n\n三。", previous_body="二变。\n\n三。")
    assert len(store.list_invalidated(1)) == 1

    bad = next(p for p in (tmp_path / PROP_SUBPATH / "chapter_00001").iterdir()
               if p.name.startswith(INVALIDATED_PREFIX))
    good = bad.read_text(encoding="utf-8")
    bad.write_text('{"chapter_no": ', encoding="utf-8")          # 半截 JSON

    assert store.list_invalidated(1) == []
    bad.write_text(good, encoding="utf-8")
    assert len(store.list_invalidated(1)) == 1, "上面那条不许是因为整目录读崩了才为空"


def test_purging_a_chapter_clears_the_invalidation_records_too(tmp_path):
    """删章连 `inv_` 一起清 —— 靠的是同一个目录，不是多写一处 `unlink`。"""
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    land(tmp_path, 1, "一变。\n\n二。")
    store.prune_unapplicable(1, "二变。\n\n三。", previous_body="二变。\n\n三。")
    assert _inv_names(tmp_path)

    assert store.purge_chapter(1) is True
    assert store.list_invalidated(1) == []
    assert not (tmp_path / PROP_SUBPATH / "chapter_00001").exists()


def test_iter_invalidated_walks_directories_not_the_chapter_list(tmp_path):
    """从外部编辑器删掉的章（没走 `ChapterStore.delete`）那批记录仍数得出。

    与 `iter_rejected` 同一条律：顺手在这里过滤"这一章还在不在"，调用方就再也没机会
    说"这笔账因为章没了而作废"，而那批记录也会变成谁也数不清的幽灵。
    """
    make_chapter(tmp_path, 1, "一。\n\n二。")
    store = ChapterProposalStore(tmp_path)
    land(tmp_path, 1, "一变。\n\n二。")
    store.prune_unapplicable(1, "二变。\n\n三。", previous_body="二变。\n\n三。")

    assert [no for no, _recs in store.iter_invalidated()] == [1]
    entry = ChapterStore(tmp_path).index.by_no(1)
    entry.path.unlink()
    assert [no for no, _recs in store.iter_invalidated()] == [1], "记录凭空消失了"


def test_an_invalidated_record_round_trips_its_own_shape(tmp_path):
    """读回来必须与写下去的完全一致（含 `""` 那一档与那两个可选的 found_ 键）。

    `invalidated_by` 是**空串也有意义**的那一格，所以它不许沿用"只在有值时写键"
    的写法：漏掉这个键，读回来会被 `from_dict` 折成同一个空串，看起来对得上，
    而盘上其实分不清"记的是无对照"与"这条记录被谁改写过"。
    """
    record = InvalidatedLanding(
        proposal_id="prop_x", hunk_id="h1", chapter_no=2, source_tool="write_file",
        created_at=1.0, invalidated_at=2.0, invalidated_by=INVALIDATED_UNKNOWN,
        found_session_id=None, found_turn_seq=None, ai_chars=13, base_chars=7,
    )
    raw = record.to_dict()
    assert "invalidated_by" in raw, "空串那一档也必须写进盘，它是判据不是缺省值"
    assert "found_session_id" not in raw and "found_turn_seq" not in raw
    assert InvalidatedLanding.from_dict(raw) == record

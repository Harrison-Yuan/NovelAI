"""章节改动提案（审阅模式）契约测试。

锁四件事：
1. 提案是"未生效的改动"—— 创建提案期间章节文件必须一个字节都没变。
2. 锚点是段落文本而不是行号 —— 采纳了前面的改动，后面的改动必须还能正确落位；
   同一句话在章里出现两遍时，第二处不能被拉回第一处的位置。
3. 未被触碰的区间逐字节原样 —— 采纳一处改动不得顺带重排全章空行
   （那会让 text_hash 变化、索引判 stale、L1 全量重提取）。
4. 定位失败时报冲突而不是硬写 —— 基线被用户改过之后，宁可让用户重审，
   也不能覆盖他自己的改动（这是静默丢稿的唯一入口）。
"""

import json
from pathlib import Path

import pytest

from app.services.chapter.chapter_proposal import (
    MAX_PENDING_PER_CHAPTER,
    ChapterProposalStore,
    Hunk,
    Proposal,
    apply_hunks,
    compute_hunks,
    is_review_enabled,
    proposal_view,
    set_review_enabled,
)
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
    """同一句出现两遍，只改第二遍：采纳后不能改到第一遍头上。"""
    old = "重复。\n\n上下文A。\n\n重复。\n\n上下文B。"
    new = "重复。\n\n上下文A。\n\n重复改。\n\n上下文B。"

    hunks = compute_hunks(old, new)

    out = apply_hunks(old, hunks)

    assert out == new
    assert out.count("重复改。") == 1


def test_partial_accept_of_multiple_hunks():
    """只采纳第 1、3 处：第 2 处被拒后不该漂移错位。"""
    old = "一。\n\n二。\n\n三。\n\n四。"
    new = "一变。\n\n二变。\n\n三变。\n\n四。"

    hunks = compute_hunks(old, new)
    assert len(hunks) == 3

    selected = [hunks[0], hunks[2]]
    out = apply_hunks(old, selected)

    assert out == "一变。\n\n二。\n\n三变。\n\n四。"


def test_stacked_proposals_apply_independently():
    """提案 A 落盘后，提案 B 仍可定位（段落文本锚点不受行号漂移影响）。"""
    base = "一。\n\n二。\n\n三。"
    h_a = compute_hunks(base, "一变。\n\n二。\n\n三。")
    h_b = compute_hunks(base, "一。\n\n二。\n\n三变。")

    after_a = apply_hunks(base, h_a)
    after_b = apply_hunks(after_a, h_b)

    assert after_b == "一变。\n\n二。\n\n三变。"


def test_locate_failure_raises_not_silent_write():
    from app.services.chapter.chapter_proposal import LocateError

    hunks = compute_hunks("一。\n\n二。", "一。\n\n改变。")
    moved_on = "一。\n\n二已经被用户自己删了。"

    with pytest.raises(LocateError):
        apply_hunks(moved_on, hunks)


def test_title_change_produces_no_body_hunks():
    """改标题走 rename：闸门只看正文，H1 变化不得混进提案（否则会从后门改标题）。"""
    old = body_of("# 旧题\n\n正文。")
    new = body_of("# 新题\n\n正文。")

    assert compute_hunks(old, new) == []


# ==================== 存储 ====================


def test_create_persists_and_lists(tmp_path):
    store = ChapterProposalStore(tmp_path)

    prop = store.create(1, "一。\n\n二。", "一。\n\n二变。", source_tool="edit_file")

    assert prop is not None
    pending = store.list_pending(1)
    assert [p.id for p in pending] == [prop.id]
    assert store.get(1, prop.id).source_tool == "edit_file"
    assert (tmp_path / PROP_SUBPATH / "chapter_00001" / f"{prop.id}.json").exists()


def test_resubmitting_same_change_merges_into_one(tmp_path):
    """模型在自检-修复循环里会把同一处改动再提一遍：必须收敛成一份。"""
    store = ChapterProposalStore(tmp_path)

    first = store.create(1, "一。\n\n二。", "一。\n\n二变。")
    second = store.create(1, "一。\n\n二。", "一。\n\n二变。")

    assert first.id == second.id
    assert len(store.list_pending(1)) == 1


def test_identical_text_creates_nothing(tmp_path):
    store = ChapterProposalStore(tmp_path)

    assert store.create(1, "一。\n\n二。", "一。\n\n二。") is None
    assert store.list_pending(1) == []


def test_pending_cap_rejects_overflow(tmp_path):
    store = ChapterProposalStore(tmp_path)
    for i in range(MAX_PENDING_PER_CHAPTER):
        assert store.create(1, f"段{i}。", f"段{i}改。") is not None

    with pytest.raises(RuntimeError):
        store.create(1, "另一段。", "另一段改。")


def test_delete_is_reject(tmp_path):
    store = ChapterProposalStore(tmp_path)
    prop = store.create(1, "一。", "一变。")

    assert store.delete(1, prop.id) is True
    assert store.get(1, prop.id) is None
    assert store.delete(1, prop.id) is False, "重复拒绝不是错误，但也不能报成功删了东西"


def test_corrupt_file_skipped_not_fatal(tmp_path):
    store = ChapterProposalStore(tmp_path)
    good = store.create(1, "一。", "一变。")
    bad = tmp_path / PROP_SUBPATH / "chapter_00001" / "prop_broken.json"
    bad.write_text("{ 这不是 JSON", encoding="utf-8")

    pending = store.list_pending(1)

    assert [p.id for p in pending] == [good.id]


def test_count_pending_by_chapter(tmp_path):
    store = ChapterProposalStore(tmp_path)
    store.create(1, "一。", "一变。")
    store.create(1, "二。", "二变。")
    store.create(2, "三。", "三变。")

    assert store.count_pending_by_chapter() == {"chapter_00001": 2, "chapter_00002": 1}


def test_count_pending_ignores_stray_dirs(tmp_path):
    """.novelai/proposals 下混进非章节目录时不得崩，也不得报出幽灵计数。"""
    root = tmp_path / PROP_SUBPATH / "not_a_chapter"
    root.mkdir(parents=True)
    (root / "prop_x.json").write_text("{}", encoding="utf-8")

    assert ChapterProposalStore(tmp_path).count_pending_by_chapter() == {}


def test_get_rejects_id_filename_mismatch(tmp_path):
    """内容与文件名不一致时认目录里那个 id：否则前端拿到一条点不动的提案。"""
    store = ChapterProposalStore(tmp_path)
    prop = store.create(1, "一。", "一变。")
    path = tmp_path / PROP_SUBPATH / "chapter_00001" / f"{prop.id}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["id"] = "prop_other"
    path.write_text(json.dumps(raw), encoding="utf-8")

    assert store.get(1, prop.id) is None


def test_proposal_survives_roundtrip(tmp_path):
    store = ChapterProposalStore(tmp_path)
    prop = store.create(1, "一。\n\n二。", "一变。\n\n二。\n\n新增。")

    got = store.get(1, prop.id)

    assert got.hunks == prop.hunks
    assert got.baseline_hash == prop.baseline_hash


# ==================== 展示与冲突 ====================


def test_view_reports_conflict_instead_of_fake_diff():
    hunk = Hunk(old=("二。",), new=("二变。",), after="一。")
    prop = Proposal(
        id="prop_t", chapter_no=1, hunks=(hunk,),
        baseline_hash="x", source_tool="edit_file", created_at=0,
    )

    view = proposal_view(prop, "一。\n\n二被用户删了。")

    assert view["conflict"] is not None
    assert view["conflict"]["index"] == 0
    assert all(h["locatable"] is False for h in view["hunks"])


def test_view_marks_baseline_as_stale(tmp_path):
    """基线指纹对不上时要说出来：这是"用户后来又改过"的唯一线索。"""
    store = ChapterProposalStore(tmp_path)
    prop = store.create(1, "一。\n\n二。", "一。\n\n二变。")

    assert proposal_view(prop, "一。\n\n二。")["conflict"] is None
    assert proposal_view(prop, "一。\n\n二。\n\n三。")["hunks"][0]["locatable"] is True
    moved = store.get(1, prop.id)
    assert proposal_view(moved, "一。\n\n二被改得面目全非。")["conflict"]["stale"] is True


# ==================== 审阅开关 ====================


def test_review_on_by_default(tmp_path):
    assert is_review_enabled(tmp_path) is True


def test_review_toggle_persists(tmp_path):
    set_review_enabled(tmp_path, False)

    assert is_review_enabled(tmp_path) is False
    assert set_review_enabled(tmp_path, True) is True
    assert is_review_enabled(tmp_path) is True


def test_unreadable_config_falls_back_to_on(tmp_path):
    """读不到配置就默认审阅开启：默认直接写盘等于默认允许静默改稿。"""
    cfg = tmp_path / Path(".novelai") / "agent" / "review.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("坏文件", encoding="utf-8")

    assert is_review_enabled(tmp_path) is True


def test_no_project_means_review_on():
    assert is_review_enabled(None) is True

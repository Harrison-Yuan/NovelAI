"""章节写路径（ChapterStore）契约测试。

核心要锁的是"改名/挪序的代价"：
    改名 = 改 H1 + 重命名一个文件；身份不变，下游一个都不动
    挪序 = 只改 chapters.json 的数组位置；连文件都不碰
旧实现里改名会连带换 L1 文件名、换版本目录名、换前端本地键，
实测一次普通改名就把已提取的摘要判成"从未提取"。
"""

import json

import pytest

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_index import ChapterIndex
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.chapter.chapter_store import (
    ChapterNameCollision,
    ChapterNotFound,
    ChapterStore,
    InvalidChapterNo,
)
from app.services.chapter.chapter_text import body_of, count_words, render
from app.services.summary.storage_config import StorageConfig


def seed(project, titles):
    """按新规范铺几章，返回 chapter_no 列表"""
    store = ChapterStore(project)
    return [store.create(t).chapter_no for t in titles]


def fake_l1(project, chapter_no, summary="主角推门而出"):
    """放一份 L1 索引，用来证明改名不会让它变成孤儿"""
    l1_dir = StorageConfig.get_l1_index_dir(project)
    cid = format_id(chapter_no)
    path = l1_dir / f"{cid}.json"
    path.write_text(
        json.dumps(
            {"unit_id": cid, "metadata": {"chapter_id": cid}, "tree_data": {"detailed_summary": summary}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


# ==================== create ====================


def test_create_uses_projection_and_registers_order(tmp_path):
    entry = ChapterStore(tmp_path).create("第一章 开棺", "正文一段")

    assert entry.chapter_no == 1 and entry.order == 1
    assert entry.chapter_id == "chapter_00001"
    # 标题里的"第一章"与编号重复，投影里剥掉
    assert entry.path.name == "chapter_00001_开棺.md"
    assert entry.path.read_text(encoding="utf-8") == render("第一章 开棺", "正文一段")
    assert ChapterManifest(tmp_path).chapter_nos() == [1]


def test_create_inserts_without_renumbering_others(tmp_path):
    nos = seed(tmp_path, ["起势", "转折", "终局"])

    inserted = ChapterStore(tmp_path).create("插曲", at_order=2)

    assert inserted.chapter_no == 4  # 编号是新领的，绝不复用 1..3
    assert ChapterManifest(tmp_path).chapter_nos() == [1, 4, 2, 3]
    # 其它章的文件与编号一个都没动 —— 插章不再需要重排身份
    names = {e.chapter_no: e.path.name for e in ChapterIndex(tmp_path).entries()}
    assert names[nos[1]] == "chapter_00002_转折.md"


def test_create_never_reuses_a_number_after_delete(tmp_path):
    seed(tmp_path, ["a"])
    store = ChapterStore(tmp_path)
    store.delete(1)

    second = store.create("c")
    assert second.chapter_no == 2, "编号回退会让新章冒名领到旧章的 L1 索引与版本历史"


# ==================== rename ====================


def test_rename_only_touches_h1_and_file_name(tmp_path):
    seed(tmp_path, ["第一章 开棺"])
    l1 = fake_l1(tmp_path, 1)
    before = ChapterIndex(tmp_path).by_no(1)
    before_body = body_of(before.path.read_text(encoding="utf-8"))

    after = ChapterStore(tmp_path).rename(1, "第二章 开棺之后")

    assert after.chapter_id == before.chapter_id == "chapter_00001"  # 身份不变
    assert after.title == "第二章 开棺之后"
    assert not before.path.exists() and after.path.name == "chapter_00001_开棺之后.md"
    assert body_of(after.path.read_text(encoding="utf-8")) == before_body
    # L1 按身份寻址，原地不动、内容未变 —— 旧实现这里它就成了孤儿
    assert l1.exists()
    assert json.loads(l1.read_text(encoding="utf-8"))["metadata"]["chapter_id"] == "chapter_00001"


def test_rename_keeps_body_byte_identical(tmp_path):
    body = "第一段\n\n第二段\n\n第三段\n"
    ChapterStore(tmp_path).create("开局", body)

    entry = ChapterStore(tmp_path).rename(1, "开棺之后")

    text = entry.path.read_text(encoding="utf-8")
    assert body_of(text) == body, "改名不许顺手规范化空行：那会改 text_hash，引发全量重提取"


def test_rename_to_same_title_is_a_noop_on_files(tmp_path):
    ChapterStore(tmp_path).create("开局", "正文")
    before = ChapterIndex(tmp_path).by_no(1).path

    after = ChapterStore(tmp_path).rename(1, "开局").path

    assert before == after and before.exists()


# ==================== save ====================


def test_save_content_preserves_title_and_counts_body(tmp_path):
    ChapterStore(tmp_path).create("第一章 开棺", "旧正文")

    entry = ChapterStore(tmp_path).save_content(1, "新正文，长一些")

    assert entry.path.read_text(encoding="utf-8") == render("第一章 开棺", "新正文，长一些")
    assert entry.title == "第一章 开棺"
    assert entry.word_count == count_words("新正文，长一些")


def test_save_backs_up_previous_version(tmp_path):
    from app.novel_services.data.chapter_version_manager import ChapterVersionManager

    store = ChapterStore(tmp_path)
    store.create("开局", "第一版正文")

    entry = store.save_content(1, "第二版正文", force_version=True)

    # 备份目录同样按身份命名：改名之后回滚依然找得到
    listed = ChapterVersionManager(tmp_path).list_versions("chapter_00001")
    assert [v["version"] for v in listed] == [1]
    assert "第一版正文" in ChapterVersionManager(tmp_path).get_version_content("chapter_00001", 1)
    assert entry.word_count == count_words("第二版正文")


# ==================== create_many（导入整本） ====================


def test_create_many_orders_and_registers_all(tmp_path):
    entries = ChapterStore(tmp_path).create_many([("起势", "a"), ("转折", "bb")])

    assert [e.chapter_no for e in entries] == [1, 2]
    assert [e.path.name for e in entries] == ["chapter_00001_起势.md", "chapter_00002_转折.md"]
    assert ChapterManifest(tmp_path).chapter_nos() == [1, 2]


def test_create_many_continues_after_existing_chapters(tmp_path):
    seed(tmp_path, ["a"])

    entries = ChapterStore(tmp_path).create_many([("b", "x"), ("c", "y")])

    assert [e.chapter_no for e in entries] == [2, 3]
    assert [e.order for e in ChapterIndex(tmp_path).entries()] == [1, 2, 3]


def test_create_many_aborts_before_writing_half_a_book(tmp_path):
    """撞名要在落盘之前就失败：导入到一半才发现冲突会留下半本书。"""
    (tmp_path / "chapters").mkdir(parents=True)
    (tmp_path / "chapters" / "chapter_00001_起势.md").write_text("占位", encoding="utf-8")

    with pytest.raises(ChapterNameCollision):
        ChapterStore(tmp_path).create_many([("起势", "a"), ("转折", "b")])

    assert ChapterManifest(tmp_path).chapter_nos() == []
    assert not (tmp_path / "chapters" / "chapter_00002_转折.md").exists()


def test_create_many_with_nothing_is_a_noop(tmp_path):
    assert ChapterStore(tmp_path).create_many([]) == []
    assert not ChapterManifest(tmp_path).path.exists()


# ==================== delete / move ====================


def test_a_failed_derived_purge_never_undoes_the_deletion(tmp_path, monkeypatch):
    """🔴 清理失败 ≠ 删除失败：正文已经删了，报错回滚是更大的破坏；各步还互不阻断

    这里把**提案清理与 L1 清理同时**打爆，两个 `except` 分支各钉一件事：
    ① 不许把异常抛给调用方 —— "没删成"而盘上那一章已经没了，是假账反着记，
       比留一份残留更难收拾（作者会再点一次删除，或以为编号还在）；
    ② L1 清理失败之后，追踪重渲与排树对账**照旧要跑**。这里以前是 `return`，
       理由是"后面两步都会读到那份 L1，做了也白做"；而 P0-a 之后投影按在册面过滤，
       那份孤儿根本读不进账本 —— 提前返回只会让作者看得见的追踪文件继续挂着已删章节。

    ⚠️ 第一版只打爆了 L1 那一步，于是"提案清理失败改成 raise"这条变异活着：
    没被执行过的 `except` 分支里的代码，删掉与改掉都不会有任何差别。
    """
    from app.services.character_state_service import CharacterStateService
    from app.services.summary.l1_index_store import L1IndexStore

    nos = seed(tmp_path, ["一", "二"])
    fake_l1(tmp_path, nos[1])

    def _boom(self, *_a, **_kw):
        raise OSError("盘被占用（模拟清理失败）")

    rendered = []
    monkeypatch.setattr(L1IndexStore, "delete_l1", _boom)
    monkeypatch.setattr(
        "app.services.chapter.chapter_proposal.ChapterProposalStore.purge_chapter", _boom
    )
    monkeypatch.setattr(
        CharacterStateService, "render_from_state",
        lambda self, state: rendered.append(state) or True,
    )

    assert ChapterStore(tmp_path).delete(nos[1]) is True
    assert rendered, "L1 没清成就跳过重渲：作者看得见的那份还在说已删的章节"


def test_delete_removes_file_and_order_entry(tmp_path):
    seed(tmp_path, ["a", "b"])

    assert ChapterStore(tmp_path).delete(2) is True

    assert ChapterManifest(tmp_path).chapter_nos() == [1]
    assert ChapterIndex(tmp_path).by_no(2) is None


def test_operations_on_missing_chapter_raise(tmp_path):
    store = ChapterStore(tmp_path)

    with pytest.raises(ChapterNotFound):
        store.rename(7, "不存在的章")
    with pytest.raises(ChapterNotFound):
        store.delete(7)
    with pytest.raises(InvalidChapterNo):
        store.save_content(0, "正文")
    with pytest.raises(InvalidChapterNo):
        store.save_content(None, "正文")


def test_move_only_changes_array_position(tmp_path):
    seed(tmp_path, ["起势", "转折", "终局"])
    store = ChapterStore(tmp_path)
    before = {e.chapter_no: (e.path.name, e.path.read_text(encoding="utf-8")) for e in ChapterIndex(tmp_path).entries()}

    entry = store.move(3, 1)

    assert entry.order == 1
    assert ChapterManifest(tmp_path).chapter_nos() == [3, 1, 2]
    after = {e.chapter_no: (e.path.name, e.path.read_text(encoding="utf-8")) for e in ChapterIndex(tmp_path).entries()}
    assert after == before, "挪序不该碰任何文件"


def test_target_name_collision_is_reported(tmp_path):
    """目标投影名被来历不明的文件占用：硬失败，不偷偷加时间戳造第二个身份。

    旧实现是 `chapter_id_{timestamp}` 一路改名避让，结果是同一章出现两份文件、
    两份 L1、两个版本目录 —— 而且没有任何地方说它们是同一章。
    """
    seed(tmp_path, ["开局"])
    store = ChapterStore(tmp_path)
    squatter = tmp_path / "chapters" / "chapter_00002_撞名.md"
    squatter.write_text(render("内容完全不同的占位文件", "x"), encoding="utf-8")

    with pytest.raises(ChapterNameCollision):
        store.create("撞名")

    assert ChapterManifest(tmp_path).chapter_nos() == [1]
    # 编号被烧掉但不进顺序表：宁可跳号，也不能让两个文件共用一个身份
    assert ChapterManifest(tmp_path).load()["next_chapter_no"] == 3

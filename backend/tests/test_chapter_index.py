"""章节索引的可执行契约：派生缓存不可能说谎。

这里测的不是"扫描对不对"，而是 ChapterRegistry 那一套结构上做不到的事：
    1. 顺序来自 chapters.json，不受文件名排序影响（build_from_filesystem 会按 sorted 重编号）
    2. 新章落盘即可见，不需要任何"登记"动作（上一轮 agent 任务中断的成因）
    3. 正文一改立刻反映（registry 是快照，靠 clear_cache 碰运气）
    4. 改标题只影响文件名投影，身份与下游寻址一动不动
"""

import os
import time
from pathlib import Path

import pytest

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_index import ChapterEntry, ChapterIndex, clear_memo
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.chapter.chapter_text import (
    body_of,
    count_words,
    extract_title,
    render,
    replace_title,
)


@pytest.fixture(autouse=True)
def _clean_memo():
    clear_memo()
    yield
    clear_memo()


def make_chapter(project, chapter_no: int, title: str, body: str = "正文内容") -> ChapterManifest:
    """按新规范写一章：登记进清单 + 落盘（文件名是投影）"""
    m = ChapterManifest(project)
    m.register(chapter_no)
    path = project / "chapters"
    path.mkdir(parents=True, exist_ok=True)
    (path / f"{format_id(chapter_no)}_{title}.md").write_text(
        render(title, body), encoding="utf-8"
    )
    return m


def touch_later(path, when_ns: int) -> None:
    """显式改 mtime，绕开同一纳秒内写完又改导致指纹未变的测试抖动。"""
    os.utime(path, ns=(when_ns, when_ns))


# ==================== 1. 顺序的真源是清单，不是文件名 ====================


def test_order_comes_from_manifest_not_filename(tmp_path):
    for no in (1, 2, 3):
        make_chapter(tmp_path, no, f"标题{no}")
    m = ChapterManifest(tmp_path)
    m.move(3, 1)

    entries = ChapterIndex(tmp_path).entries()
    assert [e.chapter_no for e in entries] == [3, 1, 2]
    assert [e.order for e in entries] == [1, 2, 3]
    # 编号本身一个都没变：这就是"插章不再重排身份"的根据
    assert sorted(e.chapter_no for e in entries) == [1, 2, 3]


def test_by_order_and_by_no_agree(tmp_path):
    """编号不连续是常态（删过章、插过章），寻址与顺序都不该因此错位。"""
    make_chapter(tmp_path, 7, "先写的那章")
    make_chapter(tmp_path, 3, "后写的排在它后面")

    idx = ChapterIndex(tmp_path)
    assert idx.by_no(7).order == 1 and idx.by_no(3).order == 2
    assert idx.by_order(1).chapter_no == 7
    assert idx.by_no(3).title == "后写的排在它后面"
    assert idx.by_no(99) is None and idx.by_order(99) is None


# ==================== 2. 新章无需登记即可见 ====================


def test_new_chapter_visible_without_registration(tmp_path):
    """结构性消灭「章节不存在」：没有登记这个步骤，就没有忘记登记的 bug。"""
    make_chapter(tmp_path, 1, "第一章")
    stray = tmp_path / "chapters" / "chapter_00002_临时写的.md"
    stray.write_text(render("临时写的", "内容"), encoding="utf-8")

    idx = ChapterIndex(tmp_path)
    entries = idx.entries()
    assert [e.chapter_no for e in entries] == [1, 2]
    assert entries[1].registered is False
    assert idx.by_no(2).title == "临时写的"  # 工具按编号取章，绝不再报「不存在」

    assert idx.reconcile()["added"] == [2]
    assert idx.by_no(2).registered is True
    assert ChapterManifest(tmp_path).chapter_nos() == [1, 2]


def test_resolve_refuses_filename_as_identity(tmp_path):
    """文件名不是标识。允许它当标识，就等于把"改名即改身份"重新请回来。"""
    make_chapter(tmp_path, 1, "开局")
    idx = ChapterIndex(tmp_path)
    assert idx.resolve("chapter_00001_开局") is None
    assert idx.resolve("chapter_00001").chapter_no == 1
    assert idx.by_no(1).chapter_id == "chapter_00001"


# ==================== 3. 改了正文立刻反映 ====================


def test_edit_is_immediately_visible(tmp_path):
    make_chapter(tmp_path, 1, "开局", "原正文")
    idx = ChapterIndex(tmp_path)
    before = idx.by_no(1)

    path = tmp_path / "chapters" / "chapter_00001_开局.md"
    path.write_text(render("开局", "改过之后长很多的正文"), encoding="utf-8")
    touch_later(path, int(time.time_ns()) + 1_000_000_000)
    clear_memo(tmp_path)  # 只为验证不依赖它：去掉这行结果应当完全一致

    after = ChapterIndex(tmp_path).by_no(1)
    assert after.word_count == count_words(path.read_text(encoding="utf-8"))
    assert after.word_count != before.word_count


def test_fingerprint_memo_is_validated_not_trusted(tmp_path):
    """缓存命中必须靠指纹相等；文件变了指纹必变，所以缓存不可能给出旧内容。"""
    make_chapter(tmp_path, 1, "开局", "AAAA")
    idx = ChapterIndex(tmp_path)
    assert idx.by_no(1).word_count == count_words(render("开局", "AAAA"))
    assert idx.by_no(1).word_count == idx.by_no(1).word_count  # 第二次走缓存

    path = tmp_path / "chapters" / "chapter_00001_开局.md"
    path.write_text(render("开局", "BBBBBB"), encoding="utf-8")
    touch_later(path, int(time.time_ns()) + 1_000_000_000)
    assert idx.by_no(1).word_count == count_words(render("开局", "BBBBBB"))


# ==================== 4. 改标题只是重命名投影 ====================


def test_repair_projections_renames_without_touching_identity(tmp_path):
    make_chapter(tmp_path, 5, "旧标题")
    stale = tmp_path / "chapters" / "chapter_00005_旧标题.md"
    stale.write_text(render("新标题", "正文不变"), encoding="utf-8")  # 只改了 H1

    idx = ChapterIndex(tmp_path)
    drift = idx.problems()["drift"]
    assert drift == [{"chapter_no": 5, "actual": "chapter_00005_旧标题.md", "expected": "chapter_00005_新标题.md"}]

    assert idx.repair_projections(dry_run=True) == [
        {"chapter_no": 5, "from": "chapter_00005_旧标题.md", "to": "chapter_00005_新标题.md"}
    ]
    assert (tmp_path / "chapters" / "chapter_00005_旧标题.md").exists()  # dry_run 不落动作

    assert idx.repair_projections(dry_run=False) != []
    assert idx.by_no(5).title == "新标题"
    assert idx.problems()["drift"] == []


def test_downstream_addressing_survives_rename(tmp_path):
    """L1 / 版本目录按 chapter_id 寻址：改了标题与顺序，它们依然指向同一个键。"""
    make_chapter(tmp_path, 5, "旧标题")
    idx = ChapterIndex(tmp_path)
    key = idx.by_no(5).chapter_id

    (tmp_path / "chapters" / f"{key}_旧标题.md").write_text(render("换了个名字", "x"), "utf-8")
    idx.repair_projections(dry_run=False)
    ChapterManifest(tmp_path).move(5, 1)

    assert idx.by_no(5).chapter_id == key == "chapter_00005"


# ==================== 5. 异常必须报出来，不许静默挑一个 ====================


def test_duplicate_number_is_reported_not_arbitrarily_picked(tmp_path):
    make_chapter(tmp_path, 1, "开局")
    dup = tmp_path / "chapters" / "chapter_00001_副本.md"
    dup.write_text(render("开局副本", "抄来的"), encoding="utf-8")

    problems = ChapterIndex(tmp_path).problems()
    assert sorted(problems["conflicts"][1]) == ["chapter_00001_副本.md", "chapter_00001_开局.md"]


def test_twin_with_illegal_projection_does_not_win_the_number(tmp_path):
    """撞号时赢家由标题投影判，不按文件名字典序 —— 事故本体。

    现场：agent 猜裸名 `edit_file chapters/chapter_00002.md` 被拒（"文件不存在"），
    glob 学到真名之后**改用 `write_file` 写同一个裸名** —— write 不要求文件先存在，
    于是盘上凭空多出 `chapter_00002.md`，与 `chapter_00002_清场夜.md` 同属编号 2。
    旧索引先到先得，而 `.`(0x2E) 恰好排在 `_`(0x5F) 之前 ⇒ **手写那份永远赢**：
    作者与所有读路径看到的都是它，`create_chapter` 发号写出来的那份反而对全系统隐身，
    而界面上没有一处异常。14:02 那次编辑器保存也落在了裸名那份上，两份就此分叉。
    """
    make_chapter(tmp_path, 2, "清场夜", body="正主：create_chapter 写的那一份")
    twin = tmp_path / "chapters" / "chapter_00002.md"
    twin.write_text(render("清场夜", "孪生：模型按编号拼出来的那一份"), encoding="utf-8")

    idx = ChapterIndex(tmp_path)
    entry = idx.by_no(2)
    assert entry.path.name == "chapter_00002_清场夜.md", (
        "认错了那份：作者改的就不是 create_chapter 发出去的那一篇，"
        "L1、版本目录、检索全在正主身上，界面却显示孪生"
    )
    # 冲突仍然必须报出来：赢家是"先挑一份能读的"，不是"这事就此了结"
    assert sorted(idx.problems()["conflicts"][2]) == ["chapter_00002.md", "chapter_00002_清场夜.md"]


def test_missing_file_is_ghost_not_silently_unregistered(tmp_path):
    make_chapter(tmp_path, 1, "开局")
    make_chapter(tmp_path, 2, "第二章")
    (tmp_path / "chapters" / "chapter_00002_第二章.md").unlink()

    idx = ChapterIndex(tmp_path)
    assert idx.problems()["ghost"] == [2]
    assert [e.chapter_no for e in idx.entries()] == [1]
    idx.reconcile()
    assert ChapterManifest(tmp_path).chapter_nos() == [1, 2]  # 补齐绝不连带删登记


def test_unparsable_filename_skipped_without_inventing_order_zero(tmp_path):
    """旧 registry 会把解析失败的文件兜底成 order=0 塌进同一条目，这里直接跳过并告警。"""
    make_chapter(tmp_path, 1, "开局")
    (tmp_path / "chapters" / "chapter_abc.md").write_text("x", encoding="utf-8")
    (tmp_path / "chapters" / "chapter_0.md").write_text("x", encoding="utf-8")

    idx = ChapterIndex(tmp_path)
    assert [e.chapter_no for e in idx.entries()] == [1]
    assert idx.total() == 1


def test_public_view_exposes_no_absolute_path(tmp_path):
    """对外只给身份、顺序、标题、字数、时间；绝对路径与投影文件名不出后端。"""
    make_chapter(tmp_path, 1, "开局", "正文")
    listed = ChapterIndex(tmp_path).public_list()
    assert len(listed) == 1
    view = listed[0]
    assert view["id"] == "chapter_00001"
    assert view["chapter_no"] == 1
    assert view["order"] == 1
    assert view["title"] == "开局"
    assert view["word_count"] == count_words("正文\n")
    assert view["updated_at"].endswith("Z")
    # 绝对路径、文件名这些实现细节一律不外泄
    assert set(view) == {"id", "chapter_no", "order", "title", "word_count", "updated_at"}


# ==================== chapter_text ====================


@pytest.mark.parametrize(
    "text,expected",
    [
        ("# 标题\n正文", "标题"),
        ("  # 两侧有空格  \n", "两侧有空格"),
        ("正文里没有标题行", None),
        ("#\n", None),
        ("#不是 markdown 标题", None),  # 缺空格，是正文不是 H1
        ("", None),
    ],
)
def test_extract_title(text, expected):
    assert extract_title(text) == expected


def test_word_count_excludes_title_line():
    """字数只算正文，H1 标题行不计入 —— 与侧栏一直显示的口径一致。"""
    assert count_words(render("开局", "正文内容")) == count_words("正文内容") == 4
    assert count_words("正文内容") == 4  # 没有 H1 时整篇都是正文
    assert count_words("# 只有标题") == 0


@pytest.mark.parametrize(
    "title,body",
    [("开局", "正文"), ("带:冒号", "第一段\n\n第二段"), ("t", ""), ("多行标题 说明", "a\nb\nc")],
)
def test_render_and_body_of_are_inverse(title, body):
    """写回拼 H1（render）与读取切 H1（body_of）必须互逆，否则每存一次格式就漂一点。"""
    assert body_of(render(title, body)) == body
    assert extract_title(render(title, body)) == title


def test_replace_title_keeps_body_byte_identical():
    """改名不许顺手规范化空行/换行：那会改 text_hash，让一次改名引发全量重提取。"""
    original = render("旧标题", "第一段\n\n第二段\n\n\n")
    renamed = replace_title(original, "新标题")
    assert renamed.startswith("# 新标题\n")
    assert renamed.split("\n", 1)[1] == original.split("\n", 1)[1]


def test_replace_title_prepends_when_h1_absent():
    assert replace_title("正文", "补一个标题") == "# 补一个标题\n\n正文"
    assert replace_title("", "只有标题") == "# 只有标题\n"


def test_entry_is_immutable():
    """条目是某一时刻的派生视图，改它不会改到磁盘，所以类型上就不许改。"""
    e = ChapterEntry(1, 1, "t", 0, Path("/dev/null"))
    with pytest.raises(Exception):
        e.title = "改不动"

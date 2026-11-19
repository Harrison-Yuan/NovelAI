"""章节身份 / 章节顺序清单的可执行契约。

这两个模块是整个身份改造的地基，测的是不变量而不是实现细节：
    I1 chapter_no 不可变，且改标题、改顺序都不会改变它
    I3 顺序只有 chapters.json 一处权威，编号永不复用，损坏必炸不静默
"""

import json

import pytest

from app.services.chapter.chapter_identity import (
    InvalidChapterId,
    chapter_no_from_file_name,
    display_file_name,
    format_id,
    is_valid_chapter_no,
    parse_id,
    slugify_title,
)
from app.services.chapter.chapter_manifest import ChapterManifest, ChapterManifestError


# ==================== 身份：规范形态 ====================


def test_format_and_parse_roundtrip():
    for no in (1, 9, 35, 99999, 100000, 1234567):
        assert parse_id(format_id(no)) == no


@pytest.mark.parametrize("bad", [0, -1, None, "35", 3.5, True, [1]])
def test_format_id_rejects_non_chapter_no(bad):
    """非法输入必须硬失败：兜底成 0 会让"解析失败"和"第 0 章"塌成同一个键。"""
    with pytest.raises(InvalidChapterId):
        format_id(bad)


@pytest.mark.parametrize(
    "text",
    ["chapter_00035_开局", "chapter_00035.md", "chapter_abc", "35", "chapter_", "chapter_0", ""],
)
def test_parse_id_is_strict(text):
    """带 slug 的文件名不是标识。混用这两者是当前三套身份互相查不到的原因。"""
    assert parse_id(text) is None


def test_leading_zeros_canonicalize():
    assert parse_id("chapter_0000035") == 35
    assert format_id(35) == "chapter_00035"


# ==================== 身份：派生文件名（投影） ====================


@pytest.mark.parametrize(
    "title,expected",
    [
        ("开局", "chapter_00035_开局.md"),
        ("第一章 开棺", "chapter_00035_开棺.md"),  # 标题里的"第一章"与编号重复，剥掉
        ("第3章、净区", "chapter_00035_净区.md"),
        ("Chapter 5: 大清洗", "chapter_00035_大清洗.md"),
        ("第一章: 开棺", "chapter_00035_开棺.md"),  # ASCII 冒号被剔除
        ("  带/斜\\杠|星号?  ", "chapter_00035_带斜杠星号.md"),
        ("", "chapter_00035.md"),
        (":::", "chapter_00035.md"),  # 净化后为空 ⇒ 退化为无 slug，而不是造出畸形名
        # 这些是真标题，不是章节标记，不许剥
        ("序章", "chapter_00035_序章.md"),
        ("楔子：来源", "chapter_00035_楔子：来源.md"),  # 全角冒号是合法文件名字符，保留
        ("番外 觉醒", "chapter_00035_番外_觉醒.md"),
        ("第三年的夏天", "chapter_00035_第三年的夏天.md"),
    ],
)
def test_display_file_name(title, expected):
    assert display_file_name(35, title) == expected


def test_long_title_slug_is_bounded():
    name = display_file_name(1, "标题" * 100)
    assert len(name) < len("chapter_00001.md") + 45


@pytest.mark.parametrize("title", ["开局", "35秒之后", "第2章 转折", "CON", "带 空格 和\t制表"])
def test_identity_survives_any_title_change(title):
    """核心不变量：无论标题变成什么，从文件名取回的 chapter_no 恒定。

    "35秒之后" 这类以数字开头的标题专门测：只认前缀后的第一段数字，
    否则会把标题里的 35 误当成身份。
    """
    assert chapter_no_from_file_name(display_file_name(35, title)) == 35


@pytest.mark.parametrize(
    "name,no",
    [
        ("chapter_00035_旧标题.md", 35),  # 历史/迁移前形态
        ("chapter_00035.md", 35),
        ("chapter_35.md", 35),
        ("chapters/chapter_00035_开局.md", 35),
    ],
)
def test_chapter_no_from_file_name_recovers_identity(name, no):
    assert chapter_no_from_file_name(name) == no


@pytest.mark.parametrize("name", ["notes.md", "chapter_abc.md", "chapter_0.md", ""])
def test_chapter_no_from_file_name_rejects_garbage(name):
    assert chapter_no_from_file_name(name) is None


def test_is_valid_chapter_no_excludes_bool():
    assert is_valid_chapter_no(1) and not is_valid_chapter_no(True)
    assert slugify_title("a b") == "a_b"


# ==================== 顺序清单 ====================


def test_allocate_is_monotonic_and_never_reuses(tmp_path):
    m = ChapterManifest(tmp_path)
    assert m.total() == 0
    assert [m.allocate() for _ in range(3)] == [1, 2, 3]

    m.remove(3)
    # 删掉最后一章也不能把 3 号还回去：编号一旦被 L1/版本/图谱引用过就不能再出现
    assert m.allocate() == 4
    assert ChapterManifest(tmp_path).chapter_nos() == [1, 2, 4]


def test_no_in_memory_copy_between_instances(tmp_path):
    """不留内存副本：换一个实例也必须看到最新顺序（旧 Registry 的 cache 正是失效事故源）。"""
    m = ChapterManifest(tmp_path)
    first, second = m.allocate(), m.allocate()
    other = ChapterManifest(tmp_path)
    assert other.chapter_nos() == [first, second]
    other.move(second, 1)
    assert m.chapter_nos() == [second, first]


def test_allocate_many_is_a_single_batch(tmp_path):
    """批量导入必须一次领号：逐章 allocate 会把整张表重写 N 次（O(N²)）。"""
    m = ChapterManifest(tmp_path)
    assert m.allocate_many(3) == [1, 2, 3]
    assert m.chapter_nos() == [1, 2, 3]
    assert m.allocate_many(0) == []
    assert m.allocate() == 4
    with pytest.raises(ValueError):
        m.allocate_many(-1)


def test_order_is_array_position(tmp_path):
    m = ChapterManifest(tmp_path)
    nos = [m.allocate() for _ in range(3)]
    assert m.order_of(nos[2]) == 3
    assert m.chapter_no_at(1) == nos[0]

    m.register(900, order=2)
    assert m.chapter_nos() == [1, 900, 2, 3]
    assert m.order_of(900) == 2 and m.order_of(3) == 4
    assert m.chapter_no_at(99) is None and m.chapter_no_at(0) is None


def test_register_existing_is_idempotent_and_keeps_position(tmp_path):
    """位置是真实用户数据，重复登记绝不能把它挪到末尾。"""
    m = ChapterManifest(tmp_path)
    for _ in range(3):
        m.allocate()
    m.move(3, 1)
    assert m.chapter_nos() == [3, 1, 2]
    assert m.register(3) is False
    assert m.chapter_nos() == [3, 1, 2]


def test_reconcile_backfills_without_deleting(tmp_path):
    m = ChapterManifest(tmp_path)
    m.register(5)
    m.register(7)

    result = m.reconcile([5, 7, 6, 8])
    assert result["added"] == [6, 8]
    assert result["ghost"] == []
    assert m.chapter_nos() == [5, 7, 6, 8]  # 补齐只追加，不重排

    # 文件暂时不见 ⇒ 只报 ghost，不静默删除
    result = m.reconcile([5, 7, 8])
    assert result["added"] == [] and result["ghost"] == [6]
    assert m.chapter_nos() == [5, 7, 6, 8]


def test_next_chapter_no_repaired_when_behind(tmp_path):
    m = ChapterManifest(tmp_path)
    m.register(50)
    data = m.load()
    data["next_chapter_no"] = 3  # 落后于最大编号：必须被推出，否则 allocate 会造出重复身份
    m._save(data)
    assert m.allocate() == 51


@pytest.mark.parametrize(
    "payload",
    [
        "{ not json",
        "[]",
        '{"chapter_nos": [1, 1, 2]}',  # 重复编号
        '{"chapter_nos": [1, 0]}',  # 非法编号
        '{"chapter_nos": "12"}',  # 结构不认识
    ],
)
def test_corrupt_manifest_raises_instead_of_silently_emptying(tmp_path, payload):
    """静默返回空表 = 下次保存就把用户的章节顺序抹平，这是数据损失，必须炸。"""
    (tmp_path / ".novelai").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".novelai" / "chapters.json").write_text(payload, encoding="utf-8")
    with pytest.raises(ChapterManifestError):
        ChapterManifest(tmp_path).load()


def test_rebuild_from_sorts_explicitly(tmp_path):
    m = ChapterManifest(tmp_path)
    assert m.rebuild_from([7, 3, 9, 3]) == [3, 7, 9]
    assert m.allocate() == 10


def test_save_leaves_no_temp_file_and_writes_atomically(tmp_path):
    m = ChapterManifest(tmp_path)
    m.allocate()
    leftovers = [p.name for p in (tmp_path / ".novelai").glob("chapters.json.tmp.*")]
    assert leftovers == []
    assert json.loads(m.path.read_text(encoding="utf-8"))["chapter_nos"] == [1]

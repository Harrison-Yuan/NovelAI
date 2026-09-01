"""L1 索引覆盖度（单一真源）测试

覆盖：
1. 从未提取 → 全部 missing
2. 索引与正文一致 → 全部 indexed（mtime 快路径）
3. 正文改写、索引未跟上 → stale（而不是"文件存在即已索引"）
4. 改写后重新提取（hash 一致）→ 回到 indexed
5. 章节身份是 chapter_no 的规范形态，不是文件名 stem —— 索引按身份寻址，
   文件名只是标题的投影
"""
import json
import os
import hashlib
import sys

sys.path.insert(0, '.')

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.summary.l1_coverage import (
    compute_l1_coverage,
    list_chapter_files,
    REASON_MISSING,
    REASON_STALE,
)
from app.services.summary.storage_config import StorageConfig


def _write_chapter(project, chapter_no, title, body):
    """按新规范写一章：登记进顺序清单 + 落盘（文件名带标题投影）。

    返回 (规范 chapter_id, 全文)。规范 id 不含标题，因此 L1 索引文件名也不含标题。
    """
    ChapterManifest(project).register(chapter_no)
    content = f"# {title}\n\n{body}\n"
    chapter_id = format_id(chapter_no)
    (project / "chapters").mkdir(parents=True, exist_ok=True)
    (project / "chapters" / f"{chapter_id}_{title}.md").write_text(content, encoding="utf-8")
    return chapter_id, content


def _write_l1(project, chapter_id, content):
    """按当前正文写一份 L1 索引（模拟提取完成：L1 比章节新）"""
    l1_dir = StorageConfig.get_l1_index_dir(project)
    (l1_dir / f"{chapter_id}.json").write_text(
        json.dumps(
            {
                "unit_id": chapter_id,
                "metadata": {
                    "chapter_id": chapter_id,
                    "text_hash": hashlib.md5(content.encode("utf-8")).hexdigest(),
                },
                "tree_data": {"detailed_summary": "摘要"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _chapter_file(project, chapter_id, title):
    """章节文件在磁盘上的路径（文件名 = 身份 + 标题投影）"""
    return project / "chapters" / f"{chapter_id}_{title}.md"


def _touch_newer(path, ts):
    """显式设置 mtime，避免依赖文件系统时间精度"""
    os.utime(path, (ts, ts))


# ═══════════════════════ 文件名身份 ═══════════════════════

def test_chapter_id_is_identity_not_file_name(tmp_path):
    """身份 = chapter_no 的规范形态。文件名带标题投影，但它不是身份。

    旧契约把文件名 stem 当身份（chapter_00001_开局），于是改一次标题就换一个身份，
    L1 索引按旧身份命名的文件立刻变成"从未提取"。
    """
    _write_chapter(tmp_path, 1, "开局", "正文")
    _write_chapter(tmp_path, 2, "龙渊城", "正文")

    chapters = list_chapter_files(tmp_path)
    assert [c["id"] for c in chapters] == ["chapter_00001", "chapter_00002"]
    assert [c["chapter_no"] for c in chapters] == [1, 2]
    assert [c["order"] for c in chapters] == [1, 2]
    # 标题取自 H1，不是从文件名里 split 出来的
    assert chapters[0]["title"] == "开局"
    assert chapters[0]["path"].name == "chapter_00001_开局.md"


def test_title_change_keeps_index_findable(tmp_path):
    """改标题后，已有摘要必须还找得到（判 stale 重提，而不是判 missing 全丢）。"""
    cid, text = _write_chapter(tmp_path, 1, "开局", "正文")
    _write_l1(tmp_path, cid, text)
    assert compute_l1_coverage(tmp_path).indexed == 1

    old_file = _chapter_file(tmp_path, cid, "开局")
    new_body = "# 开棺之后\n\n正文\n"  # 正文一字未动，只改标题
    old_file.write_text(new_body, encoding="utf-8")
    old_file.rename(_chapter_file(tmp_path, cid, "开棺之后"))

    cov = compute_l1_coverage(tmp_path)
    assert cov.total == 1
    # H1 属于正文的一部分，改了标题 text_hash 必然变 → 需要重提取一次。
    # 关键是它走 stale 分支：索引文件按身份仍能找到，摘要不会凭空消失。
    assert cov.pending[0]["reason"] == REASON_STALE
    assert cov.pending[0]["chapter_id"] == cid


def test_list_chapter_files_empty(tmp_path):
    """没有 chapters/ 目录 → 空清单（不抛异常）"""
    assert list_chapter_files(tmp_path) == []


# ═══════════════════════ 覆盖度判定 ═══════════════════════

def test_coverage_all_missing(tmp_path):
    """有章节无索引 → 全算缺口的 missing"""
    _write_chapter(tmp_path, 1, "开局", "a")
    _write_chapter(tmp_path, 2, "转折", "b")

    cov = compute_l1_coverage(tmp_path)
    assert (cov.total, cov.indexed) == (2, 0)
    assert cov.complete is False
    assert [g["reason"] for g in cov.pending] == [REASON_MISSING, REASON_MISSING]


def test_coverage_all_indexed(tmp_path):
    """索引与正文一致 → 全 indexed，无缺口"""
    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    c2, t2 = _write_chapter(tmp_path, 2, "转折", "b")
    _write_l1(tmp_path, c1, t1)
    _write_l1(tmp_path, c2, t2)

    cov = compute_l1_coverage(tmp_path)
    assert (cov.total, cov.indexed, cov.pending) == (2, 2, [])
    assert cov.complete is True


def test_coverage_detects_stale_content(tmp_path):
    """正文改写、索引未跟上 → 判 stale

    这是本模块存在的理由：只判"文件是否存在"的旧口径会把它报成已索引。
    """
    cid, old = _write_chapter(tmp_path, 1, "开局", "旧正文")
    _write_l1(tmp_path, cid, old)

    # 作者改了正文，并把章节时间推到索引之后（模拟保存后的真实 mtime 关系）
    new = old.replace("旧正文", "新正文，加了一段")
    ch_file = _chapter_file(tmp_path, cid, "开局")
    ch_file.write_text(new, encoding="utf-8")
    l1_file = StorageConfig.get_l1_index_dir(tmp_path) / f"{cid}.json"
    _touch_newer(l1_file, 1_000_000)
    _touch_newer(ch_file, 2_000_000)

    cov = compute_l1_coverage(tmp_path)
    assert (cov.total, cov.indexed) == (1, 0)
    assert cov.stale_count == 1
    assert cov.pending[0]["reason"] == REASON_STALE
    assert cov.pending[0]["chapter_id"] == cid


def test_coverage_stale_cleared_after_reindex(tmp_path):
    """改写后重新提取（hash 对齐）→ 回到 indexed"""
    cid, old = _write_chapter(tmp_path, 1, "开局", "旧正文")
    _write_l1(tmp_path, cid, old)

    new = old + "又补了一段。"
    ch_file = _chapter_file(tmp_path, cid, "开局")
    ch_file.write_text(new, encoding="utf-8")
    _write_l1(tmp_path, cid, new)  # 重新提取，L1 mtime 更新

    cov = compute_l1_coverage(tmp_path)
    assert (cov.indexed, cov.pending) == (1, [])


def test_coverage_mixed(tmp_path):
    """部分缺索引：只有缺口章进 pending，order 升序"""
    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_chapter(tmp_path, 2, "转折", "b")
    c3, t3 = _write_chapter(tmp_path, 3, "终局", "c")
    _write_l1(tmp_path, c1, t1)
    _write_l1(tmp_path, c3, t3)

    cov = compute_l1_coverage(tmp_path)
    assert (cov.total, cov.indexed) == (3, 2)
    assert [g["order"] for g in cov.pending] == [2]

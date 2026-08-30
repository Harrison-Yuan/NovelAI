"""L1 索引覆盖度（单一真源）测试

覆盖：
1. 从未提取 → 全部 missing
2. 索引与正文一致 → 全部 indexed（mtime 快路径）
3. 正文改写、索引未跟上 → stale（而不是"文件存在即已索引"）
4. 改写后重新提取（hash 一致）→ 回到 indexed
5. 带标题的章节文件名 → chapter_id 解析正确（防 recent_summaries 用拼出来的 id 查不到 L1）
"""
import json
import os
import hashlib
import sys

sys.path.insert(0, '.')

from app.services.summary.l1_coverage import (
    compute_l1_coverage,
    list_chapter_files,
    REASON_MISSING,
    REASON_STALE,
)
from app.services.summary.storage_config import StorageConfig


def _write_chapter(project, order, title, body):
    """写一个章节文件，返回 (chapter_id, 全文)"""
    content = f"# {title}\n\n{body}\n"
    chapter_id = f"chapter_{order:05d}_{title}"
    (project / "chapters").mkdir(parents=True, exist_ok=True)
    (project / "chapters" / f"{chapter_id}.md").write_text(content, encoding="utf-8")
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


def _touch_newer(path, ts):
    """显式设置 mtime，避免依赖文件系统时间精度"""
    os.utime(path, (ts, ts))


# ═══════════════════════ 文件名身份 ═══════════════════════

def test_list_chapter_files_keeps_title_in_id(tmp_path):
    """章节身份 = 文件名 stem（含标题），不是拼出来的 chapter_00001"""
    cid, _ = _write_chapter(tmp_path, 1, "开局", "正文")
    also = _write_chapter(tmp_path, 2, "龙渊城", "正文")[0]

    chapters = list_chapter_files(tmp_path)
    assert [c["id"] for c in chapters] == [cid, also]
    assert cid == "chapter_00001_开局"
    assert [c["order"] for c in chapters] == [1, 2]
    assert chapters[0]["title"] == "开局"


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
    ch_file = tmp_path / "chapters" / f"{cid}.md"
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
    ch_file = tmp_path / "chapters" / f"{cid}.md"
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

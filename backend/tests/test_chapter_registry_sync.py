"""ChapterRegistry 单章同步测试（write_file 后「章节不存在」的根因锁定）

事故链：agent 用 write_file 写下新章节 → 同一轮里 extract_chapter_l1 / deslop_chapter /
update_story_state 按 order 取章节 → ChapterRegistry 里没有这一章 → 一律报
「章节不存在: order=N」→ 任务中断。

根因是 file_tools 的同步用错了方法：ChapterRegistry.update_chapter 在条目不存在时
只 return False（不创建），而它的返回值还被调用方忽略后无条件打「已同步」日志，
故障就此被抹平。修复是给 builder 补一个真正的 upsert。
"""
import sys
import asyncio

sys.path.insert(0, '.')

from app.services.chapter.chapter_registry import ChapterRegistry
from app.services.chapter.chapter_registry_builder import ChapterRegistryBuilder
from app.tools.atomic import file_tools


def _write_chapter(project, name, title, body):
    (project / "chapters").mkdir(parents=True, exist_ok=True)
    f = project / "chapters" / f"{name}.md"
    f.write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
    return f


# ═════════════ upsert 本体 ═════════════

def test_sync_registers_chapter_missing_from_registry(tmp_path):
    """映射表里没有这一章 → 必须登记，而不是静默 False"""
    f = _write_chapter(tmp_path, "chapter_00004_新章", "第四章 新章", "正文一段。")
    reg = ChapterRegistry(tmp_path)

    # 病灶复现：update-only 在条目缺失时必然失败，且不会创建条目
    assert reg.update_chapter(4, {"title": "第四章 新章"}) is False
    assert reg.get_chapter_by_order(4) is None

    assert ChapterRegistryBuilder(tmp_path).sync_chapter_from_file(f) is True

    entry = ChapterRegistry(tmp_path).get_chapter_by_order(4)
    assert entry is not None, "写入过的章节必须能被按 order 查到"
    assert entry["chapter_id"] == "chapter_00004_新章"
    assert entry["title"] == "第四章 新章"
    assert entry["file_path"] == "chapters/chapter_00004_新章.md"
    assert entry["has_content"] is True


def test_sync_refreshes_existing_entry_keeps_created_at(tmp_path):
    """已登记 → 刷新正文派生字段，但保留真实创建时间"""
    f = _write_chapter(tmp_path, "chapter_00002_净区", "第二章 净区", "短")
    builder = ChapterRegistryBuilder(tmp_path)
    assert builder.sync_chapter_from_file(f) is True
    created_at = ChapterRegistry(tmp_path).get_chapter_by_order(2)["created_at"]

    f.write_text("# 第二章 净区\n\n" + "长" * 60 + "\n", encoding="utf-8")
    assert ChapterRegistryBuilder(tmp_path).sync_chapter_from_file(f) is True

    entry = ChapterRegistry(tmp_path).get_chapter_by_order(2)
    assert entry["word_count"] > 60, "正文字数应跟随文件刷新"
    assert entry["created_at"] == created_at, "重复同步不得改写创建时间"


def test_sync_rejects_non_chapter_file(tmp_path):
    """文件名解析不出序号 → 返回 False（调用方据此告警，不打假成功）"""
    (tmp_path / "chapters").mkdir(parents=True)
    f = tmp_path / "chapters" / "chapter_abc.md"
    f.write_text("# 乱序\n\n正文\n", encoding="utf-8")
    assert ChapterRegistryBuilder(tmp_path).sync_chapter_from_file(f) is False


# ═════════════ write_file / edit_file 接入 ═════════════

def _patch_project(monkeypatch, project):
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: project)


def test_write_file_registers_new_chapter(monkeypatch, tmp_path):
    """agent 写下新章节 → 映射表立即可查（事故现场要等到 7 分钟后才被补上）"""
    _patch_project(monkeypatch, tmp_path)
    r = asyncio.run(file_tools._write_file_fn(
        file_path="chapters/chapter_00003_大清洗.md",
        content="# 第三章 大清洗\n\n他扣上了舱盖。\n",
    ))
    assert r.success

    entry = ChapterRegistry(tmp_path).get_chapter_by_order(3)
    assert entry is not None, "write_file 之后按 order 取章节不得报「章节不存在」"
    assert entry["title"] == "第三章 大清洗"
    assert entry["word_count"] == len("# 第三章 大清洗\n\n他扣上了舱盖。\n")


def test_edit_file_keeps_registry_in_step_with_body(monkeypatch, tmp_path):
    """编辑后映射表字数同步刷新（缺这一步会让 registry 字数长期落后于正文）"""
    _write_chapter(tmp_path, "chapter_00005_潮信", "第五章 潮信", "他扣上了舱盖。")
    _patch_project(monkeypatch, tmp_path)
    assert asyncio.run(file_tools._write_file_fn(
        file_path="chapters/chapter_00005_潮信.md",
        content="# 第五章 潮信\n\n他扣上了舱盖。\n",
    )).success
    before = ChapterRegistry(tmp_path).get_chapter_by_order(5)["word_count"]

    r = asyncio.run(file_tools._edit_file_fn(
        file_path="chapters/chapter_00005_潮信.md",
        old_string="他扣上了舱盖。",
        new_string="他扣上舱盖，听见外面潮水一线一线地拍。",
    ))
    assert r.success

    entry = ChapterRegistry(tmp_path).get_chapter_by_order(5)
    assert entry["word_count"] > before, "编辑后映射表字数必须前进"
    assert entry["word_count"] == len(
        (tmp_path / "chapters" / "chapter_00005_潮信.md").read_text(encoding="utf-8")
    )

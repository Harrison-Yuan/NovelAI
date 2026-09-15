"""章节接口的契约测试（直接调协程，不起 HTTP 栈）。

锁三件事：
1. 身份在响应里恒定：rename 不再返回 new_chapter_id，id 从请求到响应不变
2. 入参只认规范标识：把文件名（带标题投影）当 id 传进来一律 400
3. 未打开项目是 400，不是被 except 兜成 500 —— 前端那段"自动重开再重试"
   的兜底逻辑靠的就是 400 这个信号
"""

import asyncio
import json

import pytest
from fastapi import HTTPException

from app.api.endpoints import project as api
from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_index import ChapterIndex
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.summary.storage_config import StorageConfig


@pytest.fixture
def project(tmp_path, monkeypatch):
    """把接口指向一个临时作品目录"""
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    return tmp_path


def call(coro):
    return asyncio.run(coro)


# ==================== create ====================


def test_create_returns_stable_identity(project):
    res = call(api.create_chapter(api.CreateChapterRequest(title="第一章 开棺")))

    ch = res["chapter"]
    assert ch["id"] == "chapter_00001" and ch["order"] == 1
    assert ch["word_count"] == 0
    assert (project / "chapters" / "chapter_00001_开棺.md").exists()
    assert "created_at" not in ch, "接口不再返回前端自造的占位字段"


def test_create_with_at_order_inserts(project):
    for t in ("起势", "转折"):
        call(api.create_chapter(api.CreateChapterRequest(title=t)))

    res = call(api.create_chapter(api.CreateChapterRequest(title="插曲", at_order=1)))

    assert res["chapter"]["id"] == "chapter_00003"
    assert res["chapter"]["order"] == 1
    assert ChapterManifest(project).chapter_nos() == [3, 1, 2]


# ==================== rename ====================


def test_rename_keeps_identity_and_leaves_l1_alone(project):
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))
    l1_dir = StorageConfig.get_l1_index_dir(project)
    l1 = l1_dir / "chapter_00001.json"
    l1.write_text(
        json.dumps({"metadata": {"chapter_id": "chapter_00001"}, "tree_data": {}}),
        encoding="utf-8",
    )

    res = call(api.rename_chapter(api.RenameChapterRequest(chapter_id="chapter_00001", title="第一章 开棺之后")))

    assert res["chapter"]["id"] == "chapter_00001", "改名不许换身份"
    assert "new_chapter_id" not in res, "这个字段的存在本身就说明身份被标题牵着走"
    assert res["chapter"]["title"] == "第一章 开棺之后"
    assert l1.exists(), "L1 按身份寻址，改名不影响它"
    assert ChapterIndex(project).by_no(1).path.name == "chapter_00001_开棺之后.md"


@pytest.mark.parametrize("bad_id", ["chapter_00001_开局", "1", "开局", "chapter_0"])
def test_file_name_is_not_an_identity(project, bad_id):
    """文件名、裸数字都不接受 —— 否则前端可以继续拿投影当身份。"""
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))

    with pytest.raises(HTTPException) as exc:
        call(api.rename_chapter(api.RenameChapterRequest(chapter_id=bad_id, title="新名")))
    assert exc.value.status_code == 400


def test_rename_unknown_chapter_is_404(project):
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))

    with pytest.raises(HTTPException) as exc:
        call(api.rename_chapter(api.RenameChapterRequest(chapter_id="chapter_00009", title="x")))
    assert exc.value.status_code == 404


def test_rename_blank_title_is_400(project):
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))

    with pytest.raises(HTTPException) as exc:
        call(api.rename_chapter(api.RenameChapterRequest(chapter_id="chapter_00001", title="   ")))
    assert exc.value.status_code == 400


# ==================== save / list / detail ====================


def test_save_then_list_then_detail_roundtrip(project):
    created = call(api.create_chapter(api.CreateChapterRequest(title="第一章 开棺")))["chapter"]

    call(api.save_chapter_content(api.SaveChapterRequest(chapter_id=created["id"], content="正文一段")))

    listed = call(api.get_project_chapters())["chapters"]
    assert [(c["id"], c["order"], c["title"], c["word_count"]) for c in listed] == [
        ("chapter_00001", 1, "第一章 开棺", 4)
    ]

    detail = call(api.get_chapter(created["id"]))["chapter"]
    assert detail["content"] == "正文一段"
    assert detail["title"] == "第一章 开棺"
    assert detail["word_count"] == 4


def test_save_does_not_swallow_title(project):
    """前端保存时只发正文：标题必须从现有 H1 保留下来，否则一次自动保存就抹掉标题"""
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))

    call(api.save_chapter_content(api.SaveChapterRequest(chapter_id="chapter_00001", content="正文")))

    assert ChapterIndex(project).by_no(1).title == "开局"


def test_save_schedules_bookkeeping_with_chapter_no(project, monkeypatch):
    """保存正文必须调度一次 L1 刷新——它是索引与圣经候选的唯一自动入口。

    以前这条链只挂在 agent 写文件和 watcher 轮询上：作者自己 ⌘S 保存，
    索引、账本、圣经候选一个都不更新，"角色为什么没长出来"无从解释。
    账本自己是投影，索引跟上了它就是新的，这里没有单独的"记账"要调度。
    """
    from app.novel_services.data import story_state

    calls = []
    monkeypatch.setattr(
        story_state, "schedule_auto_update",
        lambda path, chapter_no, content: calls.append((path, chapter_no, content)),
    )
    call(api.create_chapter(api.CreateChapterRequest(title="开棺")))

    call(api.save_chapter_content(
        api.SaveChapterRequest(chapter_id="chapter_00001", content="他挖开了棺材")
    ))

    assert calls == [(project, 1, "他挖开了棺材")], "必须传不可变编号，不是文件名也不是 order"


def test_bookkeeping_failure_does_not_break_save(project, monkeypatch):
    """记账是附加品：它炸了也不能让作者的保存失败"""
    from app.novel_services.data import story_state

    def boom(*args, **kwargs):
        raise RuntimeError("LLM 服务不可用")

    monkeypatch.setattr(story_state, "schedule_auto_update", boom)
    call(api.create_chapter(api.CreateChapterRequest(title="开棺")))

    res = call(api.save_chapter_content(
        api.SaveChapterRequest(chapter_id="chapter_00001", content="正文")
    ))

    assert res["success"] is True
    assert ChapterIndex(project).by_no(1).title == "开棺"


# ==================== delete ====================


def test_delete_then_gone_everywhere(project):
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))

    call(api.delete_chapter("chapter_00001"))

    assert ChapterManifest(project).chapter_nos() == []
    assert list((project / "chapters").glob("chapter_*.md")) == []
    with pytest.raises(HTTPException) as exc:
        call(api.delete_chapter("chapter_00001"))
    assert exc.value.status_code == 404


def test_deleted_number_is_not_reissued(project):
    call(api.create_chapter(api.CreateChapterRequest(title="一")))
    call(api.delete_chapter("chapter_00001"))

    again = call(api.create_chapter(api.CreateChapterRequest(title="二")))["chapter"]

    assert again["id"] == format_id(2), "复用旧编号会让新章继承旧章的 L1 与版本历史"


# ==================== 未打开项目 ====================


def test_no_project_is_400_not_500(monkeypatch):
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: False)

    for coro in (
        api.get_project_chapters(),
        api.get_chapter("chapter_00001"),
        api.rename_chapter(api.RenameChapterRequest(chapter_id="chapter_00001", title="x")),
        api.create_chapter(api.CreateChapterRequest(title="x")),
    ):
        with pytest.raises(HTTPException) as exc:
            call(coro)
        assert exc.value.status_code == 400, "未打开项目必须是 400，前端的自动重开兜底依赖这个信号"


# ==================== 版本差异 ====================


def seed_versions(project, texts):
    from app.novel_services.data.chapter_version_manager import ChapterVersionManager

    mgr = ChapterVersionManager(project)
    for t in texts:
        mgr.save_version("chapter_00001", t, source="user_edit")
    return mgr


def test_version_diff_response_shape_is_minimal(project):
    """/chapter/version-diff 的响应就是那 7 个字段：不夹带无关数据，也不漏掉 reason"""
    seed_versions(project, ["正文 v1\n", "正文 v1\n新增一行\n"])

    res = call(api.get_chapter_version_diff("chapter_00001", 2))

    assert set(res) == {
        "success", "chapter_id", "diff", "version", "from_version", "reason", "stats"
    }, f"响应字段漂移: {sorted(res)}"
    assert res["reason"] is None and res["from_version"] == 1
    assert res["stats"] == {"added": 1, "removed": 0}


def test_version_diff_says_why_there_is_nothing_to_show(project):
    """空差异必须带原因：initial 与 unchanged 是两件事，前端据此分文案"""
    seed_versions(project, ["同一份正文\n", "同一份正文\n"])

    assert call(api.get_chapter_version_diff("chapter_00001", 1))["reason"] == "initial"
    assert call(api.get_chapter_version_diff("chapter_00001", 2))["reason"] == "unchanged"

    with pytest.raises(HTTPException) as exc:
        call(api.get_chapter_version_diff("chapter_00001", 9))
    assert exc.value.status_code == 404

    with pytest.raises(HTTPException) as exc:
        call(api.get_chapter_version_diff("chapter_00001_开局", 1))
    assert exc.value.status_code == 400, "文件名不是章节标识"


def test_diff_vs_content_compares_editor_buffer(project):
    """正文 vs 某版：差异算在后端，前端不必再实现一套 diff"""
    seed_versions(project, ["# 开局\n\n正文一段\n"])

    res = call(api.post_chapter_diff_vs_content(api.DiffVsContentRequest(
        chapter_id="chapter_00001", version=1, content="正文一段\n作者新写的一句\n"
    )))

    assert res["against"] == "content" and res["reason"] is None
    assert "+作者新写的一句" in res["diff"]
    assert "开局" not in res["diff"], "编辑器递来的正文不含 H1，标题不该变成假差异"

    same = call(api.post_chapter_diff_vs_content(api.DiffVsContentRequest(
        chapter_id="chapter_00001", version=1, content="正文一段\n"
    )))
    assert same["reason"] == "same_as_version"

    with pytest.raises(HTTPException) as exc:
        call(api.post_chapter_diff_vs_content(api.DiffVsContentRequest(
            chapter_id="chapter_00001", version=7, content="x"
        )))
    assert exc.value.status_code == 404

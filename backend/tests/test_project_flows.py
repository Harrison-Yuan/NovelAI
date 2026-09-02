"""作品三条入口的端到端冒烟测试：新建 / 导入 / 打开本地作品。

这三条是作者唯一会做的事，也是身份改造最容易碰坏的地方——它们各自决定
"目录叫什么、第一章从哪来、章节列表能不能立刻看到东西"。
不起 HTTP 栈，直接调端点协程，但走真实的 ProjectContext.open_project
与真实磁盘（tmp_path），因为要验的正是"落到盘上的东西能不能被读回来"。
"""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi import UploadFile

from app.api.endpoints import project as api
from app.services.project.project_context import project_context
from app.services.project.project_manager import ProjectManager
from app.services.summary.storage_config import StorageConfig


def call(coro):
    return asyncio.run(coro)


@pytest.fixture
def works_root(tmp_path, monkeypatch):
    """把作品根目录与"上次打开作品"的快照都指到 tmp，并保证起始没有打开的作品。"""
    root = tmp_path / "projects"
    root.mkdir()
    monkeypatch.setattr("app.core.paths.PROJECTS_ROOT", str(root))
    monkeypatch.setattr(project_context, "_state_file", tmp_path / "project_state.json")
    project_context.close_project()
    yield root
    project_context.close_project()


def chapters_of(root: Path, work_name: str) -> list:
    """按作品名找到它的目录并列出章节（模拟"作者从作品列表点开它"）"""
    path = ProjectManager.find_work_by_name(root, work_name)
    assert path is not None, f"作品列表里找不到《{work_name}》"
    assert project_context.open_project(str(path))
    return call(api.get_project_chapters())["chapters"]


def uploaded(text: str, filename: str = "novel.txt") -> UploadFile:
    from io import BytesIO

    buf = BytesIO(text.encode("utf-8"))
    return UploadFile(file=buf, filename=filename)


# ==================== 新建 ====================


def test_create_then_open_shows_chapter_one(works_root):
    res = call(api.create_empty_project(
        api.CreateProjectRequest(work_name="新书"), db=None, current_user=None
    ))

    assert res["project"]["work_id"], "必须发一个身份"
    # 目录名 = work_id，不是作品名
    assert Path(res["project"]["path"]).name == res["project"]["work_id"]
    assert project_context.is_project_open()

    chapters = call(api.get_project_chapters())["chapters"]
    assert [c["id"] for c in chapters] == ["chapter_00001"]
    assert chapters[0]["order"] == 1
    assert chapters[0]["title"] == "第一章"


def test_created_work_survives_reopen(works_root):
    """关掉再打开（进程重启的等价路径）之后，章节必须还在、身份必须还是那个。"""
    call(api.create_empty_project(
        api.CreateProjectRequest(work_name="重生测试"), db=None, current_user=None
    ))
    path = Path(project_context.get_project_path())
    project_context.close_project()

    assert project_context.open_project(str(path))
    chapters = call(api.get_project_chapters())["chapters"]
    assert [c["id"] for c in chapters] == ["chapter_00001"]
    # 重开不会让清单多出一章（对账必须是幂等的）
    assert (path / ".novelai" / "chapters.json").exists()


def test_create_then_list_projects_returns_name_not_directory(works_root):
    """作品列表页的标题取 work_name；目录名是十六进制身份，不能当标题外泄。"""
    res = call(api.create_empty_project(
        api.CreateProjectRequest(work_name="标题与目录"), db=None, current_user=None
    ))
    work_id = res["project"]["work_id"]

    entry = json.loads(
        StorageConfig.get_project_config_path(Path(res["project"]["path"])).read_text(encoding="utf-8")
    )
    assert entry["work_name"] == "标题与目录"
    assert work_id != "标题与目录"
    assert ProjectManager.get_work_name(Path(res["project"]["path"])) == "标题与目录"


# ==================== 导入 ====================


async def collect_sse(gen) -> list:
    events = []
    async for chunk in gen:
        for line in str(chunk).split("\n"):
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    return events


def txt_with_chapters() -> str:
    """每章正文要过 split_by_candidates 的 min_chapter_length（500 字）合并线，
    否则拆出来的"三章"会在导入阶段被并成一章——那是拆分器的既定行为，不是 bug。
    正文里刻意不再出现"第N章"，否则会被扫描器当成新的章节候选。
    """
    return "\n\n".join(
        f"第{i}章 测试{i}\n" + ("这一段的正文内容用来验证导入链路的字数与拆分是否正确。" * 20)
        for i in range(1, 4)
    )


def test_import_txt_creates_work_and_chapters(works_root):
    from app.services.project.novel_splitter import scan_chapter_candidates, split_by_candidates

    raw = txt_with_chapters()
    candidates = scan_chapter_candidates(raw)
    assert candidates, "测试数据必须能被扫描出章节候选"

    res = call(api.import_txt_file(
        file=uploaded(raw),
        work_name="导入作品",
        author="某人",
        chapters=json.dumps(candidates, ensure_ascii=False),
        db=None,
        current_user=None,
    ))
    events = call(collect_sse(res.body_iterator))

    done = [e for e in events if e.get("type") == "complete"]
    assert done, f"导入没有走到 complete：{events[-3:]}"
    # 导入的章数必须等于拆分器给的章数（扫描/拆分自身的去重口径不在本测试的断言范围里）
    assert done[0]["chapter_count"] == len(split_by_candidates(raw, candidates))
    assert Path(done[0]["project_path"]).name == done[0]["work_id"], "目录名应是 work_id"

    chapters = chapters_of(works_root, "导入作品")
    assert chapters, "导入完的作品必须立刻能列出章节"
    assert done[0]["chapter_count"] == len(chapters)
    ids = [c["id"] for c in chapters]
    assert ids == [f"chapter_{n:05d}" for n in range(1, len(ids) + 1)], "编号必须连续从 1 起"
    assert all(c["word_count"] > 0 for c in chapters), "导入的正文不能是空的"


def test_reimport_same_name_reuses_identity(works_root):
    """重复导入同一部作品：复用目录与 work_id，不产生第二条同路径记录。"""
    from app.services.project.novel_splitter import scan_chapter_candidates

    raw = txt_with_chapters()
    payload = json.dumps(scan_chapter_candidates(raw), ensure_ascii=False)

    def do_import():
        res = call(api.import_txt_file(
            file=uploaded(raw), work_name="重复导入", author="",
            chapters=payload, db=None, current_user=None,
        ))
        return [e for e in call(collect_sse(res.body_iterator)) if e.get("type") == "complete"]

    first, second = do_import()[0], do_import()[0]

    assert first["work_id"] == second["work_id"]
    assert first["project_path"] == second["project_path"]
    assert ProjectManager.find_work_by_name(works_root, "重复导入") is not None


def test_import_rejects_blank_name(works_root):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as err:
        call(api.import_txt_file(
            file=uploaded("正文"), work_name="   ", author="",
            chapters="[]", db=None, current_user=None,
        ))
    assert err.value.status_code == 400


# ==================== 打开本地作品 ====================


def test_open_legacy_name_based_directory_still_works(works_root):
    """老作品（目录名 == 作品名、没有 chapters.json）照样能打开并自动补齐清单。"""
    legacy = works_root / "旧作品目录名"
    ProjectManager.create_project(str(legacy), "deadbeef", "旧作品目录名", "")
    (legacy / "chapters").mkdir(parents=True, exist_ok=True)
    (legacy / "chapters" / "chapter_00001.md").write_text("# 开棺\n\n正文一。\n", encoding="utf-8")
    (legacy / "chapters" / "chapter_00002.md").write_text("# 净区\n\n正文二。\n", encoding="utf-8")
    assert not (legacy / ".novelai" / "chapters.json").exists()

    assert call(api.open_project(api.OpenProjectRequest(project_path=str(legacy))))["success"]

    chapters = call(api.get_project_chapters())["chapters"]
    assert [c["id"] for c in chapters] == ["chapter_00001", "chapter_00002"]
    assert [c["title"] for c in chapters] == ["开棺", "净区"]

    detail = call(api.get_chapter("chapter_00002"))["chapter"]
    assert detail["title"] == "净区"
    assert detail["content"].strip() == "正文二。"


def test_open_rejects_non_project(tmp_path):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as err:
        call(api.open_project(api.OpenProjectRequest(project_path=str(tmp_path))))
    assert err.value.status_code == 400
    assert "project.json" in err.value.detail
    assert not project_context.is_project_open()


def test_rename_work_then_reopen_keeps_new_name(works_root):
    """改完名字关掉再打开：新名字必须还在（这是作品身份解耦要买到的东西）。"""
    call(api.create_empty_project(
        api.CreateProjectRequest(work_name="改名前"), db=None, current_user=None
    ))
    path = Path(project_context.get_project_path())

    call(api.rename_work(api.RenameWorkRequest(work_name="改名后"), db=None, current_user=None))
    project_context.close_project()

    assert project_context.open_project(str(path))
    assert project_context.get_work_name() == "改名后"
    assert ProjectManager.find_work_by_name(works_root, "改名后") == path
    assert ProjectManager.find_work_by_name(works_root, "改名前") is None

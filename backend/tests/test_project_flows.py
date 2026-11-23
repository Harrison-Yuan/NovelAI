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
from fastapi import HTTPException, UploadFile

from app.api.endpoints import project as api
from app.services.project.project_context import project_context
from app.services.project.project_manager import ProjectManager
from app.services.summary.storage_config import StorageConfig
from tests.local_db import bindings_of, local_db, mirror_user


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


# ==================== 归属：未登录也要绑到镜像用户 ====================


def test_unauthenticated_local_create_binds_the_work_to_the_mirror_user(works_root):
    """本地形态未登录新建 ⇒ 绑定落在镜像用户名下，`/list` 因此不是空手回来。

    这条语义是随 `921a7144e` 进来的，而**那一次没带任何测试**（只改了 project.py 那 40 行）。
    没有产地会怎样：下一次有人把 `_owner_or_local` 挪进 try 的更深处、或把绑定条件改回
    `if current_user:`，全仓没有一条会红，而用户看到的又回到"新建的作品重启后不见了"。
    ⇒ `db=None` 那 25 处**不能**替代这条：它们验的是别的端点在没有会话时不炸，
    而这里验的正是"有会话时它真的写了那一行"。
    """
    db = local_db()
    res = call(api.create_empty_project(
        api.CreateProjectRequest(work_name="未登录新建"), db=db, current_user=None
    ))
    path = res["project"]["path"]

    mirror = mirror_user(db)
    assert mirror is not None, "development 形态未登录该落回镜像用户（local@local.dev）"
    assert bindings_of(db, mirror.id) == [(path, res["project"]["work_id"], "未登录新建")], \
        "新建的作品没写进绑定表：重启后它就不在列表里"

    listed = api.list_user_projects(db=db, current_user=None, _=None)
    titles = [p["title"] for p in listed["data"]]
    assert titles == ["未登录新建"], f"未登录时 /list 该把这部作品念回来，读到 {titles}"


def test_binding_without_a_session_is_a_warning_not_a_failure(works_root, monkeypatch):
    """拿不到会话时绑定只该留下一行 warning，不许把入口本身变成失败。

    钉的是两处被分开的东西：`/create`、`/open`、`/import-txt` 各自那句"不影响创建/打开/导入"
    （所以取 owner 必须在 try 里面——`921a7144e` 第一版写在外面，一次会话缺失就是 500），
    与"失败不许静默"（所以那一行必须真被念出来——把它改成 `except Exception: pass`
    会让运维只剩"作品怎么没进列表"，而现场什么都没有）。

    为什么不用 caplog：本项目的 logger 来自 `logging_config.get_logger`，
    不经过 pytest 的 root handler（同 `test_chapter_version_ledger.py:248` 那句）。
    """
    seen: list = []

    class _Recorder:
        def warning(self, msg, *args, **kwargs):
            seen.append(str(msg))

        def __getattr__(self, name):
            return lambda *args, **kwargs: None

    monkeypatch.setattr(api, "logger", _Recorder())

    res = call(api.create_empty_project(
        api.CreateProjectRequest(work_name="没有会话的新建"), db=None, current_user=None
    ))
    assert res["success"] is True, "拿不到会话不该让新建失败（绑定是尽力而为）"
    assert len(seen) == 1, f"绑定失败要么被静默了，要么喊了两遍：{seen}"
    assert "绑定" in seen[0] and "不影响创建" in seen[0], seen[0]

    path = Path(res["project"]["path"])
    project_context.close_project()
    opened = call(api.open_project(api.OpenProjectRequest(project_path=str(path)),
                                   db=None, current_user=None))
    assert opened["success"] is True, "同一条律在 /open 那一头也要成立"
    assert any("不影响打开" in s for s in seen[1:]), f"/open 的绑定失败没留痕迹：{seen}"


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


# ==================== 入库：把库外的作品目录收进唯一根 ====================


def make_work(path: Path, work_id: str, work_name: str) -> Path:
    """造一个真作品（模拟"别人给的一部书 / 从备份恢复出来的目录"）"""
    ProjectManager.create_project(str(path), work_id, work_name, "")
    (path / "chapters").mkdir(parents=True, exist_ok=True)
    (path / "chapters" / "chapter_00001.md").write_text("# 开局\n\n正文一。\n", encoding="utf-8")
    return path


def ingest(path: Path, db=None):
    return call(api.ingest_project(api.IngestProjectRequest(project_path=str(path)), db=db))


def test_ingest_moves_external_work_into_root(works_root, tmp_path):
    """库外的目录被搬进根目录，目录名换成 work_id；搬完能打开、能看见章节。"""
    outside = make_work(tmp_path / "外来书", "abcd1234", "外来书")

    res = ingest(outside)

    assert res["success"] and res["moved"] is True
    assert res["path"] == str(works_root / "abcd1234")
    assert res["work_name"] == "外来书"
    assert not outside.exists()
    assert (works_root / "abcd1234" / ".novelai" / "config" / "project.json").is_file()

    assert call(api.open_project(api.OpenProjectRequest(project_path=res["path"])))["success"]
    assert [c["id"] for c in call(api.get_project_chapters())["chapters"]] == ["chapter_00001"]


def test_ingest_inside_root_is_idempotent(works_root):
    """已经在根里的目录原样返回：调用方不必先判断"这个要不要入库"。"""
    call(api.create_empty_project(api.CreateProjectRequest(work_name="库内书"), db=None, current_user=None))
    path = Path(project_context.get_project_path())

    res = ingest(path)

    assert res["success"] and res["moved"] is False and Path(res["path"]) == path


def test_ingest_rejects_non_project(works_root, tmp_path):
    junk = tmp_path / "只是张照片"
    junk.mkdir()

    with pytest.raises(HTTPException) as err:
        ingest(junk)

    assert err.value.status_code == 400
    assert "project.json" in err.value.detail
    assert not (junk / ".novelai").exists()  # 判定不许在用户挑的目录里留空壳


def test_ingest_refuses_to_clobber_same_work_id(works_root, tmp_path):
    """同一 work_id 的两份拷贝：第二份拒收，两份都留在原处，不猜哪份是真的。"""
    first = make_work(tmp_path / "第一部", "dup00001", "第一部")
    second = make_work(tmp_path / "第二部", "dup00001", "第二部")

    assert ingest(first)["moved"] is True
    with pytest.raises(HTTPException) as err:
        ingest(second)

    assert err.value.status_code == 409
    assert second.exists() and (works_root / "dup00001" / "chapters").is_dir()
    assert _work_name(works_root / "dup00001") == "第一部"


def _work_name(path: Path) -> str:
    return json.loads(
        (path / ".novelai" / "config" / "project.json").read_text(encoding="utf-8")
    ).get("work_name", "")


def test_ingest_rewrites_binding_path(works_root, tmp_path):
    """搬家必须顺手改掉绑定里的门牌号。

    留着指向老路径的那行，`/list` 会因为"路径不存在"把它静默过滤 ——
    作者看到的就是"我入库了一部书，然后它从列表里消失了"。
    """
    from sqlalchemy import create_engine, select, func
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.models import Base, UserLocalProject

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine, tables=[UserLocalProject.__table__])
    db = sessionmaker(bind=engine)()
    outside = make_work(tmp_path / "绑过的书", "bind0001", "绑过的书")
    db.add(UserLocalProject(user_id=8, project_path=str(outside), work_id="bind0001",
                            work_name="绑过的书"))
    db.commit()

    res = ingest(outside, db=db)

    paths = [r.project_path for r in db.execute(select(UserLocalProject)).scalars()]
    assert paths == [res["path"]]
    assert db.execute(select(func.count()).select_from(UserLocalProject)).scalar_one() == 1


# ==================== 列表自愈：作品库是唯一真相 ====================


def test_list_recovers_a_work_missing_from_the_binding_index(works_root):
    """绑定表丢一行（DB 重建 / 老版本没绑定）不许让盘上的作品消失。

    作品的**文件系统**是唯一真相，`user_local_projects` 只是索引。列列表之前按
    作品库对一次账，缺的绑定补回来 —— 否则用户看到的就是"我昨天写的书不见了"。
    """
    make_work(works_root / "lost0001", "lost0001", "丢了绑定的书")
    db = local_db()

    listed = api.list_user_projects(db=db, current_user=None, _=None)

    assert [p["title"] for p in listed["data"]] == ["丢了绑定的书"]
    owner = mirror_user(db)
    assert bindings_of(db, owner.id) == [
        (str(works_root / "lost0001"), "lost0001", "丢了绑定的书")
    ], "自愈没把绑定写回去：下一次列列表还得再扫一遍"


def test_list_repairs_a_binding_whose_path_moved(works_root, tmp_path):
    """数据目录搬家后绑定里的绝对路径会失效：按 work_id 找回同一部书并改门牌号。

    这就是 `%APPDATA%\\.novelai` → `%LOCALAPPDATA%\\.novelai` 迁移后的形状：
    目录整体 rename 了，而绑定表里的 `project_path` 还指着旧绝对路径。
    静默过滤 = 用户眼里"作品没了"。
    """
    from app.models import UserLocalProject

    make_work(works_root / "moved001", "moved001", "搬过家的书")
    db = local_db()
    api.list_user_projects(db=db, current_user=None, _=None)  # 先让镜像用户建立绑定

    binding = db.query(UserLocalProject).one()
    binding.project_path = str(tmp_path / "old-data" / "projects" / "moved001")
    db.commit()

    listed = api.list_user_projects(db=db, current_user=None, _=None)

    assert [p["title"] for p in listed["data"]] == ["搬过家的书"]
    assert db.query(UserLocalProject).one().project_path == str(works_root / "moved001"), \
        "旧路径没被改回来：用户下一次启动还得靠扫库兜"

    # 老绑定行可能连 work_id 都没有（那一列是后加的）：目录名就是 work_id，按它也要认回来
    binding = db.query(UserLocalProject).one()
    binding.project_path = str(tmp_path / "old-data" / "projects" / "moved001")
    binding.work_id = None
    db.commit()

    listed = api.list_user_projects(db=db, current_user=None, _=None)

    assert [p["title"] for p in listed["data"]] == ["搬过家的书"], \
        "work_id 为空的老绑定行没有被目录名兜住：升级上来的用户仍然看不见作品"


def test_list_does_not_auto_bind_the_library_outside_local_mode(works_root, monkeypatch):
    """服务器形态（ENV != development）不许把作品库自动绑给当前用户。

    本地桌面形态是单用户，"盘上的作品都属于这台机器"成立；服务器上不止一个账号，
    自动绑定等于把别人的作品交给第一个打开列表的人。
    """
    from app.api.deps import ensure_local_user

    make_work(works_root / "shared01", "shared01", "服务器上的书")
    db = local_db()
    owner = ensure_local_user(db)
    monkeypatch.setattr(api, "ENV", "production")

    listed = api.list_user_projects(db=db, current_user=owner, _=None)

    assert listed["data"] == []
    assert bindings_of(db, owner.id) == [], "服务器形态把作品库自动绑给了当前用户"


# ==================== 打开：库外目录不再就地注册 ====================


def test_open_refuses_work_outside_root(works_root, tmp_path):
    """作品只有一个家。就地注册任意目录正是"作品有两个根"的来路：
    列表按绑定表给 3 部、目录框按位置只看得见 2 部，两边都没错，只是不同源。"""
    outside = make_work(tmp_path / "库外书", "out00001", "库外书")

    with pytest.raises(HTTPException) as err:
        call(api.open_project(api.OpenProjectRequest(project_path=str(outside))))

    assert err.value.status_code == 400
    assert "入库" in err.value.detail
    assert not project_context.is_project_open()


def test_projects_root_endpoint_points_at_the_one_root(works_root):
    """目录选择框的开点必须就是唯一根，否则"看到的"和"列表里的"又会分家。"""
    res = call(api.get_projects_root())

    assert res["success"] and Path(res["path"]) == works_root


def test_root_directory_itself_is_not_a_work(works_root):
    """根目录不算"库内的一部作品"。

    少这一条判断，往根里直接放一个 project.json 就会让根自己变成作品，
    `/open` 的库外守卫会当场失效（它以为已经在库内了）。
    """
    assert api._under_projects_root(works_root) is False
    assert api._under_projects_root(works_root / "676edd33") is True
    assert api._under_projects_root(works_root / "a" / "b") is True


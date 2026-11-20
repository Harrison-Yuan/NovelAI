"""作品层身份与命名的契约测试。

改造前"作品名 == 目录名"，于是：
- 没有任何改名接口——改名等于搬目录，账号绑定里的 project_path、前端缓存的
  lastOpenedProjectPath、派生索引分片会一起断，所以干脆不敢做；
- 作者只能在访达里改目录名，后端缓存里还是老名字，agent 检测不到（原始报障）。

现在：目录名 = 不可变 work_id，work_name 只是 project.json 里一个可写的标签。
本文件锁住这个分工。
"""

import asyncio
import json
import os
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.api.endpoints import project as api
from app.services.project.project_manager import ProjectManager
from app.services.project.project_context import ProjectContext
from app.services.summary.storage_config import StorageConfig


def call(coro):
    return asyncio.run(coro)


def make_work(root, work_id="a1b2c3d4", work_name="宇宙文明"):
    """在 root 下建一部最小可开的作品，返回其路径"""
    path = root / work_id
    assert ProjectManager.create_project(str(path), work_id, work_name, "")
    (path / "chapters").mkdir(parents=True, exist_ok=True)
    return path


def read_config(path):
    return json.loads(
        StorageConfig.get_project_config_path(path).read_text(encoding="utf-8")
    )


# ==================== work_id ====================


def test_tests_never_touch_the_real_user_data_dir():
    """护栏：测试进程的用户数据根必须是临时目录。

    导入 project_context 会构造 ProjectContext 单例并自动恢复"上次打开的作品"——
    指向真实的 ~/.novelai 时，一次单元测试就会往作者正在写的那部作品里追加事件日志、
    启动文件监听。conftest 用 USER_DATA_DIR 环境变量挡掉这件事，这里锁住它别被改回去。
    """
    import tempfile

    from app.core.paths import PROJECTS_ROOT

    assert PROJECTS_ROOT.startswith(tempfile.gettempdir()), (
        f"测试指向了真实用户数据目录: {PROJECTS_ROOT}"
    )


def test_work_id_is_safe_as_directory_name():
    """work_id 直接当目录名用，所以它必须只含文件系统安全字符。"""
    for _ in range(20):
        work_id = ProjectManager.new_work_id()
        assert len(work_id) == 8
        assert all(c in "0123456789abcdef" for c in work_id)


# ==================== 改名 ====================


def test_rename_changes_name_but_not_directory(tmp_path):
    """改名的全部副作用边界：只动 project.json 的 work_name。

    目录名如果跟着变，这条测试立刻红——那正是旧版不敢做改名的原因。
    """
    path = make_work(tmp_path)

    ProjectManager.rename_work(path, "深空纪元")

    assert path.is_dir(), "目录不能被搬走或改名"
    assert ProjectManager.get_work_name(path) == "深空纪元"
    config = read_config(path)
    assert config["work_id"] == "a1b2c3d4", "身份不能跟着名字漂"
    assert config["updated_at"], "改了名字要留下更新时间"


def test_rename_preserves_other_config_sections(tmp_path):
    path = make_work(tmp_path)
    ProjectManager._update_project_metadata(path, {"chapter_count": 7})

    before = read_config(path)
    ProjectManager.rename_work(path, "深空纪元")

    config = read_config(path)
    assert config["metadata"]["chapter_count"] == 7
    # created_at 是"改名只动 work_name 与 updated_at"的证据。
    # 这里原先钉的是 config["settings"]["auto_save"]，而 settings 整段是写了没人读的假配置
    # （auto_backup: True 承诺的是一个不存在的功能），已随 v3.8 一起删掉——
    # 拿一段死数据当"别的段"来验"不会顺手重写"，验的其实是空气。
    assert config["created_at"] == before["created_at"], "改名不许把创建时间也刷掉"
    assert "settings" not in config and "structure" not in config, (
        "project.json 里不许再有写了没人读的配置段（封条见 test_project_structure.py）"
    )


@pytest.mark.parametrize("bad", ["", "   ", None])
def test_rename_rejects_empty_name(tmp_path, bad):
    path = make_work(tmp_path)
    with pytest.raises(ValueError):
        ProjectManager.rename_work(path, bad)
    assert ProjectManager.get_work_name(path) == "宇宙文明"


def test_rename_on_non_project_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        ProjectManager.rename_work(tmp_path / "nope", "任何名字")


# ==================== 同名判定 ====================


def test_find_work_by_name_reads_config_not_directory(tmp_path):
    """目录名不再承载作品名，所以"有没有同名作品"只能读配置判断。"""
    make_work(tmp_path, work_id="aaaa1111", work_name="宇宙文明")

    assert ProjectManager.find_work_by_name(tmp_path, "宇宙文明").name == "aaaa1111"
    # 目录名恰好等于某作品名时也不能误判
    assert ProjectManager.find_work_by_name(tmp_path, "aaaa1111") is None
    assert ProjectManager.find_work_by_name(tmp_path, "不存在的作品") is None


def test_find_work_by_name_ignores_non_projects(tmp_path):
    (tmp_path / "random-dir").mkdir()
    (tmp_path / "afile.txt").write_text("x", encoding="utf-8")

    assert ProjectManager.find_work_by_name(tmp_path, "随便") is None


# ==================== 缓存失效（原始报障） ====================


def _bare_context(tmp_path, project_path) -> ProjectContext:
    """绕开单例 __new__ 与启动自恢复，只测缓存语义。"""
    ctx = ProjectContext.__new__(ProjectContext)
    ctx._current_project_path = project_path
    ctx._project_config = ctx._load_config(project_path)
    ctx._state_file = tmp_path / "outside" / "project_state.json"
    return ctx


def test_config_cache_reflects_external_edit(tmp_path):
    """外部直接改 project.json，get_work_name 必须看得到。

    这是"改了作品名称，agent 检测不到"的根因：缓存一旦建立就永不失效，
    只有 close/open 才刷新，而 agent 走的是内存里那份旧配置。
    """
    path = make_work(tmp_path)
    ctx = _bare_context(tmp_path, path)
    assert ctx.get_work_name() == "宇宙文明"

    ProjectManager.rename_work(path, "深空纪元")

    assert ctx.get_work_name() == "深空纪元"
    assert ctx.get_config()["work_name"] == "深空纪元"


def test_config_cache_reloads_only_when_file_changes(tmp_path):
    """没变化时不能每次都重读——顺带锁住"读一次 stat 而非读整份 JSON"。"""
    path = make_work(tmp_path)
    ctx = _bare_context(tmp_path, path)
    config_before = ctx.get_config()

    assert ctx.get_config() is config_before, "文件没动，缓存必须原样复用"

    StorageConfig.get_project_config_path(path).write_text(
        json.dumps({**read_config(path), "author": "某人"}, ensure_ascii=False),
        encoding="utf-8",
    )
    assert ctx.get_config() is not config_before, "文件动了，缓存必须失效"


def test_the_config_freshness_does_not_trust_the_clock_granularity(tmp_path):
    """缓存靠**内容**失效，不靠时间戳——时间戳的分辨率是这台机器的钟，不是 0。

    产地：第十次真跑（Windows runner）`tests/test_work_identity.py×2`，
    红话是 `AssertionError: assert '宇宙文明' == '深空纪元'`。
    那一头的系统 tick ≈15.6 ms：改名（写 project.json）与紧随其后的读落在**同一个 tick 里**
    ⇒ `st_mtime_ns` 一模一样 ⇒ 旧实现（判 mtime）把"改了"读成"没改"，
    而且不会自己好——下一次读拿到的还是同一个 tick 里的旧戳。
    这正是本文件立项那条原始报障（"作者改了名，agent 检测不到"）的一种成因，
    只是它换成了机器尺度：**这不是"晚一点就看得见"，是永远看不见。**

    ⚠️ mac 上这把钟是 ns 级，所以这两条在本机永远绿（第七次那族同一条律：
    `%f` 是格式不是分辨率）。这里不靠等下一台机器复现，而是把那一台的粒度**搬到本机**：
    把 mtime 钉回写入前的那个值，就造出了"内容变了、戳没变"这一台机器的常态。
    假钟必须先自证它真的粗了，否则这条判据恒过。
    """
    path = make_work(tmp_path)
    ctx = _bare_context(tmp_path, path)
    assert ctx.get_work_name() == "宇宙文明"

    config_path = StorageConfig.get_project_config_path(path)
    pinned = config_path.stat().st_mtime_ns
    bytes_before = config_path.read_bytes()

    ProjectManager.rename_work(path, "深空纪元")
    # 把时间戳钉回去：模拟那台机器的 tick 内完成写入
    os.utime(config_path, ns=(pinned, pinned))
    assert config_path.stat().st_mtime_ns == pinned, (
        "夹具失效：mtime 没钉住 ⇒ 这台机器压根没被冒充成粗钟，本次注入是空转")
    assert config_path.read_bytes() != bytes_before, (
        "夹具失效：内容也没变 ⇒ 什么都没验")

    assert ctx.get_work_name() == "深空纪元", (
        "内容变了而时间戳没变（那台机器的 tick）⇒ 缓存必须靠内容失效。"
        "旧实现只信 mtime，于是那次改名在这台机器上永久隐形")
    assert ctx.get_config()["work_name"] == "深空纪元"
    # 而"看得见"不是靠每次重读重解析换来的：内容没动，对象必须还是那一个
    cached = ctx.get_config()
    assert ctx.get_config() is cached, "为了正确把缓存废掉了：判据的另一半不许丢"


def test_reload_config_refreshes_state_snapshot(tmp_path):
    """~/.novelai/project_state.json 是重启后恢复用的快照，也得跟着更新。"""
    path = make_work(tmp_path)
    ctx = _bare_context(tmp_path, path)

    ProjectManager.rename_work(path, "深空纪元")
    ctx.reload_config()

    state = json.loads(ctx._state_file.read_text(encoding="utf-8"))
    assert state["work_name"] == "深空纪元"
    assert state["work_id"] == "a1b2c3d4"


def test_getters_survive_missing_config(tmp_path):
    ctx = ProjectContext.__new__(ProjectContext)
    ctx._current_project_path = None
    ctx._project_config = None
    ctx._config_stamp = None
    ctx._state_file = tmp_path / "project_state.json"

    assert ctx.get_work_name() is None
    assert ctx.get_work_id() is None
    assert ctx.get_config() is None


# ==================== 接口 ====================


@pytest.fixture
def opened_work(tmp_path, monkeypatch):
    """把接口指向一部已打开的临时作品，并把作品根目录与状态快照也指向 tmp。"""
    path = make_work(tmp_path)
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: path)
    monkeypatch.setattr(project_context, "_current_project_path", path)
    monkeypatch.setattr(project_context, "_project_config", None)
    monkeypatch.setattr(project_context, "_config_stamp", None)
    monkeypatch.setattr(project_context, "_state_file", tmp_path / "project_state.json")
    monkeypatch.setattr("app.core.paths.PROJECTS_ROOT", str(tmp_path))
    return path


def test_rename_endpoint_keeps_work_id(opened_work):
    res = call(api.rename_work(
        api.RenameWorkRequest(work_name="深空纪元"), db=None, current_user=None
    ))

    assert res["project"]["work_id"] == "a1b2c3d4"
    assert res["project"]["work_name"] == "深空纪元"
    assert res["project"]["path"] == str(opened_work)
    assert ProjectManager.get_work_name(opened_work) == "深空纪元"


def test_rename_endpoint_rejects_existing_name(opened_work):
    make_work(opened_work.parent, work_id="bbbb2222", work_name="深空纪元")

    with pytest.raises(HTTPException) as err:
        call(api.rename_work(
            api.RenameWorkRequest(work_name="深空纪元"), db=None, current_user=None
        ))

    assert err.value.status_code == 409
    assert ProjectManager.get_work_name(opened_work) == "宇宙文明"


def test_rename_endpoint_allows_its_own_name(opened_work):
    """同名判定必须把自己排除掉，否则"确认一下没改"都会 409。"""
    make_work(opened_work.parent, work_id="cccc3333", work_name="另一部")

    res = call(api.rename_work(
        api.RenameWorkRequest(work_name="宇宙文明"), db=None, current_user=None
    ))

    assert res["project"]["work_name"] == "宇宙文明"


@pytest.mark.parametrize("bad", ["", "  "])
def test_rename_endpoint_rejects_blank(opened_work, bad):
    with pytest.raises(HTTPException) as err:
        call(api.rename_work(api.RenameWorkRequest(work_name=bad), db=None, current_user=None))
    assert err.value.status_code == 400


def test_create_endpoint_uses_work_id_as_directory(tmp_path, monkeypatch):
    """新建的作品：目录名是 work_id，作品名只活在 project.json 里。"""
    from app.services.project.project_context import project_context

    monkeypatch.setattr("app.core.paths.PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setattr(project_context, "open_project", lambda _p: True)

    res = call(api.create_empty_project(
        api.CreateProjectRequest(work_name="深空/纪元：不能当目录名"), db=None, current_user=None
    ))

    project_path = tmp_path / res["project"]["work_id"]
    assert res["project"]["path"] == str(project_path)
    assert project_path.is_dir()
    assert ProjectManager.get_work_name(project_path) == "深空/纪元：不能当目录名"


def test_create_endpoint_makes_chapter_one_visible_in_list(tmp_path, monkeypatch):
    """首章必须同时落文件和登记顺序表，否则章节列表是空的。"""
    from app.novel_services import chapter_utils
    from app.services.project.project_context import project_context

    monkeypatch.setattr("app.core.paths.PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setattr(project_context, "open_project", lambda _p: True)

    res = call(api.create_empty_project(
        api.CreateProjectRequest(work_name="新书"), db=None, current_user=None
    ))
    path = Path(res["project"]["path"])

    chapters = chapter_utils.list_chapters(path)
    assert [c.chapter_id for c in chapters] == ["chapter_00001"]


def test_create_endpoint_rejects_duplicate_name(tmp_path, monkeypatch):
    from app.services.project.project_context import project_context

    monkeypatch.setattr("app.core.paths.PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setattr(project_context, "open_project", lambda _p: True)
    make_work(tmp_path, work_id="dddd4444", work_name="新书")

    with pytest.raises(HTTPException) as err:
        call(api.create_empty_project(
            api.CreateProjectRequest(work_name="新书"), db=None, current_user=None
        ))

    assert err.value.status_code == 409

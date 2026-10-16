"""新建作品该建哪些目录：每个目录都必须有主人。

`ProjectManager.STANDARD_DIRS` 曾有 15 项，其中 10 项全仓找不到一个写入方
（`indexes/l1_atomic_units`、`indexes/l2_arcs`、`cache`、`chat_history`、`backups`、
`characters`、`worldbuilding`、`outline`、`assets`、`exports`）：每建一部作品就凭空
mkdir 十个空壳。空壳的代价不是磁盘，是**它让 `.novelai/` 看上去像一套数据源**——
实测就有人进去翻章节注册表，翻到一份 8-31 就停更的死文件，误判成"界面与磁盘不一致"。

同级的 `world_bible/`、`config/`、`agent/`、`chapter_versions/` 反倒一直好好的：
它们不在这张表上，靠各自 getter 现取现建。所以规则定成两条：

1. 建作品只 eager 建两个根：`chapters/` 与 `.novelai/`
2. 谁要一个目录，谁就提供并调用自己的 `StorageConfig.get_xxx_dir`

顺手把同一族的另一个病钉住：判定函数不许有写副作用（用户在目录框里点一下，
就在别人文件夹里留下 `.novelai/config/` 两个壳）。
"""

import ast
import json
import re
import subprocess
from inspect import getfile
from pathlib import Path

from app.services.project.project_manager import ProjectManager
from app.services.summary.storage_config import StorageConfig

# .../backend/app/services/summary/storage_config.py → .../backend/app
APP_ROOT = Path(getfile(StorageConfig)).resolve().parents[2]

# 唯一允许在建作品时就创建的目录
EAGER_ROOTS = {"chapters", ".novelai"}

# 已经确认无主、被从 STANDARD_DIRS 里删掉的名字（防止有人手滑加回去）
RETIRED_SHELLS = (
    "characters", "worldbuilding", "outline", "assets", "exports",
    "backups", "cache", "chat_history",
)


def _getter_relative_dirs(tmp_path: Path) -> dict:
    """每个 `get_*_dir` 实际算出的目录（相对作品根）。真调用出来的，不猜字符串。"""
    produced = {}
    for name in sorted(dir(StorageConfig)):
        if not (name.startswith("get_") and name.endswith("_dir")):
            continue
        fn = getattr(StorageConfig, name)
        if not callable(fn):
            continue
        try:
            path = fn(tmp_path, create=False)
        except TypeError:
            path = fn(tmp_path)
        if isinstance(path, Path) and path.is_relative_to(tmp_path):
            produced[name] = path.relative_to(tmp_path).as_posix()
    return produced


def _called_getters() -> set:
    """storage_config.py 之外真实调用过的 getter 名。

    只认 `xxx.get_yyy_dir(...)` 这种调用点（AST），不算注释与字符串：
    "声明过"从来不是"有人用"，这个仓库在这里摔过两次（paths.py 的 10 个常量、
    STANDARD_DIRS 的 10 个壳）。
    """
    files = [f for f in APP_ROOT.rglob("*.py") if f.name != "storage_config.py"]
    assert len(files) > 100, f"扫描范围不对：{APP_ROOT} 下只找到 {len(files)} 个源文件"

    used = set()
    for file in files:
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                name = node.func.attr
                if name.startswith("get_") and name.endswith("_dir"):
                    used.add(name)
    return used


def test_standard_dirs_have_owners(tmp_path):
    """表里除两个根之外，每一项都必须由一个"确实有人调用"的 getter 算出来。"""
    produced = _getter_relative_dirs(tmp_path)
    used = _called_getters()

    owned = set(EAGER_ROOTS)
    for getter, rel in produced.items():
        if getter in used:
            parts = rel.split("/")
            for i in range(1, len(parts) + 1):  # owner 建到叶子，祖先目录同样算有主
                owned.add("/".join(parts[:i]))

    orphans = sorted(set(ProjectManager.STANDARD_DIRS) - owned)
    assert not orphans, (
        f"这些目录没有写入方，只会在每次新建作品时凭空 mkdir 空壳：{orphans}。"
        f"要它，先在 StorageConfig 里加一个被人调用的 get_xxx_dir"
    )


def test_standard_dirs_stay_minimal():
    """两个根之外一律懒建。

    上一条挡不住"有个 getter 但 getter 自己没人调"的情况，这条把表钉死在两个根上。
    """
    extra = sorted(set(ProjectManager.STANDARD_DIRS) - EAGER_ROOTS)
    assert not extra, f"这些目录该由各自的 owner 懒建，不该出现在建作品的路径上：{extra}"


def test_created_project_is_still_a_real_book(tmp_path, monkeypatch):
    """缩表之后，新建作品仍然是能打开、能认、能读配置的一部书。"""
    monkeypatch.setattr("app.core.paths.PROJECTS_ROOT", str(tmp_path / "projects"))
    path = tmp_path / "projects" / "测试作品"

    assert ProjectManager.create_project(str(path), "testwork01", "测试作品", "") is True

    assert (path / "chapters").is_dir(), "chapters/ 是'这是一本书'的凭据，必须建"
    assert ProjectManager.is_novelai_project(path)
    assert ProjectManager.get_project_config(path)["work_name"] == "测试作品"

    for gone in RETIRED_SHELLS:
        assert not (path / ".novelai" / gone).exists(), f".novelai/{gone} 又被人建出来了"
    for l1_leaf in ("l1_atomic_units", "l2_arcs"):
        assert not (path / ".novelai" / "indexes" / l1_leaf).exists()


def test_is_novelai_project_creates_nothing(tmp_path):
    """判定函数不许有写副作用：目录框里点一下就留两个空壳。"""
    picked = tmp_path / "用户的一些照片"
    picked.mkdir()

    assert ProjectManager.is_novelai_project(picked) is False
    assert list(picked.iterdir()) == []


# ==================== 作品目录里的"话"不许与盘上的事实分家 ====================
#
# 上面那两条把"没人的目录"从建作品的路径上摘掉了，这一组摘的是同一族的另外三样东西：
# **写了没人读的配置**、**排除不存在对象的规则**、**没有做法的承诺**。它们的害处都不在磁盘，
# 而在"下一个人（或下一个模型）会把它当事实读"：
#
# · `project.json` 曾有 `settings`（四个开关）与 `structure`（五个目录名）两段，实测
#   **九条键全仓零读者**。其中 `auto_backup: True` + `backup_interval_minutes: 30` 是对作者
#   明写一个不存在的功能；`auto_save` / `index_auto_build` 只是碰巧说的是真话
#   （那两件事真的存在，但住在前端 store 与 `schedule_auto_update` 里，与这两个键无关）。
#   目录名的权威是常量 `chapter_identity.CHAPTERS_DIR_NAME`，不是 `structure.chapters_dir`。
# · 项目 `.gitignore` 曾排除 `.novelai/cache/`、`.novelai/backups/`、`exports/` —— 那三个目录
#   根本不会被生成，三条规则一条都没挡过任何东西（与本仓清掉的 `uv.lock`、
#   `alembic/versions/*.py` 两条假规则同形），还埋着雷：真实现 backups/ 那天会当场把备份挡住。
# · README 那句"定期备份项目"没有任何做法。实测它想说的其实是管用的（拷走目录 / 一次 Git
#   提交都能保住稿子与版本历史），所以不撤这句话，**把它写实**。
# · 同一族的第四处是一份**文件**：`.novelai/config/settings.json`（editor / ai_assistant /
#   index / export 四组设置），写它的只有建作品那一步，全仓零读者 ⇒ 一并撤掉。

RETIRED_CONFIG_SECTIONS = ("settings", "structure")
RETIRED_PROMISE_KEYS = ("auto_backup", "backup_interval_minutes")
RETIRED_IGNORE_RULES = (".novelai/cache/", ".novelai/backups/", "exports/")
# 建作品时曾经写出来、全仓却没有一个读者的一份文件
RETIRED_ARTIFACT_FILES = (".novelai/config/settings.json",)
REPO_ROOT = APP_ROOT.parents[1]


def _new_work(tmp_path) -> Path:
    path = tmp_path / "我的书"
    assert ProjectManager.create_project(str(path), "ab12cd34", "我的书", "") is True
    return path


def test_the_retired_lists_are_not_emptied():
    """四张"已经撤掉的东西"清单不许被清空——清空等于把封条拆了却还留着门。

    这类自毁在别处以另一种形式出现过：把基线台账清零、把扫描根减少一项，测试立刻全绿，
    而它守的东西已经没人守了。所以**清单本身**要有一条断言。
    """
    assert RETIRED_CONFIG_SECTIONS, "撤掉过的配置段清单不许清空"
    assert RETIRED_PROMISE_KEYS, "撤掉过的假承诺键清单不许清空"
    assert RETIRED_IGNORE_RULES, "撤掉过的死排除规则清单不许清空"
    assert RETIRED_ARTIFACT_FILES, "撤掉过的没人读的文件清单不许清空"


def _git(work: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=work, capture_output=True, text=True, check=True
    ).stdout


def _promise_key_hits(roots) -> list:
    """在这些目录里找"把假承诺键当成键写/读"的地方。

    抽成函数是为了让它**自己被验一次**（见下面那条 planted 用例）：
    没被验过的守卫等于没有守卫——本仓在 `git check-ignore` 少 `--no-index`、
    workspace 封条只认一种 YAML 形状这两处都摔过。
    只认引号里的键形状（`"auto_backup"`）：解释这段历史的注释与封条自己都要提到这个名字，
    把它们也算成违规只会逼注释改口——那不是本条要防的东西。
    """
    used_as_key = re.compile(r"""['"](""" + "|".join(RETIRED_PROMISE_KEYS) + r""")['"]""")
    hits = []
    for root in roots:
        for file in root.rglob("*"):
            if file.suffix not in (".py", ".ts", ".tsx"):
                continue
            text = file.read_text(encoding="utf-8", errors="ignore")
            for lineno, line in enumerate(text.splitlines(), 1):
                for match in used_as_key.finditer(line):
                    hits.append(f"{file}:{lineno}: {match.group(0)}")
    return hits


def test_created_project_has_no_unread_config_sections(tmp_path):
    """新建的 project.json 里不许再有 settings / structure 这两段，也不许多写一份没人读的文件。"""
    work = _new_work(tmp_path)
    config = json.loads((work / ".novelai" / "config" / "project.json").read_text(encoding="utf-8"))

    for gone in RETIRED_CONFIG_SECTIONS:
        assert gone not in config, f"project.json 里又出现了没人读的配置段：{gone}"
    for gone in RETIRED_ARTIFACT_FILES:
        assert not (work / gone).exists(), (
            f"{gone} 是一份写了没人读的文件：作者会当它是配置入口，改它不会有任何效果"
        )
    # 反向对照：真在用的那几样不许被"顺手删干净"
    assert config["work_id"] == "ab12cd34"
    assert config["work_name"] == "我的书"
    assert "metadata" in config, "metadata 有写入方（章数/字数账目），不属于这一族"


# 假承诺键可能藏身的两处真代码：后端与桌面前端
PROMISE_SCAN_ROOTS = (APP_ROOT, REPO_ROOT / "frontend-electron" / "src")


def test_the_fake_backup_promise_is_gone_repo_wide():
    """两个假承诺键名不许再被当成**键**写或读——连读取方都不许有。

    允许有人读它 = 允许这个不存在的功能被"接线"成一个开关，而那正是这句话的来源。
    真要做自动备份时，先写功能、再让它自己长出键名与读者。
    """
    assert not _promise_key_hits(PROMISE_SCAN_ROOTS), (
        "这两条键是对作者承诺一个不存在的功能，已整条撤掉"
    )


def test_the_promise_scan_itself_catches_a_planted_key(tmp_path):
    """封条自己先验一次：塞一个含假键的文件进去必须报出来，写成注释的不报。"""
    hit = tmp_path / "backend" / "app" / "planted.py"
    hit.parent.mkdir(parents=True)
    hit.write_text('SETTINGS = {"auto_backup": True}\n', encoding="utf-8")
    assert len(_promise_key_hits([tmp_path])) == 1, "扫描器抓不住键形状，这条封条就是空的"

    hit.unlink()
    prose = tmp_path / "backend" / "app" / "notes.py"
    prose.write_text("# 这里曾有 `auto_backup: True` 这条假承诺（已删）\n", encoding="utf-8")
    assert not _promise_key_hits([tmp_path]), "注释里提到这个名字不该算违规"


def test_the_promise_scan_roots_are_the_real_code():
    """扫描范围错了会让上面两条永远全绿——所以范围本身也要钉住（含"不许缩小"）。"""
    assert set(PROMISE_SCAN_ROOTS) == {APP_ROOT, REPO_ROOT / "frontend-electron" / "src"}, (
        "假承诺键既可能住在后端、也可能被前端读，扫描面少一头就是给自己留口子"
    )
    assert len(list(APP_ROOT.rglob("*.py"))) > 100, "backend/app 下连 100 个源文件都没有？八成指错了"
    assert len(list((REPO_ROOT / "frontend-electron" / "src").rglob("*.ts"))) > 30


def test_gitignore_template_carries_no_dead_rules(tmp_path):
    """.gitignore 模板里不许有排除不存在目录的规则，垃圾文件那几条必须留着。"""
    work = _new_work(tmp_path)
    content = (work / ".gitignore").read_text(encoding="utf-8")
    lines = [ln.strip() for ln in content.splitlines()]

    for dead in RETIRED_IGNORE_RULES:
        assert dead not in lines, f"{dead} 排除的是一个根本不会被生成的目录，属于死规则"
    for keep in ("*.tmp", "*.bak", ".DS_Store", "Thumbs.db"):
        assert keep in lines, f"垃圾文件规则被删过头了：{keep}"


def _one_chapter_book(tmp_path) -> Path:
    """一部真的写过一章、并且留下过一版历史快照的作品（作者要保的就是这些）"""
    from app.services.chapter.chapter_store import ChapterStore

    work = _new_work(tmp_path)
    store = ChapterStore(work)
    entry = store.create("开局", "他推开门，走进雨里。")
    store.save_content(entry.chapter_no, "他推开门，走进雨里。风很大。", force_version=True)
    return work


def _git_state(work: Path) -> tuple:
    """(被 .gitignore 挡在版本库外的文件, 会被带进版本库的文件)——同一次 git 调用算出来的两半

    `core.quotepath=false`：默认 git 会把非 ASCII 路径转义成 `"chapters/chapter_00001_\\345..."`，
    那样断言就在跟转义后的字符串较劲，失败信息也没人能读。
    """
    status = _git(
        work, "-c", "core.quotepath=false", "status",
        "--porcelain", "--ignored", "--untracked-files=all",
    )
    excluded, included = [], []
    for line in status.splitlines():
        if not line.strip():
            continue
        mark, body = line[:3], line[3:]  # porcelain v1：两列状态码 + 一个空格 + 路径
        if mark == "!! ":
            excluded.append(body)
        elif mark == "?? ":
            included.append(body)
    return excluded, included


def test_git_backup_carries_the_manuscript(tmp_path):
    """README 教作者"用 Git 提交一次也算备份"——这条就是拿真 git 验那句话管不管用。

    不自己实现一份 .gitignore 匹配器：那是第二套真相，它会与真 git 漂开（本仓清过无数次的
    "两处事实不对账"就是这个）。判据两条：**没有任何真实文件被排除**，且稿子与版本历史
    快照都在"会被带进版本库"的那一份里。将来谁把排除规则加回来，这里当场红。
    """
    work = _one_chapter_book(tmp_path)
    _git(work, "init", "-q")

    excluded, included = _git_state(work)
    assert not excluded, f"这些真东西被 .gitignore 挡在版本库外：{excluded}"

    listed = " ".join(included)
    assert "chapters/chapter_00001_" in listed, "稿子必须能被备份（README 明写了它）"
    assert ".novelai/chapter_versions/chapter_00001/" in listed, "版本历史快照必须能被备份"
    assert ".novelai/chapters.json" in listed, "顺序表没了，还原出来是一堆散文件"


def test_the_backup_probe_itself_notices_an_exclusion(tmp_path):
    """上一条断言的是"一个都没被排除"，所以它必须能抓到"有东西被排除"。

    阳性对照：往 .gitignore 里加一条真会挡住稿子的规则，同一段读法必须报出被挡的文件。
    没有这条，上一条的全绿可能只是因为读不懂 `git status` 的输出形状（`!! ` 前缀），
    而"永远读不出排除"的守卫比没有守卫更糟——它看起来像在把关。
    """
    work = _one_chapter_book(tmp_path)
    _git(work, "init", "-q")
    excluded, _ = _git_state(work)
    assert not excluded, "前提：这个目录默认不挡任何东西"

    with open(work / ".gitignore", "a", encoding="utf-8") as f:
        f.write("chapters/\n")

    excluded, included = _git_state(work)
    assert any(p.startswith("chapters/") for p in excluded), (
        "加了排除规则却抓不到——上一条的『没有文件被排除』全绿只是因为读不懂 git"
    )
    assert not any(p.startswith("chapters/") for p in included), "同一份文件不许既被排除又被带上"


def _markdown_section(text: str, needle: str) -> str:
    """取标题里含 needle 的那一节（正文，到下一个标题为止）。"""
    body: list = []
    inside = False
    for line in text.splitlines():
        if line.startswith("#"):
            if inside:
                break
            inside = needle in line
            continue
        if inside:
            body.append(line)
    return "\n".join(body)


def test_readme_backs_up_its_promise_with_paths(tmp_path):
    """README 里讲备份的那一节必须同时给出**保什么**与**怎么做**。

    钉形状而不是钉措辞：将来重写这段文案不该红，但"定期备份项目"这种
    既没说保的是什么、也没说怎么做的空话必须红——作者照着它做不出任何动作。
    """
    work = _new_work(tmp_path)
    readme = (work / "README.md").read_text(encoding="utf-8")

    section = _markdown_section(readme, "备份")
    assert section.strip(), (
        "README 不能再不提备份——本地作品形态下，这是作者唯一靠自己就能做的事"
    )
    assert "chapters/" in section and "chapter_versions" in section, (
        "备份那段必须点名保的是哪些路径（稿子 chapters/ 与版本历史 .novelai/chapter_versions/），"
        "只说'记得备份'等于没说什么"
    )
    assert ("拷" in section) or ("Git" in section), (
        "备份那段必须给出做得出的动作（整个文件夹拷走 / 一次 Git 提交）"
    )


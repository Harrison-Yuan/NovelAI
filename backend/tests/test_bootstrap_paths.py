"""启动通路与建表通路的对账（§二十二 / N43，绑址那一半见 §二十四 / N45）。

这一族管一件事：**「这张库的结构由谁决定」这句话，在代码里必须只有一个答案**。

为什么单开一族：`alembic` 那条链在这里不是"没用的东西"，而是**一个每次启动都会失败、还把失败说成正常
的假通路**（`start-dev.sh` 里那步 `uv run alembic upgrade head`，2026-11-02 撤）。假通路比缺通路更贵 ——
读码的人会以为迁移是事实源，改 `alembic/versions/` 而不是改 `app/models`，然后发现自己的改动没人执行。

现场凭据（2026-11-02 现跑，全部写在这里，不留"见文档"式悬空引用）：
- 撤之前，`start-dev.sh:113` 是**全仓唯一**调用 alembic 的地方：`backend/docker/` 里 `alembic` 零命中，
  `Dockerfile:52` 的 CMD 是 `uv run --no-sync uvicorn app.main:app …`，打包 spec 里只有
  `collect_data_files('alembic')`（那是"把包带上"，不是"跑它"）。
- 在**副本**上实测 `alembic upgrade head` → **rc=1**：`alembic_version` 空表 ⇒ 它认为一个迁移都没跑过、
  要从 `<base>` 全量重放，第一个迁移 `afae0169b433_initial_schema.py:26` 就抛
  `UnsupportedCompilationError`（`SQLiteDDLCompiler` 渲染不了 `ColumnComment`）；`alembic history`
  显示这条链有**三个 `<base>` 只有一个 `head`**。而当时那句 `if … else` 打印成「可能已是最新」。
- 真通路只有一个：`app.main.setup_db()` 里 `Base.metadata.create_all(bind=engine)`（`app/main.py:46`），
  新增列走它下面那段幂等补列（`inspect(engine)` + 缺列才 `ALTER`，`app/main.py:47` 起）。
"""
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND.parent

#: 会**执行**的东西才算启动通路；`.md` 里讲历史是合法的（有 docs/ 那一族专门管链接真假）
EXECUTABLE_STARTUPS = [
    BACKEND / "start-dev.sh",
    BACKEND / "docker" / "Dockerfile",
    BACKEND / "scripts" / "build_backend.sh",
]

#: shell 的 `#` 注释与 Dockerfile 的 `#` 注释要跳过 —— 判据钉的是"有没有在跑它"，
#: 不是"有没有提到它"（我刚在 start-dev.sh 里留了一段交代死因的注释，它必须不算违规）。
COMMENT_PREFIX = ("#",)


def _executable_lines(path: Path):
    out = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith(COMMENT_PREFIX):
            continue
        out.append((lineno, stripped))
    return out


def test_no_startup_path_runs_the_broken_migration_chain():
    """三条会执行的东西里，非注释行都不许再出现 alembic。

    正例（不然这条会被"把整个文件删了"骗绿）：这三只文件必须在、且各自的**真命令**在场。
    """
    offenders = []
    for p in EXECUTABLE_STARTUPS:
        assert p.exists(), f"启动通路的一部分不见了：{p.relative_to(REPO_ROOT)} —— 这条判据失去对象"
        for lineno, line in _executable_lines(p):
            if re.search(r"\balembic\b", line):
                offenders.append(f"{p.relative_to(REPO_ROOT)}:{lineno}  {line[:80]}")
    # 正例：start-dev.sh 里 uvicorn 那条仍在、Dockerfile 的 CMD 仍在
    dev = (BACKEND / "start-dev.sh").read_text(encoding="utf-8", errors="ignore")
    assert "uvicorn app.main:app" in dev, "start-dev.sh 里连启动命令都没了，上面那句『没有 alembic』不可信"
    dockerfile = (BACKEND / "docker" / "Dockerfile").read_text(encoding="utf-8", errors="ignore")
    assert re.search(r"^CMD ", dockerfile, re.M), "Dockerfile 的 CMD 不见了，同上"
    assert not offenders, "这条链跑不起来（首个迁移 rc=1），别再在启动通路里跑它：\n  " + "\n  ".join(offenders)


def test_the_table_shape_has_exactly_one_owner_and_it_really_builds():
    """撤掉假通路之后，真通路必须在场，而且要**真调一次 `setup_db()`** 看盘上长出什么。

    ⚠️ 这条为什么不能只读源码文本、也不能只"自己按 metadata 建一遍"：
    - 只读文本：把那句 `create_all` 包进 `if False:` 里，文本判据照样绿；
    - 自己在 tmp 库里 `Base.metadata.create_all(...)`：那验的是 **SQLAlchemy 能不能建表**，
      不是**本仓那条通路会不会建表** —— 而这一口撤掉的正是一条"看着在跑、其实每次都失败"的通路，
      拿一个不自证的替代品去替它作证，就是把这次的错重新犯一遍。
    所以这里调真的 `setup_db()`，然后看它 bind 的那个 engine 上究竟长出了哪些表。
    ⚠️ 另有一条现成的坑支持这个选择：`setup_db()` 整个函数包在 `try / except Exception` 里
    （`app/main.py` 那段），失败只 log 不抛 ⇒ **靠"没抛异常"判它成功是无效的**，必须看盘。
    """
    from app.db.session import engine
    from app.main import setup_db
    from app.models import Base
    from sqlalchemy import inspect as sa_inspect

    src = Path(setup_db.__code__.co_filename).read_text(encoding="utf-8", errors="ignore")
    body = src[src.index("def setup_db"):]
    assert "Base.metadata.create_all(bind=engine)" in body, (
        "setup_db() 里不再按 metadata 建表 —— 那这张库由谁建？"
    )

    declared = set(Base.metadata.tables)
    assert len(declared) == 20, f"metadata 现在是 {len(declared)} 张，与第 3 刀之后认定的 20 张不符"

    setup_db()                      # 真的跑一遍本仓的建表通路
    built = set(sa_inspect(engine).get_table_names())
    assert not declared - built, f"setup_db() 没建出这些表：{sorted(declared - built)}"
    assert not built - declared, (
        f"盘上多出 metadata 没声明的表：{sorted(built - declared)} —— "
        f"这正是第 3 刀判死那批的形状，不该在**新建**的库里回来"
    )
    # 这条判据会真的写库，所以必须确认它写的不是作者那份：隔离的产地是 tests/conftest.py:18-21，
    # 它把 USER_DATA_DIR **覆盖**成一个 novelai-tests-* 临时目录（不是 setdefault），
    # settings 的 DATABASE_PATH 从它派生。哪天那个隔离没了，下面这条先红，而不是动作者盘上那 36 张表。
    from app.core.settings import DATABASE_PATH

    live_db = Path.home() / ".novelai" / "novelai.db"
    assert Path(DATABASE_PATH).resolve() != live_db, (
        f"settings 把库指到了作者的真库 {live_db} —— conftest 的 USER_DATA_DIR 隔离失效了，"
        f"先修隔离再让这条判据建表"
    )


def test_the_dependency_and_its_migrations_leave_together():
    """`alembic` 依赖与 `backend/alembic/` 那批迁移必须**同进同退**。

    半撤的两种形状都真造过：撤依赖留目录 ⇒ import 炸；撤目录留依赖 ⇒ 多一条"声明了没人读"的依赖
    （本仓 v4.11 一口气撤过 19 条那种账，靠的就是这条对账）。这里不做"哪个都不许动"的姿势，
    只钉"要动就一起动"。
    """
    pyproject = (BACKEND / "pyproject.toml").read_text(encoding="utf-8", errors="ignore")
    declared = bool(re.search(r'^\s*"alembic[>=\[]', pyproject, re.M))
    env_py = BACKEND / "alembic" / "env.py"
    migrations = sorted((BACKEND / "alembic" / "versions").glob("*.py"))
    assert declared == env_py.exists(), (
        f"pyproject 里声明 alembic={declared}，但 backend/alembic/env.py 存在={env_py.exists()} —— "
        f"要撤就一起撤（依赖、env.py、versions/ 那 {len(migrations)} 个迁移）"
    )
    if declared:
        assert env_py.exists() and migrations, "声明了 alembic 却没有 env.py 或没有任何迁移文件"
        # 正例：这些迁移确实是 alembic 的直接读者（release gate 那条零读者判据把它们算在扫描面里）
        read = sum(1 for p in migrations if "from alembic import op" in p.read_text(encoding="utf-8"))
        assert read >= 1, "backend/alembic/ 里没有任何 `from alembic import op` —— 那 alembic 依赖就是零读者"


# ═════════════════════ 桌面侧绑址（§二十四 / N45 收口） ═════════════════════

"""桌面后端到底**听哪个地址**，在仓里曾有四个答案：`start-dev.sh` 两处 `0.0.0.0`、
`app/main.py::__main__` 缺省 `127.0.0.1`、`electron/backend-manager.js` 传的 `127.0.0.1`，
再加 `backend/README.md` 那条抄脚本的示例。前两份是**开发通路**，后两份是**桌面正式通路** ——
2026-11-02 实测的形状是"打包产物从来只绑本机，只有开发脚本对整个网段敞开"，
所以这次收口不是新增约束，是**把开发脚本拉回桌面通路已有的做法**（凭据：顶层 `README.md:59`、
`README_CN.md:58`、`frontend-electron/README.md:63`、`docs/launch-checklist.md:1595` 四处文档
写的都是 `--host 127.0.0.1`；全仓 `192.168.` / `10.0.` 零命中；前端只有
`src/api/client.ts:7` 那个缺省 `http://localhost:18888`，没有 `.env` 覆盖过它）。

为什么值得被钉：`0.0.0.0` 不是一个"风格差异"。这台后端上跑的
`--host 0.0.0.0 --port 18888` 把整个网段变成"可读写当前打开那部书"的客户端，
而它上面**没有任何一处判过资源归属**（2026-11-02 现跑：八只圣经/设定端点里
`UserLocalProject` / `user_id` / `binding` 零命中；本该做归属的
`app/middlewares/resource_ownership.py` 在第 3 刀删除前只被 `middlewares/__init__.py`
re-export 过一次，`main.py` 从没 `add_middleware` 它 —— 见 N45）。
归属那道闸今天仍然欠着（作者定：留在能单独决定的一格里）；这一族只把**暴露面**收口。
"""

#: 本机地址的三种写法。`::1` 算本机但**不许用**（下面那条"绑址唯一"会抓到拼法分裂）。
LOOPBACK = {"127.0.0.1", "localhost", "::1"}

#: 绑址的产地。跨仓那一处（`electron/backend-manager.js`）**必须在射程里** ——
#: 少扫一处就会出"脚本收到本机、打包产物还听 0.0.0.0"那种半收口，
#: 而那正是"看着改了、其实没改完"的形状（与 §二十二 那条假通路同族）。
DESKTOP_BINDING_POINTS = [
    (BACKEND / "start-dev.sh", re.compile(r"--host\s+([^\s'\"]+)"), ("#",)),
    (BACKEND / "app" / "main.py", re.compile(r'^\s*host\s*=\s*"([^"]+)"'), ("#",)),
    (REPO_ROOT / "frontend-electron" / "electron" / "backend-manager.js",
     re.compile(r"'--host',\s*'([^']+)'"), ("//",)),
]


def _non_comment_lines(path: Path, prefixes: tuple[str, ...]):
    out = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith(prefixes):
            continue
        out.append((lineno, stripped))
    return out


def _desktop_bindings() -> list[tuple[Path, int, str]]:
    found = []
    for path, pattern, prefixes in DESKTOP_BINDING_POINTS:
        assert path.exists(), f"绑址产地不见了：{path.relative_to(REPO_ROOT)} —— 这条判据失去对象"
        for lineno, line in _non_comment_lines(path, prefixes):
            for host in pattern.findall(line):
                found.append((path, lineno, host))
    return found


def test_the_desktop_side_binds_only_loopback():
    """桌面侧四处绑址必须全是本机地址，且**必须真扫到 4 处以上**（防空转）。"""
    found = _desktop_bindings()
    assert len(found) >= 4, (
        f"只扫到 {len(found)} 处绑址读数（预期 ≥4）—— 产地少了一处，这条判据就是摆设"
    )
    offenders = [
        f"{p.relative_to(REPO_ROOT)}:{lineno} → --host {host}" for p, lineno, host in found
        if host not in LOOPBACK
    ]
    assert not offenders, (
        "这台后端的消费者只有本机（同机的 electron 与浏览器），绑非本机地址等于把整个网段"
        "变成可读写当前作品的客户端 —— 而归属那道闸今天不存在（见本文件顶部那段与 N45）：\n  "
        + "\n  ".join(offenders)
    )


def test_the_container_is_the_one_place_lan_binding_is_required():
    """⚠️ 反向钉：`docker/Dockerfile` 的 CMD **必须仍是 `--host 0.0.0.0`**。

    容器有独立网络命名空间，进程绑 `127.0.0.1` 时宿主的端口映射答不上来 ——
    那一处不是漏改，是**必须不同**。上一族判据里"不许出现 alembic"的豁免靠注释行区分，
    这一族的豁免靠**文件**区分，所以它必须有一条自己的判据：
    有人"顺手统一口径"把容器也改掉，这里当场红（契约 37：不判的那一侧也要验真）。
    """
    dockerfile = BACKEND / "docker" / "Dockerfile"
    assert dockerfile.exists(), f"Dockerfile 不见了：{dockerfile}"
    cmd_hosts = [
        host
        for _, line in _executable_lines(dockerfile)
        if line.startswith("CMD")
        for host in re.findall(r"--host[\"',\s]+([^\s'\",\]]+)", line)
    ]
    assert cmd_hosts == ["0.0.0.0"], (
        f"Dockerfile 的 CMD 绑址现在是 {cmd_hosts} —— 容器里必须听 0.0.0.0，"
        "否则宿主映射不到容器内的服务；要改先想清楚改的是哪一侧"
    )


def test_the_documented_manual_start_matches_the_script():
    """README 那条手动启动示例的 `--host` 必须**等于**脚本实际用的那个值。

    死链判据管的是"点过去有没有东西"，管不了"值对不对"：上一口的 README 就是照脚本抄的，
    脚本当时写 `0.0.0.0`，于是那句谎穿得比原来更整齐。这条把"抄"变成"对账"。
    顺带钉一条更硬的：桌面侧不许有两种本机拼法（`127.0.0.1` 与 `localhost` 的 IPv6 回退行为
    不一样，两个名字就是"一句话几个家"的又一入口）。
    """
    readme = (BACKEND / "README.md").read_text(encoding="utf-8", errors="ignore")
    # 逐行扫、跳过 `#` 注释行：判据认的是**读者会照着敲的那一行**，
    # 不是文件里第一次出现这串字符的地方（我刚在 README 里加了一句"容器那条必须 0.0.0.0"的
    # 交代，它必须不算示例 —— 与上一口那条"跳过注释"同一条立场，变异 m-q7 验这一档）。
    shown = next(
        (m for m in (
            re.search(r"uvicorn app\.main:app --host (\S+)", line.strip())
            for line in readme.splitlines() if not line.strip().startswith("#")
        ) if m),
        None,
    )
    assert shown, "README 里那条手动启动示例读不到 —— 这条一致性判据失去对象"

    hosts = {host for _, _, host in _desktop_bindings()}
    assert len(hosts) == 1, f"桌面侧的绑址不唯一：{sorted(hosts)} —— 四处产地该是同一个答案"
    assert shown.group(1) == hosts.pop(), (
        f"README 教的是 `--host {shown.group(1)}`，而脚本与打包产物实际用的是另一份 —— "
        "读者照着敲出来的服务与作者屏幕上那个不是同一个东西"
    )

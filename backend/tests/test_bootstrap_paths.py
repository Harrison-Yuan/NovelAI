"""启动通路与建表通路的对账（§二十二 / N43）。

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

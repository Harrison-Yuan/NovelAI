"""运行角色（desktop / gateway）的路由面与能力面封条 —— L0-2 第 1 格。

决策④钉的是"网关与桌面端共用一个代码库、共用事实源"。共用代码库换来的**唯一新风险**
不是网关没做好，而是**网关角色不小心挂上了碰作品目录的那批路由**——
L0-1 实测到发布进程挂着 116 条路径，而加路由在本库是"默认全挂"的形状。

所以这里的判据全部是**白名单方向**的：
· 网关的路由集合必须等于认领表展开出来的集合，多一条算红、少一条也算红；
· 网关不装本地工具（互斥不能只裁路由，能力也得断）；
· 角色拼错（`gatewau`）必须在 import 期抛，不许静默退回 desktop；
· 断根之后（第 4 格）：厂商凭据只被两个模块看见，原始 `.env` 只有一个读者。
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI

from app.api import router as router_module
from app.api.router import api_router
from app.core.settings import API_V1_STR
from app.main import create_app, routers_for_role, should_load_local_tools

BACKEND_DIR = Path(__file__).resolve().parents[1]
MAIN_SOURCE = (BACKEND_DIR / "app" / "main.py").read_text(encoding="utf-8")

#: create_app 自己挂的两条 + FastAPI 的文档件——它们与角色无关（文档开关归 ENV，见 L0-3）
BASE_APP_PATHS = {"/", "/health", "/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"}


def _business_paths(app: FastAPI) -> set[str]:
    """这个 app 对外可达的**业务**路径（去掉与角色无关的骨架路径）。"""
    return {route.path for route in app.routes} - BASE_APP_PATHS


def _claimed_paths() -> set[str]:
    """把认领表独立展开一遍——这是"网关应该挂什么**算**"的另一侧。

    刻意不复用 `build_gateway_router` / `create_app` 的结果，否则封条就在跟自己比：
    展开时漏了前缀这种错，两边会一起错、一起绿。
    `API_V1_STR` 这层前缀是 `create_app` 挂路由时加的（认领表里的前缀是 `/api` 之下的那一段），
    所以另一侧也必须按同一规则加上。
    """
    probe = FastAPI()
    for claimed_router, prefix, tag in router_module.GATEWAY_ROUTERS:
        probe.include_router(
            claimed_router, prefix=f"{API_V1_STR}{prefix}", tags=[tag]
        )
    return {route.path for route in probe.routes} - BASE_APP_PATHS


def _as_gateway(monkeypatch: pytest.MonkeyPatch) -> None:
    """把进程切到网关角色。

    `ENV` 必须一起切成 production：网关 + 开发态是 `create_app` 直接拒绝启动的组合
    （开发态的"Bearer 存在即信任"会把这个持有平台 key 的进程变成任何人可白拿额度的端口）。
    """
    monkeypatch.setattr("app.main.ROLE", "gateway")
    monkeypatch.setattr("app.main.ENV", "production")


# ═══════════════════════════════════════════════════════════
# A · 路由面
# ═══════════════════════════════════════════════════════════


def test_gateway_route_surface_equals_the_claimed_whitelist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """网关实际挂出的业务路径集合 == 认领表展开的集合（两边都算红）。

    多一条：绕过白名单进来了（L0-1 那个 116 条路径的形状重演）；
    少一条：认领了却没接线（前端调过去就是 404，而没人会去翻路由表）。
    """
    _as_gateway(monkeypatch)

    assert _business_paths(create_app()) == _claimed_paths()


def test_claimed_entries_reach_the_gateway_with_their_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """认领表**非空时**也走一遍——今天的表是空的，空表只能证明"没多挂"。

    用一张合成认领表打同一条展开路径：条目被漏掉、前缀写歪，都会在这里当场对不上。
    两条断言各守一边：对拍防"两边一起错"，成员断言防"两边一起漏得干干净净"。
    """
    probe = APIRouter()
    probe.add_api_route("/chat", lambda: {}, methods=["POST"])
    monkeypatch.setattr(router_module, "GATEWAY_ROUTERS", [(probe, "/inference", "inference")])
    _as_gateway(monkeypatch)

    assert f"{API_V1_STR}/inference/chat" in _claimed_paths()
    assert _business_paths(create_app()) == _claimed_paths()


def test_gateway_mounts_no_project_route_and_no_websocket_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """点名两条最不该出现在网关上的面：作品目录路由、Agent 的 WS 通道。"""
    _as_gateway(monkeypatch)
    paths = _business_paths(create_app())

    assert not [p for p in paths if p.startswith(f"{API_V1_STR}/project")], paths
    assert not [p for p in paths if "/ws-agent" in p], paths
    # 设备授权网页是给本机后端拉起浏览器用的，不属于网关
    assert "/device" not in paths


def test_desktop_still_mounts_the_full_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """反方向也要封：默认角色不能因为加了开关而少挂东西。"""
    monkeypatch.setattr("app.main.ROLE", "desktop")
    paths = _business_paths(create_app())

    assert f"{API_V1_STR}/project/open" in paths
    assert "/device" in paths
    assert len(paths) > 50  # 桌面端是"默认全挂"的那一侧


@pytest.mark.parametrize(
    "role, env, refused",
    [
        ("gateway", "development", True),   # 任何 Bearer 都能刷平台账户
        ("gateway", "production", False),
        ("desktop", "development", False),  # 本机单用户的既定形态
        ("desktop", "production", False),
    ],
)
def test_gateway_refuses_to_boot_with_the_development_auth_shortcut(
    role: str, env: str, refused: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """网关 + `ENV=development` 必须**起不来**，而不是打一行 warning。

    `deps.py:112-113` 在开发态是"Bearer 后面有东西就算登录"。桌面端这样跑是本机单用户
    的既定形态；同一个进程持有平台厂商 key 时，它就变成"任何连得上这个端口的人都能白拿额度，
    账单落在运营方头上"。L0-3 给出真验签之前，这个组合不许存在。
    """
    monkeypatch.setattr("app.main.ROLE", role)
    monkeypatch.setattr("app.main.ENV", env)

    if refused:
        with pytest.raises(RuntimeError, match="gateway 角色不许在 ENV=development"):
            create_app()
    else:
        create_app()


def test_routers_for_role_picks_the_whitelist_for_gateway() -> None:
    """分派表本体：网关只有白名单一条且带 `/api` 前缀，桌面是全集 + 设备页。"""
    gateway_plan = routers_for_role("gateway")

    assert len(gateway_plan) == 1
    gateway_router, prefix = gateway_plan[0]
    assert prefix == API_V1_STR
    assert gateway_router is not api_router, "网关拿到了全集"
    assert not any(route.path.startswith(f"{API_V1_STR}/project") for route in gateway_router.routes)

    desktop_plan = routers_for_role("desktop")
    assert len(desktop_plan) == 2
    assert desktop_plan[0] == (api_router, API_V1_STR)
    assert desktop_plan[1][1] is None, "设备授权网页不带 /api 前缀"


# ═══════════════════════════════════════════════════════════
# B · 能力面：网关不装本地工具
# ═══════════════════════════════════════════════════════════


@pytest.mark.parametrize("role, expected", [("desktop", True), ("gateway", False)])
def test_only_the_desktop_role_loads_local_tools(role: str, expected: bool) -> None:
    assert should_load_local_tools(role) is expected


def test_startup_asks_the_role_before_loading_tools() -> None:
    """封条：`startup_event` 里加载工具那一步必须走在 `should_load_local_tools` 的分支里。

    封形状而不是封行为，是因为"网关顺手把 27 个本地工具装上"这件事在运行时看不出来——
    它不会报错，只会让下一个加路由的人以为网关可以读写作品目录。
    """
    tree = ast.parse(MAIN_SOURCE)
    startup = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "startup_event"
    )

    guards = [
        node
        for node in ast.walk(startup)
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Call)
        and getattr(node.test.func, "id", "") == "should_load_local_tools"
    ]
    loading = [
        node
        for node in ast.walk(startup)
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "auto_load_tools"
    ]

    assert loading, "startup_event 里已经不加载工具了？那这条封条要改成断言'永不加载'"
    assert guards, "工具加载没有按角色分支：网关会装上整套本地工具"
    assert any(
        any(
            isinstance(inner, ast.Call) and getattr(inner.func, "id", "") == "auto_load_tools"
            for inner in ast.walk(guard)
        )
        for guard in guards
    ), "auto_load_tools 不在角色分支里"


# ═══════════════════════════════════════════════════════════
# C · 角色值本身：拼错必须响亮
# ═══════════════════════════════════════════════════════════


def _boot_settings(role_value: str, *, stdio: str = "utf-8") -> subprocess.CompletedProcess:
    """在**独立子进程**里 import 一次 settings（角色是 import 期定的，只能这么判）。

    `stdio` 这一格是第七次真跑之后加的：那个子进程的 stdio 用什么编码，是**那台机器**的事
    （英文 Windows 的默认是 cp1252，本机的是 UTF-8）。把它做成参数，本机才复现得出来；
    与 `release_gate.tool_command(system=)` / `repo_relative(path_cls=)` 同一个理由。
    ⚠️ `PYTHONUTF8` 显式钉成 "0"：PEP 540 的 UTF-8 模式**优先级高于** `PYTHONIOENCODING`，
    留着它，这把假控制台就又被本机糊过去了（第七次真跑那四条红的形状会整个消失）。
    """
    env = {
        **os.environ,
        "AINOVEL_ROLE": role_value,
        "ENV": "dev",
        "AINOVEL_DATABASE_TYPE": "sqlite",
        "PYTHONIOENCODING": stdio,
        "PYTHONUTF8": "0",
    }
    return subprocess.run(
        [sys.executable, "-c", "import app.core.settings as s; print(s.ROLE)"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        # 显式编码（Windows runner 的默认是 cp1252，本机照不出这个形状）：判据
        # `subprocess_locale_decoding_gaps`，理由见 scripts/release_gate.py 的 `_capture`。
        encoding="utf-8", errors="replace",
    )


def test_a_typoed_role_is_refused_at_import_not_silently_desktop() -> None:
    """`AINOVEL_ROLE=gatewau` 静默退回 desktop 的后果：部署出来的"网关"
    是一个能读写作品目录的单机后端，而且没人会注意到。"""
    result = _boot_settings("gatewau")

    assert result.returncode != 0, result.stdout
    assert "AINOVEL_ROLE" in result.stderr
    assert "desktop" in result.stderr and "gateway" in result.stderr


def test_blank_role_is_treated_as_desktop() -> None:
    """留空 = 不设 = 桌面端（唯一的静默方向，因为它是**默认形态**而不是拼错的形态）。"""
    result = _boot_settings("")

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("desktop")


def test_the_role_still_answers_on_a_console_that_cannot_encode_chinese() -> None:
    """控制台写不出中文时，角色那一格仍然要说**角色的**话 —— 而不是把进程打死。

    这是第七次真跑（Windows runner，英文区域 = cp1252）在这里念回的四条同根红：

        assert 'AINOVEL_ROLE' in 'Traceback (most recent call last): ...
        UnicodeEncodeError: \\'charmap\\' codec can\\'t encode characters in position 6-13

    根因不在角色校验，在它**前面**：settings 的 import 期那句 `INFO: 创建应用配置单例`
    走的是裸 `print`（`_get_settings_logger()` 因循环导入必然退到 SimpleLogger 那一条），
    写进 cp1252 的管道当场炸 ⇒ 整个 import 死在校验之前 ⇒ 念回来的那句栈与角色一个字都不相干，
    而那台机器上的真实症状是"后端起不来"。修法见 `app/core/settings.py` 的 `_utf8_stdio()`。

    ⚠️ 本机复现到的是三条（同一个产地，第四条在同一文件里，留给下一次真跑对账）：
    把 `_utf8_stdio()` 那一行摘掉，这三条立刻红回原文那个形状。
    """
    refused = _boot_settings("gatewau", stdio="cp1252")
    assert "UnicodeEncodeError" not in refused.stderr, (
        f"日志把进程打死了，念出来的却不是角色的错：{refused.stderr}")
    assert refused.returncode != 0, refused.stdout
    assert "AINOVEL_ROLE" in refused.stderr, refused.stderr

    started = _boot_settings("", stdio="cp1252")
    assert started.returncode == 0, started.stderr
    assert started.stdout.strip().endswith("desktop"), started.stdout
    # 那句中文也得**真的到了**：悄悄不写了同样叫"没炸"，而作者是靠这行看后端在干什么的
    assert "创建应用配置单例" in started.stdout, (
        f"进程活着但日志不见了（编码修成哑巴不是修法）：{started.stdout!r}")


# ═══════════════════════════════════════════════════════════
# D · 断根：厂商凭据与 .env 都只有一个产地（L0-2 第 4 格）
# ═══════════════════════════════════════════════════════════

APP_DIR = BACKEND_DIR / "app"

#: 厂商凭据常量允许被读取的模块（相对 `app/`）。
#: `settings.py` 是**定义处**（它按名字取环境变量，不 import 自己），
#: `llm_config.py` 是把它们装进模型表的唯一一处——按角色解析就在那里的 `resolve_wire_config`。
_CREDENTIAL_READERS = {"core/settings.py", "core/llm_config.py"}

#: 平台侧凭据的名字：出现在这两个文件之外，就意味着多了一条能绕过网关打厂商的路
_CREDENTIAL_NAMES = (
    "DEEPSEEK_API_KEY",
    "DEEPSEEK_API_BASE",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
)

#: 原始配置文件只许在 `settings` 的 import 期被读一次
_DOTENV_OWNERS = {"core/settings.py"}

#: dotenv 的 API（读文件的动作本身）
_DOTENV_MARKERS = ("dotenv_values", "load_dotenv", "find_dotenv")


def _source_files() -> list[Path]:
    return sorted(APP_DIR.rglob("*.py"))


def _code_only(text: str) -> str:
    """去掉整行注释——`#:` 里提到某个配置名是文档，不是读取它。"""
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )


def _dotenv_uses(path: Path) -> list[str]:
    """这个文件里**真的在动手读 `.env`** 的地方。

    按 AST 认（调用名 + 恰好等于 `.env` 的字符串字面量），不按文本认：
    解释"为什么这条回退被删掉"的 docstring 里必然要点名 `dotenv_values`，
    文本扫描会把讲道理的那一句当成作案现场——而一处误报会让整条封条被无视。
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else getattr(node.func, "attr", "")
            )
            if called in _DOTENV_MARKERS:
                hits.append(called)
        elif isinstance(node, ast.Constant) and node.value == ".env":
            hits.append('".env" 字面量')
    return hits


def test_only_the_role_resolver_ever_touches_vendor_credentials() -> None:
    """断根之后，**能看见厂商 key 的一方模块只剩两个**。

    多一个读者就多一个"绕过网关直接打厂商"的入口。它不会以功能的形式出现，
    只会以"我加了个 helper，顺手读了一下配置"的形式出现——而双线开发就是这么开始的。
    """
    readers = set()
    for path in _source_files():
        rel = path.relative_to(APP_DIR).as_posix()
        if any(name in _code_only(path.read_text(encoding="utf-8")) for name in _CREDENTIAL_NAMES):
            readers.add(rel)

    assert readers == _CREDENTIAL_READERS, f"厂商凭据多出读者：{sorted(readers - _CREDENTIAL_READERS)}"


def test_the_raw_env_file_has_exactly_one_reader() -> None:
    """.env 只在 `settings` import 时读一次；别处不许再自己去开这个文件。

    `app/tools/web/providers.py` 原来有一条"环境变量没有就现场 `dotenv_values` 读文件"的回退
    （名义是免重启热加载）。危险不在它读到了什么，在于**配置从此有两个产地**：
    改完 .env 有的地方生效、有的地方不生效，"我改了配置为什么没生效"就没有唯一答案。
    而发布包里根本没有 `backend/.env`——那条 `parents[3]` 在冻结态指向包内目录，
    等于给"分发包不许碰原始配置文件"留了一个随时能走通的例外。
    """
    offenders = []
    for path in _source_files():
        rel = path.relative_to(APP_DIR).as_posix()
        if rel in _DOTENV_OWNERS:
            continue
        hit = _dotenv_uses(path)
        if hit:
            offenders.append((rel, hit))

    assert offenders == []

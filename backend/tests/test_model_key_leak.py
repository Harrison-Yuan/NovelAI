"""外泄面封条（L0-2 b1 ④）：key 能被存下来的那一刻起，"不外泄"就得已经封住。

BYOK 把 key 从运营方手上搬到作者手上，**判据一字未改，只是主体换了**
（原来那条是"平台 key 绝不进分发包"）。四个面：

· **接口出参**：`GET /api/models` 与任何 provider 相关端点都不许带出 key（清单不是凭据）。
· **日志**：生产代码里 `logger.*(…)` 的实参表达式里不许出现 key。
· **版本库**：配置文件的家在仓库之外，而 `.env` 这类真实凭据文件被 gitignore 挡住。
· **异常与错误信息**：缺 key 那句话点名 provider 与位置，但不点名 key 本身。

后两条是形状封条：一次行为测试看不见"下个 commit 顺手加的一行日志"，
而这一族的泄露**不会以功能的形式出现**，只会以"我加了个 debug"的形式出现。
按 AST 认动作、不按文本认提及——本仓已经两次把"讲道理的那句 docstring"当成作案现场。
"""

import ast
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core import model_config
from app.main import create_app

USER_KEY = "sk-leak-scan-99887766"
BACKEND_DIR = Path(__file__).resolve().parents[1]
APP_DIR = BACKEND_DIR / "app"

#: 手里会碰到 key 的生产模块——日志封条只扫这几个，扫全仓会把"讲道理的那句"扫进来
_KEY_HANDLING_MODULES = (
    "core/model_config.py",
    "core/llm_config.py",
    "llm/factory.py",
    "api/endpoints/model_catalog.py",
    # b2 起多出的两个：前者是**全仓唯一收到 key 的请求体**，后者把厂商原文往 detail 里放
    "api/endpoints/model_config.py",
    "services/model_verification.py",
)

#: 会被这些名字"点名"的写法：局部变量名、字段名、字典键
_KEY_NAMES = {"api_key", "apikey", "key", "keys", "secret", "token", "password"}


def _keyish(node: ast.AST) -> set[str]:
    """这截语法树里有没有**指着一把 key 的表达式**（裸名 / 属性 / 下标）。"""
    found: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and child.id.lower() in _KEY_NAMES:
            found.add(child.id)
        elif isinstance(child, ast.Attribute) and child.attr.lower() in _KEY_NAMES:
            found.add(child.attr)
        elif isinstance(child, ast.Subscript) and isinstance(child.slice, ast.Constant):
            if isinstance(child.slice.value, str) and child.slice.value.lower() in _KEY_NAMES:
                found.add(child.slice.value)
    return found


def _log_calls_with_key_arguments(relative: str) -> list[str]:
    """这个模块里"把 key 递进日志"的调用，按 AST 认（函数名 + 实参表达式）。"""
    path = APP_DIR / relative
    tree = ast.parse(path.read_text(encoding="utf-8"))
    hits: list[str] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        if not (isinstance(function, ast.Attribute) and function.attr in {
            "debug", "info", "warning", "error", "exception", "critical", "log"
        }):
            continue
        if not (isinstance(function.value, ast.Name) and "logger" in function.value.id.lower()):
            continue
        # `logger.exception()` 里那句 f-string 的插值也在 args 的语法树里，walk 覆盖得到
        for argument in [*node.args, *(keyword.value for keyword in node.keywords)]:
            found = _keyish(argument)
            if found:
                hits.append(f"{relative}:{node.lineno} -> {sorted(found)}")
    return hits


# ═══════════════════════════════════════════════════════════
# A · 接口出参
# ═══════════════════════════════════════════════════════════


@pytest.fixture()
def desktop_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr("app.main.ROLE", "desktop")
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    return TestClient(app)


def test_the_model_list_never_carries_a_key(desktop_client: TestClient) -> None:
    """真走一次 HTTP：配置里躺着 key，出参里一个字都不许有。

    这条是"key 能被存下来的那一刻起就不外泄"的正面判据——清单只回答"能选哪个"。
    """
    model_config.set_api_key("deepseek", USER_KEY)

    response = desktop_client.get("/api/models")

    assert response.status_code == 200
    assert USER_KEY in str(model_config.api_keys().values()), "前提：这把 key 真的配上了"
    body = response.json()
    assert body["models"], "前提：清单不是空的（空清单当然不含 key，那条证不了什么）"
    assert USER_KEY not in response.text
    for entry in body["models"]:
        assert set(entry) == {"alias", "provider", "context_length", "max_output_tokens"}


def test_the_settings_endpoints_carry_no_key(desktop_client: TestClient) -> None:
    """作品设定端点与模型配置**不是一个东西**（`Setting` 是小说设定，不是应用配置）。

    这一条防的是"以后有人把 key 塞进那张按 work_id 存的表里"：那等于把凭据印进作品目录，
    备份、导出、同步都会带上它（清单 v3.0 特意记了一句"别拿它当 key 的家"）。
    """
    model_config.set_api_key("deepseek", USER_KEY)

    for path in ("/api/settings/list", "/api/setting-categories"):
        assert USER_KEY not in desktop_client.get(path).text, f"{path} 把 key 带出去了"


def test_the_mask_is_the_only_shape_a_key_may_take_when_it_is_shown() -> None:
    """展示只许走 `mask`：掩码里既不含完整 key，也不含中间那串原文。"""
    shown = model_config.mask(USER_KEY)

    assert USER_KEY not in shown
    assert shown.endswith(USER_KEY[-4:])
    assert USER_KEY[:6] not in shown


# ═══════════════════════════════════════════════════════════
# B · 形状封条：日志与出参都不许碰 key
# ═══════════════════════════════════════════════════════════


@pytest.mark.parametrize("relative", _KEY_HANDLING_MODULES)
def test_no_log_call_ever_passes_a_key(relative: str) -> None:
    """这四个模块里没有任何 `logger.*` 把 key 递进实参。

    行为测试照不到这一类：日志里的 key 不影响任何返回值，测试全绿而 key 已经落进
    `logs/app_*.log`（会随反馈包发出去的那份）。所以只能按形状钉。
    """
    offenders = _log_calls_with_key_arguments(relative)

    assert offenders == [], f"{relative} 里有把 key 写进日志的调用：{offenders}"


def test_the_shape_seal_itself_is_not_blinded_by_prose() -> None:
    """反向自检：这条封条**真的看得见**作案动作——拿一段合成代码喂给它。

    封条自己也是被测对象。上一轮的教训是"扫全仓第一条命中的是讲道理的那句 docstring"，
    这一轮的教训是别把封条写成"永远返回空"的那种假绿：它杀不掉变异就等于没有。
    """
    sample = ast.parse(
        'import logging\n'
        'logger = logging.getLogger(__name__)\n'
        'api_key = load_key()\n'
        'logger.info(f"key={api_key}")\n'
        'logger.error("bad", extra={"api_key": api_key})\n'
        'logger.warning("这行没提 key")\n'
    )
    hits = 0
    for node in ast.walk(sample):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in {"info", "warning", "error"}:
                for argument in [*node.args, *(k.value for k in node.keywords)]:
                    if _keyish(argument):
                        hits += 1

    assert hits == 2, f"封条自己失灵了：合成代码里的两案发只认出 {hits} 案"


def test_the_catalog_module_never_touches_the_credential_field() -> None:
    """清单端点这一格**不看 key 的值**，只看"这个 provider 有没有 key"（那是 `desktop_aliases` 的事）。

    于是它可以整块封死：`model_catalog.py` 里不许出现 `api_key` 这个字段的任何读取。
    """
    path = APP_DIR / "api/endpoints/model_catalog.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))

    reads = {
        node.slice.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Subscript)
        and isinstance(node.slice, ast.Constant)
        and node.slice.value == "api_key"
    } | {
        node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and node.attr == "api_key"
    }

    assert reads == set(), f"清单这一格开始读 key 了：{sorted(reads)}"


# ═══════════════════════════════════════════════════════════
# C · 版本库
# ═══════════════════════════════════════════════════════════


def test_no_credential_file_is_tracked_by_git() -> None:
    """`.env` 必须仍被 gitignore 挡住，而 `model_config.json` 绝不该出现在跟踪清单里。

    用 `git check-ignore` 问 git 自己，而不是去解析 `.gitignore`——后者会给出一个
    "看着对、其实那条规则被后面的反选吃掉"的答案（本仓 L0-4 那条 `build/` 吃掉图标就是同族）。
    ⚠️ v6.2 校正一句假话：这里原来写着"历史遗留在库里的两份凭据（`app/.env.py` /
    `app/.secrets.toml`）归 L0-6 处置，这一条只保证新落点没有把暴露面扩大"——**两头都没处置**：
    这一条看不见 `.secrets.toml`（它只查 `.env` 与 `model_config.json`），而 V 组那条判据当时不存在。
    今天 `.secrets.toml` 已摘出跟踪，"规则说该挡、库里却躺着"这一整族由
    `test_release_gate.py` V 组对**整份 index** 核住，不再靠点名。
    """
    env_file = BACKEND_DIR / ".env"
    if env_file.exists():
        check = subprocess.run(
            ["git", "check-ignore", "-q", str(env_file)],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
            # 显式编码：`text=True` 不写 encoding 时用的是这台机器的默认编码，
            # mac 上恒是 UTF-8（本机照不出）、Windows runner 上是 cp1252。
            # 判据 `subprocess_locale_decoding_gaps`，理由见 scripts/release_gate.py 的 `_capture`。
            encoding="utf-8", errors="replace",
        )
        if check.returncode not in (0, 1):
            pytest.skip(f"这台机器上问不了 git：{check.stderr.strip()}")
        assert check.returncode == 0, "backend/.env 没有被忽略：真实凭据随时会被 commit 带走"

    listing = subprocess.run(
        ["git", "ls-files", "--", "*model_config.json"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8", errors="replace",
    )
    assert listing.stdout.strip() == "", "模型配置不知何时被跟踪进了版本库"


def test_the_runtime_config_never_lands_inside_the_source_tree() -> None:
    """`config_path()` 是绝对路径且不在仓库里。

    防的是最阴的一种改法：把拼接改成相对 —— 桌面端 CWD 由 Electron 决定，
    一旦相对，key 就可能落进 `backend/` 里，然后被下一次 `git add -A` 顺手带走。
    """
    path = model_config.config_path()

    assert path.is_absolute()
    assert not path.resolve().is_relative_to(BACKEND_DIR.parent.resolve()), (
        f"模型配置落在仓库里：{path}"
    )


def test_an_error_about_a_missing_key_names_the_provider_not_the_key() -> None:
    """错误信息是**会进日志**的那类出参：它点名"缺哪一把"，一个字都不带 key 的值。

    配过的那把（openai）与缺的那把（deepseek）同时在场景里：报 deepseek 时
    不许顺嘴把 openai 的原文带出去——那正是"顺手把 keys 打出来好排查"那一行的形状。
    """
    model_config.set_api_key("openai", USER_KEY)

    with pytest.raises(model_config.MissingModelKey) as exc:
        model_config.resolve_key("deepseek", model_config.api_keys())

    message = str(exc.value)
    assert "deepseek" in message
    assert USER_KEY not in message

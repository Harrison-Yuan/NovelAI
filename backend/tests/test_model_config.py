"""模型配置的产地（L0-2 b1 ①）：`USER_DATA_DIR/model_config.json` 的读、写、权限、坏损，
以及 `resolve_key` 这个纯函数判据。

这里钉的是四件事，每件都对应一个"看起来更省事"的错法：

① **按 provider 存 key，不按别名存**：deepseek 的两个别名共用一把 key，让用户粘两次就有两个
   产地，而第二次失败会被读成"我刚才那一下没生效"。
② **内置 provider 的文件里只有 key**：`base_url` / 厂商模型 id / 静态事实一律内置在
   `MODEL_MAPPING`，写进这份配置就是给作者一份他看不懂的表让他改（清单 v3.0 换尺子的第 1 条）。
   v2 起**用户自建端点**是唯一的例外：那一家没有内置表可依，定义只能住在这一份文件里
   （`base_url` + 模型列表 + 能力声明），而内置 provider 的条目形状一个字没变。
③ **调用时读，不在 import 期固化**：作者粘完 key 不该需要重启进程。代价是一次 `stat`，
   用 (路径, mtime, 大小) 做缓存——**mtime 变了还用旧值**就是要在这里杀掉的形状。
④ **坏损不当成功**：读不出来就按"没配"处理，但原因必须留给调用方（界面要说的是
   "配过但读不出来"，不是"还没配"——两句会让人去做两件不同的事）。

`conftest.py` 的 autouse 夹具已经把 `USER_DATA_DIR` 指到每条测试自己的 tmp 目录，
所以这里既不会读到开发机上真实的那一把 key，也不会把测试写的 key 漏给别的测试。
"""

import ast
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from app.core import model_config
from app.core.model_config import (
    CONFIG_FILE_NAME,
    MissingModelKey,
    StoredConfig,
    mask,
    resolve_key,
)

DEEPSEEK_KEY = "sk-aaaaaaaaaa12345678"
OTHER_KEY = "sk-bbbbbbbbbb87654321"

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent


def _write_raw(text: str) -> Path:
    """直接写盘（绕开 `set_api_key`）：坏损与畸形形状只能用这种方式造出来。"""
    path = model_config.config_path()
    path.write_text(text, encoding="utf-8")
    _bump_mtime(path)
    return path


def _bump_mtime(path: Path) -> None:
    """把 mtime 推到一个必然与缓存里那份不同的值。

    刻意不靠 `sleep`：文件系统时间戳有分辨率，"写完之后睡一下再看"在 CI 上就是随机失败。
    """
    stamp = path.stat().st_mtime_ns + 1_000_000_000
    os.utime(path, ns=(stamp, stamp))


# ═══════════════════════════════════════════════════════════
# A · 形状与读写
# ═══════════════════════════════════════════════════════════


def test_a_missing_file_means_not_configured_rather_than_broken() -> None:
    """没有这个文件 = 作者还没配过，不是坏损：第一屏不该看到"配置文件读不出来"。"""
    stored = model_config.load()

    assert stored.keys == {}
    assert stored.problem == "", "文件不存在不该被说成读不出来"
    assert not model_config.config_path().exists()


def test_set_then_read_returns_the_same_key() -> None:
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)

    assert model_config.api_keys() == {"deepseek": DEEPSEEK_KEY}


def test_the_file_is_owner_only() -> None:
    """`0600`：这把 key 是作者个人的东西，同机其它账户/进程不该读得到。

    只验 `os.open` 的 mode 不够——umask 会削掉它，所以实现里补了一次 `chmod`，
    这条就是在验那一次补刀真的发生了（也防将来有人把写入改成 `Path.write_text`）。

    ⚠️ 第八次真跑（Windows runner）念回的 `权限是 0o666，应该是 0o600` 不是尺子写错了，
    是**产品在那台机器上没有做到它声称的事**：NTFS 没有 POSIX mode 那套语义，
    `os.chmod(0o600)` 在那里只切「只读」一位、`stat()` 恒读回 `0o666` ⇒ 三刀砍在空处。
    所以这一格在 Windows 上**判不了**（既不许报成"数字不对"那种假病灶，更不许放宽成"通过"——
    那会把一次漏报洗成"已验证"）；那一头的读数归下一条管，它把两台机器各判一次。
    """
    if os.name == "nt":
        pytest.skip(
            "这台机器的文件系统不报 POSIX 权限位（`stat` 恒是 0o666）⇒ 「真是 0600 吗」"
            "在这里判不了，不是通过。产品那边必须把这句念出来，见 "
            "`test_the_owner_only_claim_says_which_machine_it_is_on`")
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)

    mode = stat.S_IMODE(model_config.config_path().stat().st_mode)
    assert mode == 0o600, f"权限是 {oct(mode)}，应该是 0o600"


def test_the_owner_only_claim_says_which_machine_it_is_on(monkeypatch) -> None:
    """那三种读数必须分得开——否则"这台机器的空操作"与"有人把权限改宽了"长得一模一样。

    产地就是第八次真跑那一条红。这里把**另一台机器的形状搬进本机判一次**：
    Windows 那一头没法在本机跑，但它那一头**该说的话**在本机就能验（`os.name` 注入）；
    POSIX 那一头的病灶也不用等第二台机器（当场 `chmod 0o644` 就是）。
    """
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)
    path = model_config.config_path()

    # ① 这台机器**报得出** POSIX 位时，照着真读数判一次：0600 ⇒ 没有原因可念。
    #    ⚠️ 第九次真跑（Windows runner）红的就是这一格，而且是我上一轮自己写下的：
    #    `assert verdict == ""` 未加条件，等于把"本机是 POSIX"又当了一遍前提——
    #    Windows 上 `verdict` 正是那句"这台机器不报这个"，于是它念出来的是
    #    「本机明明是 0600 却念出了原因」，**红在自己写的道理上**（判据不许那样）。
    #    修法不是放宽成"两种都算过"：那台机器的读数归 ② 管，这里只在报得出时判。
    if os.name != "nt":
        assert model_config.owner_only_verdict(path) == "", "本机明明是 0600 却念出了原因"

    # ② 那台机器的形状：NTFS 上没有这套语义 ⇒ 必须明说"判不了 + 出路"，不许冒充病灶也不许冒充通过
    monkeypatch.setattr(model_config.os, "name", "nt")
    said = model_config.owner_only_verdict(path)
    assert said, "Windows 那一头不许把这一格读成「已验证是 0600」"
    assert "POSIX" in said and "砍在空处" in said, f"没说明白这台机器没有那套语义：{said}"
    assert "icacls" in said, f"没给出路（出路在那台机器的那一套，不在放宽判据）：{said}"
    assert "任意进程都读得到" in said, f"没把后果说给作者：{said}"
    monkeypatch.undo()

    # ③ POSIX 那一头的真病灶：有人把权限开宽了，红话要点名是哪几位。
    #    同样只在"这台机器报得出 POSIX 位"时判——Windows 上 ③ 与 ② 是同一段代码的返回值，
    #    在那里判 ③ 就是让它替 ② 再红一次。
    if os.name != "nt":
        os.chmod(path, 0o644)
        widened = model_config.owner_only_verdict(path)
        assert "0o644" in widened and "其它任何人" in widened, (
            f"改宽了却点名不出谁多开了：{widened}")
        os.chmod(path, 0o600)


def test_the_stored_shape_is_per_provider_not_per_alias() -> None:
    """内置那一家的条目就是 `{"api_key": …}`，别的都没有。

    两个 deepseek 别名共用这一条；而 `base_url`、厂商模型 id、窗口大小出现在这里
    就是第二个产地——它们属于 `MODEL_MAPPING`，不属于内置 provider 的配置条目。
    """
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)

    payload = json.loads(model_config.config_path().read_text(encoding="utf-8"))
    assert payload == {"version": 2, "providers": {"deepseek": {"api_key": DEEPSEEK_KEY}}}
    assert CONFIG_FILE_NAME not in ("", None)


def test_a_half_written_custom_entry_is_refused_not_half_read() -> None:
    """手写一个只有 `base_url`、没有模型列表的条目 ⇒ 整条按"读不懂"处理。

    v2 允许自定义端点之后，`base_url` 不再是陌生字段；但它只与 `models` 一起才构成一家
    可用的 provider。半截条目被"尽力读进来"的后果是：界面上出现一张没有模型的卡片，
    点进去既不能生成也删不干净。
    """
    _write_raw(
        json.dumps(
            {
                "version": 2,
                "providers": {"deepseek": {"api_key": DEEPSEEK_KEY, "base_url": "x"}},
            }
        )
    )

    stored = model_config.load()
    assert stored.custom == {}
    assert stored.problem, "半截自定义条目必须被说成读不懂，而不是被猜成一家 provider"


def test_the_write_path_only_ever_asks_for_the_owner_only_mode() -> None:
    """形状条：本模块里每一个权限字面量都必须是 `0o600`。

    写入路径上有两处收口（临时文件的 `chmod`，与 replace 之后那一次兜底）。行为测试只看得到
    最终结果，所以"把其中一处放宽成 0644"是个**今天行为等价的变异**——它杀不掉，但判据不能因此
    放弃（本仓的规矩：等价的变异用形状钉住）。
    """
    tree = ast.parse(Path(model_config.__file__).read_text(encoding="utf-8"))
    offenders: list[int] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        called = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
        mode = None
        if called == "chmod" and len(node.args) >= 2:
            mode = node.args[1]
        elif called == "open" and len(node.args) >= 3:
            mode = node.args[2]
        if mode is not None and not (isinstance(mode, ast.Constant) and mode.value == 0o600):
            offenders.append(node.lineno)

    assert offenders == [], f"这些行上的权限字面量不是 0o600：{offenders}"


def test_corrupt_json_is_not_configured_but_keeps_the_reason() -> None:
    """坏损就当作"没配"，但**原因不许静默吞**：界面要说的是"配过但读不出来"那一句。"""
    _write_raw("{这截断了一半：sk-")

    stored = model_config.load()
    assert stored.keys == {}
    assert stored.problem, "坏损必须留下原因"
    assert "JSON" in stored.problem
    assert "sk-" not in stored.problem, "原因里不许带上文件内容——那就是 key 本身"


def test_a_provider_entry_that_is_not_an_object_is_reported_not_guessed() -> None:
    """形状不认识就按没配处理并说明白，"尽力解析出几项算几项"会被界面当成配好了。"""
    _write_raw(json.dumps({"version": 1, "providers": {"deepseek": DEEPSEEK_KEY}}))

    stored = model_config.load()
    assert stored.keys == {}
    assert stored.problem


def test_a_blank_key_is_no_key_but_not_an_error() -> None:
    """`{"api_key": ""}` 就是"没配"（清掉之后留下的空壳），不是坏损。

    这一档与坏损分开：前者作者该去粘 key，后者该去重粘一次或删掉文件——
    把两者说成一句，两种人都会有一半时间做错事。
    """
    _write_raw(json.dumps({"version": 1, "providers": {"deepseek": {"api_key": "   "}}}))

    stored = model_config.load()
    assert stored.keys == {}
    assert stored.problem == ""


def test_clearing_removes_the_entry_and_the_key() -> None:
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)
    model_config.clear_api_key("deepseek")

    assert model_config.api_keys() == {}
    assert DEEPSEEK_KEY not in model_config.config_path().read_text(encoding="utf-8")


def test_clearing_something_never_set_is_not_an_error() -> None:
    """界面上的"清除"不该因为本来就没有而报错（幂等）。"""
    model_config.clear_api_key("openai")

    assert model_config.api_keys() == {}


def test_an_empty_key_is_refused_instead_of_looking_like_a_configured_provider() -> None:
    """存一把空 key 会让界面显示"已配置"，而第一次调用必失败——当场拒绝才有机会说清楚。"""
    with pytest.raises(ValueError, match="空的"):
        model_config.set_api_key("deepseek", "   ")

    assert model_config.api_keys() == {}


def test_provider_names_are_normalised() -> None:
    """`MODEL_MAPPING` 里的 provider 是小写；存 `DeepSeek` 也认（大小写不该是两个产地）。"""
    model_config.set_api_key("DeepSeek ", DEEPSEEK_KEY)

    assert model_config.api_keys() == {"deepseek": DEEPSEEK_KEY}
    assert resolve_key("DEEPSEEK", model_config.api_keys()) == DEEPSEEK_KEY


def test_each_provider_keeps_its_own_key() -> None:
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)
    model_config.set_api_key("openai", OTHER_KEY)

    assert model_config.api_keys() == {"deepseek": DEEPSEEK_KEY, "openai": OTHER_KEY}


# ═══════════════════════════════════════════════════════════
# B · 调用时读（不 import 期固化）
# ═══════════════════════════════════════════════════════════


def test_a_key_written_after_import_is_read_without_restarting() -> None:
    """这条是整个"调用时读"的正面判据：先读一次（建立缓存/建立 import 快照），再写，再读。

    如果实现在 import 期或首次调用期把 key 定死了，作者粘完 key 就得重启应用——
    而界面上没有任何地方告诉他这件事。
    """
    assert model_config.api_keys() == {}

    model_config.set_api_key("deepseek", DEEPSEEK_KEY)

    assert model_config.api_keys() == {"deepseek": DEEPSEEK_KEY}


def test_an_external_writer_bumping_the_mtime_invalidates_the_cache() -> None:
    """绕过本模块直接改盘 + 改 mtime ⇒ 必须读到新值。

    这条杀的是"mtime 变了仍用旧值"那个变异：缓存一旦不看 mtime，作者用别的工具
    （或以后 b2 的另一个入口）改过 key 之后，本进程会一直拿着旧的那把。
    """
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)
    assert model_config.api_keys() == {"deepseek": DEEPSEEK_KEY}

    model_config.config_path().write_text(
        json.dumps({"version": 1, "providers": {"deepseek": {"api_key": OTHER_KEY}}}),
        encoding="utf-8",
    )
    _bump_mtime(model_config.config_path())

    assert model_config.api_keys() == {"deepseek": OTHER_KEY}


def test_an_unchanged_file_is_parsed_once_not_once_per_call() -> None:
    """缓存是真的在起作用（一次 `stat` + 复用解析结果），不是每次都重读重解析。

    这条不是为了省那几微秒，是为了让上一条判据**有意义**：既然有缓存，
    "什么时候失效"就必须有明确答案（mtime/大小变了、或本模块自己写过）。
    """
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)
    calls: list[Path] = []
    real = model_config._load_uncached

    def counting(path: Path) -> StoredConfig:
        calls.append(path)
        return real(path)

    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(model_config, "_load_uncached", counting)
        for _ in range(3):
            assert model_config.api_keys() == {"deepseek": DEEPSEEK_KEY}
        assert calls == []

        _bump_mtime(model_config.config_path())
        assert model_config.api_keys() == {"deepseek": DEEPSEEK_KEY}
        assert len(calls) == 1, "mtime 变了却没有重新读盘"
    finally:
        monkey.undo()


def test_deleting_the_file_is_not_read_as_the_previous_key() -> None:
    """撤掉配置（文件没了）之后必须立刻变成"没配"：残留一把已撤销的 key 是凭据驻留。"""
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)
    model_config.api_keys()  # 建立缓存
    model_config.config_path().unlink()

    assert model_config.api_keys() == {}
    with pytest.raises(MissingModelKey):
        resolve_key("deepseek", model_config.api_keys())


# ═══════════════════════════════════════════════════════════
# C · `resolve_key`：判据只在这一处（纯函数）
# ═══════════════════════════════════════════════════════════


def test_resolve_key_returns_what_is_there() -> None:
    assert resolve_key("deepseek", {"deepseek": DEEPSEEK_KEY}) == DEEPSEEK_KEY


def test_resolve_key_refuses_and_names_the_provider() -> None:
    with pytest.raises(MissingModelKey) as exc:
        resolve_key("deepseek", {"openai": OTHER_KEY})

    message = str(exc.value)
    assert "deepseek" in message, f"没点名缺的是哪一把：{message}"
    assert OTHER_KEY not in message, "错误信息里不许带上别的 provider 的 key"


def test_resolve_key_is_a_value_error_so_existing_handlers_still_catch_it() -> None:
    """单独一个类型只为"认得出这是哪一类失败"，但它仍继承 `ValueError`：
    工厂、任务状态机、索引刷新那些 `except ValueError` 一律照旧。"""
    assert issubclass(MissingModelKey, ValueError)


def test_resolve_key_reads_nothing_but_its_arguments(tmp_path: Path) -> None:
    """纯函数的封条：`USER_DATA_DIR` 里明明有一把 key，传进来的表是空的 ⇒ 照样抛。

    判据要是能"顺手自己去读一下盘"，它就不再是判据而是第二个产地——
    调用方（清单端点、解析器）也就失去了"同一份 keys 给同一个答案"这个唯一有用的性质。
    """
    model_config.set_api_key("deepseek", DEEPSEEK_KEY)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(model_config, "USER_DATA_DIR", str(elsewhere))
        model_config.set_api_key("deepseek", DEEPSEEK_KEY)
        assert model_config.api_keys() == {"deepseek": DEEPSEEK_KEY}
        with pytest.raises(MissingModelKey):
            resolve_key("deepseek", {})
    finally:
        monkey.undo()


# ═══════════════════════════════════════════════════════════
# D · 展示与位置
# ═══════════════════════════════════════════════════════════


@pytest.mark.parametrize(
    "value",
    [DEEPSEEK_KEY, "sk-x", "short", "a" * 40],
)
def test_mask_never_returns_the_whole_key(value: str) -> None:
    """任何出参/日志里能出现的只有掩码。短到藏不住的也不许原样回——那就不叫掩码了。"""
    shown = mask(value)

    assert shown != value
    assert value not in shown
    assert "…" in shown


def test_mask_of_nothing_is_nothing() -> None:
    assert mask("") == ""
    assert mask("   ") == ""


def test_the_default_home_of_this_config_is_outside_the_repository(tmp_path: Path) -> None:
    """key 不进版本库的**根**：默认位置在仓库之外（`~/.novelai`），不在 `backend/` 里。

    用一条干净的子进程验默认值——本进程的 `USER_DATA_DIR` 已被 `conftest` 改过，
    照它断言等于什么都没验（这正是"测试把开发机的状态当前提"那一族）。
    APPDATA/LOCALAPPDATA 也指向 tmp：`get_user_data_dir()` 会把旧的 Windows
    数据目录改名到新位置，那是**用户数据迁移**，绝不能让跑测试顺带做掉。
    """
    env = {key: value for key, value in os.environ.items() if key != "USER_DATA_DIR"}
    env.pop("AINOVEL_USER_DATA_DIR", None)
    env["APPDATA"] = str(tmp_path / "roaming")
    env["LOCALAPPDATA"] = str(tmp_path / "local")
    result = subprocess.run(
        [sys.executable, "-c", "import app.core.settings as s; print(s.USER_DATA_DIR)"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        # 显式编码（子进程打印的是路径，可能含中文；Windows runner 默认 cp1252）：
        # 判据 `subprocess_locale_decoding_gaps`，理由见 scripts/release_gate.py 的 `_capture`。
        encoding="utf-8", errors="replace",
    )
    assert result.returncode == 0, result.stderr

    # `settings` 在 import 时会往 stdout 打一句（logger 还没接好时的 SimpleLogger），
    # 所以取**最后一行**才是那个目录，不能整段当路径用。
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    default_dir = Path(lines[-1].strip()).resolve()
    assert not default_dir.is_relative_to(REPO_ROOT.resolve()), (
        f"模型配置默认落在仓库里：{default_dir}"
    )


def test_the_config_module_hard_codes_no_key_and_reads_no_env_credential() -> None:
    """形状封条两条：① 模块里没有任何 `sk-` 开头的字符串常量；② 它不引用 `DEEPSEEK_API_KEY`
    / `OPENAI_API_KEY` 这些**环境变量里的那把 key**。

    按 AST 认动作，不按文本认——"不许把 key 写进代码"这句话本身就写在 docstring 里，
    文本扫描第一条命中的永远是讲道理的那一句（本仓为这事踩过两次）。
    第 ② 条守的是"配置只有一个产地"：这一格要是顺手从 `settings` 兜一个底，
    开发机就永远测不出用户走的那条路。
    """
    tree = ast.parse(Path(model_config.__file__).read_text(encoding="utf-8"))

    hardcoded = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value.startswith("sk-")
    ]
    assert hardcoded == [], f"配置模块里出现了像 key 的常量：{hardcoded}"

    forbidden_names = {"DEEPSEEK_API_KEY", "OPENAI_API_KEY"}
    referenced = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and node.id in forbidden_names
    } | {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr in forbidden_names
    }
    assert referenced == set(), f"这份配置又去读环境变量里的那把 key：{sorted(referenced)}"

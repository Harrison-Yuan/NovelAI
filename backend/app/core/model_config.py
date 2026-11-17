"""用户自带 key（BYOK）住在哪里：`USER_DATA_DIR/model_config.json`（上线清单 L0-2 b1）。

形状**按 provider 存 key，不按模型别名存**：deepseek 的两个别名（flash / pro）本来就是同一把
key，让用户粘两次就有两个产地，而第二次失败会被读成"我刚才那一下没生效"。
`base_url`、厂商模型 id、静态事实（窗口 / 上限 / 定价）**全部内置**在
`llm_config.MODEL_MAPPING` 里，这个文件不存它们，界面也不许编辑它们——
给作者一份他看不懂的表让他改，比不给他改更糟（清单 v3.0 换尺子的第 1 条）。

为什么不落进 sqlite（那是 L0-5 的射程）：① 与作品库**刻意不同命**——导出/备份作品不许带上 key；
② 迁移链今天不可信（`alembic_version` 实测为空），存进 sqlite 等于让这一格顺带替 L0-5 还债；
③ Keychain 的首次访问系统弹窗会让作者以为程序坏了，不是纯收益项。
代价"换一台机器要重填一次"由界面写成一句人话即可。

为什么是 `0600`：这把 key 是作者个人的东西，同一台机器上别的进程/账户不该读得到。
创建时就把权限收到 0600（`os.open` 的 mode 会被 umask 削，所以显式 `chmod` 一次）。
⚠️ 但那三刀**只在 POSIX 那一头落地**。第八次真跑（Windows runner）念回的
`权限是 0o666，应该是 0o600` 是这一模块的真缺陷：NTFS 没有 POSIX mode 那套语义，
Python 在 Windows 上的 `chmod` 只切「只读」一位，读回来恒是 `0o666` ——
于是那里实际的保护只剩"`USER_DATA_DIR` 住在当前用户的配置目录里"这一层（同机其它账户读不到，
但**同一个用户登录后跑的任意进程都读得到**）。出路在 Windows 那一套（`icacls` 显式 ACL、
DPAPI、凭据管理器），本模块**还没有做**；先做的是"不许把没做说成做过"：
读数由 `owner_only_verdict()` 给，写盘时把那句话进日志。判据不许改成"通过"，
因为那会把一次漏报洗成"已验证"（清单第八次真跑那一节）。

读取时机是**调用时**，不是 import 时：作者粘完 key 不该需要重启进程。
代价是一次 `stat`——用 (路径, mtime, 大小) 做单槽缓存，文件没动就复用解析结果。
"""

import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional, Tuple

from app.core.logging_config import get_logger
from app.core.settings import USER_DATA_DIR

logger = get_logger(__name__)

#: 配置文件名（落在 `USER_DATA_DIR` 根上，与作品目录、sqlite 库都不同命）
CONFIG_FILE_NAME = "model_config.json"

#: 现在只认这一份形状。将来要换形状必须能认出旧版本号来迁移，所以版本号**写进文件**而不是靠猜。
CONFIG_VERSION = 1


class MissingModelKey(ValueError):
    """这个 provider 还没配 key，因此**不发**这个请求。

    单独一个类型（仍继承 `ValueError`，原有的 `except ValueError` 一律照旧）只为让调用方
    分得清三件事：**本机没配 key**（作者能自己修，重试不会好）、**网络不通**（等一会/看代理）、
    **厂商拒绝这把 key**（key 错了或没钱了）。合成一句"AI 用不了"会让人去查错的地方——
    这条判据从"缺地址与缺凭据必须分开报"原样继承，只是主体从我们自己换成了用户。
    """


@dataclass(frozen=True)
class StoredConfig:
    """盘上那份配置的读取结果。

    `keys` 是 provider → api_key（值一律非空：空的条目在解析时就丢掉）。
    `problem` 非空 = "这份配置为什么按没配处理"——坏损、权限不对、形状不认识都走这里。
    **不许静默吞**：调用方（清单端点）要把它翻成给用户看的另一句话。
    """

    keys: Dict[str, str] = field(default_factory=dict)
    problem: str = ""


def config_path() -> Path:
    """配置文件的位置（每次调用现取 `USER_DATA_DIR`，不在 import 期绑死）。"""
    return Path(USER_DATA_DIR) / CONFIG_FILE_NAME


# ═══════════════════════════════════════════════════════════
# 读
# ═══════════════════════════════════════════════════════════

#: 单槽缓存：(路径, mtime_ns, 大小) → 解析结果。文件一动就失效；不同路径之间不共享。
_cache: Optional[Tuple[Tuple[str, int, int], StoredConfig]] = None


def _stat_key(path: Path) -> Optional[Tuple[str, int, int]]:
    try:
        stat_result = path.stat()
    except OSError:
        return None  # 文件不存在/读不到 stat：由 `_load_uncached` 给出解释
    return (str(path), stat_result.st_mtime_ns, stat_result.st_size)


def _parse(payload: object) -> Tuple[Dict[str, str], str]:
    """把盘上那份 JSON 收成 provider → key。形状不认识就返回空 + 一句原因。"""
    if not isinstance(payload, dict):
        return {}, "顶层不是 JSON 对象"

    raw_providers = payload.get("providers")
    if not isinstance(raw_providers, dict):
        return {}, "缺少 providers 对象（或它不是对象）"

    keys: Dict[str, str] = {}
    problems: list[str] = []
    for provider, entry in raw_providers.items():
        if not isinstance(provider, str) or not isinstance(entry, dict):
            problems.append(f"{provider} 那一条不是对象")
            continue
        api_key = entry.get("api_key")
        if not isinstance(api_key, str):
            problems.append(f"{provider} 那一条没有字符串 api_key")
            continue
        value = api_key.strip()
        if value:
            keys[provider.strip().lower()] = value

    if not keys and problems:
        return {}, "；".join(problems)
    return keys, ""


def _unreadable(reason: str) -> StoredConfig:
    """坏损/读不出来这一类的统一出口：按没配处理，但**原因既留给调用方也打一行日志**。

    日志里只有原因与路径，一个字都不带文件内容——那份内容就是作者的 key。
    调用方拿到的 `problem` 会被清单端点翻成另一句人话（"配过了但读不出来"与"还没配"
    是两件事，合成一句会让人去重做已经做过的那一步）。
    """
    logger.warning(f"📵 模型配置文件读不出来，按未配置处理: {config_path()}（{reason}）")
    return StoredConfig(problem=reason)


def _load_uncached(path: Path) -> StoredConfig:
    if not path.exists():
        # 没这个文件就是"还没配"，不是坏损：作者第一次打开应用时它本来就不该存在
        return StoredConfig()

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        return _unreadable(f"读不出来（{type(e).__name__}）")

    if not text.strip():
        return StoredConfig()

    try:
        payload = json.loads(text)
    except ValueError as e:
        # 只说异常类型：`e` 的正文里可能带上被截到的那段原文，而那里面就是 key
        return _unreadable(f"不是合法的 JSON（{type(e).__name__}）")

    keys, problem = _parse(payload)
    if problem:
        return _unreadable(problem)
    return StoredConfig(keys=keys)


def load() -> StoredConfig:
    """调用时读盘（带 mtime 失效的缓存）。**这是唯一读这份文件的入口。**"""
    global _cache

    path = config_path()
    stat_key = _stat_key(path)
    if stat_key is None:
        _cache = None
        return _load_uncached(path)
    if _cache is not None and _cache[0] == stat_key:
        return _cache[1]

    result = _load_uncached(path)
    _cache = (stat_key, result)
    return result


def api_keys() -> Dict[str, str]:
    """provider → api_key。读不出来就按"没配"给出空表（原因在 `load().problem` 里）。"""
    return load().keys


# ═══════════════════════════════════════════════════════════
# 写
# ═══════════════════════════════════════════════════════════


def owner_only_verdict(path: Path) -> str:
    """这把 key 在**这台机器**上是不是真的只有作者读得到。`""` = 是；否则是那句原因。

    为什么是一个返回值而不是一句 `assert`：`0o600` 这个数在 Windows（NTFS + Python）上
    **没有对应的语义**——那里的 `os.chmod` 只切「只读」一位，`stat()` 读回来恒是 `0o666`。
    第八次真跑（Windows runner）念回的 `权限是 0o666，应该是 0o600` 就是这一格：
    报出来的那个数不是"有人把权限改宽了"，而是"这台机器根本不报这个"。
    两种读数必须分得开，否则下一次真有人 `chmod 0644` 时它和这台机器的空操作长得一模一样：

    · POSIX 那一头、真是 `0600` ⇒ `""`；
    · POSIX 那一头但被改宽了 ⇒ 点名多开了哪几位（**这是病灶**）；
    · 这台机器不认 POSIX mode ⇒ 明说"这一格在这台机器上没有对应语义、这把 key 由该用户登录后
      的任意进程可读"，出路是那台机器的那一套（`icacls` / DPAPI / 凭据管理器）。
      这句话不许被读成通过，也不许洗成"数字不对"。
    """
    if os.name == "nt":
        return (
            "这台机器（Windows）的文件系统不认 POSIX 权限位：`os.chmod(0o600)` 在这里只切"
            "「只读」一位，`stat()` 读回来恒是 0o666 ⇒ 那三刀砍在空处。"
            f"这份 key 实际的保护只有「{path.parent} 住在当前用户的配置目录里」这一层："
            "同机其它账户读不到，但同一个用户登录后跑的任意进程都读得到。"
            "要收到只有本人，出路是 Windows 那一套（`icacls` 显式 ACL / DPAPI / 凭据管理器），"
            "本模块还没做——这不等于「已验证是 0600」"
        )
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode == 0o600:
        return ""
    extra = mode & ~0o600
    widened = []
    if extra & (stat.S_IRGRP | stat.S_IWGRP):
        widened.append("同组可读写")
    if extra & (stat.S_IROTH | stat.S_IWOTH):
        widened.append("其它任何人可读写")
    if extra & stat.S_IXUSR:
        widened.append("owner 可执行位")
    if not widened:
        widened.append(f"多开了 {oct(extra)}")
    return (f"权限是 {oct(mode)}，比 0o600 多开了：{'、'.join(widened)} ⇒ "
            "这把作者的个人 key 在本机不止作者一人读得到")


def _write_keys(keys: Dict[str, str]) -> None:
    """整份重写（只写 key 与该管的字段）。

    刻意**不保留**盘上的陌生字段：手改出来的 `base_url`、厂商 id 之类不属于这份配置，
    留着它们既不会被读，又给了"配置文件里那行到底是什么"一个没人答得了的问题。
    """
    global _cache

    path = config_path()
    payload = {
        "version": CONFIG_VERSION,
        "providers": {provider: {"api_key": key} for provider, key in sorted(keys.items())},
    }
    path.parent.mkdir(parents=True, exist_ok=True)

    # 先写临时文件再 rename：崩在中途留下的是坏损的 `.tmp`，而不是把作者已有的 key 抹掉半截
    temp_path = path.with_name(f"{path.name}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(temp_path, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.chmod(temp_path, 0o600)  # umask 会削掉 os.open 的 mode，这里补一刀
        os.replace(temp_path, path)
        os.chmod(path, 0o600)
    except OSError:
        temp_path.unlink(missing_ok=True)
        raise

    # ⚠️ 上面三刀在 Windows 上是空操作（NTFS 没有 POSIX mode 那套语义，见 `owner_only_verdict`）。
    # 这里不静默：写完就照这台机器的读数念一句，作者与日志都看得见"这把 key 到底被谁保护着"。
    verdict = owner_only_verdict(path)
    if verdict:
        logger.warning("个人 key 文件的归属没有收到只有本人（%s）：%s", path, verdict)

    # 写完立刻把缓存换成这一份：省掉"自己刚写的还要靠 mtime 追上"，
    # 而同一次写入把 mtime 推得跟旧值相同（文件系统时间戳有分辨率）时也不会读到旧的
    _cache = (_stat_key(path), StoredConfig(keys=dict(keys)))


def set_api_key(provider: str, key: str) -> None:
    """配一把 key。空 key 不是配置——否则"保存了一个空的"会伪装成"配好了"。

    ⚠️ 这句话会**原样出现在界面上**（端点把它放进 400 的 message），所以它是写给作者看的，
    不是写给调用本函数的人看的：不许出现函数名、参数名、Python 的 `repr` 列表。
    上一版写的是"要撤掉请用 clear_api_key"，作者读到的是一个他从未见过的英文标识符。
    """
    name = (provider or "").strip().lower()
    if not name:
        raise ValueError("没说要给哪家配 key。请从界面上的那张卡片里粘贴 key。")
    value = (key or "").strip()
    if not value:
        raise ValueError(
            "粘进来的 key 是空的（大概是复制或粘贴时没带上内容）。"
            "要撤掉已经配好的 key，请点「清除」，不用留一个空的在这里。"
        )

    keys = dict(api_keys())
    keys[name] = value
    _write_keys(keys)


def clear_api_key(provider: str) -> None:
    """撤掉一把 key。没配过也当成功（幂等：界面上的"清除"不该因为本来就没有而报错）。"""
    name = (provider or "").strip().lower()
    if not name:
        raise ValueError("provider 不能为空")

    keys = dict(api_keys())
    if keys.pop(name, None) is None:
        return
    _write_keys(keys)


# ═══════════════════════════════════════════════════════════
# 判据（纯函数）与展示
# ═══════════════════════════════════════════════════════════


def resolve_key(provider: str, keys: Dict[str, str]) -> str:
    """这个 provider 到底能不能发请求——判据**只写在这一处**（纯函数：不读盘、不读环境变量）。

    `keys` 由调用方传进来（`llm_config.get_model_config` 在调用时读一次），
    所以这里既没有 import 期的快照，也没有第二份产地。
    取不到就抛 `MissingModelKey`，点名是哪个 provider、去哪儿填。
    """
    name = (provider or "").strip().lower()
    value = (keys.get(name) or "").strip() if name else ""
    if not value:
        raise MissingModelKey(
            f"本机还没有 {name or '该 provider'} 的模型 key"
            f"（配置位置：{config_path()}）。"
            "在应用的模型设置里粘贴你自己的 API key 就能开始用 AI，本地稿子照常能写能看。"
            "这一句只说明「本机没配 key」这一件事：它不是发了出去被拒，重跑一次也不会变好。"
        )
    return value


def mask(key: str) -> str:
    """把 key 收成能安全出现在日志/出参里的形态：`sk-…4a7f`。

    **任何**要展示"配了哪把 key"的地方都必须先过这里；短到藏不住的（≤7 字符）只留尾巴——
    把整串原样发出去的那个函数不叫掩码。
    """
    value = (key or "").strip()
    if not value:
        return ""
    if len(value) <= 7:
        return f"…{value[-2:]}"
    return f"{value[:3]}…{value[-4:]}"

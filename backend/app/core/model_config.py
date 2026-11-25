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
创建时就把权限收到 0600（临时文件由 `tempfile.mkstemp` 开出来就是 0600，它不看 umask；
`os.replace` 之后照例再 `chmod` 一次）。
⚠️ 但那几刀**只在 POSIX 那一头落地**。第八次真跑（Windows runner）念回的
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

import functools
import ipaddress
import json
import os
import re
import stat
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.parse import urlsplit

from app.core.logging_config import get_logger
from app.core.settings import USER_DATA_DIR

logger = get_logger(__name__)

#: 配置文件名（落在 `USER_DATA_DIR` 根上，与作品目录、sqlite 库都不同命）
CONFIG_FILE_NAME = "model_config.json"

#: 现在只认这一份形状。将来要换形状必须能认出旧版本号来迁移，所以版本号**写进文件**而不是靠猜。
#:
#: v2 = 除了"内置 provider 的一把 key"，还允许用户自己加 provider（`base_url` + 模型列表 +
#: 能力声明 + 兼容开关）。v1 文件照旧读得动：只有 `api_key` 的条目就是内置 provider 的 key，
#: 不需要迁移步骤——"有没有 `base_url`"本身就是两代形状的判据，比版本号更不容易漂。
CONFIG_VERSION = 2

#: 自定义 provider 的 id 判据：小写字母数字与 `-` `_`，且**不含 `/`**。
#: 因为模型别名是 `{provider}/{model}` 拼出来的，id 里再出一个 `/`，拆回来就有两种读法。
_PROVIDER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")

#: 自定义模型 id 的判据：允许 `.`（厂商 id 里常见 `gpt-4.1`）与 `/`（命名空间）。
#:
#: 为什么必须放 `/`：OpenRouter 一类的聚合端点，模型 id 本身就带前缀
#: （`openai/gpt-4o-mini`、`anthropic/claude-3.5-sonnet`），界面又明确宣称支持 OpenRouter——
#: 拦住 `/` 等于那一家一个模型都加不上。
#: 别名拆回来不会有两种读法：`llm_config` 用的是 `partition("/")`，**只切第一个** `/`，
#: 前面是 provider id（那里仍然不许有 `/`），余下整段原样当 model id 精确匹配。
_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")

#: 能力与兼容开关的**闭集**。写进文件的每一个键都必须在这里有名字：
#: 用户手改出来的拼写错误不该静默变成一个"看起来配了、其实没生效"的字段。
MAX_TOKENS_FIELDS = ("max_tokens", "max_completion_tokens")
SYSTEM_ROLES = ("system", "developer")
THINKING_FORMATS = ("", "deepseek")

#: 没填能力声明时的默认。取**内置 DeepSeek V4 的同一档**（1M 窗口 / 384K 输出），
#: 也就是"默认最高"：作者接进来的多数是长上下文模型，默认按小窗口算会让压缩比实际更早触发，
#: 白白丢掉还能用的前文。声明错了的代价是厂商回 400，改小即可——比"悄悄少给上下文"更容易发现。
DEFAULT_CONTEXT_LENGTH = 1_000_000
DEFAULT_MAX_OUTPUT_TOKENS = 384_000


class MissingModelKey(ValueError):
    """这个 provider 还没配 key，因此**不发**这个请求。

    单独一个类型（仍继承 `ValueError`，原有的 `except ValueError` 一律照旧）只为让调用方
    分得清三件事：**本机没配 key**（作者能自己修，重试不会好）、**网络不通**（等一会/看代理）、
    **厂商拒绝这把 key**（key 错了或没钱了）。合成一句"AI 用不了"会让人去查错的地方——
    这条判据从"缺地址与缺凭据必须分开报"原样继承，只是主体从我们自己换成了用户。
    """


@dataclass(frozen=True)
class ModelEntry:
    """用户自建 provider 里的一个模型，以及它对**这条端点**的能力声明。

    这些格子刻意都是"用户声明"，不是我们探测来的：`context_length` 只喂压缩阈值，
    `supports_tools` 只决定要不要把工具 schema 发出去。声明错了的表现是"请求被厂商拒"，
    而不是"我们这边崩了"——所以校验只保证类型与闭集，不保证厂商真支持。
    """

    id: str
    label: str = ""
    context_length: int = DEFAULT_CONTEXT_LENGTH
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS
    supports_tools: bool = True
    #: 只放闭集里的键（见 `MAX_TOKENS_FIELDS` / `SYSTEM_ROLES` / `THINKING_FORMATS`）
    compat: Dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderEntry:
    """用户自己加的一家模型服务（OpenAI 兼容协议）。

    `provider` 是用户起的 id，也是别名前缀（`{provider}/{model}`）。
    它**不是** Provider 类名——驱动永远是 OpenAI 兼容那一个，见 `llm/factory.py`。
    """

    provider: str
    api_key: str
    base_url: str
    label: str = ""
    models: tuple = ()


@dataclass(frozen=True)
class StoredConfig:
    """盘上那份配置的读取结果。

    `keys` 是 provider → api_key（值一律非空：空的条目在解析时就丢掉）。
    `custom` 是用户自建 provider 的完整定义（含 key）；内置 provider 不在这里。
    `problem` 非空 = "这份配置为什么按没配处理"——坏损、权限不对、形状不认识都走这里。
    **不许静默吞**：调用方（清单端点）要把它翻成给用户看的另一句话。
    """

    keys: Dict[str, str] = field(default_factory=dict)
    custom: Dict[str, ProviderEntry] = field(default_factory=dict)
    #: 用户选定的默认模型别名（内置别名或 `{provider}/{model}`）；空 = 用内置默认
    default_model: str = ""
    problem: str = ""


def config_path() -> Path:
    """配置文件的位置（每次调用现取 `USER_DATA_DIR`，不在 import 期绑死）。"""
    return Path(USER_DATA_DIR) / CONFIG_FILE_NAME


# ═══════════════════════════════════════════════════════════
# 并发：一份文件、一把锁
# ═══════════════════════════════════════════════════════════

#: 罩住"读盘 → 改 → 写盘"整段的那一把锁。**可重入是必须的**：`remove_provider` 在
#: "这家不是自定义的"那一支会转调 `clear_api_key`，两边都上了这道锁，换成 `Lock`
#: 就是自己把自己锁死。
_write_lock = threading.RLock()


def _serialized(fn):
    """把一个"读盘 → 改 → 写盘"的函数串到 `_write_lock` 上（一把锁、一个家）。

    这不是预防性设计：往这份文件写东西的端点有一半是同步 `def`
    （`remove_model_key` / `delete_custom_provider` / `choose_default_model`），
    FastAPI 把同步端点丢进线程池跑 —— 作者在设置页连着点两下就是两个线程。
    `mkstemp` 那个每次唯一的名字只保证"不会写出半截 JSON"，**管不了丢更新**：
    A 线程删一家、B 线程同时改默认模型，而 B 手里那份 `stored` 是删之前读的，
    B 写回去就把那一家原地复活了 —— 两次操作还都回了"成功"。
    """

    @functools.wraps(fn)
    def locked(*args, **kwargs):
        with _write_lock:
            return fn(*args, **kwargs)

    return locked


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


def _as_int(value: object, default: int, *, low: int, high: int) -> int:
    """用户填的数字：不是 int（含 bool）或越界就退回默认。

    越界不报错是为了让一份手改过的配置仍能用起来；但**不许**把字符串 "128000" 静默转成
    数字——那会让"填了但没生效"看起来像成功，而它只会表现为压缩比预期更早触发。
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return max(low, min(high, value))


def _parse_compat(raw: object) -> Dict[str, str]:
    """兼容开关：只收闭集里的键与值，其余一律丢掉。

    "丢掉"而不是"报错"：这几个开关是给网关怪癖用的，少一个最常见的后果是照默认发、
    厂商拒了作者再回来调；而报错会让一份能用九成的配置整个失效。
    """
    if not isinstance(raw, dict):
        return {}
    compat: Dict[str, str] = {}
    field = raw.get("max_tokens_field")
    if field in MAX_TOKENS_FIELDS:
        compat["max_tokens_field"] = str(field)
    role = raw.get("system_role")
    if role in SYSTEM_ROLES:
        compat["system_role"] = str(role)
    thinking = raw.get("thinking_format")
    if thinking in THINKING_FORMATS and thinking:
        compat["thinking_format"] = str(thinking)
    return compat


def _parse_custom(
    provider: str, entry: dict, api_key: str, problems: list[str]
) -> Optional[ProviderEntry]:
    """v2 条目 → `ProviderEntry`；结构不对就记一条问题并跳过这一家。

    判据是"有没有 `base_url`"而不是版本号：v1 文件里不会有它，v2 里没它就不是一家
    自定义 provider。这样两代形状可以混在同一份文件里，迁移不需要一次写盘动作。
    """
    raw_base = entry.get("base_url")
    if not isinstance(raw_base, str) or not raw_base.strip():
        problems.append(f"{provider} 有模型列表却没有 base_url")
        return None
    base_url = raw_base.strip().rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        problems.append(f"{provider} 的 base_url 必须是 http:// 或 https:// 地址")
        return None

    raw_models = entry.get("models")
    if not isinstance(raw_models, list) or not raw_models:
        problems.append(f"{provider} 至少要有一个模型")
        return None

    models: list[ModelEntry] = []
    for raw in raw_models:
        if not isinstance(raw, dict):
            problems.append(f"{provider} 的模型列表里有一条不是对象")
            continue
        raw_id = raw.get("id")
        model_id = raw_id.strip() if isinstance(raw_id, str) else ""
        if not _MODEL_ID_RE.match(model_id):
            problems.append(f"{provider} 里有一个模型 id 不合法（{model_id or '空'}）")
            continue
        raw_label = raw.get("label")
        models.append(
            ModelEntry(
                id=model_id,
                label=raw_label.strip() if isinstance(raw_label, str) else "",
                context_length=_as_int(
                    raw.get("context_length"), DEFAULT_CONTEXT_LENGTH, low=1_000, high=10_000_000
                ),
                max_output_tokens=_as_int(
                    raw.get("max_output_tokens"), DEFAULT_MAX_OUTPUT_TOKENS, low=256, high=1_000_000
                ),
                # 默认支持工具：agent 的整条写作链都靠工具调用，默认关掉等于"接进来也不能用"
                supports_tools=bool(raw.get("supports_tools", True)),
                compat=_parse_compat(raw.get("compat")),
            )
        )

    if not models:
        problems.append(f"{provider} 的模型列表里没有一个合法条目")
        return None

    raw_label = entry.get("label")
    return ProviderEntry(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        label=raw_label.strip() if isinstance(raw_label, str) and raw_label.strip() else provider,
        models=tuple(models),
    )


def _parse(payload: object) -> Tuple[Dict[str, str], Dict[str, ProviderEntry], str, str]:
    """把盘上那份 JSON 收成（provider → key, 自定义 provider 定义, 默认模型, 一句问题）。

    v1 条目（只有 `api_key`）与 v2 条目（带 `base_url` + `models`）在同一份文件里共存：
    前者是内置 provider 的 key，后者是用户自建的一家。见 `_parse_custom` 的判据说明。
    """
    if not isinstance(payload, dict):
        return {}, {}, "", "顶层不是 JSON 对象"

    raw_providers = payload.get("providers")
    if not isinstance(raw_providers, dict):
        return {}, {}, "", "缺少 providers 对象（或它不是对象）"

    raw_default = payload.get("default_model")
    default_model = raw_default.strip() if isinstance(raw_default, str) else ""

    keys: Dict[str, str] = {}
    custom: Dict[str, ProviderEntry] = {}
    problems: list[str] = []
    for provider, entry in raw_providers.items():
        if not isinstance(provider, str) or not isinstance(entry, dict):
            problems.append(f"{provider} 那一条不是对象")
            continue
        name = provider.strip().lower()
        api_key = entry.get("api_key")
        key = api_key.strip() if isinstance(api_key, str) else ""

        if "base_url" in entry or "models" in entry:
            parsed = _parse_custom(name, entry, key, problems)
            if parsed is not None:
                custom[name] = parsed
                if key:
                    keys[name] = key
            continue

        if not isinstance(api_key, str):
            problems.append(f"{provider} 那一条没有字符串 api_key")
            continue
        if key:
            keys[name] = key

    if not keys and not custom and problems:
        return {}, {}, "", "；".join(problems)
    return keys, custom, default_model, ""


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

    keys, custom, default_model, problem = _parse(payload)
    if problem:
        return _unreadable(problem)
    return StoredConfig(keys=keys, custom=custom, default_model=default_model)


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


def custom_providers() -> Dict[str, ProviderEntry]:
    """用户自建的那几家（含定义与 key）。内置 provider 不在这里。"""
    return load().custom


def default_model() -> str:
    """用户选定的默认模型；空串 = 没选过，调用方用内置默认。"""
    return load().default_model


@_serialized
def set_default_model(alias: str) -> None:
    """选定默认模型。空串 = 恢复内置默认（不是"清掉一个错误值"）。

    这里**不校验**别名是否存在：判据在 `LLMConfig.get_model_static`（那是唯一回答
    "这个别名认不认识"的地方）。在此复述一遍就有了两个产地，而它们迟早会一个认、
    一个不认——症状是设置页说保存成功、第一次生成说模型不支持。
    """
    stored = load()
    _write_config(dict(stored.keys), dict(stored.custom), (alias or "").strip())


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
            "「只读」一位，`stat()` 读回来恒是 0o666 ⇒ 那几刀砍在空处。"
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


def insecure_transport_verdict(base_url: str) -> str:
    """这把 key 会不会以**明文**离开这台机器。空串 = 不必提醒。

    与 `owner_only_verdict` 是同一族做法：不拦、也不假装拦住了，只把照着地址读出来的
    事实说一句。为什么这里不设"内网/环回地址不许填"那道闸——桌面端是单机单用户
    （见 `app/api/deps.py`），能提交这个地址的人本来就能改这部作品的任何一篇稿子，
    拦内网地址拦不到任何攻击者，只会拦住把 Ollama 放在家里 NAS 上的作者。
    但"http + 地址不在本机"是另一件事：那把 key 会原样躺在中间任何一段网络里，
    而作者多半没意识到 —— 本机（loopback）不提醒，因为 key 根本没出过这台机器。
    """
    try:
        parsed = urlsplit((base_url or "").strip())
    except ValueError:
        return ""
    if parsed.scheme != "http":
        return ""
    # 环回**按 IP 语义**认，不按字符串前缀认：`host.startswith("127.")` 会把
    # `127.evil.com` 放成"本机"（key 其实出了机器），而 `127.0.0.1.nip.io` 同理。
    host = (parsed.hostname or "").strip().lower().rstrip(".")  # 尾点是 FQDN 写法，同一个主机
    if not host or host == "localhost" or host.endswith(".localhost") or host in {"0.0.0.0", "::"}:
        # `0.0.0.0` / `::` 当**目的地**时就是本机（LM Studio 一类工具的默认写法），不该报
        return ""
    try:
        if ipaddress.ip_address(host).is_loopback:
            return ""
    except ValueError:
        pass  # 是个域名：能不能解析、解析到哪都不属于这一格的判断范围，按"会出机器"提醒
    return (
        "这个地址走的是不加密的 http，而它不在本机：你那把 key 会以明文经过中间的网络。"
        "换成这家服务的 https 地址再保存一次更稳妥（本机的 Ollama 用 http 不算这件事）。"
    )


def _provider_payload(entry: ProviderEntry) -> dict:
    """把一家自定义 provider 写成盘上的形状。字段名与 `_parse_custom` 一一对应。"""
    models = []
    for model in entry.models:
        item: Dict[str, object] = {
            "id": model.id,
            "context_length": model.context_length,
            "max_output_tokens": model.max_output_tokens,
            "supports_tools": model.supports_tools,
        }
        if model.label:
            item["label"] = model.label
        if model.compat:
            item["compat"] = dict(model.compat)
        models.append(item)
    return {
        "api_key": entry.api_key,
        "base_url": entry.base_url,
        "label": entry.label,
        "models": models,
    }


def _sweep_write_leftovers(path: Path, older_than_s: float = 86400.0) -> None:
    """删掉"没写完就被硬杀"留下的那份临时副本。

    正常的失败路径自己会清（见 `_write_config`），但 SIGKILL、断电、后端被 Electron
    停掉这些情况下不会再有人引用它 —— 而里面是作者**全部 key 的明文**。临时名刻意带上
    `{配置文件名}.` 这个前缀，就是为了让这里认得出来。
    "满一天才动"不是给自己留余地，是绝不去碰另一个线程**正在写**的那一份。
    """
    cutoff = time.time() - older_than_s
    try:
        leftovers = list(path.parent.glob(f"{path.name}.*.tmp"))
    except OSError:
        return
    for stale in leftovers:
        try:
            if stale.stat().st_mtime < cutoff:
                stale.unlink()
                logger.warning("清掉了一份没写完的 key 临时副本：%s", stale.name)
        except OSError:
            continue  # 已经被别人删掉了


def _write_config(
    keys: Dict[str, str], custom: Dict[str, ProviderEntry], default_model: str = ""
) -> None:
    """整份重写。

    自定义 provider 写完整定义，内置 provider 只写那一把 key——两家共用同一个 `providers`
    映射是刻意的：v1 文件里没有 `base_url` 的那些条目正是内置 provider，两代形状不必分家。
    """
    global _cache

    path = config_path()
    providers: Dict[str, dict] = {}
    for name, entry in sorted(custom.items()):
        providers[name] = _provider_payload(entry)
    for name, key in sorted(keys.items()):
        if name not in providers:
            providers[name] = {"api_key": key}

    payload: Dict[str, object] = {"version": CONFIG_VERSION, "providers": providers}
    if default_model:
        payload["default_model"] = default_model
    path.parent.mkdir(parents=True, exist_ok=True)

    # 先写临时文件再 replace：崩在中途留下的是坏损的临时文件，而不是把作者已有的 key 抹掉半截。
    # 临时名必须**每次唯一**：往这个文件里写东西的端点有一半是同步 `def`
    # （`remove_model_key` / `delete_custom_provider` / `choose_default_model`），
    # FastAPI 把同步端点丢进线程池跑 —— 两个线程共用一个固定名 `{path}.tmp` 时，
    # 后到的那次 `O_TRUNC` 会把前一个还没 replace 的临时文件截空，
    # 于是 replace 出去的是半截 JSON：作者所有 key 一起没，且界面上看不出发生过什么。
    fd, temp_name = tempfile.mkstemp(
        prefix=f"{path.name}.", suffix=".tmp", dir=path.parent
    )  # mkstemp 恒 0600，不受 umask 削
    temp_path = Path(temp_name)
    try:
        handle = os.fdopen(fd, "w", encoding="utf-8")
    except OSError:  # `fdopen` 失败时**不会**替我们关掉这个 fd
        os.close(fd)
        temp_path.unlink(missing_ok=True)
        raise
    try:
        with handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp_path, path)
        os.chmod(path, 0o600)  # replace 带过来的是临时文件的 0600，这一刀是给"本来就该如此"上保险
    except Exception:  # noqa: BLE001  任何一步失败都不该把一份装着全部 key 的副本留在盘上
        temp_path.unlink(missing_ok=True)
        raise
    _sweep_write_leftovers(path)

    # ⚠️ 上面把文件收到"只有本人可读"这件事在 Windows 上是空操作（NTFS 没有 POSIX mode 那套语义，
    # 见 `owner_only_verdict`）。这里不静默：写完就照这台机器的读数念一句，
    # 作者与日志都看得见"这把 key 到底被谁保护着"。
    verdict = owner_only_verdict(path)
    if verdict:
        logger.warning("个人 key 文件的归属没有收到只有本人（%s）：%s", path, verdict)

    # 写完立刻把缓存换成这一份：省掉"自己刚写的还要靠 mtime 追上"，
    # 而同一次写入把 mtime 推得跟旧值相同（文件系统时间戳有分辨率）时也不会读到旧的
    _cache = (
        _stat_key(path),
        StoredConfig(keys=dict(keys), custom=dict(custom), default_model=default_model),
    )


def builtin_provider_names() -> set[str]:
    """内置 provider 的 id 集合 = **那些 key 的家**的名字。

    判据取自 `LLMConfig.MODEL_MAPPING` 里每条的 `provider`，不在这里另列一份名单：
    名单写第二处，迟早一处认 `openai` 一处不认，而后果是作者的内置 key 被顶掉。
    """
    # 延迟 import：`llm_config` 在模块期就 import 本模块，写在文件顶部会成环。
    from app.core.llm_config import LLMConfig

    return {
        config["provider"]
        for config in LLMConfig.MODEL_MAPPING.values()
        if config.get("provider")
    }


def _normalize_provider_id(provider: str) -> str:
    """自定义 provider 的 id：小写、不含 `/`，且**不许撞上内置 provider 的名字**。

    撞名的后果不是"两个卡片长一样"这种外观问题，而是数据丢失：内置与自定义共用
    同一个 `providers` 映射（见 `_write_config`），而自定义条目带着 `base_url` 被写进去后，
    内置那一家的 key 条目就没了位置——作者原来那把 DeepSeek key 一个字都不剩。
    名字里带 `/` 会被别名拆出两种读法，撞内置名会把内置 key 顶掉，两者都必须在这里拦住。
    """
    name = (provider or "").strip().lower()
    if not _PROVIDER_ID_RE.match(name):
        raise ValueError(
            "模型服务的标识只能用小写字母、数字、`-` 和 `_`（例如 my-gateway），"
            "而且不能带 `/`——它会被拼进模型名的前缀里。"
        )
    if name in builtin_provider_names():
        raise ValueError(
            f"「{name}」是应用内置的模型服务，不能被自建的那家顶替——"
            "同名会把你在设置页里配好的那把 key 冲掉。"
            "请给自建的服务起一个别的名字（例如 my-gateway）。"
        )
    return name


def _reject_duplicate_model_ids(models: list) -> None:
    """同一家里不许填两个同名的模型 —— 填了第二个就是死配置。

    别名 `{provider}/{model}` 认模型走的是"第一个 id 相等的"，重复的第二个永远读不到：
    作者改的是下面那一行的窗口上限，生效的却是上面那一行，而且界面上两行同名并列，
    看不出哪一行算数。读侧（盘上已有的旧文件）保持宽容，这里只在写侧拦。
    """
    seen: set[str] = set()
    for item in models or []:
        if not isinstance(item, dict):
            continue
        model_id = item.get("id")
        name = model_id.strip() if isinstance(model_id, str) else ""
        if not name:
            continue
        if name in seen:
            raise ValueError(
                f"这家服务里「{name}」填了不止一次。同一个 id 填两遍，"
                "应用只认第一遍，你改第二遍里的数字不会生效——"
                "请删掉多余的那一行，或者给它填一个真正的模型 id（例如换个版本的号）。"
            )
        seen.add(name)


@_serialized
def save_provider(
    provider: str,
    *,
    api_key: str,
    base_url: str,
    label: str = "",
    models: list,
) -> ProviderEntry:
    """新建或整份替换一家自定义模型服务。

    `models` 收的是**原始形状**（与盘上 JSON 同形），校验走 `_parse_custom`——
    端点不做第二遍校验：一份判据两处写，迟早一处认 `base_url` 而另一处不认。

    `api_key` 为空且这家本来就有 key 时**保留旧的那把**：界面编辑时只显示掩码，
    拿不到原文；把"没重填"当成"要清掉"，作者改一次 base_url 就会顺手丢一次凭据。
    真要清空走 `clear_api_key`。
    """
    name = _normalize_provider_id(provider)
    stored = load()
    previous = stored.custom.get(name)
    key = (api_key or "").strip() or (previous.api_key if previous else "")
    _reject_duplicate_model_ids(models)
    raw = {
        "api_key": key,
        "base_url": base_url,
        "label": label,
        "models": models,
    }
    problems: list[str] = []
    parsed = _parse_custom(name, raw, key, problems)
    if parsed is None:
        raise ValueError(problems[0] if problems else "这家模型服务的信息还不完整。")

    keys = dict(stored.keys)
    custom = dict(stored.custom)
    custom[name] = parsed
    if parsed.api_key:
        keys[name] = parsed.api_key
    else:
        keys.pop(name, None)
    _write_config(keys, custom, stored.default_model)
    return parsed


@_serialized
def remove_provider(provider: str) -> None:
    """整条删掉一家自定义模型服务（定义 + key）。没建过也当成功（幂等）。"""
    name = (provider or "").strip().lower()
    stored = load()
    if name not in stored.custom:
        # 不是自定义的：调用方可能拿它当"删 key"，交给 clear_api_key 的语义
        clear_api_key(name)
        return
    keys = dict(stored.keys)
    custom = dict(stored.custom)
    keys.pop(name, None)
    custom.pop(name, None)
    _write_config(keys, custom, stored.default_model)


@_serialized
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

    stored = load()
    keys = dict(stored.keys)
    custom = dict(stored.custom)
    keys[name] = value
    if name in custom:
        # 自定义 provider 的定义里也存着 key：两处不一致会让"界面上显示配了、实际没发出去"
        custom[name] = ProviderEntry(
            provider=custom[name].provider,
            api_key=value,
            base_url=custom[name].base_url,
            label=custom[name].label,
            models=custom[name].models,
        )
    _write_config(keys, custom, stored.default_model)


@_serialized
def clear_api_key(provider: str) -> None:
    """撤掉一把 key。没配过也当成功（幂等：界面上的"清除"不该因为本来就没有而报错）。

    对自定义 provider 只清 key，**保留那家的定义**（`base_url` 与模型列表还在）：
    换一把 key 是比重新填一遍整张表常见得多的动作。要整条删掉走 `remove_provider`。
    """
    name = (provider or "").strip().lower()
    if not name:
        raise ValueError("provider 不能为空")

    stored = load()
    keys = dict(stored.keys)
    custom = dict(stored.custom)
    had_key = keys.pop(name, None) is not None
    if name in custom:
        entry = custom[name]
        if entry.api_key:
            had_key = True
        custom[name] = ProviderEntry(
            provider=entry.provider,
            api_key="",
            base_url=entry.base_url,
            label=entry.label,
            models=entry.models,
        )
    if not had_key and name not in custom:
        return
    _write_config(keys, custom, stored.default_model)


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

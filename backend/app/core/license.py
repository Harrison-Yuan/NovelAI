"""离线许可：住在哪、怎么验、验不过怎么办（决策⑥连带后果② / 上线次序第 3 步）。

**非对称是收费前提，不是安全加分项**。今天的登录 JWT 用 `SECRET_KEY`（HS256 对称）——
在本地认证里它合法（自己签给自己用），但拿来发许可就是白送：验签需要的钥匙与签发
需要的钥匙是同一把，客户端能验签就等于能自签发任意档位。所以：

· 本模块只认 **Ed25519 公钥**——公钥随包（一个常量，第二产地由判据 S 组拦），
  私钥只住运营侧的签发机（生成与签发在 `backend/scripts/gen_license_keys.py` /
  `sign_license.py`，仓库里没有它们能读到的私钥）；
· `SECRET_KEY` / `jose` / `HS256` **不许出现在本模块**——判据 S2 把这句话钉成机器检查
  （这就是次序表里"撤掉 HS256 那条自签通路"的兑现形状：不是删登录 JWT，是不许收费
  通路借用那把对称钥匙）；
· 任何验不过都**落回 `FREE` 并带上原因**，不抛错、不拦启动——判定点不许升级成
  "没许可证就锁住作者的手稿"（那正是 entitlements docstring 里禁止的自锁）。
  原因经 `GET /api/license` 说给界面（失败可见化：落回 FREE 是事实，静默才是错）。

账号维度今天的诚实边界：桌面端**没有外发账号体系**（本地是单用户镜像，
`local@local.dev`），所以许可证里的 `email` 是**运营侧签发与吊销的记录字段**，
参与签名载荷但不参与桌面验签——拿一个不存在的"当前登录邮箱"去比对，
测出来的是一条不存在的边。次序表"重装后同账号重新激活"的真实语义由 device 承担：
重装系统不改硬件序列号 ⇒ 同一份许可证继续可用；换机才是换 device ⇒ 运营侧按
email 记录重签一份。账号做强（邮箱参与验签）等第 4 步付费通路一起做，登记在文档。

许可证文件：`USER_DATA_DIR/license.json`（与 `model_config.json` 同目录不同命——
它不含任何秘密，导出作品目录不许带上它，也不许被作品备份牵连）。

    {"payload": {"version": 1, "email": "作者邮箱", "device_serial": "硬件序列号",
                 "plan": "pro", "issued_at": "2026-10-21T12:00:00+08:00",
                 "expires_at": null},
     "signature": "<base64(Ed25519(规范字节))>"}

规范字节只有一个产地：`canonical_payload_bytes`（签发与验签共用它）。签名覆盖**除
signature 外的一切 payload 字段**——`plan` 从 pro 改成 enterprise 就是改签名，落回 FREE。
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

from app.core.settings import USER_DATA_DIR
from app.schemas.payment import SubscriptionPlan

#: 许可证文件名（落在 `USER_DATA_DIR` 根上；每次调用现取目录，不 import 期绑死——同 model_config 律）。
LICENSE_FILE_NAME = "license.json"

#: 载荷格式版本。将来换形状必须能认出旧版本号来迁移，所以版本号写进文件而不是靠猜。
LICENSE_VERSION = 1

#: **运营侧公钥（唯一产地，判据 S1 数赋值次数）**。生产启用 = 跑 `scripts/gen_license_keys.py`
#: 生成密钥对、把打印出的公钥 base64 贴到这里、私钥放到仓库外（签发机）。
#: 今天刻意留空：私钥必须由用户本人生成并保管，任何人（包括我）都不该在仓里替他放公钥——
#: 空的语义是"许可机制尚未启用"，`current_plan_from_license` 会对任何文件判 FREE 并说明原因。
LICENSE_PUBLIC_KEY_B64 = ""


def license_path() -> Path:
    return Path(USER_DATA_DIR) / LICENSE_FILE_NAME


def canonical_payload_bytes(payload: dict) -> bytes:
    """签发与验签共用的规范字节（sort_keys + 无空白 + UTF-8）。

    ⚠️ 两边各自 json.dumps 而参数不同 = 同一份许可证在一台机器上成立、另一台落回 FREE，
    那是最难查的那种"偶尔白送/偶尔收不到钱"。所以这个函数是**唯一**的字节化产地。
    """
    body = {k: v for k, v in payload.items() if k != "signature"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


#: 硬件序列号的模块内缓存（同一进程内 ioreg 不必跑第二次；测试通过 monkeypatch 本函数打桩）。
_cached_serial: Optional[str] = None

_SERIAL_RE = re.compile(r'"IOPlatformSerialNumber"\s*=\s*"([^"]+)"')


def device_serial() -> str:
    """本机硬件序列号（macOS `IOPlatformSerialNumber`）。读不出返回空串——空串永远配不上
    任何许可证，方向是收紧不是白送。

    为什么是序列号（实测决策②定形）：重装系统不改它 ⇒ "重装后同账号重新激活"对作者零摩擦；
    换机才变 ⇒ 换机要走运营侧重签，这正是绑定的意义。非 macOS 今天读不出（本通路只在
    mac 发布机上成立），如实空串，不假装覆盖。
    """
    global _cached_serial
    if _cached_serial is not None:
        return _cached_serial
    if sys.platform != "darwin":
        _cached_serial = ""
        return _cached_serial
    try:
        out = subprocess.run(
            ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
            capture_output=True, text=True, timeout=5,
            # 显式编码：`text=True` 不给 encoding 时用的是这台机器的默认编码（Windows 上是
            # cp1252，本机照不出来）。这一处今天走不到那条路（上面按 darwin 分过岔），
            # 但形状判据不看运行时——留一个不写的，下一次写的人就多一个可抄的错形状。
            encoding="utf-8", errors="replace",
        ).stdout
        match = _SERIAL_RE.search(out)
        _cached_serial = match.group(1) if match else ""
    except Exception:  # noqa: BLE001 - ioreg 挂了也是"读不出"，不许把主进程带崩
        _cached_serial = ""
    return _cached_serial


def _public_key_bytes() -> Optional[bytes]:
    if not LICENSE_PUBLIC_KEY_B64:
        return None
    try:
        raw = base64.b64decode(LICENSE_PUBLIC_KEY_B64, validate=True)
    except (binascii.Error, ValueError):
        return None
    return raw if len(raw) == 32 else None


def verify_payload(payload: dict, signature_b64: str) -> Tuple[bool, str]:
    """验签名本身（不查设备/到期——分开是为了让原因能一条条说）。"""
    raw_key = _public_key_bytes()
    if raw_key is None:
        return False, "许可公钥未配置（生产启用见 app/core/license.py 的 LICENSE_PUBLIC_KEY_B64 注释）"
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        Ed25519PublicKey.from_public_bytes(raw_key).verify(
            base64.b64decode(signature_b64, validate=True), canonical_payload_bytes(payload)
        )
        return True, ""
    except Exception:  # noqa: BLE001 - Ed25519 的失败面（签名坏/载荷被改/非法 base64）同族同处置
        return False, "签名校验失败（文件被改过，或不是这把公钥签发的）"


def plan_from_license() -> Tuple[SubscriptionPlan, str]:
    """读 `license.json` 并给出 (档位, 原因)。每一句原因都是给界面/作者看的（失败可见化）。

    ⚠️ 公钥未配置的检查必须在**读文件之前**（v4.13 实测教的：测试把"没配公钥却有许可证文件"
    的生产形状写进临时目录，第一版先解析文件、撞在 `verify_payload` 里才说"公钥未配置"——
    但文件形状不对时它先说"读不出可用的形状"，作者就去检查文件了，指错了要修的地方）。
    """
    if _public_key_bytes() is None:
        return SubscriptionPlan.FREE, "许可公钥未配置（生产启用见 app/core/license.py 的 LICENSE_PUBLIC_KEY_B64 注释）"
    path = license_path()
    if not path.is_file():
        return SubscriptionPlan.FREE, "没有许可证文件"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        payload = doc["payload"]
        signature = doc["signature"]
        version = int(payload["version"])
        plan = SubscriptionPlan(payload["plan"])
        device_in_license = str(payload["device_serial"])
        expires_raw = payload.get("expires_at")
    except Exception:  # noqa: BLE001 - 半截 JSON 与乱码同样是"这张证不成立"
        return SubscriptionPlan.FREE, "许可证文件读不出可用的形状"
    if version != LICENSE_VERSION:
        return SubscriptionPlan.FREE, f"许可证格式版本 {version} 不被当前程序认识"
    if plan == SubscriptionPlan.FREE:
        return SubscriptionPlan.FREE, "许可证本来就写着 free"
    ok, reason = verify_payload(payload, signature)
    if not ok:
        return SubscriptionPlan.FREE, reason
    this = device_serial()
    if not this:
        return SubscriptionPlan.FREE, "本机硬件序列号读不出，许可证无法核对设备"
    if device_in_license != this:
        return SubscriptionPlan.FREE, "许可证签给的设备不是本机"
    if expires_raw:
        try:
            expires = datetime.fromisoformat(str(expires_raw))
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > expires:
                return SubscriptionPlan.FREE, "许可证已过期"
        except ValueError:
            return SubscriptionPlan.FREE, "许可证的到期时间不是能认识的格式"
    return plan, f"许可证有效（签给 {payload.get('email', '未知持有人')}）"


def license_status() -> dict:
    """`GET /api/license` 的读数：档位 + 为什么。不含任何秘密，也不含邮箱全文（脱敏）。"""
    plan, reason = plan_from_license()
    email = ""
    try:
        doc = json.loads(license_path().read_text(encoding="utf-8"))
        email = str(doc["payload"].get("email", ""))
    except Exception:  # noqa: BLE001 - 状态端点不许因为文件坏而 500
        pass
    masked = (email[:2] + "***@" + email.split("@", 1)[1]) if "@" in email else ""
    return {
        "plan": plan.value,
        "reason": reason,
        "has_license_file": license_path().is_file(),
        "license_email": masked,
        "device_known": bool(device_serial()),
        "public_key_configured": _public_key_bytes() is not None,
    }

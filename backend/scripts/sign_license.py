"""给一台设备签一份离线许可——**运营侧动作**（作者把 `GET /api/license` 里的设备序列号发给你）。

流程（低频人工发货，与"工位买断"匹配；付费通路本身在第 4 步，这里不碰钱）：

    cd backend && uv run python scripts/sign_license.py \
        --key ~/secrets/andu_license_ed25519.pem \
        --email 作者邮箱 --device 设备序列号 --plan pro [--expires 2027-12-31] [--out license.json]

产物 `license.json` 发给作者放到 `~/.novelai/`（与 `model_config.json` 同目录）。

形状纪律：签名字节由 `app.core.license.canonical_payload_bytes` 定义——**签发与验签共用
同一个函数**，两边各写一遍 json.dumps 参数就是"同一张证在一台机器成立、另一台落回 FREE"
的成因。`email` 今天进签名载荷是运营侧的记录与吊销依据（桌面端没有外发账号体系，不参与
验签——诚实边界写在 license.py 的 docstring，第 4 步做账号时再强绑定）。
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.license import LICENSE_VERSION, canonical_payload_bytes  # noqa: E402
from app.schemas.payment import SubscriptionPlan  # noqa: E402


def sign(payload: dict, key_path: Path) -> dict:
    """私钥只在这里被读——读不到就报错退出，**不许有兜底**（没拿到私钥签出来的东西全是废证）。"""
    from cryptography.hazmat.primitives import serialization

    private = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    signature = private.sign(canonical_payload_bytes(payload))
    return {"payload": payload, "signature": base64.standard_b64encode(signature).decode("ascii")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="签发案头离线许可（运营侧）")
    parser.add_argument("--key", required=True, help="私钥 PEM 路径（gen_license_keys.py 的产物）")
    parser.add_argument("--email", required=True, help="作者邮箱（签发记录与吊销依据）")
    parser.add_argument("--device", required=True, help="设备序列号（界面上 GET /api/license 可读）")
    parser.add_argument("--plan", required=True, choices=["pro", "enterprise"])
    parser.add_argument("--expires", default=None, help="到期日 ISO（如 2027-12-31）；不给 = 不过期")
    parser.add_argument("--out", default="-", help="写到文件；缺省打印到 stdout")
    args = parser.parse_args(argv)

    if args.plan == SubscriptionPlan.FREE.value:  # 防御未来手滑加了 choice
        print("❌ free 不需要许可证", file=sys.stderr)
        return 2
    key_path = Path(args.key).expanduser()
    if not key_path.is_file():
        print(f"❌ 读不到私钥 {key_path}——没有私钥就没有签发，这里不做任何兜底", file=sys.stderr)
        return 1
    issued = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {
        "version": LICENSE_VERSION,
        "email": args.email,
        "device_serial": args.device,
        "plan": args.plan,
        "issued_at": issued,
        "expires_at": args.expires or None,
    }
    doc = sign(payload, key_path)
    text = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    if args.out == "-":
        sys.stdout.write(text)
    else:
        Path(args.out).expanduser().write_text(text, encoding="utf-8")
        print(f"✅ 已写 {args.out}——发给作者放进 ~/.novelai/ 即可", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

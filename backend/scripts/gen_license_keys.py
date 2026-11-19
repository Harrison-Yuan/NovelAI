"""生成 Ed25519 许可密钥对——**只在运营侧机器上跑一次**（上线次序第 3 步）。

私钥的去留是这个机制的全部意义：私钥进仓、进备份、或落到任何"客户端读得到"的地方，
"客户端能验签 = 客户端能自签发"就回来了（决策⑥连带后果②；判据 S2 在代码侧拦这条路，
这条命令在操作侧把门）。所以这里：

· 私钥写到 `--key-out` 指定的路径（默认 `./andu_license_ed25519.pem`，**立刻移到仓库外并备份**，
  脚本会把这条提醒打在输出里）；
· 只打印公钥——把那一行贴进 `app/core/license.py` 的 `LICENSE_PUBLIC_KEY_B64`（唯一产地，
  S1 数它的赋值次数），提交即"公钥随包"；
· 已存在的私钥文件**拒绝覆盖**：私钥丢了可以再签新的，但旧许可证会全体作废——
  覆盖不该是一条命令顺手发生的事。

用法（Python 只在本仓 venv 里跑）：

    cd backend && uv run python scripts/gen_license_keys.py --key-out ~/secrets/andu_license_ed25519.pem
"""

from __future__ import annotations

import argparse
import base64
import sys
from pathlib import Path

# 让 `from app...` 在 scripts/ 下直接可用（与 migrate_wechat_user.py 同法：脚本住在包里跑）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ed25519  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成案头离线许可的 Ed25519 密钥对（运营侧）")
    parser.add_argument("--key-out", required=True, help="私钥 PEM 写到这个路径（放仓库外！）")
    args = parser.parse_args(argv)

    key_path = Path(args.key_out).expanduser()
    if key_path.exists():
        print(f"❌ {key_path} 已存在——私钥不该被一条命令顺手覆盖。", file=sys.stderr)
        print("   要换钥匙请先人工归档旧私钥（旧许可证会随之作废），再删掉这个文件重跑。", file=sys.stderr)
        return 1
    key_path.parent.mkdir(parents=True, exist_ok=True)

    private = ed25519.Ed25519PrivateKey.generate()
    key_path.write_bytes(
        private.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    key_path.chmod(0o600)

    public_b64 = base64.standard_b64encode(
        private.public_key().public_bytes(
            encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
        )
    ).decode("ascii")

    print(f"✅ 私钥已写入 {key_path}（权限 600）——**备份到离线介质，然后确认它不在任何仓库/备份作品的位置**")
    print()
    print("把下面这一行贴进 backend/app/core/license.py 的 LICENSE_PUBLIC_KEY_B64（唯一产地），提交：")
    print()
    print(f'LICENSE_PUBLIC_KEY_B64 = "{public_b64}"')
    return 0


if __name__ == "__main__":
    sys.exit(main())

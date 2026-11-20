"""下载 cl100k_base.tiktoken 到项目 assets/bpe（多源尝试，运行一次即可）

背景：tiktoken 首次使用会从 openai CDN 下载 BPE 文件，国内网络经常失败。
本项目内置该文件后，agent 的 token 估算将完全离线、永不等待网络。

文件必须与官方 blob **字节级一致**（tiktoken 缓存会校验 SHA256）：
  expected sha256 = 223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7

下载策略（按序尝试）：
  1. 官方 blob —— curl（系统证书库）→ urllib 标准校验 → urllib 不校验
  2. jsdelivr npm JSON（国内可访问）—— 下载 tiktoken npm 包的
     encoders/cl100k_base.json 并转换为官方 .tiktoken 格式，再 SHA256 校验

运行：
    backend/.venv/bin/python scripts/fetch_cl100k_bpe.py

文件将保存到：backend/assets/bpe/cl100k_base.tiktoken (~1.7MB)
"""
import base64
import hashlib
import json
import shutil
import ssl
import subprocess
import sys
import urllib.request
from pathlib import Path

DEST = (
    Path(__file__).resolve().parent.parent
    / "backend" / "assets" / "bpe" / "cl100k_base.tiktoken"
)

# 官方 blob（tiktoken/load.py 源码确认）
OFFICIAL_URL = "https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken"
# jsdelivr npm 镜像（tiktoken npm 包，JSON 格式）
NPM_JSON_URL = "https://cdn.jsdelivr.net/npm/tiktoken@1.0.22/encoders/cl100k_base.json"

# tiktoken 对 cl100k_base 的 expected_hash（tiktoken_ext/openai_public.py 源码确认）
EXPECTED_SHA256 = "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"


def _check() -> bool:
    """严格校验：SHA256 必须与官方 expected_hash 完全一致"""
    if not DEST.exists():
        return False
    actual = hashlib.sha256(DEST.read_bytes()).hexdigest()
    ok = actual == EXPECTED_SHA256
    if not ok:
        print(f"      (SHA256 不匹配: {actual[:16]}…，文件无效)")
        DEST.unlink(missing_ok=True)
    return ok


def _download_curl(url: str) -> bool:
    print(f"    ① curl ...")
    try:
        r = subprocess.run(
            ["curl", "-sS", "-m", "90", "-L", "-o", str(DEST), url],
            capture_output=True,
            timeout=120,
        )
        if r.returncode == 0 and _check():
            return True
        if r.stderr:
            print(f"      (curl: {r.stderr.decode(errors='ignore').strip()[:120]})")
        DEST.unlink(missing_ok=True)
    except Exception as e:  # noqa: BLE001
        print(f"      (curl 异常: {e})")
    return False


def _download_urllib(url: str, verify: bool) -> bool:
    ctx = ssl.create_default_context() if verify else ssl._create_unverified_context()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60, context=ctx) as resp, open(
            DEST, "wb"
        ) as f:
            shutil.copyfileobj(resp, f)
        return _check()
    except Exception as e:  # noqa: BLE001
        print(f"      ({'标准校验' if verify else '不校验'}失败: {e})")
        DEST.unlink(missing_ok=True)
        return False


def _download_json_convert(url: str) -> bool:
    """jsdelivr npm JSON（bpe_ranks/special_tokens/pat_str）→ 官方 .tiktoken 格式

    官方格式每行：base64(token_bytes) rank（按 rank 升序，见 tiktoken/load.py
    load_tiktoken_bpe / dump_tiktoken_bpe）。转换后必须 SHA256 匹配官方文件。
    """
    print("    ② npm JSON 镜像 → 转换...")
    ctx = ssl._create_unverified_context()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=90, context=ctx) as resp:
            data = json.load(resp)
        items = [(bytes(t[0]), int(t[1])) for t in data["bpe_ranks"]]
        items.sort(key=lambda x: x[1])
        lines = [f"{base64.b64encode(tok).decode()} {rank}" for tok, rank in items]
        payload = ("\n".join(lines) + "\n").encode()
        DEST.write_bytes(payload)
        return _check()
    except Exception as e:  # noqa: BLE001
        print(f"      (JSON 镜像失败: {e})")
        DEST.unlink(missing_ok=True)
        return False


def main() -> int:
    DEST.parent.mkdir(parents=True, exist_ok=True)
    if _check():
        print(f"已存在有效文件，跳过: {DEST} ({DEST.stat().st_size} 字节)")
        return 0

    print(f"尝试官方源: {OFFICIAL_URL}")
    if (
        _download_curl(OFFICIAL_URL)
        or _download_urllib(OFFICIAL_URL, verify=True)
        or _download_urllib(OFFICIAL_URL, verify=False)
    ):
        print(f"✅ 下载成功: {DEST} ({DEST.stat().st_size} 字节)")
        return 0

    print(f"尝试 jsdelivr npm 镜像: {NPM_JSON_URL}")
    if _download_json_convert(NPM_JSON_URL):
        print(f"✅ 下载并转换成功: {DEST} ({DEST.stat().st_size} 字节)")
        return 0

    print(f"所有源均失败。请用浏览器/手机访问以下地址下载，"
          f"并放到: {DEST}")
    print(f"  {OFFICIAL_URL}")
    print(f"（SHA256 校验值: {EXPECTED_SHA256}）")
    return 1


if __name__ == "__main__":
    sys.exit(main())

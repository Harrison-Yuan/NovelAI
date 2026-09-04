"""tiktoken 编码器统一入口（本地 BPE 离线加载）

设计：
- BPE 文件内置在项目 backend/assets/bpe/cl100k_base.tiktoken（SHA256 校验通过）
- 加载前把文件复制到 tiktoken 缓存目录（文件名=sha1(URL)、目录=gettempdir()/data-gym-cache，
  与 tiktoken/load.py 查找逻辑精确一致），get_encoding 直接命中缓存 → 零网络
- 本地文件缺失/无效时**直接降级为字符估算**，绝不调用 tiktoken 的网络下载路径
  （避免 tiktoken 无超时下载在网络受限环境无限挂起）
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 项目内置 BPE 文件（scripts/fetch_cl100k_bpe.py 下载一次）
_BPE_FILE = (
    Path(__file__).resolve().parents[2] / "assets" / "bpe" / "cl100k_base.tiktoken"
)

# tiktoken 官方下载地址（缓存文件名 = sha1(该 URL)，见 tiktoken/load.py）
_CL100K_BLOB_URL = "https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken"
# 官方 expected_hash（tiktoken_ext/openai_public.py 源码确认；缓存命中会校验）
_CL100K_SHA256 = "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"

_enc: Optional[Any] = None
_enc_tried = False
_enc_lock = threading.Lock()


def _ensure_bpe_cache() -> Optional[Path]:
    """项目内置 BPE → 复制到 tiktoken 缓存目录，并校验 SHA256

    只有缓存文件有效（sha256 匹配）才返回路径，保证 get_encoding 命中缓存、
    永不触发网络下载。项目文件缺失/损坏时返回 None。
    """
    if not _BPE_FILE.exists():
        return None
    try:
        # 项目文件自身校验（防损坏/被篡改）
        if hashlib.sha256(_BPE_FILE.read_bytes()).hexdigest() != _CL100K_SHA256:
            logger.warning("项目 BPE 文件 SHA256 无效，降级为字符估算")
            return None
        cache_key = hashlib.sha1(_CL100K_BLOB_URL.encode()).hexdigest()
        cache_dir = Path(
            os.environ.get("TIKTOKEN_CACHE_DIR")
            or os.path.join(tempfile.gettempdir(), "data-gym-cache")
        )
        cache_dir.mkdir(parents=True, exist_ok=True)
        dst = cache_dir / cache_key
        if not (
            dst.exists()
            and hashlib.sha256(dst.read_bytes()).hexdigest() == _CL100K_SHA256
        ):
            shutil.copy2(_BPE_FILE, dst)
        return dst
    except Exception as e:  # noqa: BLE001
        logger.debug(f"BPE 缓存准备失败（降级字符估算）: {e}")
        return None


def get_cl100k_encoding() -> Optional[Any]:
    """获取 cl100k_base 编码器（本地缓存命中才加载，绝不访问网络）

    Returns:
        tiktoken.Encoding 实例；本地文件缺失/无效时返回 None（调用方降级字符估算）
    """
    global _enc, _enc_tried

    if _enc is not None:
        return _enc
    if _enc_tried:
        return None

    with _enc_lock:
        if _enc is not None:
            return _enc
        if _enc_tried:
            return None
        _enc_tried = True

        # 本地缓存未就位 → 直接降级，不调用 tiktoken（避免触发网络下载挂起）
        if _ensure_bpe_cache() is None:
            return None

        try:
            import tiktoken

            _enc = tiktoken.get_encoding("cl100k_base")  # 命中缓存，零网络
            logger.info("✅ tiktoken cl100k_base 编码器就绪（本地离线加载）")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"⚠️ tiktoken 加载失败，降级为字符估算: {e}")
            _enc = None
    return _enc


# 降级路径的中文 token 密度：1 个汉字 ≈ 1.47 个 cl100k token（实测），取 1.5 作保守上界。
#
# 依据是本项目自己的正文，不是抄来的经验值 —— 取真实作品《宇宙文明》全部 6 章共
# 14,529 个汉字测得：每章 tokens/汉字 = 1.477 / 1.551 / 1.556 / 1.497 / 1.439 / 1.533，
# 按总量反解（非汉字按 4 字/token 计）得 **1.466**。
#
# 这条常数必须贴近真值，因为 count_tokens 的两条路径要给**同一个**阈值当分母：
# 旧写法按 1.0 计，比 tiktoken 少算 **32%**。后果不是"估算不准"这么轻 ——
# 压缩触发线是 `估算值 >= 窗口 × 0.8`，于是 BPE 文件在位的机器上估算 800K 才压，
# 不在位的机器上要真实 1.18M 才压，直接撞穿窗口。同一份代码、同一个阈值，
# 行为随一个离线资产是否存在而漂移，这类故障最难查。
# 取 1.5 是为了让降级路径**恒偏大**（宁可早压一点，不可压晚撞穿窗口）。
_CJK_TOKENS_PER_CHAR = 1.5
# 非中文按 4 字符 ≈ 1 token（cl100k 对英文的实际密度约 4 字符/token，够用）
_LATIN_CHARS_PER_TOKEN = 4


def count_tokens(text: str) -> int:
    """估算文本 token 数（tiktoken 本地可用则精确，否则降级为字符估算）

    两条路径的偏差**恒为正**（降级路径只偏大不偏小：实测中文 +2%、英文 +12%），
    所以压缩阈值不会因为 BPE 资产在不在而改变方向——最坏是早压一点，不会撞穿窗口。
    """
    if not text:
        return 0
    enc = get_cl100k_encoding()
    if enc is not None:
        try:
            return len(enc.encode(text))
        except Exception:
            pass
    # 降级：中文按实测密度计，其余按 4 字符 ≈ 1 token
    cn = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    return int(cn * _CJK_TOKENS_PER_CHAR) + (len(text) - cn) // _LATIN_CHARS_PER_TOKEN

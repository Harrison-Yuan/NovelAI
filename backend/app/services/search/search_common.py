"""搜索体系共享工具：错误语义化 + 查询规范化 + 嵌入文本 token 截断 + 作品作用域

对齐 deepseek-harness session-query 的实践：
- 稳定错误码（closed union），区分"无结果"与"环境失败"，禁止把服务故障伪装成空结果
- 查询即数据：规范化（trim / 折叠空白 / 拒绝 NUL / 限制长度），保证索引查询可预测
- 嵌入输入按 token 截断（而非字符数），对齐模型 token 上限，避免字符截断破坏语义
"""

import hashlib
import re
from enum import Enum
from pathlib import Path
from typing import Optional

import tiktoken

from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ─────────────────────────────────────────────────────────────
# 错误码（closed union）
# ─────────────────────────────────────────────────────────────

class SearchErrorCode(str, Enum):
    """搜索体系稳定错误码。调用方按码路由，而非解析日志消息。"""

    # 嵌入/查询环境失败
    EMBEDDING_DISABLED = "EMBEDDING_DISABLED"
    EMBEDDING_API_KEY_MISSING = "EMBEDDING_API_KEY_MISSING"
    EMBEDDING_API_FAILED = "EMBEDDING_API_FAILED"
    EMBEDDING_DIMENSION_MISMATCH = "EMBEDDING_DIMENSION_MISMATCH"

    # 查询验证失败
    QUERY_EMPTY = "QUERY_EMPTY"
    QUERY_INVALID = "QUERY_INVALID"

    # 索引环境失败
    INDEX_EMPTY = "INDEX_EMPTY"
    INDEX_CORRUPT = "INDEX_CORRUPT"
    INDEX_STALE = "INDEX_STALE"
    INDEX_REBUILD_FAILED = "INDEX_REBUILD_FAILED"
    INDEX_DISABLED = "INDEX_DISABLED"

    # 存储失败
    STORE_IO_FAILED = "STORE_IO_FAILED"


class SearchError(Exception):
    """搜索环境失败（区别于"无结果"）。

    调用方应捕获此异常并降级/提示，而不是当作空结果返回给用户。
    """

    def __init__(self, code: SearchErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self) -> str:
        return f"[{self.code.value}] {self.message}"


# ─────────────────────────────────────────────────────────────
# 查询规范化（查询即数据）
# ─────────────────────────────────────────────────────────────

MAX_QUERY_LENGTH = 500


def normalize_query(query: Optional[str], max_length: int = MAX_QUERY_LENGTH) -> str:
    """规范化查询文本。

    规则：
    - 拒绝 NUL（QUERY_INVALID）
    - trim 并折叠连续空白
    - 空查询抛 QUERY_EMPTY
    - 超长截断到 max_length

    Args:
        query: 原始查询
        max_length: 查询最大长度

    Returns:
        规范化后的查询文本

    Raises:
        SearchError: QUERY_EMPTY / QUERY_INVALID
    """
    if query is None:
        raise SearchError(SearchErrorCode.QUERY_EMPTY, "查询不能为空")
    if not isinstance(query, str):
        raise SearchError(SearchErrorCode.QUERY_INVALID, "查询必须是文本")
    if "\x00" in query:
        raise SearchError(SearchErrorCode.QUERY_INVALID, "查询不能包含 NUL 字符")

    normalized = " ".join(query.split()).strip()
    if not normalized:
        raise SearchError(SearchErrorCode.QUERY_EMPTY, "查询必须包含非空白文本")
    if len(normalized) > max_length:
        normalized = normalized[:max_length]
    return normalized


# ─────────────────────────────────────────────────────────────
# 嵌入文本按 token 截断
# ─────────────────────────────────────────────────────────────

# OpenAI text-embedding-3 / ada-002 系列使用的 tokenizer
_EMBEDDING_TOKENIZER_NAME = "cl100k_base"

_tokenizer_cache: Optional[tiktoken.Encoding] = None


def _get_embedding_tokenizer() -> tiktoken.Encoding:
    global _tokenizer_cache
    if _tokenizer_cache is None:
        # tiktoken 下载无超时 → 走统一超时保护入口（搜索路径阻塞可接受一次等待）
        from app.llm.tokenizer_utils import get_cl100k_encoding
        enc = get_cl100k_encoding()
        if enc is None:
            raise RuntimeError("tiktoken 不可用（网络受限）")
        _tokenizer_cache = enc
    return _tokenizer_cache


def truncate_text_to_tokens(text: str, max_tokens: int = 8000) -> str:
    """按 token 上限截断嵌入输入（默认 8000，为 OpenAI 8191 上限预留余量）。

    中文在 cl100k_base 中约 1-2 token/字，字符数判断不可靠，
    因此超过安全字符预算时精确编码截断；tiktoken 保证解码结果字节完整。

    Args:
        text: 原始文本
        max_tokens: token 上限

    Returns:
        截断后的文本
    """
    if not text:
        return text

    # 字符数 × 2 ≤ 上限时（中文极端约 2 token/字）必然安全，跳过编码
    if len(text) * 2 <= max_tokens:
        return text

    try:
        encoding = _get_embedding_tokenizer()
        tokens = encoding.encode_ordinary(text)[:max_tokens]
        return encoding.decode(tokens)
    except Exception:
        # tokenizer 不可用时保守降级：按 2 字符/token 估
        logger.warning("tiktoken 不可用，退回字符截断")
        return text[: max_tokens // 2]


# ─────────────────────────────────────────────────────────────
# 作品作用域（派生索引的物理隔离键）
# ─────────────────────────────────────────────────────────────

_WORK_ID_SAFE_RE = re.compile(r"^[0-9A-Za-z_-]{1,32}$")


def resolve_work_scope(project_path: Path) -> str:
    """返回可直接用作文件名片段的"这部作品"标识。

    为什么需要它：派生索引（faiss / L1 实体库）放在全局 USER_DATA_DIR 下，
    而 chapter_id、L1 文件名这类键**只在单部作品内唯一**——每部作品的编号都从 1
    开始。全局共用一份库时，第二本书的 chapter_00001 会把第一本书的整段覆盖掉，
    搜索还会跨书串内容。所以全局库必须按作品分片。

    - 优先用 config.json 里的 work_id（稳定、与 Kuzu/DB 用的是同一个值）
    - 缺失或形态不合法时退回项目绝对路径的短哈希：不报错，但换目录就得重建
      （派生物可重建，符合"索引一律是缓存"的约定）
    """
    from app.services.project.project_manager import ProjectManager

    work_id = ProjectManager.get_work_id(Path(project_path))
    if work_id and _WORK_ID_SAFE_RE.match(work_id):
        return work_id

    digest = hashlib.sha1(
        str(Path(project_path).resolve()).encode("utf-8")
    ).hexdigest()[:12]
    logger.warning(
        f"作品缺少合法 work_id，派生索引改用路径哈希分片（重命名目录会触发重建）: {project_path}"
    )
    return f"p{digest}"


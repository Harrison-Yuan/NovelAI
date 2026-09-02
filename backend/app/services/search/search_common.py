"""检索共享工具：查询规范化 + 稳定错误码

对齐 deepseek-harness 的实践：
- 稳定错误码（closed union），区分"无结果"与"输入不合法"，禁止把空查询当成"书里没写过"
- 查询即数据：规范化（trim / 折叠空白 / 拒绝 NUL / 限制长度），保证检索行为可预测

这里曾经还有两块：按 token 截断嵌入输入、以及全局派生索引的作品分片键。
它们唯一的消费方是 L1 实体向量库，那条通道已摘除（详见 docs/data-sources.md §十一），
留着就是零调用方的死码。
"""

from enum import Enum
from typing import Optional


# ─────────────────────────────────────────────────────────────
# 错误码（closed union）
# ─────────────────────────────────────────────────────────────

class SearchErrorCode(str, Enum):
    """检索输入的稳定错误码。调用方按码路由，而非解析日志消息。"""

    QUERY_EMPTY = "QUERY_EMPTY"
    QUERY_INVALID = "QUERY_INVALID"


class SearchError(Exception):
    """检索输入不合法（区别于"没命中"）。

    没命中是正常结果：success=True、total=0。
    输入不合法才是失败：调用方应提示用户改查询，而不是显示"书里没有"。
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

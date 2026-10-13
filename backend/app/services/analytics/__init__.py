"""统计层：从盘上已有的事实源算出"作者到底做了什么"。

只有一个产地：`decisions`（作者决策的投影）。这一层**只读**：不新增存储、不修事件流、
不写任何文件（`docs/creation-scenarios.md` §6.1 末那两条欠账的下家就在这里）。
"""

from app.services.analytics.decisions import (
    AuthorDecisions,
    WriteRoots,
    bucket_of,
    compute_author_decisions,
    compute_decisions_from_facts,
    decisions_to_text,
    write_roots,
)

__all__ = [
    "AuthorDecisions",
    "WriteRoots",
    "bucket_of",
    "compute_author_decisions",
    "compute_decisions_from_facts",
    "decisions_to_text",
    "write_roots",
]

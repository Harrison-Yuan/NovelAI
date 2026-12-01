"""统计层：从盘上已有的事实源算出"作者到底做了什么、到底读没读"。

三个读数，原料都还是盘上那些事实（事件流 / 版本快照 / 被拒台账 / 内置知识库清单）：

· `decisions` —— 作者决策的投影（退回、撤回、作废、AI 稿失效三档、非章节写入落点）。
· `craft_loading` —— 工艺料装载的投影（动笔的那些轮读没读 `rules/`，见
  `docs/harness-alignment.md` §E6 第二刀·补）。
· `ledger_followthrough` —— 退回台账段的**疗效**投影（段在场时动有账的章之前读没读现文，
  见 `ARCHITECTURE.md` N64「没做①」）。

这一层**只读**：不新增存储、不修事件流、不写任何文件
（`docs/creation-scenarios.md` §6.1 末那两条欠账的下家就在这里）。
"""

from app.services.analytics.craft_loading import (
    CraftLoading,
    TurnRecord,
    compute_craft_loading,
    craft_loading_to_text,
    fold_turn,
)
from app.services.analytics.decisions import (
    AuthorDecisions,
    WriteRoots,
    bucket_of,
    compute_author_decisions,
    compute_decisions_from_facts,
    decisions_to_text,
    session_events,
    write_roots,
)
from app.services.analytics.ledger_followthrough import (
    LedgerEpisode,
    LedgerFollowthrough,
    compute_ledger_followthrough,
    ledger_followthrough_to_text,
)

__all__ = [
    "AuthorDecisions",
    "CraftLoading",
    "LedgerEpisode",
    "LedgerFollowthrough",
    "TurnRecord",
    "WriteRoots",
    "bucket_of",
    "compute_author_decisions",
    "compute_craft_loading",
    "compute_decisions_from_facts",
    "compute_ledger_followthrough",
    "craft_loading_to_text",
    "decisions_to_text",
    "fold_turn",
    "ledger_followthrough_to_text",
    "session_events",
    "write_roots",
]

"""作者那枚「同时保留本章 N 处待审改动」勾选框背后的授权凭据 —— 只住在事件流里，没有第二份存储。

这是 `docs/harness-alignment.md` §E5 第二半的两条不变量的落地（1 与 2）：

1. **授权是作者的一次显式动作，落在他那条消息上。** 前端在"发送"这一刻带一个布尔
   （开关**默认关闭** —— 默认开启等于把每一条消息都当成整批放行，
   那会把"作者没看 diff 就点头"变成常态），后端把它快照成一份 **授权记录**写进
   `user/message` 的 metadata。事件流由传输层写，**模型没有任何写事件流的工具**，
   所以这份记录它造不出来、也改不了（改等于改写已落盘的事件，违反 R1）。
2. **凭据一次性、绑轮次。** 这里靠的是两件已经存在的事实，不需要再造一个"已消费"表：
   · 快照里那份 **proposal_id 清单**就是"作者点开关那一刻他这一章悬着的改动" ——
     本轮里模型新提的改动不在这份清单上，因而落不了地（这正是"一次性"的实质：
     授权覆盖的是作者当时看见的那一批，不是"本轮我做的所有事"）；
   · 落地会把这些提案从 store 里消费掉，于是同一份凭据第二次来就是"这批已不在待审"
     （§E5 契约 5 的幂等）。

⇒ **一个在幻觉里认为"作者已经批准了"的模型，落不下任何一个字**：它只能调一个被拒绝的
工具，然后照实说。工具的参数面是**零**（连章节号都不收，见
`app/tools/atomic/proposal_landing_tool.py` 与 `tests/test_pending_landing.py` 的 T4），
所以它连"试着说服后端"的接口都没有。

⚠️ 一条登记着的残留风险（不假装它被消掉了，原文见 §E5「残留风险」）：这份凭据由
本机前端铸造，桌面进程理论上可被本机程序伪造。威胁模型是**误伤**（模型自作主张落盘），
不是**敌对本地进程**；默认关闭 + 绑轮次快照 + 范围锁死"作者当时打开那一章"
三条已经把误伤压到"作者这一轮真的在那一章上点过一次，而那一章的红绿块就摊在他眼前"。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import format_id, parse_id

logger = get_logger(__name__)

#: `user/message` metadata 里那份授权记录键名。写侧（传输层）与读侧（工具）共用这一个名字，
#: 各写一遍字符串就会长出两种拼法，而拼错的那一半永远是静默失效。
APPROVAL_KEY = "land_pending_approval"


def mint(project_path: Path, chapter_id: str) -> Dict[str, Any]:
    """快照"作者点开开关这一刻，这一章悬着哪些改动"。

    快照而不是旗标：只带一个 `true` 的凭据等于授权"本轮结束时这一章的所有待审项"，
    而模型完全可以在同一轮里再提一批他没见过 diff 的改动 —— 那批不该由这句话落地。

    没有待审项也照样铸一份（`hunks=0`）：那条路径的回执要说的是"这一章没有在审的改动"，
    而不是"你没授权"，两件事在作者听来完全不同。
    """
    from app.services.chapter.chapter_proposal import ChapterProposalStore

    chapter_no = parse_id(chapter_id) if chapter_id else None
    if chapter_no is None:
        return {}
    pending = ChapterProposalStore(Path(project_path)).list_pending(chapter_no)
    record = {
        "chapter_id": format_id(chapter_no),
        "chapter_no": chapter_no,
        "proposal_ids": [p.id for p in pending],
        "hunks": sum(len(p.hunks) for p in pending),
    }
    logger.info(
        f"🔑 授权快照铸成：第 {chapter_no} 章 {len(record['proposal_ids'])} 份提案 / "
        f"{record['hunks']} 处改动（{APPROVAL_KEY}）"
    )
    return record


def read(event_log) -> Optional[Dict[str, Any]]:
    """本轮那条作者消息带的授权记录；没有就回 None（**默认无授权**）。

    判据"什么算一条作者消息"沿用 `SessionEventLog._chat_events` 那一份，
    不在这里重算 —— 空正文、角色、seq 序都是它管的。
    """
    if event_log is None:
        return None
    try:
        last = event_log.last_user_message()
    except Exception as e:  # noqa: BLE001 读不出就当没授权，绝不能反过来当有授权
        logger.warning(f"⚠️ 授权记录读取失败（按未授权处理）: {e}")
        return None
    if not last:
        return None
    record = (last.get("metadata") or {}).get(APPROVAL_KEY)
    return record if isinstance(record, dict) else None


def describe(record: Optional[Dict[str, Any]]) -> str:
    """把凭据讲成一句人话（回执与日志共用，避免两处各拼一套措辞）。"""
    if not record:
        return "作者这一轮没有授权保留本章的待审改动"
    return (
        f"作者授权的是他按下发送那一刻第 {record.get('chapter_no')} 章的 "
        f"{len(record.get('proposal_ids') or [])} 份提案 / {record.get('hunks', 0)} 处改动"
    )


def approved_proposal_ids(record: Dict[str, Any]) -> List[str]:
    """这份授权覆盖的提案清单（顺序就是作者那一批的顺序）。"""
    ids = record.get("proposal_ids") or []
    return [str(i) for i in ids if isinstance(i, (str, int))]

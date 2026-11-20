"""质量债 —— 重算还会发现的同一件事（投影，不落盘）

**债的定义**：现在重读那一章的正文、跑一遍免费检查，仍然会发现它。不是"上次审计说过
一次"，也不是"记了几笔"。所以：

· 作者改掉那段 → 这条债**自动消失**，不需要 TTL、不需要谁去销账（与
  `chapter_proposal.rejected_review_note` 同一条取向：判据就是"这件事还成不成立"）；
· 盘上、内存里都没有债这张账。改造前它住在进程字典 `_ledgers` 里，既不是事实源也不是
  可重算投影 —— 同一本书重启两次，被告知的内容不同，那是律一禁的第三种东西；
· 因此**没有 provider 参数**：投影在结构上就调不动模型。轮内每次写章都叫一次 LLM 去
  "评估逻辑一致性"的那条链已删（判据是"回答里没有『无问题』就算有问题"，把模型的沉默
  当罪证，一次空返回就产出一条进 prompt 的假问题）。

只收**能机械判定**的三件事（AI 味用词/章末总结体、结构、节奏），它们都在
`checks.CHECKS` 里注册，与 `QualityDimension` 由封条对齐。跨章一致性（人物崩、伏笔忘收、
大纲脱节）不在这里 —— 那是两份来源对账，不是对一份正文的扫描，有自己的位置。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence, Tuple, Union

from app.core.logging_config import get_logger
from app.services.quality.checks import scan_body
from app.services.quality.types import IssueSeverity, QualityDimension

logger = get_logger(__name__)

# 债只报"作者即将往下写的那一段"：全书 2000 章都扫一遍既慢又没人看得完，
# 而远处那一章的 AI 味不是本轮该操心的事。
DEFAULT_LOOKBACK_CHAPTERS = 20

# 注入的条数上限。超出部分只报数量 —— "共 9 处，这里列 3 处"与"只有 3 处"
# 是两个事实，把被压掉的量说出口，模型才知道自己看到的不是全部。
MAX_ITEMS_IN_PROMPT = 3

# 低级发现（`IssueSeverity.LOW` 的定义就是"可忽略，仅记录"）不进债：
# 那只会把清单变成每轮都在喊的背景噪音，而噪音的下场是被无视。
DEBT_SEVERITIES = (IssueSeverity.HIGH, IssueSeverity.MEDIUM)


@dataclass(frozen=True)
class DebtItem:
    """一笔债 = 某一章的某一件事。"""

    chapter_no: int
    """不可变章节身份 —— 模型会拿它当下一步动作的依据。"""
    order: int
    """**本次读到的叙事位置**，不是身份：插过序章的书里它与 chapter_no 不必同向。
    只用于排序（离作者往下写的那条线越近越先报），不进任何存储。"""
    dimension: QualityDimension
    severity: IssueSeverity
    summary: str
    signature: str
    location: str = ""
    """发现落在哪一处（"章尾"等）。模型只知"章尾疑似总结体"而不知章尾在哪，就会去改开头。"""
    suggestion: str = ""

    @property
    def chapter_id(self) -> str:
        from app.services.chapter.chapter_identity import format_id

        return format_id(self.chapter_no)


@dataclass(frozen=True)
class QualityDebt:
    items: Tuple[DebtItem, ...] = ()
    chapters_scanned: int = 0

    @property
    def total(self) -> int:
        return len(self.items)


def compute_quality_debt_from_bodies(
    bodies: Sequence[Tuple[int, int, str]],
) -> QualityDebt:
    """(chapter_no, order, 正文) 清单 → 债。纯函数：不落盘、不调模型、与输入顺序无关。

    正文一律是**不含 H1 的 body**（调用方负责 `body_of`）：标题行不是稿件正文，
    拿它去数对话密度、判章末总结体都是假信号 —— 与 ¶N 寻址、提案 diff 同一份文本。
    """
    items: List[DebtItem] = []
    for chapter_no, order, body in bodies:
        if not (body or "").strip():
            continue
        for issue in scan_body(body):
            if issue.severity not in DEBT_SEVERITIES:
                continue
            items.append(
                DebtItem(
                    chapter_no=chapter_no,
                    order=order,
                    dimension=issue.dimension,
                    severity=issue.severity,
                    summary=issue.summary,
                    signature=issue.signature,
                    location=issue.location,
                    suggestion=issue.suggestion,
                )
            )

    # 同一章同一件事只留一笔（signature 就是"同一件事"的判据，与旧账本的键同含义、
    # 但不再计次）；排序键刻意不含输入顺序：打乱清单必须给出同一个结果。
    deduped = {(i.chapter_no, i.signature): i for i in items}
    ordered = sorted(deduped.values(), key=lambda i: (-i.order, i.signature))
    return QualityDebt(items=tuple(ordered), chapters_scanned=len(bodies))


def compute_quality_debt(
    project_path: Union[str, Path],
    *,
    lookback_chapters: int = DEFAULT_LOOKBACK_CHAPTERS,
) -> QualityDebt:
    """读最近 N 章正文现算债。清单与顺序取自 `l1_coverage.list_chapter_files`
    （章节身份与 order 的唯一口径），判据取自纯函数那一份。"""
    from app.services.chapter.chapter_text import body_of
    from app.services.summary.l1_coverage import list_chapter_files

    path = Path(project_path)
    chapters = sorted(list_chapter_files(path), key=lambda c: c["order"])
    if lookback_chapters > 0:
        chapters = chapters[-lookback_chapters:]

    bodies: List[Tuple[int, int, str]] = []
    for ch in chapters:
        try:
            text = ch["path"].read_text(encoding="utf-8")
        except OSError as e:  # 读不到就当没这一章：债的清单不许因为一个坏文件而整个失声
            logger.warning(f"⚠️ 质量投影跳过一章（读不出正文）: {ch['id']}, {e}")
            continue
        bodies.append((ch["chapter_no"], ch["order"], body_of(text)))

    return compute_quality_debt_from_bodies(bodies)


def debt_for_chapter(
    project_path: Union[str, Path, None], chapter_no: int
) -> List[DebtItem]:
    """刚写完的那一章现在有哪几笔债 —— 热路径唯一的读法（同样没有 provider）。

    读的是**盘上正文**而不是工具入参里那份字符串：闸门扣住时磁盘没动，评入参等于
    评一份还没落地的稿子；而 edit_file 只改一段，入参根本不是整章。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_text import body_of

    if not project_path:
        return []
    entry = chapter_utils.get_chapter(Path(project_path), chapter_no)
    if entry is None:
        return []
    try:
        text = entry.path.read_text(encoding="utf-8")
    except OSError as e:
        logger.warning(f"⚠️ 质量投影跳过一章（读不出正文）: {chapter_no}, {e}")
        return []

    debt = compute_quality_debt_from_bodies([(chapter_no, entry.order, body_of(text))])
    return list(debt.items)


def debt_to_prompt(debt: QualityDebt, limit: int = MAX_ITEMS_IN_PROMPT) -> str:
    """债 → 注入续写上下文的那段话。空债返回空串（稳态零 token，这是它能常驻的前提）。

    措辞里必须带**行动边界**：这些是正文里现在还在的东西，改那一段就够，
    不是"这一章要重写"。少了那句，模型会把整章推倒重来 —— 而那才是真正的损失：
    作者等着看的那版稿子被一次措辞不当的提示覆盖掉。
    """
    if not debt.items:
        return ""

    shown = debt.items[:limit]
    lines = [
        "## 质量待处理（按现稿重算，不是历史账）",
        "以下是这些章节的正文**现在仍然**触发机械检查的地方。改对应那一段即可，"
        "不要重写整章，也不要顺带调整别的段落：",
    ]
    for item in shown:
        where = f"{item.chapter_id}"
        # 位置也要给：模型拿到"章尾疑似总结体"却不知道章尾在哪，就会去改开头。
        place = f"（在{item.location}）" if item.location else ""
        detail = f"：{item.summary}" if item.summary else ""
        advice = f"（建议：{item.suggestion}）" if item.suggestion else ""
        lines.append(f"- {where}{place}{detail}{advice}")

    left = debt.total - len(shown)
    if left > 0:
        # 不指工具：全仓没有"把整张债清单摊给模型看"的工具（`deslop_chapter` 只出 AI 味
        # 那一族，且是单章）。指一个不存在的名字，模型就会去调一个调不通的工具。
        lines.append(f"- 另有 {left} 处（离往下写的那条线更远，先不列在这里）")
    return "\n".join(lines) + "\n"


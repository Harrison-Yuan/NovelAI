"""
质量闭环 — 机械检查（免费、可重算、纯函数）

每个维度一个纯函数，再由 `CHECKS` 注册表统一对外：`scan_body` 是质量债唯一的扫描入口。
注册表与 `QualityDimension` 之间由封条对齐（`test_every_dimension_has_an_implementing_check`）
—— 这个枚举曾有六个值，其中三个没有任何实现产地，读代码的人以为它们在跑。

不在这里的东西：**任何调用模型的检查**。轮内每次写章都叫一次 LLM 去"评估逻辑一致性"，
判据是"回答里没有『无问题』『一致』就算有问题"（把模型的沉默当罪证），产物进 prompt
却没有下家 —— 已删。跨章一致性属于两份来源对账，不是对一份正文的扫描，不住这里。
"""

from dataclasses import dataclass
from typing import Callable, List, Tuple

from app.core.logging_config import get_logger
from app.services.quality.types import (
    IssueSeverity,
    QualityDimension,
    QualityIssue,
)

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# 维度1: AI 味自检
# ═══════════════════════════════════════════════════════════

def check_ai_patterns(text: str) -> List[QualityIssue]:
    """AI 味自检（改稿提示，非 AI 来源判定）"""
    issues: List[QualityIssue] = []
    try:
        from app.tools.knowledge.deslop_tool import _scan_ai_patterns
        scan = _scan_ai_patterns(text)
        if scan["total_issues"] > 0:
            high = scan["severity_counts"]["high"]
            issues.append(QualityIssue(
                dimension=QualityDimension.AI_PATTERN,
                severity=IssueSeverity.HIGH if high > 0 else IssueSeverity.MEDIUM,
                summary=scan["summary"],
                detail=f"共{scan['total_issues']}处，高风险{high}处",
                suggestion="使用 deslop_chapter 工具检测并修复",
                signature=f"ai_pattern:{scan.get('signature', 'general')}",
            ))
            # 各具体问题
            # ⚠️ 两处字段名的坑，都踩过：
            # · `_scan_ai_patterns` 产出的是 `type`/`detail`/`severity`，**没有** `description`
            #   /`location`/`suggestion` —— 早先按那些键取，每条明细都是一句空话；
            # · signature 必须细到"这一个具体表现"。曾用 `ai_pattern:{kind}`，而"疑似AI味用词"
            #   这个 kind 下「仿佛」出现 3 次与「似乎」出现 2 次是**两件可分别改的事**，
            #   粗归并直接把后者吞掉 —— 少报比多报更难发现，因为它看起来一切正常。
            for item in scan.get("issues", []):
                kind = item.get("type", "unknown")
                detail = item.get("detail", "")
                issues.append(QualityIssue(
                    dimension=QualityDimension.AI_PATTERN,
                    severity=IssueSeverity.HIGH if item.get("severity") == "high" else IssueSeverity.LOW,
                    summary=f"{kind}：{detail}" if detail else kind,
                    suggestion=item.get("suggestion", ""),
                    signature=f"ai_pattern:{kind}:{detail}",
                ))
    except Exception as e:
        logger.debug(f"AI味自检失败: {e}")
    return issues


# ═══════════════════════════════════════════════════════════
# 维度2: 结构完整性检查
# ═══════════════════════════════════════════════════════════

def check_structural(text: str) -> List[QualityIssue]:
    """检查结构完整性（开头钩子/章尾总结/对话密度）"""
    issues: List[QualityIssue] = []

    body = text.strip()
    if body.startswith("#"):
        nl = body.find("\n\n")
        if nl > 0:
            body = body[nl + 2:]

    if not body.strip():
        return issues

    # 2a. 章尾是否总结式结尾
    last_150 = body[-150:].strip()
    summary_endings = [
        "终于明白", "终于理解", "一切尽在", "人生就是",
        "注定", "命运", "这一夜", "这一刻", "从今以后",
        "他不知道", "更大的风暴",
    ]
    for pattern in summary_endings:
        if pattern in last_150:
            issues.append(QualityIssue(
                dimension=QualityDimension.STRUCTURAL,
                severity=IssueSeverity.MEDIUM,
                summary=f"章尾疑似总结体「{pattern}...」",
                location="章尾",
                suggestion="用具体情节/对话收尾，避免总结性陈述",
                signature="structural:summary_ending",
            ))
            break

    # 2b. 对话密度检测
    total_lines = body.count("\n") + 1
    dialog_lines = sum(
        1 for line in body.split("\n")
        if line.strip().startswith(('"', '"', "「", "「"))
    )
    dialog_ratio = (dialog_lines / max(total_lines, 1)) * 100
    if dialog_ratio > 75 and total_lines > 20:
        issues.append(QualityIssue(
            dimension=QualityDimension.STRUCTURAL,
            severity=IssueSeverity.MEDIUM,
            summary=f"对话密度 {dialog_ratio:.0f}%（>75%，可能碎片化）",
            suggestion="适当插入叙述段落和环境描写",
            signature="structural:dialog_overload",
        ))

    return issues


# ═══════════════════════════════════════════════════════════
# 维度3: 节奏检测
# ═══════════════════════════════════════════════════════════

def check_rhythm(text: str) -> List[QualityIssue]:
    """检查节奏（连续长句/无对话段落）"""
    issues: List[QualityIssue] = []

    body = text.strip()
    if body.startswith("#"):
        nl = body.find("\n\n")
        if nl > 0:
            body = body[nl + 2:]

    if not body.strip():
        return issues

    # 3a. 连续长句
    sentences = [
        s.strip() for s in body.replace("！", "。").replace("？", "。").split("。")
        if s.strip()
    ]
    long_seq = 0
    max_long_seq = 0
    for s in sentences:
        if len(s) > 25:
            long_seq += 1
            max_long_seq = max(max_long_seq, long_seq)
        else:
            long_seq = 0

    if max_long_seq > 5:
        issues.append(QualityIssue(
            dimension=QualityDimension.RHYTHM,
            severity=IssueSeverity.LOW,
            summary=f"连续 {max_long_seq} 句长句(>25字)",
            suggestion="插入短句或对话调节节奏",
            signature="rhythm:long_sentence_chain",
        ))

    # 3b. 连续无对话段落
    lines = body.split("\n")
    no_dialog_seq = 0
    max_no_dialog = 0
    for line in lines:
        stripped = line.strip()
        if stripped and not any(
            stripped.startswith(c) for c in ('"', '"', "「", "「")
        ) and "说" not in stripped and "问" not in stripped:
            no_dialog_seq += 1
            max_no_dialog = max(max_no_dialog, no_dialog_seq)
        else:
            no_dialog_seq = 0

    if max_no_dialog > 8:
        issues.append(QualityIssue(
            dimension=QualityDimension.RHYTHM,
            severity=IssueSeverity.LOW,
            summary=f"连续 {max_no_dialog} 行无对话/动作",
            suggestion="插入对话或动作描写打破单调",
            signature="rhythm:no_dialog_stretch",
        ))

    return issues


# ═══════════════════════════════════════════════════════════
# 注册表：维度与实现的对应只在这一处
# ═══════════════════════════════════════════════════════════

@dataclass(frozen=True)
class Check:
    """一个维度 = 一个函数。加维度必须在这里注册，否则封条红
    （`QualityDimension` 与实现两套各说各话，就是本次要收掉的那笔欠账）。"""

    dimension: QualityDimension
    run: Callable[[str], List[QualityIssue]]


CHECKS: Tuple[Check, ...] = (
    Check(QualityDimension.AI_PATTERN, check_ai_patterns),
    Check(QualityDimension.STRUCTURAL, check_structural),
    Check(QualityDimension.RHYTHM, check_rhythm),
)


def scan_body(body: str) -> List[QualityIssue]:
    """对一份**正文**跑完全部机械检查。免费、无状态、可重算。

    调用方传 `body_of(text)`（不含 H1）：标题行不是稿件正文，拿它去数对话密度、
    判章尾总结体都是假信号。各检查函数里仍留着自剥标题的兜底，那是给
    `deslop_chapter` 这类直接吃整份文件的调用路径用的，不是第二把尺子。
    """
    found: List[QualityIssue] = []
    for check in CHECKS:
        found.extend(check.run(body))
    return found

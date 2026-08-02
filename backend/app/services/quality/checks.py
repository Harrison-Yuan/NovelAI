"""
质量闭环 — 质量检查实现

将 agent_node.py 的 _self_review 函数中的检查逻辑结构化，
每个检查维度一个纯函数。
"""

from typing import List, Optional

from app.core.logging_config import get_logger
from app.services.quality.types import (
    AuditResult,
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
            for item in scan.get("issues", []):
                issues.append(QualityIssue(
                    dimension=QualityDimension.AI_PATTERN,
                    severity=IssueSeverity.HIGH if item.get("severity") == "high" else IssueSeverity.LOW,
                    summary=item.get("description", ""),
                    location=item.get("location", ""),
                    suggestion=item.get("suggestion", ""),
                    signature=f"ai_pattern:{item.get('type', 'unknown')}",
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
# 维度4: LLM 逻辑一致度检查
# ═══════════════════════════════════════════════════════════

async def check_logical(text: str, llm_provider=None) -> List[QualityIssue]:
    """LLM 逻辑一致度检查（核心维度，需一次小 LLM 调用）"""
    issues: List[QualityIssue] = []
    if not llm_provider or len(text) < 200:
        return issues

    try:
        review_prompt = (
            "用1句话评估这段内容的逻辑一致性"
            "(角色行为/时间线/因果链):\n"
            f"{text[:1000]}"
        )
        response = await llm_provider.chat(
            messages=[{"role": "user", "content": review_prompt}],
            max_tokens=100,
        )
        result = (
            response.content
            if hasattr(response, "content")
            else str(response)
        ).strip()

        if result and "无问题" not in result and "一致" not in result:
            # 判断严重程度
            severity = IssueSeverity.MEDIUM
            if any(w in result for w in ["矛盾", "错误", "不一致"]):
                severity = IssueSeverity.HIGH

            issues.append(QualityIssue(
                dimension=QualityDimension.LOGICAL,
                severity=severity,
                summary=result[:200],
                suggestion="检查相关章节的角色动机和时间线",
                signature="logical:inconsistency",
            ))
    except Exception as e:
        logger.debug(f"逻辑检查失败: {e}")

    return issues


# ═══════════════════════════════════════════════════════════
# 综合审计入口
# ═══════════════════════════════════════════════════════════

async def audit_text(
    text: str,
    llm_provider=None,
    skip_logical: bool = False,
) -> AuditResult:
    """对文本执行全面质量审计

    Args:
        text: 待审计文本
        llm_provider: LLM 提供商（用于逻辑检查）
        skip_logical: 是否跳过 LLM 逻辑检查（节省开销）

    Returns:
        AuditResult
    """
    all_issues: List[QualityIssue] = []
    dims_checked: List[QualityDimension] = []

    # 规则维度（免费）
    ai_issues = check_ai_patterns(text)
    if ai_issues:
        all_issues.extend(ai_issues)
    dims_checked.append(QualityDimension.AI_PATTERN)

    structural_issues = check_structural(text)
    if structural_issues:
        all_issues.extend(structural_issues)
    dims_checked.append(QualityDimension.STRUCTURAL)

    rhythm_issues = check_rhythm(text)
    if rhythm_issues:
        all_issues.extend(rhythm_issues)
    dims_checked.append(QualityDimension.RHYTHM)

    # LLM 维度
    if not skip_logical:
        logical_issues = await check_logical(text, llm_provider)
        if logical_issues:
            all_issues.extend(logical_issues)
        dims_checked.append(QualityDimension.LOGICAL)

    # 汇总
    high_count = len([i for i in all_issues if i.severity in (
        IssueSeverity.HIGH, IssueSeverity.CRITICAL
    )])
    total_count = len(all_issues)

    if total_count == 0:
        summary = "质量良好，未发现问题"
    elif high_count == 0:
        # 🔥 报告带问题摘要（最多前 2 条），避免用户追问"什么问题"
        _DIM_CN = {
            "ai_pattern": "AI味",
            "structural": "结构",
            "rhythm": "节奏",
            "logical": "逻辑",
            "repetition": "重复",
            "consistency": "一致性",
        }
        _detail = "；".join(
            f"{_DIM_CN.get(i.dimension.value, i.dimension.value)}"
            f"{('[' + i.location + ']') if i.location else ''}: {i.summary[:24]}"
            for i in all_issues[:2] if i.summary.strip()
        )
        summary = f"发现 {total_count} 个低级问题（{_detail}），可忽略或选择性修复"
    else:
        summary = f"发现 {high_count} 个高风险问题（共 {total_count} 个）"

    score = max(0.0, 1.0 - (high_count * 0.2 + (total_count - high_count) * 0.05))
    passed = high_count == 0

    return AuditResult(
        dimensions_checked=dims_checked,
        issues=all_issues,
        passed=passed,
        summary=summary,
        score=score,
    )

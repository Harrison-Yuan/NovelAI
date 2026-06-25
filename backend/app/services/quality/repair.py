"""
质量闭环 — 修复策略

修复阶梯：PATCH → HEAVY_REPAIR → REPLAN → DEFER
"""

from __future__ import annotations

from typing import Optional

from app.core.logging_config import get_logger
from app.services.quality.types import (
    AuditResult,
    IssueSeverity,
    QualityDebtItem,
    QualityDebtLedger,
    QualityDimension,
    QualityIssue,
    RepairAction,
    RepairStrategy,
)

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# 修复策略判断
# ═══════════════════════════════════════════════════════════

def decide_repair(
    audit: AuditResult,
    chapter_order: int,
    attempt_count: int = 0,
) -> RepairAction:
    """根据审计结果决定修复策略

    阶梯规则：
    1. 首次: PATCH（局部补丁）
    2. 再次: HEAVY_REPAIR（整章重写）
    3. 三次以上: DEFER（暂存为质量债务）

    Args:
        audit: 审计结果
        chapter_order: 目标章节序号
        attempt_count: 已尝试修复次数

    Returns:
        RepairAction
    """
    issues = audit.high_issues

    if not issues:
        # 无高风险问题，无需修复
        return RepairAction(
            strategy=RepairStrategy.PATCH,
            target_chapter_order=chapter_order,
            issues=[],
        )

    if attempt_count <= 1:
        # 首次修复：局部补丁
        patch_instructions = _build_patch_instructions(issues)
        return RepairAction(
            strategy=RepairStrategy.PATCH,
            target_chapter_order=chapter_order,
            issues=issues,
            patch_instructions=patch_instructions,
            expected_rounds=min(len(issues) + 1, 3),
        )

    elif attempt_count <= 2:
        # 再次修复：整章重写
        return RepairAction(
            strategy=RepairStrategy.HEAVY_REPAIR,
            target_chapter_order=chapter_order,
            issues=issues,
            patch_instructions=_build_rewrite_instructions(issues),
            expected_rounds=2,
        )

    else:
        # 三次以上：暂存为质量债务
        return RepairAction(
            strategy=RepairStrategy.DEFER,
            target_chapter_order=chapter_order,
            issues=issues,
        )


def _build_patch_instructions(issues: list[QualityIssue]) -> str:
    """构建局部补丁指令"""
    lines = ["请修复以下问题（精准替换，不改无关内容）:"]
    for i, issue in enumerate(issues, 1):
        lines.append(f"\n{i}. [{issue.dimension.value}] {issue.summary}")
        if issue.location:
            lines.append(f"   位置: {issue.location}")
        if issue.suggestion:
            lines.append(f"   建议: {issue.suggestion}")
    return "\n".join(lines)


def _build_rewrite_instructions(issues: list[QualityIssue]) -> str:
    """构建整章重写指令"""
    lines = [
        "上次修复后问题依然存在，请整章重写。重点关注:",
    ]
    for issue in issues:
        lines.append(f"- [{issue.dimension.value}] {issue.summary}")
        if issue.suggestion:
            lines.append(f"  建议: {issue.suggestion}")
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════
# 质量债务管理
# ═══════════════════════════════════════════════════════════

_ledger: Optional[QualityDebtLedger] = None


def get_quality_ledger() -> QualityDebtLedger:
    """获取全局质量债务账本"""
    global _ledger
    if _ledger is None:
        _ledger = QualityDebtLedger()
    return _ledger


def reset_quality_ledger() -> None:
    """重置质量债务账本（测试用）"""
    global _ledger
    _ledger = None


def record_debt(
    chapter_order: int,
    issue: QualityIssue,
    timestamp: str = "",
) -> None:
    """记录一条质量债务"""
    from datetime import datetime
    ledger = get_quality_ledger()
    ledger.add(QualityDebtItem(
        chapter_order=chapter_order,
        timestamp=timestamp or datetime.now().isoformat(),
        issue_signature=issue.signature,
        summary=issue.summary,
        severity=issue.severity,
    ))
    logger.info(f"📋 质量债务记录: 第{chapter_order}章 - {issue.summary}")


def get_quality_debt_summary() -> str:
    """获取质量债务摘要（用于注入 system prompt）"""
    return get_quality_ledger().summary()

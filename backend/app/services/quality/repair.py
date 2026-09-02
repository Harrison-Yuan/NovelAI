"""
质量闭环 — 修复策略

修复阶梯：PATCH → HEAVY_REPAIR → REPLAN → DEFER
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional, Union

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
    chapter_no: int,
    attempt_count: int = 0,
) -> RepairAction:
    """根据审计结果决定修复策略

    阶梯规则：
    1. 首次: PATCH（局部补丁）
    2. 再次: HEAVY_REPAIR（整章重写）
    3. 三次以上: DEFER（暂存为质量债务）

    Args:
        audit: 审计结果
        chapter_no: 目标章节身份（不是"第几章"——修复动作要精确落到那一章）
        attempt_count: 已尝试修复次数

    Returns:
        RepairAction
    """
    issues = audit.high_issues

    if not issues:
        # 无高风险问题，无需修复
        return RepairAction(
            strategy=RepairStrategy.PATCH,
            target_chapter_no=chapter_no,
            issues=[],
        )

    if attempt_count <= 1:
        # 首次修复：局部补丁
        patch_instructions = _build_patch_instructions(issues)
        return RepairAction(
            strategy=RepairStrategy.PATCH,
            target_chapter_no=chapter_no,
            issues=issues,
            patch_instructions=patch_instructions,
            expected_rounds=min(len(issues) + 1, 3),
        )

    elif attempt_count <= 2:
        # 再次修复：整章重写
        return RepairAction(
            strategy=RepairStrategy.HEAVY_REPAIR,
            target_chapter_no=chapter_no,
            issues=issues,
            patch_instructions=_build_rewrite_instructions(issues),
            expected_rounds=2,
        )

    else:
        # 三次以上：暂存为质量债务
        return RepairAction(
            strategy=RepairStrategy.DEFER,
            target_chapter_no=chapter_no,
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

# 按作品分账：一个进程同时服务多部作品（多窗口共享同一个后端），
# 只有一份全局账本会把 A 书的质量问题端给 B 书的 prompt。
_ledgers: Dict[str, QualityDebtLedger] = {}


def _scope(project_path: Union[str, Path]) -> str:
    from pathlib import Path

    return str(Path(project_path).resolve())


def get_quality_ledger(project_path: Union[str, Path]) -> QualityDebtLedger:
    """获取（并懒创建）这部作品的质量债务账本"""
    scope = _scope(project_path)
    ledger = _ledgers.get(scope)
    if ledger is None:
        ledger = QualityDebtLedger()
        _ledgers[scope] = ledger
    return ledger


def reset_quality_ledger(project_path: Optional[Union[str, Path]] = None) -> None:
    """重置质量债务账本（不传路径 = 全部清空，测试用）"""
    if project_path is None:
        _ledgers.clear()
        return
    _ledgers.pop(_scope(project_path), None)


def record_debt(
    project_path: Union[str, Path],
    chapter_no: int,
    issue: QualityIssue,
    timestamp: str = "",
) -> None:
    """记录一条质量债务"""
    from datetime import datetime

    ledger = get_quality_ledger(project_path)
    ledger.add(QualityDebtItem(
        chapter_no=chapter_no,
        timestamp=timestamp or datetime.now().isoformat(),
        issue_signature=issue.signature,
        summary=issue.summary,
        severity=issue.severity,
    ))
    logger.info(f"📋 质量债务记录: 章节 {chapter_no} - {issue.summary}")


def get_quality_debt_summary(project_path: Union[str, Path]) -> str:
    """获取质量债务摘要（用于注入 system prompt）"""
    return get_quality_ledger(project_path).summary()

"""
质量闭环 — 统一入口

从"生成即完成"升级为"生成 → 审计 → 修复 → 债务追踪"的完整链条。
"""

from app.services.quality.checks import audit_text
from app.services.quality.repair import (
    decide_repair,
    record_debt,
    get_quality_ledger,
    get_quality_debt_summary,
    reset_quality_ledger,
)
from app.services.quality.types import (
    AuditResult,
    IssueSeverity,
    QualityDimension,
    QualityIssue,
    RepairAction,
    RepairStrategy,
)

__all__ = [
    "audit_text",
    "decide_repair",
    "record_debt",
    "get_quality_ledger",
    "get_quality_debt_summary",
    "reset_quality_ledger",
    "AuditResult",
    "IssueSeverity",
    "QualityDimension",
    "QualityIssue",
    "RepairAction",
    "RepairStrategy",
]

"""
质量闭环 — 统一入口

形状：**发现 → 债（投影）→ 注入**。没有"账本"，也没有"自动修复阶梯"：
前者曾住在进程字典里（重启即忘、同一本书两次被告知的内容不同），后者零生产调用方。
债的定义是"现在重算还会发现它"，所以它是可重算的投影，不是需要销的账。
"""

from app.services.quality.checks import CHECKS, Check, scan_body
from app.services.quality.debt import (
    QualityDebt,
    DebtItem,
    compute_quality_debt,
    compute_quality_debt_from_bodies,
    debt_for_chapter,
    debt_to_prompt,
)
from app.services.quality.types import (
    IssueSeverity,
    QualityDimension,
    QualityIssue,
)

__all__ = [
    "CHECKS",
    "Check",
    "scan_body",
    "QualityDebt",
    "DebtItem",
    "compute_quality_debt",
    "compute_quality_debt_from_bodies",
    "debt_for_chapter",
    "debt_to_prompt",
    "IssueSeverity",
    "QualityDimension",
    "QualityIssue",
]

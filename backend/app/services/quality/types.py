"""
质量闭环 — 类型定义

只留**有产地的**类型：`QualityDimension` 的每一个值都必须被 `checks.CHECKS` 注册，
这条对齐由封条（`test_every_dimension_has_an_implementing_check`）而不是由记忆维持。

删掉的两组东西，各自记一句为什么，免得下一个人再把它们补回来：

· `LOGICAL` / `REPETITION` / `CONSISTENCY` 三个枚举值**没有任何检查函数产出**
  （§八.6 登记过：读代码的人会以为一致性检查存在，而它从未存在）。跨章一致性是两份
  来源对账，不是对一份正文的扫描，它该在自己的模块里带着实现出生，而不是住在枚举里占位。
· `AuditResult` / `RepairAction` / `RepairStrategy` / `QualityDebtLedger`：分别是
  "评错了对象的收尾审计"、"零生产调用方的修复阶梯"、"进程内的那本债账"的形状。
  它们不是被"暂时停用"，是**没有下家**——留着就是让代码读起来像有一条闭合的环。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# ═══════════════════════════════════════════════════════════
# 质量检查维度（与 checks.CHECKS 一一对应）
# ═══════════════════════════════════════════════════════════

class QualityDimension(str, Enum):
    """能用一次免费扫描判定的维度。加一个值就必须注册一个检查函数。"""

    AI_PATTERN = "ai_pattern"      # AI 味用词/句式（改稿提示，不是 AI 来源判定）
    STRUCTURAL = "structural"      # 结构（章尾总结体、对话密度失衡）
    RHYTHM = "rhythm"              # 节奏（连排长句、长时间无对话/动作）


class IssueSeverity(str, Enum):
    """三档，每档都有产地：LOW 只报不进债，MEDIUM/HIGH 进债。"""

    LOW = "low"          # 可忽略：提一句，不占债的额度
    MEDIUM = "medium"    # 建议修
    HIGH = "high"        # 该修


# ═══════════════════════════════════════════════════════════
# 单次发现
# ═══════════════════════════════════════════════════════════

@dataclass(frozen=True)
class QualityIssue:
    """一个检查对一份正文的一次发现。

    frozen 不是装饰：它会被投影拿去按 `signature` 归并、按 severity 过滤，
    可变的话"同一件事"就可能在一次计算里变成两件事。
    """

    dimension: QualityDimension
    severity: IssueSeverity
    summary: str                 # 问题概述（一句话）
    detail: str = ""             # 详细描述
    location: str = ""           # 问题位置（如"章尾"）
    suggestion: str = ""         # 修复建议
    signature: str = ""          # "同一件事"的判据（归并同类用它，不是计数）

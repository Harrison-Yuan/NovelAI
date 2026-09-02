"""
质量闭环 — 类型定义

审计维度 + 修复策略 + 质量债务 的统一类型。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


# ═══════════════════════════════════════════════════════════
# 质量检查维度
# ═══════════════════════════════════════════════════════════

class QualityDimension(str, Enum):
    """质量检查维度"""
    AI_PATTERN = "ai_pattern"              # AI 味自检（改稿提示）
    STRUCTURAL = "structural"              # 结构完整性（开头钩子/章尾总结/对话密度）
    RHYTHM = "rhythm"                      # 节奏（长句/无对话段落）
    LOGICAL = "logical"                    # 逻辑一致度（角色行为/时间线/因果链）
    REPETITION = "repetition"              # 重复控制
    CONSISTENCY = "consistency"            # 前后一致性（角色/设定/世界观）


class IssueSeverity(str, Enum):
    """问题严重级别"""
    LOW = "low"           # 可忽略，仅记录
    MEDIUM = "medium"     # 建议修复，不影响可读性
    HIGH = "high"         # 必须修复，影响阅读体验
    CRITICAL = "critical" # 致命问题，需整章重写


# ═══════════════════════════════════════════════════════════
# 质量检查结果
# ═══════════════════════════════════════════════════════════

@dataclass
class QualityIssue:
    """单个质量问题"""
    dimension: QualityDimension
    severity: IssueSeverity
    summary: str                          # 问题概述（一句话）
    detail: str = ""                      # 详细描述
    location: str = ""                    # 问题位置（如"第3段"、"章尾"）
    suggestion: str = ""                  # 修复建议
    signature: str = ""                   # 问题签名（用于归并同类问题）


@dataclass
class AuditResult:
    """单次审计结果"""
    dimensions_checked: List[QualityDimension]
    issues: List[QualityIssue]            # 发现的全部问题
    passed: bool                          # True = 无 high/critical 问题
    summary: str = ""                     # 总体评价（一句话）
    score: float = 1.0                    # 质量评分 0.0-1.0

    @property
    def high_issues(self) -> List[QualityIssue]:
        return [i for i in self.issues if i.severity in (IssueSeverity.HIGH, IssueSeverity.CRITICAL)]

    @property
    def fixable(self) -> bool:
        """是否可自动修复"""
        return len(self.high_issues) <= 3  # 超出 3 个高风险问题需人工介入


# ═══════════════════════════════════════════════════════════
# 修复策略
# ═══════════════════════════════════════════════════════════

class RepairStrategy(str, Enum):
    """修复策略阶梯"""
    PATCH = "patch"                    # 局部补丁（edit_file）
    HEAVY_REPAIR = "heavy_repair"      # 整章重写（write_file + extract）
    REPLAN = "replan"                  # 重新规划（影响后续章节）
    DEFER = "defer"                    # 暂存为质量债务


@dataclass
class RepairAction:
    """一次修复操作"""
    strategy: RepairStrategy
    target_chapter_no: int             # 目标章节身份（chapter_no，不是第几章）
    issues: List[QualityIssue]         # 要修复的问题
    patch_content: str = ""            # patch 的内容（仅 PATCH 策略）
    patch_instructions: str = ""       # 修复指令（给 LLM 参考）
    expected_rounds: int = 1           # 预计工具调用轮次


# ═══════════════════════════════════════════════════════════
# 质量债务
# ═══════════════════════════════════════════════════════════

@dataclass
class QualityDebtItem:
    """单条质量债务"""
    chapter_no: int                    # 不可变章节身份
    timestamp: str
    issue_signature: str               # 问题签名
    summary: str                       # 问题描述
    severity: IssueSeverity
    attempt_count: int = 0             # 已尝试修复次数
    repair_strategies_tried: List[RepairStrategy] = field(default_factory=list)


@dataclass
class QualityDebtLedger:
    """质量债务账本"""
    debts: Dict[str, QualityDebtItem] = field(default_factory=dict)
    """key = f'{chapter_no}:{issue_signature}'"""

    def add(self, item: QualityDebtItem) -> None:
        key = f"{item.chapter_no}:{item.issue_signature}"
        if key in self.debts:
            self.debts[key].attempt_count += 1
        else:
            self.debts[key] = item

    def get_pending(self) -> List[QualityDebtItem]:
        return [d for d in self.debts.values() if d.attempt_count < 3]

    def summary(self) -> str:
        """待回收债务（注入 system prompt）。

        条目里给的是 chapter_no 的规范形态，不是"第几章"：这段文字会被模型
        当作下一步动作的依据，而"第 N 章"在删过章的书里指不到它原本那一章。
        """
        from app.services.chapter.chapter_identity import format_id

        pending = self.get_pending()
        if not pending:
            return ""
        lines = ["## 质量待回收"]
        for d in pending:
            lines.append(
                f"- {format_id(d.chapter_no)}: {d.summary} "
                f"({d.severity.value}, 已尝试{d.attempt_count}次)"
            )
        return "\n".join(lines)

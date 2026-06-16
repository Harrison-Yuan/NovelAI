"""
WritingSpec — 网文章节写作规格（结构化生成约束）

设计原则：
- 结构化约束替代自然语言 instruction
- 全部可选字段（除 Layer 0 基础元信息），由 Supervisor 按需填充
- 四层约束：基础元信息 → 叙事锚点 → 网文机制 → 文字参数
"""

from __future__ import annotations

import re
from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field


# ==================== WritingSpec 四层结构 ====================

class NarrativeAnchors(BaseModel):
    """Layer 1：叙事锚点（强约束，填了就必须遵守）"""

    # 衔接锚（续写/正文模式必须设置）
    tail_text: Optional[str] = Field(
        default=None,
        description="上章最后约500字，用于精确衔接（draft 模式必须提供）"
    )
    chapter_outline: Optional[str] = Field(
        default=None,
        description="本章已审核细纲（draft 模式必须提供；缺失则 PreFlight 阻断）"
    )

    # 人物锚（在 instruction 中出现的角色，系统自动锁定档案）
    locked_characters: List[str] = Field(
        default_factory=list,
        description="必须出场且性格/称谓/战力不可变的角色（系统自动从档案精确注入）"
    )
    absent_characters: List[str] = Field(
        default_factory=list,
        description="绝对不能出场的角色（已死亡/不在此地/剧情红线）"
    )

    # 剧情锚
    must_events: List[str] = Field(
        default_factory=list,
        description="本章必须发生的剧情点（如：主角突破金丹期）"
    )
    must_not_events: List[str] = Field(
        default_factory=list,
        description="本章禁止发生的事件（逻辑红线，如：主角被击败）"
    )


class WebNovelStyle(BaseModel):
    """Layer 2：网文机制（软约束，提升爽感的参数）"""

    chapter_type: Optional[Literal[
        "战斗", "日常", "阴谋/布局", "情感", "世界观展示",
        "转折/爆发", "伏笔埋设", "伏笔回收", "结局/收尾"
    ]] = Field(
        default=None,
        description="章节结构类型，影响整体节奏"
    )

    climax_type: Optional[Literal[
        "装逼打脸", "实力突破", "逆境翻盘", "真相揭露",
        "情感爆发", "无双碾压", "温情治愈", "悬念钩子"
    ]] = Field(
        default=None,
        description="爽点类型（网文核心驱动力，影响高潮设计）"
    )

    tone: Optional[Literal[
        "紧张刺激", "轻松欢快", "沉重悲壮", "热血燃情",
        "温馨治愈", "阴谋诡谲", "浪漫甜蜜"
    ]] = Field(
        default=None,
        description="情绪基调，影响用词和节奏"
    )

    ending_hook: Optional[Literal[
        "悬念未解", "突发危机", "身份揭露", "意外相遇", "无钩子"
    ]] = Field(
        default=None,
        description="结尾钩子类型（留人利器，影响下章期待感）"
    )

    has_power_up: bool = Field(
        default=False,
        description="是否涉及战力突破（True 时触发战力系统一致性检查）"
    )


class WritingSpec(BaseModel):
    """
    网文章节写作规格 — 四层约束

    Layer 0: 基础元信息（必填）
    Layer 1: 叙事锚点（强约束）
    Layer 2: 网文机制（软约束）
    Layer 3: 文字参数（最弱，允许浮动）
    """

    # --- Layer 0: 基础元信息 ---
    chapter_order: int = Field(..., description="章节序号")
    chapter_id: str = Field(..., description="章节ID，如 chapter_00203")
    content_type: Literal["outline", "draft", "polish"] = Field(
        ..., description="内容类型"
    )

    # --- Layer 1: 叙事锚点 ---
    anchors: NarrativeAnchors = Field(
        default_factory=NarrativeAnchors,
        description="叙事锚点（强约束）"
    )

    # --- Layer 2: 网文机制 ---
    style: WebNovelStyle = Field(
        default_factory=WebNovelStyle,
        description="网文风格参数（软约束）"
    )

    # --- Layer 3: 文字参数 ---
    target_word_count: int = Field(
        default=3000,
        description="目标字数"
    )
    word_count_flex: float = Field(
        default=0.25,
        description="字数弹性比例（±25%，网文允许）"
    )
    pov_character: Optional[str] = Field(
        default=None,
        description="主视角人物（默认跟随主角）"
    )

    @property
    def word_count_min(self) -> int:
        return int(self.target_word_count * (1 - self.word_count_flex))

    @property
    def word_count_max(self) -> int:
        return int(self.target_word_count * (1 + self.word_count_flex))

    def to_prompt_block(self) -> str:
        """生成注入 Ghostwriter prompt 的结构化约束区块"""
        lines = []

        # 强约束区（必须遵守）
        hard_constraints = []
        if self.anchors.locked_characters:
            hard_constraints.append(
                f"- 必须出场角色：{'、'.join(self.anchors.locked_characters)}（性格/称谓/战力见档案，不可篡改）"
            )
        if self.anchors.absent_characters:
            hard_constraints.append(
                f"- 禁止出场：{'、'.join(self.anchors.absent_characters)}"
            )
        if self.anchors.must_events:
            for evt in self.anchors.must_events:
                hard_constraints.append(f"- 必须发生：{evt}")
        if self.anchors.must_not_events:
            for evt in self.anchors.must_not_events:
                hard_constraints.append(f"- 禁止发生：{evt}")

        if hard_constraints:
            lines.append("## ✅ 本章必须约束（严格遵守，不可违反）")
            lines.extend(hard_constraints)

        # 软约束区（尽量满足）
        soft_constraints = []
        if self.style.chapter_type:
            soft_constraints.append(f"- 章节类型：{self.style.chapter_type}")
        if self.style.climax_type:
            soft_constraints.append(f"- 爽点目标：{self.style.climax_type}")
        if self.style.tone:
            soft_constraints.append(f"- 情绪基调：{self.style.tone}")
        if self.style.ending_hook and self.style.ending_hook != "无钩子":
            soft_constraints.append(f"- 结尾钩子：{self.style.ending_hook}")
        if self.style.has_power_up:
            soft_constraints.append("- ⚡ 本章涉及战力突破，请确保突破过程合理且符合力量体系设定")

        if soft_constraints:
            if lines:
                lines.append("")
            lines.append("## 🎯 网文风格参数（尽量满足）")
            lines.extend(soft_constraints)

        # 字数目标
        if lines:
            lines.append("")
        lines.append(
            f"## 📏 字数目标\n"
            f"目标 {self.target_word_count} 字"
            f"（允许 ±{int(self.word_count_flex * 100)}%，"
            f"即 {self.word_count_min}-{self.word_count_max} 字均可接受）"
        )

        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WritingSpec":
        return cls(**data)

    @classmethod
    def from_supervisor_decision(
        cls,
        chapter_id: str,
        chapter_order: int,
        content_type: str,
        decision_dict: Dict[str, Any],
    ) -> "WritingSpec":
        """从 SupervisorDecision 的附加字段构建 WritingSpec"""
        writing_spec_data = decision_dict.get("writing_spec") or {}
        if isinstance(writing_spec_data, dict):
            writing_spec_data.setdefault("chapter_id", chapter_id)
            writing_spec_data.setdefault("chapter_order", chapter_order)
            writing_spec_data.setdefault("content_type", content_type)
            return cls(**writing_spec_data)
        # 如果没有 writing_spec，构建最小规格
        return cls(
            chapter_id=chapter_id,
            chapter_order=chapter_order,
            content_type=content_type,  # type: ignore[arg-type]
        )


# ==================== PreFlight 规则表 ====================

class PreflightResult(BaseModel):
    """PreFlight 检查结果"""
    passed: bool
    block_reason: Optional[str] = None     # BLOCK 失败原因
    recoverable: bool = True               # Supervisor 可否选择跳过
    warnings: List[str] = Field(default_factory=list)
    auto_fetched: List[str] = Field(default_factory=list)


# 分场景规则：BLOCK / WARN / AUTO
PREFLIGHT_RULES: Dict[str, Dict[str, List[str]]] = {
    "outline": {
        "BLOCK": [],
        "WARN":  ["novel_outline"],
        "AUTO":  ["world_bible_characters", "world_settings"],
    },
    "draft": {
        "BLOCK": [
            "chapter_outline_approved",   # 细纲必须已审核（用户已确认）
            "latest_chapter_tail",        # 上章尾部（续写断裂无法接受）
        ],
        "WARN":  ["world_bible_characters"],
        "AUTO":  ["world_settings", "active_conflicts"],
    },
    "polish": {
        "BLOCK": ["draft_scratchpad"],
        "WARN":  ["world_settings"],
        "AUTO":  [],
    },
    "consistency_check": {
        "BLOCK": ["world_bible_characters"],
        "WARN":  ["prev_chapters_l1"],
        "AUTO":  ["plot_events", "world_settings"],
    },
}

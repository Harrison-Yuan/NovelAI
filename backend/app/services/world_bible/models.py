"""
World Bible 数据模型 - 与 L1 提取字段统一

统一的创作数据结构，用于 Agent 读写的"世界圣经"

文件结构：
├── meta.json           # 元数据
├── world.json          # 世界设定（L1 concepts 直接填充）
├── entities.json       # 实体库（L1 entities 直接填充）
├── relations.json      # 关系图谱（L1 relations 直接填充）
├── timeline.json       # 时间线/大纲（L2+ 聚合填充）
├── state.json          # 当前状态快照
├── hooks.json          # 伏笔追踪（L1 open_loops + conflicts）
└── style.json          # 文风配置（L1 style_features）

字段设计原则：
- 与 L1 提取模型保持一致，支持直接追加
- 新增聚合时需要的字段（如 chapter_num）
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


# ==================== 枚举类型 ====================

class DataSource(str, Enum):
    """数据来源"""
    EXTRACTION = "extraction"  # 从现有作品提取
    CREATION = "creation"      # Agent 创作生成
    MANUAL = "manual"          # 用户手动编辑


# ==================== Meta 元数据 ====================

class WorldBibleMeta(BaseModel):
    """元数据"""
    project_id: str = Field(..., description="项目ID")
    version: str = Field(default="1.0", description="数据版本")
    latest_chapter: int = Field(default=0, description="最新章节号")
    source: DataSource = Field(default=DataSource.EXTRACTION, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


# ==================== Entity 实体（与 L1 统一）====================

class Entity(BaseModel):
    """
    实体模型 - 与 L1 extraction_models.Entity 完全一致
    
    L1 字段：name, type, description
    """
    name: str = Field(..., description="实体名称")
    type: str = Field(default="人物", description="实体类型（Person/Item/Location/Organization）")
    description: str = Field(default="", description="描述")
    # 聚合时补充的字段
    importance: int = Field(default=5, ge=1, le=10, description="重要性 [1-10]")
    first_appearance: Optional[int] = Field(default=None, description="首次出场章节")
    appearances: int = Field(default=1, description="出现次数（聚合时累计）")


class Entities(BaseModel):
    """实体库 - L1 entities 直接追加"""
    items: List[Entity] = Field(default_factory=list, description="实体列表")


# ==================== Relation 关系（与 L1 统一）====================

class Relation(BaseModel):
    """
    关系模型 - 与 L1 extraction_models.Relation 一致
    
    L1 字段：source, target, type, sentiment, event_id
    """
    source: str = Field(..., description="关系起点（实体名）")
    target: str = Field(..., description="关系终点（实体名）")
    type: str = Field(..., description="关系类型（如：师徒、战斗、对话、互动等）")
    sentiment: float = Field(default=0.0, ge=-1.0, le=1.0, description="情感倾向 [-1.0, 1.0]")
    event_id: Optional[str] = Field(default=None, description="相关事件ID")
    # 聚合时补充的字段
    chapter_num: Optional[int] = Field(default=None, description="发生章节")
    frequency: int = Field(default=1, description="出现频率（聚合时累计）")


class Relations(BaseModel):
    """关系图谱 - L1 relations 直接追加"""
    edges: List[Relation] = Field(default_factory=list, description="关系边列表")


# ==================== Concept 概念/设定（与 L1 统一）====================

class Concept(BaseModel):
    """
    概念模型 - 与 L1 extraction_models.Concept 完全一致
    
    L1 字段：name, category, description, importance
    """
    name: str = Field(..., description="概念名称")
    category: str = Field(..., description="分类：等级体系/空间地理/势力组织/种族物种/物品装备/能力系统/自然法则/历史时代/其他")
    description: str = Field(..., description="描述")
    importance: int = Field(default=5, ge=1, le=10, description="重要性 [1-10]")
    # 聚合时补充的字段
    first_appearance: Optional[int] = Field(default=None, description="首次出现章节")


class World(BaseModel):
    """世界设定 - L1 concepts 直接追加"""
    concepts: List[Concept] = Field(default_factory=list, description="概念列表")


# ==================== Hook 伏笔（与 L1 open_loops 统一）====================

class Hook(BaseModel):
    """
    伏笔模型 - 与 L1 extraction_models.OpenLoop 一致
    
    L1 字段：id, desc, status
    """
    id: Optional[str] = Field(default=None, description="伏笔ID")
    desc: str = Field(..., description="伏笔描述")
    status: str = Field(default="Active", description="状态：Active/Resolved")
    # 聚合时补充的字段
    planted_at_chapter: Optional[int] = Field(default=None, description="埋设章节")
    resolved_at_chapter: Optional[int] = Field(default=None, description="解决章节")


# ==================== Conflict 冲突（与 L1 统一）====================

class Conflict(BaseModel):
    """
    冲突模型 - 与 L1 extraction_models.Conflict 完全一致
    
    L1 字段：id, type, desc, participants, status
    """
    id: str = Field(..., description="冲突ID")
    type: str = Field(..., description="冲突类型：Internal/Interpersonal/Environmental")
    desc: str = Field(..., description="冲突描述")
    participants: List[str] = Field(default_factory=list, description="涉及的人物")
    status: str = Field(default="Active", description="状态：Active/Resolved")
    # 聚合时补充的字段
    started_at_chapter: Optional[int] = Field(default=None, description="开始章节")
    resolved_at_chapter: Optional[int] = Field(default=None, description="解决章节")


class Foreshadowing(BaseModel):
    """伏笔追踪 - L1 open_loops 直接追加"""
    items: List[Hook] = Field(default_factory=list, description="伏笔列表")


class Conflicts(BaseModel):
    """冲突追踪 - L1 conflicts 直接追加"""
    items: List[Conflict] = Field(default_factory=list, description="冲突列表")


# ==================== StyleFeatures 文风（与 L1 统一）====================

class StyleFeatures(BaseModel):
    """
    文风特征模型 - 与 L1 extraction_models.StyleFeatures 完全一致
    
    L1 字段：pov, perspective, focus, tone, pace
    """
    pov: str = Field(default="第三人称", description="叙事人称：第一人称/第三人称/第二人称")
    perspective: str = Field(default="限知视角", description="叙事视角：全知/限知/多视角")
    focus: List[str] = Field(default_factory=list, description="描写侧重")
    tone: str = Field(default="热血", description="情感基调")
    pace: str = Field(default="中节奏", description="叙事节奏：快节奏/中节奏/慢节奏")


class Style(BaseModel):
    """文风配置 - L1 style_features 统计众数"""
    features: StyleFeatures = Field(default_factory=StyleFeatures, description="文风特征")
    samples: int = Field(default=0, description="样本数量（统计了多少章）")


# ==================== Timeline 时间线（L2+ 聚合填充）====================

class TimelineEvent(BaseModel):
    """
    时间线事件 - L2 聚合后的关键事件
    
    基于 L1 Event 压缩，只保留核心字段
    """
    id: str = Field(..., description="事件ID")
    summary: str = Field(..., description="事件摘要")
    type: str = Field(default="Setup", description="事件类型：Setup/Climax/Resolution")
    importance: int = Field(default=5, ge=1, le=10, description="重要性")
    participants: List[str] = Field(default_factory=list, description="参与者")
    chapter_range: List[int] = Field(default_factory=list, description="涉及章节范围")


class Arc(BaseModel):
    """
    剧情弧 - L2 层级（10章 → 1弧）
    """
    id: str = Field(..., description="弧ID（如 L2_arc_001）")
    name: str = Field(default="", description="弧名称")
    summary: str = Field(default="", description="弧摘要（L2 聚合生成）")
    chapter_range: List[int] = Field(default_factory=list, description="章节范围 [start, end]")
    key_events: List[str] = Field(default_factory=list, description="关键事件ID")
    status: str = Field(default="active", description="状态：active/completed")


class Section(BaseModel):
    """
    高层聚合单元 - L3 及以上层级（由章节总量动态决定层数）
    
    Ln 是纯递归架构（10:1），层数由数据量决定：
    - 1-10章:   L2 即顶层
    - 11-100章: L3 为顶层
    - 101-1000章: L4 为顶层
    - 1001-10000章: L5 为顶层
    不预设"篇章"语义，Section 只是更高层级的聚合摘要单元。
    """
    id: str = Field(..., description="单元ID（如 L3_arc_001）")
    name: str = Field(default="", description="单元名称（如 L3 单元 1）")
    summary: str = Field(default="", description="单元摘要（该层级 LLM 聚合生成）")
    arc_ids: List[str] = Field(default_factory=list, description="包含的下层单元ID")
    status: str = Field(default="active", description="状态")


class Timeline(BaseModel):
    """
    时间线 - L2+ 聚合填充（已发生的事件记录）
    
    L1 细节事件保留在 indexes/l1_index/，这里只存压缩后的关键数据
    
    更新策略：增量
    """
    book_summary: str = Field(default="", description="全书概述（Ln 顶层聚合，层数动态决定）")
    sections: List[Section] = Field(default_factory=list, description="高层聚合单元（L3及以上，Ln递归架构）")
    arcs: List[Arc] = Field(default_factory=list, description="剧情弧列表（L2 层，每10章1弧）")
    events: List[TimelineEvent] = Field(default_factory=list, description="关键事件（L2 聚合压缩）")


# ==================== Outline 大纲（创作规划）====================

class ChapterOutline(BaseModel):
    """
    章节大纲（细纲）
    
    创作前的章节规划，与 Timeline 中的已发生事件不同
    """
    chapter_number: int = Field(..., description="章节编号")
    title: str = Field(default="", description="章节标题")
    summary: str = Field(default="", description="章节概要（创作指导，不超过200字）")
    word_count_target: int = Field(default=3000, description="目标字数")
    key_events: List[str] = Field(default_factory=list, description="计划的关键事件")
    characters: List[str] = Field(default_factory=list, description="出场角色")
    notes: Optional[str] = Field(default=None, description="备注")
    status: str = Field(default="pending", description="状态：pending/writing/completed")


class VolumeOutline(BaseModel):
    """
    卷大纲（粗纲）
    
    全局创作规划
    """
    id: str = Field(..., description="卷ID")
    name: str = Field(default="", description="卷名称")
    summary: str = Field(default="", description="卷概要")
    chapter_start: int = Field(default=1, description="起始章节号")
    chapter_end: int = Field(default=10, description="结束章节号")
    main_conflict: str = Field(default="", description="本卷主要矛盾")
    status: str = Field(default="planning", description="状态：planning/writing/completed")


class Outline(BaseModel):
    """
    大纲 - Agent/用户创建的创作规划
    
    与 Timeline 的区别：
    - Outline = 创作前的规划（未来）
    - Timeline = 创作后的记录（过去）
    
    更新策略：用户/Agent 编辑
    """
    title: str = Field(default="", description="作品标题")
    genre: str = Field(default="", description="题材：玄幻/都市/科幻/...")
    target_word_count: int = Field(default=100000, description="目标总字数")
    narrative_structure: str = Field(default="三幕式", description="叙事结构")
    core_premise: str = Field(default="", description="核心设定一句话")
    main_conflict: str = Field(default="", description="全书主要矛盾")
    volumes: List[VolumeOutline] = Field(default_factory=list, description="卷大纲列表")
    chapters: List[ChapterOutline] = Field(default_factory=list, description="章节大纲列表")
    notes: str = Field(default="", description="创作备注")


# ==================== State 当前状态 ====================

class CharacterState(BaseModel):
    """角色当前状态 - 基于最新章节的 effects 提取"""
    name: str = Field(..., description="角色名称")
    level: Optional[str] = Field(default=None, description="当前等级/境界")
    location: Optional[str] = Field(default=None, description="当前位置")
    inventory: List[str] = Field(default_factory=list, description="持有物品")
    attributes: Dict[str, str] = Field(default_factory=dict, description="其他属性")


class State(BaseModel):
    """当前状态快照 - 最新章节的状态"""
    current_chapter: int = Field(default=0, description="当前章节")
    characters: List[CharacterState] = Field(default_factory=list, description="角色状态")
    # 🔥 移除：active_hooks/active_conflicts 冗余字段（从 hooks.json 查询）
    recent_events: List[str] = Field(default_factory=list, description="最近事件ID")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


# ==================== 完整 World Bible ====================

class WorldBible(BaseModel):
    """
    世界圣经 - 统一的创作数据结构
    
    文件存储及更新策略：
    - meta.json      → meta        【替换】
    - world.json     → world       【增量】
    - entities.json  → entities    【增量】
    - relations.json → relations   【增量】
    - timeline.json  → timeline         【增量】已发生的事件记录
    - outline.json   → outline          【编辑】创作规划
    - state.json     → state            【替换】
    - foreshadowing.json → foreshadowing 【增量+更新】伏笔
    - conflicts.json → conflicts         【增量+更新】冲突
    - style.json     → style            【替换】
    """
    meta: WorldBibleMeta = Field(..., description="元数据")
    world: World = Field(default_factory=World, description="世界设定")
    entities: Entities = Field(default_factory=Entities, description="实体库")
    relations: Relations = Field(default_factory=Relations, description="关系图谱")
    timeline: Timeline = Field(default_factory=Timeline, description="时间线（已发生）")
    outline: Outline = Field(default_factory=Outline, description="大纲（创作规划）")
    state: State = Field(default_factory=State, description="当前状态")
    foreshadowing: Foreshadowing = Field(default_factory=Foreshadowing, description="伏笔追踪")
    conflicts: Conflicts = Field(default_factory=Conflicts, description="冲突追踪")
    style: Style = Field(default_factory=Style, description="文风配置")
    
    @classmethod
    def create_empty(cls, project_id: str, source: DataSource = DataSource.CREATION) -> "WorldBible":
        """创建空的 World Bible"""
        return cls(
            meta=WorldBibleMeta(project_id=project_id, source=source)
        )


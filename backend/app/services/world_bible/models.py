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


class Hooks(BaseModel):
    """伏笔与冲突追踪 - L1 open_loops + conflicts 直接追加"""
    hooks: List[Hook] = Field(default_factory=list, description="伏笔列表")
    conflicts: List[Conflict] = Field(default_factory=list, description="冲突列表")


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
    篇章 - L3 层级（100章 → 1篇）
    """
    id: str = Field(..., description="篇ID（如 L3_section_001）")
    name: str = Field(default="", description="篇名称（如：人界篇）")
    summary: str = Field(default="", description="篇摘要（L3 聚合生成）")
    arc_ids: List[str] = Field(default_factory=list, description="包含的弧ID")
    status: str = Field(default="active", description="状态")


class Timeline(BaseModel):
    """
    时间线/大纲 - L2+ 聚合填充
    
    L1 细节事件保留在 indexes/l1_index/，这里只存压缩后的关键数据
    """
    book_summary: str = Field(default="", description="全书概述（顶层聚合）")
    sections: List[Section] = Field(default_factory=list, description="篇章列表（L3+）")
    arcs: List[Arc] = Field(default_factory=list, description="剧情弧列表（L2）")
    events: List[TimelineEvent] = Field(default_factory=list, description="关键事件（L2 压缩）")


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
    active_hooks: List[str] = Field(default_factory=list, description="活跃伏笔ID")
    active_conflicts: List[str] = Field(default_factory=list, description="活跃冲突ID")
    recent_events: List[str] = Field(default_factory=list, description="最近事件ID")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


# ==================== 完整 World Bible ====================

class WorldBible(BaseModel):
    """
    世界圣经 - 统一的创作数据结构
    
    文件存储：
    - meta.json      → meta
    - world.json     → world (concepts)
    - entities.json  → entities
    - relations.json → relations
    - timeline.json  → timeline
    - state.json     → state
    - hooks.json     → hooks
    - style.json     → style
    """
    meta: WorldBibleMeta = Field(..., description="元数据")
    world: World = Field(default_factory=World, description="世界设定")
    entities: Entities = Field(default_factory=Entities, description="实体库")
    relations: Relations = Field(default_factory=Relations, description="关系图谱")
    timeline: Timeline = Field(default_factory=Timeline, description="时间线/大纲")
    state: State = Field(default_factory=State, description="当前状态")
    hooks: Hooks = Field(default_factory=Hooks, description="伏笔追踪")
    style: Style = Field(default_factory=Style, description="文风配置")
    
    @classmethod
    def create_empty(cls, project_id: str, source: DataSource = DataSource.CREATION) -> "WorldBible":
        """创建空的 World Bible"""
        return cls(
            meta=WorldBibleMeta(project_id=project_id, source=source)
        )

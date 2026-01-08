"""
World Bible 数据模型

统一的创作数据结构，用于 Agent 读写的"世界圣经"

分为六大模块：
1. Meta - 元数据
2. World - 世界设定（静态）
3. Entities - 实体库（半动态）
4. Relations - 关系图谱（动态）
5. Timeline - 时间线/大纲（增量）
6. State - 当前状态快照（实时）
7. Hooks - 伏笔追踪

数据来源：
- L1 直接填充：entities, relations, world(部分), hooks
- Ln 顶层填充：timeline(聚合), state(最新)
- Agent 创作：全部可写入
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


class EntityType(str, Enum):
    """实体类型"""
    CHARACTER = "character"
    ITEM = "item"
    LOCATION = "location"
    ORGANIZATION = "organization"


class ConflictType(str, Enum):
    """冲突类型"""
    INTERNAL = "internal"          # 内心冲突
    INTERPERSONAL = "interpersonal"  # 人际冲突
    ENVIRONMENTAL = "environmental"   # 环境冲突


class HookStatus(str, Enum):
    """伏笔状态"""
    ACTIVE = "active"      # 进行中
    RESOLVED = "resolved"  # 已解决
    ABANDONED = "abandoned"  # 已放弃


# ==================== Meta 元数据 ====================

class WorldBibleMeta(BaseModel):
    """元数据"""
    project_id: str = Field(..., description="项目ID")
    version: str = Field(default="1.0", description="数据版本")
    latest_chapter: int = Field(default=0, description="最新章节号")
    source: DataSource = Field(default=DataSource.EXTRACTION, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    snapshot_hash: Optional[str] = Field(default=None, description="用于校验缓存是否过期")


# ==================== World 世界设定 ====================

class PowerLevel(BaseModel):
    """力量等级"""
    name: str = Field(..., description="等级名称")
    order: int = Field(..., description="等级顺序（越大越强）")
    description: Optional[str] = Field(default=None, description="描述")


class PowerSystem(BaseModel):
    """力量体系"""
    name: str = Field(..., description="体系名称")
    levels: List[PowerLevel] = Field(default_factory=list, description="等级列表")
    rules: List[str] = Field(default_factory=list, description="修炼规则")


class GeographyItem(BaseModel):
    """地理条目"""
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型：planet/realm/city/region")
    description: Optional[str] = Field(default=None, description="描述")
    parent: Optional[str] = Field(default=None, description="父级地点")


class FactionItem(BaseModel):
    """势力条目"""
    name: str = Field(..., description="名称")
    type: str = Field(default="organization", description="类型")
    stance: str = Field(default="neutral", description="立场：ally/enemy/neutral")
    description: Optional[str] = Field(default=None, description="描述")


class WorldRule(BaseModel):
    """世界规则"""
    name: str = Field(..., description="规则名称")
    description: str = Field(..., description="规则描述")
    category: str = Field(default="其他", description="分类")


class World(BaseModel):
    """世界设定（静态）"""
    power_system: Optional[PowerSystem] = Field(default=None, description="力量体系")
    geography: List[GeographyItem] = Field(default_factory=list, description="地理")
    factions: List[FactionItem] = Field(default_factory=list, description="势力")
    rules: List[WorldRule] = Field(default_factory=list, description="世界规则")
    # 来源：L1 concepts + Ln 顶层聚合


# ==================== Entities 实体库 ====================

class CharacterStatic(BaseModel):
    """角色静态属性"""
    personality: List[str] = Field(default_factory=list, description="性格标签")
    background: Optional[str] = Field(default=None, description="背景")
    appearance: Optional[str] = Field(default=None, description="外貌描述")


class Character(BaseModel):
    """角色"""
    id: str = Field(..., description="角色ID")
    name: str = Field(..., description="名称")
    static: CharacterStatic = Field(default_factory=CharacterStatic, description="静态属性")
    first_appearance: Optional[int] = Field(default=None, description="首次出场章节")
    importance: int = Field(default=5, ge=1, le=10, description="重要性")
    # 动态状态放在 State 中


class Item(BaseModel):
    """道具"""
    id: str = Field(..., description="道具ID")
    name: str = Field(..., description="名称")
    type: str = Field(default="weapon", description="类型")
    description: Optional[str] = Field(default=None, description="描述")
    owner: Optional[str] = Field(default=None, description="持有者ID")


class Location(BaseModel):
    """地点"""
    id: str = Field(..., description="地点ID")
    name: str = Field(..., description="名称")
    type: str = Field(default="place", description="类型")
    description: Optional[str] = Field(default=None, description="描述")


class Entities(BaseModel):
    """实体库（半动态）"""
    characters: List[Character] = Field(default_factory=list, description="角色列表")
    items: List[Item] = Field(default_factory=list, description="道具列表")
    locations: List[Location] = Field(default_factory=list, description="地点列表")
    # 来源：L1 entities 直接填充


# ==================== Relations 关系图谱 ====================

class Relation(BaseModel):
    """关系"""
    source: str = Field(..., description="源实体ID")
    target: str = Field(..., description="目标实体ID")
    type: str = Field(..., description="关系类型")
    intensity: int = Field(default=50, ge=0, le=100, description="关系强度")
    sentiment: float = Field(default=0.0, ge=-1.0, le=1.0, description="情感倾向")
    established_at_chapter: Optional[int] = Field(default=None, description="建立章节")
    last_updated_at_chapter: Optional[int] = Field(default=None, description="最后更新章节")


class Relations(BaseModel):
    """关系图谱（动态）"""
    edges: List[Relation] = Field(default_factory=list, description="关系边列表")
    # 来源：L1 relations 直接填充


# ==================== Timeline 时间线/大纲 ====================

class TimelineEvent(BaseModel):
    """时间线事件"""
    id: str = Field(..., description="事件ID")
    chapter: int = Field(..., description="所属章节")
    summary: str = Field(..., description="事件摘要")
    type: str = Field(default="Setup", description="事件类型")
    importance: int = Field(default=5, ge=1, le=10, description="重要性")
    participants: List[str] = Field(default_factory=list, description="参与者")


class Arc(BaseModel):
    """剧情弧"""
    id: str = Field(..., description="弧ID")
    name: str = Field(..., description="弧名称")
    summary: str = Field(default="", description="弧摘要")
    chapter_range: List[int] = Field(default_factory=list, description="章节范围 [start, end]")
    key_events: List[str] = Field(default_factory=list, description="关键事件ID")
    status: str = Field(default="active", description="状态：active/completed")


class Section(BaseModel):
    """篇章"""
    id: str = Field(..., description="篇ID")
    name: str = Field(..., description="篇名称")
    summary: str = Field(default="", description="篇摘要")
    arc_ids: List[str] = Field(default_factory=list, description="包含的弧ID")
    status: str = Field(default="active", description="状态")


class Timeline(BaseModel):
    """时间线/大纲（增量）"""
    book_summary: str = Field(default="", description="全书概述")
    sections: List[Section] = Field(default_factory=list, description="篇章列表")
    arcs: List[Arc] = Field(default_factory=list, description="剧情弧列表")
    events: List[TimelineEvent] = Field(default_factory=list, description="事件列表")
    # 来源：Ln 顶层聚合填充


# ==================== State 当前状态 ====================

class CharacterState(BaseModel):
    """角色当前状态"""
    character_id: str = Field(..., description="角色ID")
    level: Optional[str] = Field(default=None, description="当前等级")
    location: Optional[str] = Field(default=None, description="当前位置")
    inventory: List[str] = Field(default_factory=list, description="持有物品ID")
    active_conflicts: List[str] = Field(default_factory=list, description="活跃冲突ID")
    custom_attributes: Dict[str, Any] = Field(default_factory=dict, description="自定义属性")


class State(BaseModel):
    """当前状态快照（实时）"""
    current_chapter: int = Field(default=0, description="当前章节")
    characters: Dict[str, CharacterState] = Field(default_factory=dict, description="角色状态")
    active_hooks: List[str] = Field(default_factory=list, description="活跃伏笔ID")
    recent_events: List[str] = Field(default_factory=list, description="最近事件ID")
    generated_at: datetime = Field(default_factory=datetime.now, description="生成时间")
    # 来源：最新章节 L1 的 effects + Ln 顶层填充


# ==================== Hooks 伏笔追踪 ====================

class Hook(BaseModel):
    """伏笔"""
    id: str = Field(..., description="伏笔ID")
    description: str = Field(..., description="伏笔描述")
    status: HookStatus = Field(default=HookStatus.ACTIVE, description="状态")
    planted_at_chapter: Optional[int] = Field(default=None, description="埋设章节")
    resolved_at_chapter: Optional[int] = Field(default=None, description="解决章节")
    related_characters: List[str] = Field(default_factory=list, description="相关角色")


class Conflict(BaseModel):
    """冲突"""
    id: str = Field(..., description="冲突ID")
    type: ConflictType = Field(..., description="冲突类型")
    description: str = Field(..., description="冲突描述")
    participants: List[str] = Field(default_factory=list, description="参与者")
    status: str = Field(default="active", description="状态")
    started_at_chapter: Optional[int] = Field(default=None, description="开始章节")
    resolved_at_chapter: Optional[int] = Field(default=None, description="解决章节")


class Hooks(BaseModel):
    """伏笔与冲突追踪"""
    hooks: List[Hook] = Field(default_factory=list, description="伏笔列表")
    conflicts: List[Conflict] = Field(default_factory=list, description="冲突列表")
    # 来源：L1 open_loops + conflicts 直接填充


# ==================== 完整 World Bible ====================

class WorldBible(BaseModel):
    """
    世界圣经 - 统一的创作数据结构
    
    所有 Agent 读写的唯一数据源
    """
    meta: WorldBibleMeta = Field(..., description="元数据")
    world: World = Field(default_factory=World, description="世界设定")
    entities: Entities = Field(default_factory=Entities, description="实体库")
    relations: Relations = Field(default_factory=Relations, description="关系图谱")
    timeline: Timeline = Field(default_factory=Timeline, description="时间线/大纲")
    state: State = Field(default_factory=State, description="当前状态")
    hooks: Hooks = Field(default_factory=Hooks, description="伏笔追踪")
    
    @classmethod
    def create_empty(cls, project_id: str, source: DataSource = DataSource.CREATION) -> "WorldBible":
        """创建空的 World Bible"""
        return cls(
            meta=WorldBibleMeta(project_id=project_id, source=source)
        )

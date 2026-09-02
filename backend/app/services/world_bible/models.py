"""
世界圣经数据模型

与 L1 提取字段统一，支持用户手动维护和 L1 自动同步
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


# ==================== 枚举类型 ====================

class DataSource(str, Enum):
    """数据来源"""
    USER = "user"           # 用户手动创建
    AGENT = "agent"         # Agent 生成


class EntityType(str, Enum):
    """实体类型"""
    PERSON = "Person"
    ITEM = "Item"
    LOCATION = "Location"
    ORGANIZATION = "Organization"
    CONCEPT = "Concept"


class ConflictType(str, Enum):
    """冲突类型"""
    INTERNAL = "internal"
    EXTERNAL = "external"
    PERSON_VS_PERSON = "person_vs_person"
    PERSON_VS_SOCIETY = "person_vs_society"
    PERSON_VS_NATURE = "person_vs_nature"
    PERSON_VS_SELF = "person_vs_self"


class ConflictStatus(str, Enum):
    """冲突状态"""
    PLANNING = "planning"
    ONGOING = "ongoing"
    ESCALATING = "escalating"
    RESOLVING = "resolving"
    RESOLVED = "resolved"


class ForeshadowingStatus(str, Enum):
    """伏笔状态"""
    ACTIVE = "active"
    RESOLVED = "resolved"
    ABANDONED = "abandoned"


# ==================== Meta 元数据 ====================

class WorldBibleMeta(BaseModel):
    """世界圣经元数据

    以前这里存着 project_id（项目的绝对路径）和 project_name（目录名）——
    meta.json 本身就躺在作品目录里，再抄一份"我是哪个作品"纯属冗余，
    而且抄的是会漂的那一份：改了作品名，这里就永远是旧名。
    作品身份与作品名一律现取 project.json。
    """
    version: str = Field(default="1.0.0", description="数据版本")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    last_sync_at: Optional[datetime] = Field(default=None, description="最后同步时间")
    
    sync_status: Dict[str, Optional[datetime]] = Field(
        default_factory=dict,
        description="各模块同步状态"
    )
    
    stats: Dict[str, int] = Field(
        default_factory=dict,
        description="统计信息"
    )


# ==================== Outline 大纲 ====================

class PlotPoint(BaseModel):
    """情节点"""
    id: str = Field(..., description="情节点ID")
    title: str = Field(..., description="标题")
    description: str = Field(default="", description="描述")
    arc_id: str = Field(..., description="所属篇章ID")
    chapter_range: str = Field(default="", description="章节范围，如 '1-5'")
    order: int = Field(default=0, description="排序")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Arc(BaseModel):
    """篇章"""
    id: str = Field(..., description="篇章ID")
    title: str = Field(..., description="标题")
    description: str = Field(default="", description="描述")
    volume_id: str = Field(..., description="所属卷ID")
    order: int = Field(default=0, description="排序")
    plot_points: List[PlotPoint] = Field(default_factory=list, description="情节点列表")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Volume(BaseModel):
    """卷"""
    id: str = Field(..., description="卷ID")
    title: str = Field(..., description="标题")
    description: str = Field(default="", description="描述")
    order: int = Field(default=0, description="排序")
    arcs: List[Arc] = Field(default_factory=list, description="篇章列表")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


# 向后兼容别名
class Act(BaseModel):
    """幕/篇章（兼容旧数据）"""
    id: str = Field(..., description="幕ID")
    act_num: int = Field(..., description="幕序号")
    title: str = Field(..., description="标题")
    chapters: List[int] = Field(default_factory=list, description="包含的章节号")
    summary: str = Field(default="", description="摘要")
    key_events: List[str] = Field(default_factory=list, description="关键事件")
    status: str = Field(default="planning", description="状态")


class PlotThread(BaseModel):
    """情节线（兼容旧数据）"""
    id: str = Field(..., description="情节线ID")
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型: main/sub/background")
    description: str = Field(default="", description="描述")
    status: str = Field(default="planning", description="状态")
    chapters: List[int] = Field(default_factory=list, description="涉及章节")
    characters: List[str] = Field(default_factory=list, description="涉及角色")
    conflicts: List[str] = Field(default_factory=list, description="相关矛盾")


class Outline(BaseModel):
    """大纲"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    updated_by: DataSource = Field(default=DataSource.USER, description="更新者")

    # 新结构：卷 → 篇章 → 情节点
    volumes: List[Volume] = Field(default_factory=list, description="卷列表")

    # 旧结构（兼容）
    acts: List[Act] = Field(default_factory=list, description="幕列表（旧）")
    plot_threads: List[PlotThread] = Field(default_factory=list, description="情节线列表（旧）")


# ==================== Character 角色 ====================

class BasicInfo(BaseModel):
    """基本信息"""
    age: Optional[int] = Field(default=None, description="年龄")
    gender: Optional[str] = Field(default=None, description="性别")
    race: Optional[str] = Field(default=None, description="种族")
    occupation: Optional[str] = Field(default=None, description="职业")


class Personality(BaseModel):
    """性格"""
    traits: List[str] = Field(default_factory=list, description="性格特征")
    description: str = Field(default="", description="性格描述")


class Background(BaseModel):
    """背景"""
    summary: str = Field(default="", description="背景摘要（前端文本字段）")
    birthplace: Optional[str] = Field(default=None, description="出生地")
    family: Optional[str] = Field(default=None, description="家庭")
    education: Optional[str] = Field(default=None, description="教育")


class CharacterCategory(BaseModel):
    """角色分类"""
    id: str = Field(..., description="分类ID")
    name: str = Field(..., description="分类名称")
    order: int = Field(default=0, description="排序")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class CurrentState(BaseModel):
    """当前状态"""
    power_level: Optional[str] = Field(default=None, description="实力等级")
    location: Optional[str] = Field(default=None, description="所在地")
    status: str = Field(default="active", description="状态: active/inactive/dead")
    last_appearance: Optional[int] = Field(default=None, description="最后出场章节")


class CharacterRelationship(BaseModel):
    """角色关系"""
    target: str = Field(..., description="目标角色")
    type: str = Field(..., description="关系类型")
    description: str = Field(default="", description="关系描述")


class CharacterDevelopment(BaseModel):
    """角色发展"""
    chapter: int = Field(..., description="章节号")
    event: str = Field(..., description="事件")
    change: str = Field(..., description="变化")


class Character(BaseModel):
    """角色"""
    id: str = Field(..., description="角色ID")
    name: str = Field(..., description="名称")
    aliases: List[str] = Field(default_factory=list, description="别名")
    
    # 前端兼容字段
    category_id: Optional[str] = Field(default=None, description="分类ID")
    description: Optional[str] = Field(default=None, description="简介")
    appearance: Optional[str] = Field(default=None, description="外貌")
    other: Optional[str] = Field(default=None, description="其他")
    relationship: Optional[str] = Field(default=None, description="与主角的关系")

    basic_info: BasicInfo = Field(default_factory=BasicInfo, description="基本信息")
    personality: Personality = Field(default_factory=Personality, description="性格")
    background: Background = Field(default_factory=Background, description="背景")
    current_state: CurrentState = Field(default_factory=CurrentState, description="当前状态")
    
    relationships: List[CharacterRelationship] = Field(
        default_factory=list,
        description="关系列表"
    )
    
    development: List[CharacterDevelopment] = Field(
        default_factory=list,
        description="发展历程"
    )
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    synced_from_l1: bool = Field(default=False, description="是否从L1同步")
    l1_sync_at: Optional[datetime] = Field(default=None, description="L1同步时间")


class Characters(BaseModel):
    """角色集合"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    categories: List[CharacterCategory] = Field(default_factory=list, description="角色分类列表")
    characters: List[Character] = Field(default_factory=list, description="角色列表")


# ==================== Conflict 矛盾 ====================

class ConflictParticipant(BaseModel):
    """冲突参与者"""
    entity: str = Field(..., description="实体名称")
    role: str = Field(..., description="角色: 主角/对手/旁观者")
    stance: str = Field(default="", description="立场")


class ConflictTimeline(BaseModel):
    """冲突时间线"""
    chapter: int = Field(..., description="章节号")
    event: str = Field(..., description="事件")
    action: str = Field(..., description="动作: introduced/escalated/resolved")


# 别名，保持 API 兼容
ConflictTimelineEvent = ConflictTimeline


class Conflict(BaseModel):
    """矛盾"""
    id: str = Field(..., description="矛盾ID")
    name: str = Field(..., description="名称")
    type: ConflictType = Field(..., description="类型")
    
    description: str = Field(..., description="描述")
    
    participants: List[ConflictParticipant] = Field(
        default_factory=list,
        description="参与者"
    )
    
    status: ConflictStatus = Field(default=ConflictStatus.PLANNING, description="状态")
    intensity: int = Field(default=5, ge=1, le=10, description="强度 [1-10]")
    
    timeline: List[ConflictTimeline] = Field(
        default_factory=list,
        description="时间线"
    )
    
    related_threads: List[str] = Field(
        default_factory=list,
        description="相关情节线"
    )
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    synced_from_l1: bool = Field(default=False, description="是否从L1同步")
    l1_sync_at: Optional[datetime] = Field(default=None, description="L1同步时间")


class Conflicts(BaseModel):
    """矛盾集合"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    conflicts: List[Conflict] = Field(default_factory=list, description="矛盾列表")


# ==================== Foreshadowing 伏笔 ====================

class ForeshadowingHint(BaseModel):
    """伏笔提示"""
    chapter: int = Field(..., description="章节号")
    content: str = Field(..., description="内容")


class Foreshadowing(BaseModel):
    """伏笔"""
    id: str = Field(..., description="伏笔ID")
    title: str = Field(..., description="标题")
    description: str = Field(..., description="描述")
    
    planted_at: int = Field(..., description="埋下章节")
    planted_context: str = Field(default="", description="埋下时的上下文")
    
    status: ForeshadowingStatus = Field(default=ForeshadowingStatus.ACTIVE, description="状态")
    importance: int = Field(default=5, ge=1, le=10, description="重要性 [1-10]")
    
    hints: List[ForeshadowingHint] = Field(
        default_factory=list,
        description="提示列表"
    )
    
    resolution: Optional[str] = Field(default=None, description="解决方式")
    resolved_at: Optional[int] = Field(default=None, description="解决章节")
    
    related_characters: List[str] = Field(
        default_factory=list,
        description="相关角色"
    )
    
    related_conflicts: List[str] = Field(
        default_factory=list,
        description="相关矛盾"
    )
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    synced_from_l1: bool = Field(default=False, description="是否从L1同步")
    l1_sync_at: Optional[datetime] = Field(default=None, description="L1同步时间")


class ForeshadowingCollection(BaseModel):
    """伏笔集合"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    foreshadowing: List[Foreshadowing] = Field(default_factory=list, description="伏笔列表")


# ==================== Worldbuilding 设定 ====================

class PowerLevel(BaseModel):
    """力量等级"""
    name: str = Field(..., description="等级名称")
    description: str = Field(default="", description="描述")
    requirements: str = Field(default="", description="要求")


class PowerSystem(BaseModel):
    """力量体系"""
    id: str = Field(..., description="体系ID")
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型")
    
    levels: List[PowerLevel] = Field(default_factory=list, description="等级列表")
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Geography(BaseModel):
    """地理信息"""
    region: Optional[str] = Field(default=None, description="地区")
    climate: Optional[str] = Field(default=None, description="气候")
    terrain: Optional[str] = Field(default=None, description="地形")


class Location(BaseModel):
    """地点"""
    id: str = Field(..., description="地点ID")
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型")
    
    description: str = Field(default="", description="描述")
    
    geography: Geography = Field(default_factory=Geography, description="地理信息")
    
    population: Optional[str] = Field(default=None, description="人口")
    
    notable_places: List[str] = Field(
        default_factory=list,
        description="著名地点"
    )
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    synced_from_l1: bool = Field(default=False, description="是否从L1同步")


class Organization(BaseModel):
    """组织"""
    id: str = Field(..., description="组织ID")
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型")
    
    description: str = Field(default="", description="描述")
    
    leader: Optional[str] = Field(default=None, description="领导者")
    members: List[str] = Field(default_factory=list, description="成员")
    
    hierarchy: List[str] = Field(default_factory=list, description="层级结构")
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Concept(BaseModel):
    """概念"""
    id: str = Field(..., description="概念ID")
    name: str = Field(..., description="名称")
    category: str = Field(..., description="类别")
    
    description: str = Field(..., description="描述")
    
    properties: Dict[str, Any] = Field(
        default_factory=dict,
        description="属性"
    )
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    synced_from_l1: bool = Field(default=False, description="是否从L1同步")


class Worldbuilding(BaseModel):
    """世界设定"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    
    power_systems: List[PowerSystem] = Field(
        default_factory=list,
        description="力量体系"
    )
    
    locations: List[Location] = Field(
        default_factory=list,
        description="地点"
    )
    
    organizations: List[Organization] = Field(
        default_factory=list,
        description="组织"
    )
    
    concepts: List[Concept] = Field(
        default_factory=list,
        description="概念"
    )

"""
知识图谱提取的 Pydantic 模型
用于确保 LLM 返回正确格式的数据
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Literal

# ==================== 实体模型 ====================

class PersonEntity(BaseModel):
    """人物实体"""
    name: str = Field(..., description="角色名")
    gender: Literal["男", "女", "未知"] = Field(default="未知", description="性别")
    desc: str = Field(default="", description="简短描述(不超过30字)")


class LocationEntity(BaseModel):
    """地点实体"""
    name: str = Field(..., description="地点名")
    type: str = Field(default="", description="类型：城市/建筑/地区")


class ItemEntity(BaseModel):
    """物品实体"""
    name: str = Field(..., description="物品名")
    type: str = Field(default="", description="类型：武器/宝物/道具")


class ConceptEntity(BaseModel):
    """概念实体（势力/门派/组织）"""
    name: str = Field(..., description="概念名")
    category: str = Field(default="势力", description="类别：势力/规则/其他")


class Entities(BaseModel):
    """所有实体"""
    persons: List[PersonEntity] = Field(default_factory=list, description="人物列表")
    locations: List[LocationEntity] = Field(default_factory=list, description="地点列表")
    items: List[ItemEntity] = Field(default_factory=list, description="物品列表")
    concepts: List[ConceptEntity] = Field(default_factory=list, description="概念列表")


# ==================== 关系模型 ====================

class Relationship(BaseModel):
    """人物关系"""
    from_person: str = Field(..., alias="from", description="源人物名")
    to_person: str = Field(..., alias="to", description="目标人物名")
    type: str = Field(..., description="关系类型，例如：Friend, Enemy, Teacher, Lover, Rival, Family, Colleague等")
    summary: str = Field(default="", description="关系描述")
    is_new: bool = Field(default=False, description="是否是新建立的关系")
    is_changed: bool = Field(default=False, description="是否是关系变化")
    old_type: Optional[str] = Field(default=None, description="如果是变化，之前的关系类型")
    intensity: int = Field(default=5, ge=1, le=10, description="关系强度(1-10)")
    
    class Config:
        populate_by_name = True


# ==================== 事件模型 ====================

class EventParticipant(BaseModel):
    """事件参与者"""
    person: str = Field(..., description="人物名")
    role: Literal["protagonist", "antagonist", "witness"] = Field(..., description="角色")


class Event(BaseModel):
    """事件 - 图谱的核心枢纽"""
    summary: str = Field(..., description="事件摘要(不超过50字)")
    participants: List[EventParticipant] = Field(default_factory=list, description="参与者")
    location: Optional[str] = Field(default=None, description="发生地点名称")
    importance: int = Field(default=5, ge=1, le=10, description="重要性(1-10)")
    # 新增：剧情弧相关
    story_arc: Optional[str] = Field(default=None, description="所属剧情弧名称")
    sequence_in_arc: Optional[int] = Field(default=None, description="在剧情弧中的顺序")


# ==================== 剧情弧模型 ====================

class StoryArc(BaseModel):
    """剧情弧/宏观事件"""
    name: str = Field(..., description="剧情弧名称")
    description: str = Field(default="", description="剧情弧描述")
    is_new: bool = Field(default=True, description="是否是新剧情弧")


# ==================== 矛盾模型 ====================

class Conflict(BaseModel):
    """矛盾冲突"""
    name: str = Field(..., description="矛盾名称")
    type: Literal["内心矛盾", "情感矛盾", "人际冲突", "势力冲突", "理念冲突", "世界观冲突"] = Field(..., description="矛盾类型")
    description: str = Field(default="", description="矛盾描述")
    status: Literal["萌芽", "发展", "激化", "缓和", "解决"] = Field(default="萌芽", description="矛盾状态")
    importance: int = Field(default=5, ge=1, le=10, description="重要性(1-10)")
    involved_persons: List[str] = Field(default_factory=list, description="涉及的人物")
    involved_factions: List[str] = Field(default_factory=list, description="涉及的势力")
    is_new: bool = Field(default=True, description="是否是新矛盾")


# ==================== 设定模型 ====================

class Setting(BaseModel):
    """世界观设定"""
    name: str = Field(..., description="设定名称")
    category: str = Field(..., description="类别：武学/地点/规则/物品/势力")
    subcategory: str = Field(default="", description="子类别：内功/掌法/剑法等")
    description: str = Field(default="", description="设定描述")
    level: str = Field(default="", description="等级：绝学/高级/中级/低级")
    is_first_appearance: bool = Field(default=False, description="是否首次出现")


# ==================== 伏笔模型 ====================

class PlantedForeshadowing(BaseModel):
    """埋下的伏笔"""
    name: str = Field(..., description="伏笔名称")
    content: str = Field(..., description="伏笔内容")
    type: str = Field(default="", description="类型：物品/人物/事件/对话")
    importance: Literal["高", "中", "低"] = Field(default="中", description="重要性")
    expected_impact: str = Field(default="", description="预期影响")


class CollectedForeshadowing(BaseModel):
    """回收的伏笔"""
    name: str = Field(..., description="回收的伏笔名称(需要与之前埋下的伏笔对应)")
    content: str = Field(..., description="回收内容")
    payoff_type: Literal["完全回收", "部分回收", "暗示"] = Field(default="完全回收", description="回收类型")


class Foreshadowing(BaseModel):
    """伏笔"""
    planted: List[PlantedForeshadowing] = Field(default_factory=list, description="埋下的伏笔")
    collected: List[CollectedForeshadowing] = Field(default_factory=list, description="回收的伏笔")


# ==================== 完整提取结果模型 ====================

class ChapterExtractionResult(BaseModel):
    """章节提取结果"""
    story_arcs: List[StoryArc] = Field(default_factory=list, description="剧情弧")
    entities: Entities = Field(default_factory=Entities, description="实体")
    relationships: List[Relationship] = Field(default_factory=list, description="关系")
    events: List[Event] = Field(default_factory=list, description="事件")
    conflicts: List[Conflict] = Field(default_factory=list, description="矛盾")
    settings: List[Setting] = Field(default_factory=list, description="设定")
    foreshadowing: Foreshadowing = Field(default_factory=Foreshadowing, description="伏笔")

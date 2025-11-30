"""
NST 数据结构定义

定义叙事结构树的标准数据格式
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from enum import Enum


class EntityType(str, Enum):
    """实体类型"""
    CHARACTER = "character"
    LOCATION = "location"
    ITEM = "item"
    ORGANIZATION = "organization"
    CONCEPT = "concept"


class RelationType(str, Enum):
    """关系类型"""
    MEET = "遇见"
    CONFLICT = "冲突"
    COOPERATE = "合作"
    LOVE = "爱恋"
    HATE = "仇恨"
    BETRAY = "背叛"
    PROTECT = "保护"
    REVEAL = "揭示"
    DISCOVER = "发现"
    POSSESS = "拥有"
    LOCATED_IN = "位于"


class Entity(BaseModel):
    """实体（人物、地点、物品等）"""
    name: str = Field(..., description="实体名称")
    type: EntityType = Field(..., description="实体类型")
    first_mention: bool = Field(False, description="是否首次出现")
    description: Optional[str] = Field(None, description="本章对该实体的描述")
    aliases: List[str] = Field(default_factory=list, description="别名")
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "陈默",
                "type": "character",
                "first_mention": True,
                "description": "主角，年轻的程序员",
                "aliases": ["小陈", "陈先生"]
            }
        }


class Relation(BaseModel):
    """关系"""
    from_entity: str = Field(..., description="实体1")
    to_entity: str = Field(..., description="实体2")
    relation_type: str = Field(..., description="关系类型")
    description: str = Field(..., description="关系描述")
    bidirectional: bool = Field(False, description="是否双向关系")
    
    class Config:
        json_schema_extra = {
            "example": {
                "from_entity": "陈默",
                "to_entity": "神秘老人",
                "relation_type": "遇见",
                "description": "雨夜偶遇，老人行为诡异",
                "bidirectional": False
            }
        }


class Event(BaseModel):
    """事件"""
    description: str = Field(..., description="事件描述")
    participants: List[str] = Field(default_factory=list, description="参与者")
    location: Optional[str] = Field(None, description="发生地点")
    importance: float = Field(0.5, description="重要性评分 0-1")
    is_foreshadowing: bool = Field(False, description="是否是伏笔")
    foreshadowing_id: Optional[str] = Field(None, description="伏笔ID（如果是伏笔）")
    resolves_foreshadowing: Optional[str] = Field(None, description="解决的伏笔ID")
    
    class Config:
        json_schema_extra = {
            "example": {
                "description": "陈默发现老人并非人类",
                "participants": ["陈默", "神秘老人"],
                "location": "雨夜街道",
                "importance": 0.9,
                "is_foreshadowing": True,
                "foreshadowing_id": "foreshadow_001"
            }
        }


class Mood(str, Enum):
    """情绪类型"""
    TENSE = "紧张"
    RELAXED = "轻松"
    SAD = "悲伤"
    JOYFUL = "欢乐"
    MYSTERIOUS = "神秘"
    ROMANTIC = "浪漫"
    HORROR = "恐怖"
    EPIC = "史诗"


class Pace(str, Enum):
    """节奏类型"""
    FAST = "快速"
    MEDIUM = "中等"
    SLOW = "缓慢"


class Style(str, Enum):
    """叙事风格"""
    DIALOGUE = "对话为主"
    DESCRIPTION = "描写为主"
    ACTION = "动作为主"
    INTROSPECTION = "内心独白为主"
    MIXED = "混合"


class POV(str, Enum):
    """视角类型"""
    FIRST_PERSON = "第一人称"
    THIRD_PERSON_LIMITED = "第三人称限知"
    THIRD_PERSON_OMNISCIENT = "第三人称全知"
    SECOND_PERSON = "第二人称"


class NarrativeLayer(BaseModel):
    """
    叙事层 - 情节结构
    
    描述章节在整体叙事中的位置和作用
    """
    plot_point: str = Field(..., description="核心情节点")
    conflict: str = Field(..., description="主要冲突")
    turning_point: Optional[str] = Field(None, description="转折点")
    progression: str = Field(..., description="情节推进方向")
    stakes: Optional[str] = Field(None, description="利害关系/赌注")
    
    class Config:
        json_schema_extra = {
            "example": {
                "plot_point": "主角发现真相",
                "conflict": "内心挣扎：揭露真相 vs 保护亲人",
                "turning_point": "导师的一句话点醒主角",
                "progression": "从被动接受到主动行动",
                "stakes": "揭露真相可能导致家族覆灭"
            }
        }


class StoryLayer(BaseModel):
    """
    故事层 - 具体场景
    
    描述章节中发生的具体事件和场景
    """
    scene: str = Field(..., description="主要场景描述")
    characters: List[str] = Field(..., description="出场人物")
    location: str = Field(..., description="地点")
    time: str = Field(..., description="时间")
    atmosphere: str = Field(..., description="氛围")
    props: Optional[List[str]] = Field(None, description="重要道具")
    
    class Config:
        json_schema_extra = {
            "example": {
                "scene": "密室对话",
                "characters": ["主角", "导师"],
                "location": "古堡密室",
                "time": "深夜",
                "atmosphere": "压抑、紧张",
                "props": ["古老的卷轴", "神秘的钥匙"]
            }
        }


class TextLayer(BaseModel):
    """
    文本层 - 表现手法
    
    描述章节的写作风格和表现技巧
    """
    mood: Mood = Field(..., description="整体语气")
    pace: Pace = Field(..., description="叙事节奏")
    style: Style = Field(..., description="叙事风格")
    pov: POV = Field(..., description="叙事视角")
    techniques: Optional[List[str]] = Field(None, description="使用的写作技巧")
    
    # 统计信息（用于索引和分析）
    dialogue_count: int = Field(default=0, description="对话数量")
    scene_count: int = Field(default=1, description="场景数量")
    
    class Config:
        json_schema_extra = {
            "example": {
                "mood": "紧张",
                "pace": "快速",
                "style": "对话为主",
                "pov": "第三人称限知",
                "techniques": ["倒叙", "心理描写", "环境烘托"],
                "dialogue_count": 15,
                "scene_count": 3
            }
        }


class KeyElements(BaseModel):
    """
    关键元素 - 可检索的核心信息
    
    提取章节中的关键信息，用于搜索和索引
    """
    characters: List[str] = Field(default_factory=list, description="主要人物")
    locations: List[str] = Field(default_factory=list, description="主要地点")
    events: List[str] = Field(default_factory=list, description="关键事件")
    emotions: List[str] = Field(default_factory=list, description="主要情感")
    objects: List[str] = Field(default_factory=list, description="重要物品")
    foreshadowing: List[str] = Field(default_factory=list, description="伏笔")
    themes: List[str] = Field(default_factory=list, description="主题")
    
    class Config:
        json_schema_extra = {
            "example": {
                "characters": ["主角", "导师", "反派"],
                "locations": ["古堡密室", "森林"],
                "events": ["发现真相", "决定行动", "与导师对话"],
                "emotions": ["震惊", "愤怒", "决心"],
                "objects": ["神秘卷轴", "家族徽章"],
                "foreshadowing": ["导师提到的预言", "墙上的壁画"],
                "themes": ["真相与谎言", "责任与自由"]
            }
        }


class NSTStructure(BaseModel):
    """
    完整的 NST 结构
    
    包含三层结构 + 关键元素 + 知识图谱 + 元信息
    """
    # 三层结构
    narrative_layer: NarrativeLayer = Field(..., description="叙事层")
    story_layer: StoryLayer = Field(..., description="故事层")
    text_layer: TextLayer = Field(..., description="文本层")
    
    # 关键元素
    key_elements: KeyElements = Field(..., description="关键元素")
    
    # 知识图谱（新增）
    entities: List[Entity] = Field(default_factory=list, description="本章出现的实体")
    relations: List[Relation] = Field(default_factory=list, description="本章发生的关系")
    events: List[Event] = Field(default_factory=list, description="本章发生的事件")
    
    # 元信息
    summary: str = Field(..., description="章节摘要（100字以内）")
    keywords: List[str] = Field(..., description="关键词（3-5个）")
    
    # 质量标记
    version: str = Field(default="1.0", description="NST 版本")
    source: str = Field(default="unknown", description="生成来源：llm/rule/manual")
    confidence: Optional[float] = Field(None, ge=0, le=1, description="置信度（0-1）")
    
    class Config:
        json_schema_extra = {
            "example": {
                "narrative_layer": {
                    "plot_point": "主角发现真相",
                    "conflict": "内心挣扎",
                    "turning_point": "导师的点醒",
                    "progression": "从被动到主动"
                },
                "story_layer": {
                    "scene": "密室对话",
                    "characters": ["主角", "导师"],
                    "location": "古堡密室",
                    "time": "深夜",
                    "atmosphere": "紧张"
                },
                "text_layer": {
                    "mood": "紧张",
                    "pace": "快速",
                    "style": "对话为主",
                    "pov": "第三人称限知"
                },
                "key_elements": {
                    "characters": ["主角", "导师"],
                    "locations": ["古堡密室"],
                    "events": ["发现真相", "决定行动"],
                    "emotions": ["震惊", "决心"]
                },
                "summary": "主角在导师的引导下发现了隐藏的真相，经过内心挣扎后决定揭露阴谋。",
                "keywords": ["真相", "决心", "揭露"],
                "version": "1.0",
                "source": "llm",
                "confidence": 0.95
            }
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return self.model_dump()
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "NSTStructure":
        """从字典创建"""
        return cls(**data)
    
    def to_json(self, **kwargs) -> str:
        """转换为 JSON 字符串"""
        return self.model_dump_json(**kwargs)
    
    @classmethod
    def from_json(cls, json_str: str) -> "NSTStructure":
        """从 JSON 字符串创建"""
        return cls.model_validate_json(json_str)

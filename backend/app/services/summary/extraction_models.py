"""
L1提取的Pydantic模型
使用结构化输出 + 自动补全
"""

from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Optional
from enum import Enum

import json
from pathlib import Path

# 加载关系类型配置
_relation_config = None

def load_relation_config():
    """加载关系类型配置"""
    global _relation_config
    if _relation_config is None:
        config_path = Path(__file__).parent / "relation_types.json"
        with open(config_path, 'r', encoding='utf-8') as f:
            _relation_config = json.load(f)
    return _relation_config

def get_all_relation_types():
    """获取所有关系类型（用于提示LLM）"""
    config = load_relation_config()
    all_types = []
    for level, relations in config["relation_types"].items():
        for rel in relations:
            all_types.append(rel["type"])
    return all_types

def infer_relation_type_from_config(event_summary: str, event_type: str = None):
    """从配置推断关系类型"""
    config = load_relation_config()
    
    # 遍历所有关系类型，匹配关键词
    for level, relations in config["relation_types"].items():
        for rel in relations:
            if any(keyword in event_summary for keyword in rel["keywords"]):
                return rel["type"]
    
    # 如果没匹配到，返回默认类型
    return config["default_type"]



class EventType(str, Enum):
    """事件类型"""
    SETUP = "Setup"
    CLIMAX = "Climax"
    RESOLUTION = "Resolution"


class RelationType(str, Enum):
    """关系类型（中文）"""
    MENTOR = "师徒"
    FIGHT = "战斗"
    HELP = "帮助"
    TALK = "对话"
    MEET = "相遇"
    LOVE = "爱慕"
    CONFLICT = "冲突"
    COOPERATE = "合作"
    BETRAY = "背叛"
    PROTECT = "保护"
    FOLLOW = "追随"
    INTERACT = "互动"


class Relation(BaseModel):
    """关系模型"""
    source: str = Field(..., description="关系起点（人物名）")
    target: str = Field(..., description="关系终点（人物名）")
    type: str = Field(..., description="关系类型（如：师徒、战斗、对话、互动等）")
    sentiment: float = Field(default=0.0, ge=-1.0, le=1.0, description="情感倾向 [-1.0, 1.0]")
    event_id: str = Field(..., description="相关事件ID")
    
    @field_validator('type')
    @classmethod
    def validate_type(cls, v):
        """验证关系类型"""
        # 允许任何中文关系类型，不强制枚举
        return v


class Entity(BaseModel):
    """实体模型"""
    name: str = Field(..., description="人物名称")
    type: str = Field(default="人物", description="实体类型（人物/地点/组织等）")
    role: str = Field(default="配角", description="角色定位（主角/配角/反派等）")
    importance: int = Field(default=5, ge=1, le=10, description="重要性 [1-10]")
    
    @field_validator('importance')
    @classmethod
    def validate_importance(cls, v):
        """确保重要性在合法范围"""
        return max(1, min(10, v))


class Event(BaseModel):
    """事件模型"""
    id: str = Field(..., description="事件ID（如 evt_001）")
    summary: str = Field(..., min_length=5, description="事件摘要")
    type: EventType = Field(..., description="事件类型：Setup/Climax/Resolution")
    participants: List[str] = Field(default_factory=list, description="参与者列表")
    importance: int = Field(default=5, ge=1, le=10, description="重要性 [1-10]")
    caused_by: Optional[str] = Field(default=None, description="因果关系：由哪个事件引起")
    chunk_ids: List[int] = Field(default_factory=list, description="对应的文本块ID")
    
    @field_validator('participants')
    @classmethod
    def validate_participants(cls, v):
        """确保至少有一个参与者"""
        if not v:
            return []
        return v


class Summary(BaseModel):
    """摘要模型"""
    core_conflict: str = Field(..., min_length=5, description="核心冲突（一句话）")
    plot_flow: str = Field(..., min_length=10, description="剧情流程（详细描述）")
    keywords: List[str] = Field(default_factory=list, min_items=1, description="关键词列表")


class StateChange(BaseModel):
    """状态变更模型"""
    entity: str = Field(..., description="实体名称")
    attr: str = Field(..., description="属性名称")
    old: str = Field(..., description="旧值")
    new: str = Field(..., description="新值")
    reason: str = Field(..., description="变更原因")
    chunk_ids: List[int] = Field(default_factory=list)


class OpenLoop(BaseModel):
    """伏笔模型"""
    desc: str = Field(..., min_length=5, description="伏笔描述")
    status: str = Field(default="Active", description="状态：Active/Resolved")
    related_entities: List[str] = Field(default_factory=list, description="相关实体")


class L1ExtractionResult(BaseModel):
    """
    L1提取结果（完整模型）
    
    使用Pydantic确保数据完整性：
    1. LLM尽力返回所有字段
    2. 如果LLM漏了entities/relations，自动补全
    3. 验证数据类型和范围
    """
    events: List[Event] = Field(..., min_items=1, description="事件列表（至少1个）")
    entities: List[Entity] = Field(default_factory=list, description="实体列表")
    relations: List[Relation] = Field(default_factory=list, description="关系列表")
    summary: Summary = Field(..., description="章节摘要")
    state_changes: List[StateChange] = Field(default_factory=list, description="状态变更")
    open_loops: List[OpenLoop] = Field(default_factory=list, description="伏笔列表")
    
    @model_validator(mode='after')
    def auto_construct_if_missing(self):
        """
        自动补全逻辑：
        如果LLM没返回entities/relations，从events中自动构造
        """
        # 1. 自动构造entities
        if not self.entities:
            self.entities = self._extract_entities_from_events()
        
        # 2. 自动构造relations
        if not self.relations:
            self.relations = self._extract_relations_from_events()
        
        # 3. 去重relations（相同source-target-type合并）
        self.relations = self._deduplicate_relations()
        
        return self
    
    def _extract_entities_from_events(self) -> List[Entity]:
        """从events自动提取entities"""
        entities_dict = {}
        
        for event in self.events:
            for participant in event.participants:
                if participant not in entities_dict:
                    entities_dict[participant] = {
                        "name": participant,
                        "type": "人物",
                        "role": "配角",
                        "importance": 5,
                        "event_count": 0
                    }
                
                # 统计出现次数
                entities_dict[participant]['event_count'] += 1
        
        # 根据出现次数调整重要性和角色
        if entities_dict:
            max_count = max(e['event_count'] for e in entities_dict.values())
            
            for entity_data in entities_dict.values():
                # 调整重要性
                entity_data['importance'] = min(10, 5 + entity_data['event_count'])
                
                # 出现最多的设为主角
                if entity_data['event_count'] == max_count:
                    entity_data['role'] = "主角"
                
                # 删除临时字段
                del entity_data['event_count']
        
        return [Entity(**data) for data in entities_dict.values()]
    
    def _extract_relations_from_events(self) -> List[Relation]:
        """从events自动提取relations"""
        relations = []
        
        for event in self.events:
            participants = event.participants
            
            if len(participants) >= 2:
                # 建立第一个participant和其他participants的关系
                source = participants[0]
                for target in participants[1:]:
                    relation_type = self._infer_relation_type(event)
                    sentiment = self._infer_sentiment(event, relation_type)
                    
                    relations.append(Relation(
                        source=source,
                        target=target,
                        type=relation_type,
                        event_id=event.id,
                        sentiment=sentiment
                    ))
        
        return relations
    
    def _infer_relation_type(self, event: Event) -> str:
        """智能推导关系类型（从配置文件）"""
        return infer_relation_type_from_config(event.summary, event.type.value)
    
    def _infer_sentiment(self, event: Event, relation_type: str) -> float:
        """推导情感倾向"""
        summary = event.summary
        
        # 负面情感
        if any(word in summary for word in ['杀', '恨', '背叛', '敌对', '冲突']):
            return -0.6
        
        # 正面情感
        if any(word in summary for word in ['帮助', '救', '爱', '喜欢', '保护']):
            return 0.8
        
        # 中性情感
        if relation_type in ['对话', '相遇', '互动']:
            return 0.0
        
        return 0.0
    
    def _deduplicate_relations(self) -> List[Relation]:
        """去重relations（相同source-target-type合并）"""
        relations_dict = {}
        
        for relation in self.relations:
            key = (relation.source, relation.target, relation.type)
            
            if key not in relations_dict:
                relations_dict[key] = {
                    "source": relation.source,
                    "target": relation.target,
                    "type": relation.type,
                    "event_ids": [],
                    "sentiment": 0.0,
                    "frequency": 0
                }
            
            # 累加
            relations_dict[key]["event_ids"].append(relation.event_id)
            relations_dict[key]["frequency"] += 1
            
            # 更新情感（平均值）
            current_sentiment = relations_dict[key]["sentiment"]
            current_freq = relations_dict[key]["frequency"]
            relations_dict[key]["sentiment"] = (
                (current_sentiment * (current_freq - 1) + relation.sentiment) / current_freq
            )
        
        # 转换回Relation对象（使用第一个event_id）
        return [
            Relation(
                source=data["source"],
                target=data["target"],
                type=data["type"],
                event_id=data["event_ids"][0],  # 使用第一个
                sentiment=data["sentiment"]
            )
            for data in relations_dict.values()
        ]


def get_extraction_schema() -> dict:
    """
    获取提取schema（用于LLM结构化输出）
    
    Returns:
        JSON Schema字典
    """
    return L1ExtractionResult.model_json_schema()

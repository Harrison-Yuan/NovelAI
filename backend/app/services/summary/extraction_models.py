"""
L1提取的Pydantic模型
使用结构化输出 + 自动补全
"""

from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Optional, Dict, Any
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
    name: str = Field(..., description="实体名称")
    type: str = Field(default="人物", description="实体类型（Person/Item/Location/Organization）")
    description: str = Field(default="", description="描述（20字内，身份、关系或重要特征）")


class Event(BaseModel):
    """事件模型"""
    id: str = Field(..., description="事件ID（如 evt_001）")
    summary: str = Field(..., min_length=5, description="事件摘要")
    type: EventType = Field(..., description="事件类型：Setup/Climax/Resolution")
    participants: List[str] = Field(default_factory=list, description="参与者列表")
    importance: int = Field(default=5, ge=1, le=10, description="重要性 [1-10]")
    
    # ========== ESM 模型字段 ==========
    preconditions: List[Dict[str, str]] = Field(
        default_factory=list,
        description="前置条件（物理因果）- 替代原 caused_by"
    )
    motivations: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="心理动机（叙事核心）"
    )
    effects: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="结果影响（状态变更）- 统一的状态变更记录"
    )
    # 🔥 已删除 caused_by，用 preconditions 替代
    
    @field_validator('participants')
    @classmethod
    def validate_participants(cls, v):
        """确保至少有一个参与者"""
        if not v:
            return []
        return v

    @model_validator(mode='before')
    @classmethod
    def _normalize_entities_to_participants(cls, data):
        """兼容 prompt 示例中的嵌套格式 events[].entities.persons → 顶层 participants

        Pydantic Event 的参与者在顶层 participants 字段，而历史 prompt 示例教 LLM
        输出 entities.persons。统一在此归一化，保证参与者不丢失（图节点/账本消费）。
        """
        if not isinstance(data, dict):
            return data
        if not data.get("participants"):
            nested = data.get("entities")
            if isinstance(nested, dict):
                persons = nested.get("persons")
                if isinstance(persons, list):
                    return {**data, "participants": persons}
        return data


class Summary(BaseModel):
    """摘要模型"""
    core_conflict: Optional[str] = Field(default="", description="核心冲突（一句话，可选）")
    plot_flow: str = Field(..., min_length=10, description="剧情流程（详细描述）")


class StateChange(BaseModel):
    """状态变更模型"""
    entity: str = Field(..., description="实体名称")
    attr: str = Field(..., description="属性名称")
    old: str = Field(..., description="旧值")
    new: str = Field(..., description="新值")
    reason: str = Field(..., description="变更原因")


class OpenLoop(BaseModel):
    """伏笔模型"""
    desc: str = Field(..., min_length=5, description="伏笔描述")
    status: str = Field(default="Active", description="状态：Active/Resolved")
    id: Optional[str] = Field(default=None, description="伏笔ID")


class Conflict(BaseModel):
    """冲突模型"""
    id: str = Field(..., description="冲突ID（如 conflict_001）")
    type: str = Field(..., description="冲突类型：Internal/Interpersonal/Environmental")
    desc: str = Field(..., min_length=5, description="冲突描述")
    participants: List[str] = Field(default_factory=list, description="涉及的人物")
    status: str = Field(default="Active", description="状态：Active/Resolved")


class Concept(BaseModel):
    """概念模型（规则设定）"""
    name: str = Field(..., description="概念名称")
    category: str = Field(..., description="分类：等级体系/空间地理/势力组织/种族物种/物品装备/能力系统/自然法则/历史时代/其他")
    description: str = Field(..., max_length=50, description="描述（50字内）")
    importance: int = Field(default=5, ge=1, le=10, description="重要性 [1-10]")


class StoryStateItem(BaseModel):
    """账本实体条目（story_state 区块）：一次提取，两处消费（L1 检索 + 一致性账本）"""
    name: str = Field(..., description="实体名称")
    status: str = Field(default="", description="一句话当前状态（空表示本章无变化）")
    aliases: List[str] = Field(default_factory=list, description="别名（可选）")


class StoryStateForeshadowing(BaseModel):
    """账本伏笔条目"""
    description: str = Field(..., description="伏笔描述")
    status: str = Field(default="planted", description="planted=本章新埋设 / resolved=本章已回收")


class StoryStateExtraction(BaseModel):
    """故事状态账本区块：章节内会影响后续创作的状态变化"""
    characters: List[StoryStateItem] = Field(default_factory=list, description="本提出场角色及状态变化")
    locations: List[StoryStateItem] = Field(default_factory=list, description="新出现或状态变化的地点")
    items: List[StoryStateItem] = Field(default_factory=list, description="新获得或状态变化的物品/功法/武器")
    organizations: List[StoryStateItem] = Field(default_factory=list, description="新出现或状态变化的势力/组织")
    foreshadowing: List[StoryStateForeshadowing] = Field(default_factory=list, description="新埋设或已回收的伏笔")


class StyleFeatures(BaseModel):
    """文风特征模型（用于续写风格一致性）

    **字段没有默认值**：`pov="第三人称"` / `tone="热血"` / `pace="中节奏"` 这类"看起来像
    答案"的默认值，会让"这一章没提取到文风"被下游读成"这一章是热血中节奏"——而文风基线
    恰恰要拿它当测量值算众数。没测到就是 `None`，宁可少一个样本也不许伪造一个样本
    （`docs/creation-scenarios.md` §6.12）。
    """
    pov: Optional[str] = Field(
        default=None,
        description="叙事人称：第一人称/第三人称/第二人称；判不准留空"
    )
    perspective: Optional[str] = Field(
        default=None,
        description="叙事视角：全知/限知/多视角；判不准留空"
    )
    focus: Optional[List[str]] = Field(
        default=None,
        description="描写侧重（可多选）：战斗场景/心理描写/环境描写/对话交锋/日常生活/情感互动/修炼进阶"
    )
    tone: Optional[str] = Field(
        default=None,
        description="情感基调：紧张/轻松/热血/悲伤/幽默/沉重/温馨；判不准留空"
    )
    pace: Optional[str] = Field(
        default=None,
        description="叙事节奏：快节奏/中节奏/慢节奏；判不准留空"
    )


class EmotionalEngine(BaseModel):
    """本章的情绪驱动力（`docs/harness-alignment.md` §E6）。

    **这一格是 §E6 那条断链的本体**：提取提示词第 7 节一直在要它、输出示例也带着它，
    而这里没有对应字段 —— `model_validate_json()` + `model_dump()` 会把模型交付的这份观察
    **静默丢掉**（Pydantic v2 默认忽略多余键，连 warning 都不发）。实测真实作品 11 份 L1
    里 0 份有它，而 `analyze_structure` 一直拿 `l1.get("emotional_engine", {})` 当数据算统计。

    字段全部**没有 plausible default**（与 `StyleFeatures` 同一条纪律）：下游用它算
    "高强度章节数""情绪平缓段""爽点间隔"，一个填出来的 `intensity=5` 或
    `core_emotion="爽感"` 会冒充一次真的观察 —— 而"没测到"与"测到 0/测到 5"
    在给作者的报告里必须长得不一样。判不准就是 `None`。

    `core_emotion` 的四个取值**与创作判据共用一套词**（能力正文 `[情绪优先]`：期待感/爽感/
    危机感/代入感）。两边本来各写各的 —— 观测侧那套是**五个旧词**，与四感一字不同（字面已被
    `tests/test_emotion_priority_doctrine.py` T38 的全仓封条禁掉，所以这里不复述它；本仓被
    "封条抓到自家证词"咬过三次，每次处置都是**升尺子层级**而不是删掉事故记录，这次照旧）。
    那意味着模型对作者说"这段不推任何一感"时，系统量出来的曲线用的是另一套名字 —— 判断与读数
    永远对不上账。换词表选在这次：实测真实作品 11 份 L1 **一份都没有这一格**，
    所以不存在新旧枚举混存的历史数据（对账由 `tests/test_emotion_priority_doctrine.py` 钉住）。
    """
    core_emotion: Optional[str] = Field(
        default=None,
        description="本章主要制造的读者体验：期待感/爽感/危机感/代入感（四选一，与能力正文"
                    " `[情绪优先]` 同一套词）；主导不了就留空"
    )
    intensity: Optional[int] = Field(
        default=None, ge=1, le=10,
        description="情绪强度 1-10（1=平淡，10=极致）；判不准留空，不许填一个中间值"
    )
    trigger_pattern: Optional[str] = Field(
        default=None,
        description="本章情绪触发方式，一句话（如「身份压制→暗中布局→当众打脸→全场震惊」）"
    )
    emotion_curve: Optional[str] = Field(
        default=None, description="情绪曲线方向：上升/下降/波动/持平；判不准留空"
    )
    reader_hook: Optional[str] = Field(
        default=None, description="本章为什么让读者想继续看下去，一句话；判不准留空"
    )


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

    open_loops: List[OpenLoop] = Field(default_factory=list, description="伏笔列表")
    conflicts: List[Conflict] = Field(default_factory=list, description="冲突列表")
    concepts: List[Concept] = Field(default_factory=list, description="概念列表（规则设定）")
    style_features: Optional[StyleFeatures] = Field(default=None, description="文风特征（用于续写）")
    emotional_engine: Optional[EmotionalEngine] = Field(
        default=None,
        description="情绪引擎（§E6）：续写时保持情绪一致与跨章节奏读数的唯一数据源"
    )
    story_state: Optional[StoryStateExtraction] = Field(
        default=None, description="故事状态账本区块（供长篇一致性引擎消费，一次提取两处用）"
    )
    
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
                        "type": "人物"
                    }
        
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

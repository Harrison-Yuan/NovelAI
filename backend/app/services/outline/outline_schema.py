"""
核心大纲数据结构Schema

基于事件溯源(Event Sourcing)和ECS(Entity Component System)模式设计
这是既定的、不可更改的Schema，后续所有数据维护基于此结构

六层架构：
1. meta - 元数据层
2. entities - 实体库(ECS模式)
3. relations - 关系图谱
4. timeline - 叙事流(事件溯源核心)
5. cache_current_state - 状态快照缓存
6. plot_hooks - 伏笔追踪
"""

from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum


# ============ 枚举定义 ============

class EntityType(str, Enum):
    """实体类型"""
    CHARACTER = "Character"
    ITEM = "Item"
    LOCATION = "Location"
    ORGANIZATION = "Organization"
    CONCEPT = "Concept"


class RelationType(str, Enum):
    """关系类型"""
    ALLY = "ALLY"           # 盟友
    ENEMY = "ENEMY"         # 敌对
    FAMILY = "FAMILY"       # 亲属
    MENTOR = "MENTOR"       # 师徒
    LOVER = "LOVER"         # 恋人
    MEMBER = "MEMBER"       # 成员
    OWNS = "OWNS"           # 拥有
    LOCATED_AT = "LOCATED_AT"  # 位于


class StateOpType(str, Enum):
    """状态操作类型"""
    ADD = "ADD"     # 添加
    SET = "SET"     # 设置
    REMOVE = "REMOVE"  # 移除


class VerificationStatus(str, Enum):
    """验证状态"""
    UNVERIFIED = "unverified"  # 未验证（AI提取）
    VERIFIED = "verified"       # 已验证（人工确认）
    MANUAL = "manual"          # 手动输入


class HookStatus(str, Enum):
    """伏笔状态"""
    ACTIVE = "active"      # 活跃（未回收）
    RESOLVED = "resolved"  # 已回收


# ============ 1. 元数据层 ============

class OutlineMeta(BaseModel):
    """元数据"""
    project_id: str = Field(..., description="项目ID")
    title: str = Field(default="", description="作品标题")
    latest_chapter_processed: int = Field(default=0, description="已处理的最新章节")
    snapshot_valid_hash: str = Field(default="", description="快照有效性哈希（用于缓存校验）")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())


# ============ 2. 实体库 (ECS Pattern) ============

class EntityComponent(BaseModel):
    """实体组件（ECS动态组件）"""
    # 通用组件示例，可扩展
    pass


class CharacterComponents(BaseModel):
    """角色组件"""
    health: Optional[Dict[str, Any]] = Field(default=None, description="健康/生命")
    inventory: Optional[Dict[str, Any]] = Field(default=None, description="背包/物品")
    cultivation: Optional[Dict[str, Any]] = Field(default=None, description="修炼/等级")
    skills: Optional[List[str]] = Field(default=None, description="技能列表")


class Entity(BaseModel):
    """实体（ECS模式）"""
    entity_id: str = Field(..., description="实体ID（如char_001）")
    type: EntityType = Field(..., description="实体类型")
    name: str = Field(..., description="实体名称")
    static_traits: List[str] = Field(default_factory=list, description="静态特质（通常不变）")
    components: Dict[str, Any] = Field(default_factory=dict, description="动态组件")
    first_appeared_chapter: int = Field(default=0, description="首次出现章节")
    description: str = Field(default="", description="描述")
    
    class Config:
        use_enum_values = True


# ============ 3. 关系图谱 ============

class Relation(BaseModel):
    """关系（图谱边）"""
    relation_id: str = Field(..., description="关系ID")
    source: str = Field(..., description="源实体ID")
    target: str = Field(..., description="目标实体ID")
    type: str = Field(..., description="关系类型")
    attributes: Dict[str, Any] = Field(default_factory=dict, description="关系属性")
    established_at_chapter: int = Field(default=0, description="建立章节")
    last_updated_at_chapter: int = Field(default=0, description="最后更新章节")
    confidence: float = Field(default=0.5, ge=0.0, le=1.0, description="置信度")


# ============ 4. 叙事流 (Event Sourcing) ============

class StateOp(BaseModel):
    """状态操作（Diff记录）"""
    op: StateOpType = Field(..., description="操作类型")
    target: str = Field(..., description="目标路径（如char_001.components.inventory）")
    value: Any = Field(default=None, description="值")
    
    class Config:
        use_enum_values = True


class EventVerification(BaseModel):
    """事件验证（HITL人在回路）"""
    status: VerificationStatus = Field(default=VerificationStatus.UNVERIFIED)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    verified_by: Optional[str] = Field(default=None, description="验证者")
    verified_at: Optional[str] = Field(default=None, description="验证时间")
    
    class Config:
        use_enum_values = True


class TimelineEvent(BaseModel):
    """叙事事件（事件溯源核心）"""
    event_id: str = Field(..., description="事件ID（如evt_50_01）")
    description: str = Field(..., description="事件描述")
    importance: int = Field(default=5, ge=1, le=10, description="重要性")
    state_ops: List[StateOp] = Field(default_factory=list, description="状态变更记录")
    verification: EventVerification = Field(default_factory=EventVerification)
    participants: List[str] = Field(default_factory=list, description="参与实体ID")


class ChapterTimeline(BaseModel):
    """章节时间线"""
    chapter_num: int = Field(..., description="章节号")
    chapter_title: str = Field(default="", description="章节标题")
    events: List[TimelineEvent] = Field(default_factory=list, description="事件列表")
    summary: str = Field(default="", description="章节摘要")


class VolumeTimeline(BaseModel):
    """卷时间线"""
    vol_id: int = Field(..., description="卷号")
    vol_title: str = Field(default="", description="卷标题")
    chapters: List[ChapterTimeline] = Field(default_factory=list, description="章节列表")


# ============ 5. 状态快照缓存 ============

class StateSnapshot(BaseModel):
    """状态快照（缓存，非存储）"""
    generated_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    valid_until_chapter: int = Field(default=0, description="有效至章节")
    entity_states: Dict[str, Dict[str, Any]] = Field(
        default_factory=dict, 
        description="实体当前状态（通过state_ops计算）"
    )


# ============ 6. 伏笔追踪 ============

class PlotHook(BaseModel):
    """伏笔"""
    hook_id: str = Field(..., description="伏笔ID")
    description: str = Field(..., description="伏笔描述")
    planted_at_chapter: int = Field(..., description="埋设章节")
    resolved_at_chapter: Optional[int] = Field(default=None, description="回收章节")
    status: HookStatus = Field(default=HookStatus.ACTIVE)
    related_entities: List[str] = Field(default_factory=list, description="相关实体")
    
    class Config:
        use_enum_values = True


class PlotHooks(BaseModel):
    """伏笔追踪器"""
    active: List[PlotHook] = Field(default_factory=list, description="活跃伏笔")
    resolved: List[PlotHook] = Field(default_factory=list, description="已回收伏笔")


# ============ 核心大纲结构 ============

class NovelOutline(BaseModel):
    """
    核心大纲数据结构
    
    这是既定的、不可更改的Schema
    所有数据通过L1/L2提取填充，或用户手动编辑
    """
    
    # 1. 元数据
    meta: OutlineMeta = Field(..., description="元数据")
    
    # 2. 实体库
    entities: Dict[str, Entity] = Field(default_factory=dict, description="实体库")
    
    # 3. 关系图谱
    relations: List[Relation] = Field(default_factory=list, description="关系图谱")
    
    # 4. 叙事流
    timeline: List[VolumeTimeline] = Field(default_factory=list, description="叙事流")
    
    # 5. 状态快照缓存
    cache_current_state: Optional[StateSnapshot] = Field(default=None, description="状态快照缓存")
    
    # 6. 伏笔追踪
    plot_hooks: PlotHooks = Field(default_factory=PlotHooks, description="伏笔追踪")
    
    def get_entity(self, entity_id: str) -> Optional[Entity]:
        """获取实体"""
        return self.entities.get(entity_id)
    
    def get_chapter(self, chapter_num: int) -> Optional[ChapterTimeline]:
        """获取章节"""
        for vol in self.timeline:
            for ch in vol.chapters:
                if ch.chapter_num == chapter_num:
                    return ch
        return None
    
    def get_active_hooks(self) -> List[PlotHook]:
        """获取活跃伏笔"""
        return self.plot_hooks.active
    
    def invalidate_cache(self):
        """使缓存失效"""
        self.cache_current_state = None


# ============ 工厂函数 ============

def create_empty_outline(project_id: str, title: str = "") -> NovelOutline:
    """创建空白大纲"""
    return NovelOutline(
        meta=OutlineMeta(
            project_id=project_id,
            title=title
        )
    )

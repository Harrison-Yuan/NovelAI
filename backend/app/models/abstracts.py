"""
抽象索引数据模型

分层抽象架构：
- ChapterAbstract: 章节级抽象（300字）
- VolumeAbstract: 卷级抽象（800字）
- WorkAbstract: 作品级抽象（1500字）
- PlotStructureIndex: 情节进展索引
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from app.models import Base


class ChapterAbstract(Base):
    """章节抽象表"""
    __tablename__ = "chapter_abstracts"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    chapter_id = Column(String(6), nullable=False, unique=True, index=True, comment="章节ID")
    chapter_number = Column(Integer, nullable=False, comment="章节序号")
    work_id = Column(String(6), nullable=False, index=True, comment="作品ID")
    volume_id = Column(String(6), nullable=True, index=True, comment="卷ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="用户ID")
    
    # 抽象内容（JSON格式）- 15维度完整体系
    abstract = Column(JSON, nullable=False, comment="章节抽象数据")
    # 结构：
    # {
    #   # === A. 叙事维度 ===
    #   "core_plot": {
    #     "summary": "核心情节摘要（100字）",
    #     "plot_type": "exposition|rising_action|climax|falling_action|resolution",
    #     "plot_intensity": 1-10,
    #     "key_events": [{"event": "事件", "importance": "critical|major|minor", "timestamp": "时间"}]
    #   },
    #   "character_dynamics": {
    #     "角色名": {
    #       "actions": ["行为1", "行为2"],
    #       "goals": "目标",
    #       "obstacles": "障碍",
    #       "decisions": ["决策"],
    #       "emotional_arc": {"start": "开始情绪", "end": "结束情绪", "turning_point": "转折点"},
    #       "relationships_changed": [{"with": "角色B", "change": "变化"}],
    #       "growth": "成长"
    #     }
    #   },
    #   "conflict_progress": {
    #     "矛盾名": {
    #       "type": "internal|external|interpersonal|societal",
    #       "stage": "introduction|escalation|peak|resolution",
    #       "intensity_change": "+2",
    #       "new_complications": ["复杂因素"],
    #       "resolution_hints": "解决线索"
    #     }
    #   },
    #   "foreshadowing_and_callbacks": {
    #     "foreshadowing": [{"content": "伏笔", "type": "hint|symbol|dialogue|event", "target": "预示", "subtlety": "obvious|moderate|subtle"}],
    #     "callbacks": [{"reference": "呼应内容", "chapter": "第X章", "significance": "意义"}]
    #   },
    #   
    #   # === B. 场景维度 ===
    #   "scene_structure": {
    #     "scenes": [{"location": "地点", "time": "时间", "duration": "时长", "participants": ["角色"], "scene_type": "action|dialogue|description|reflection", "purpose": "目的", "mood": "氛围"}],
    #     "scene_transitions": [{"from": "场景A", "to": "场景B", "method": "cut|fade|continuous"}]
    #   },
    #   "spatiotemporal_info": {
    #     "timeline": {"absolute_time": "具体时间", "relative_time": "相对位置", "time_span": "时间跨度", "time_flow": "linear|flashback|flash_forward|parallel"},
    #     "locations": [{"name": "地点", "type": "indoor|outdoor|virtual", "significance": "意义", "first_appearance": true|false}],
    #     "world_building": ["新设定"]
    #   },
    #   "sensory_and_atmosphere": {
    #     "dominant_senses": ["visual", "auditory", "tactile", "olfactory", "gustatory"],
    #     "atmosphere": {"overall": "整体氛围", "keywords": ["关键词"], "intensity": 1-10},
    #     "symbolic_elements": [{"symbol": "象征物", "meaning": "意义"}]
    #   },
    #   
    #   # === C. 创作维度 ===
    #   "emotional_tone": {
    #     "primary_emotion": "主要情绪",
    #     "secondary_emotions": ["次要情绪"],
    #     "emotional_intensity": 1-10,
    #     "emotional_variety": "单一|丰富",
    #     "reader_impact": "读者反应"
    #   },
    #   "narrative_pacing": {
    #     "overall_pace": "slow|moderate|fast|varied",
    #     "pace_changes": [{"position": "位置", "from": "原节奏", "to": "新节奏", "reason": "原因"}],
    #     "tension_curve": [0.3, 0.5, 0.7, 0.9, 0.6],
    #     "pacing_techniques": ["dialogue", "action", "description", "reflection"]
    #   },
    #   "narrative_perspective": {
    #     "pov": "first_person|third_person_limited|third_person_omniscient|second_person",
    #     "pov_character": "视角角色",
    #     "pov_shifts": [{"to_character": "角色", "reason": "原因"}],
    #     "narrative_distance": "close|moderate|distant",
    #     "reliability": "reliable|unreliable"
    #   },
    #   "dialogue_and_monologue": {
    #     "dialogue_ratio": 0.4,
    #     "key_dialogues": [{"speaker": "说话者", "content": "内容", "significance": "意义", "subtext": "潜台词"}],
    #     "dialogue_functions": ["reveal_character", "advance_plot", "create_tension", "provide_info"],
    #     "internal_monologue": [{"character": "角色", "content": "独白", "reveals": "揭示"}]
    #   },
    #   "writing_techniques": {
    #     "literary_devices": [{"device": "手法", "example": "例子", "effect": "效果"}],
    #     "narrative_techniques": ["技巧"],
    #     "style_features": ["风格特征"],
    #     "unique_elements": ["独特元素"]
    #   },
    #   "theme_and_meaning": {
    #     "themes": [{"theme": "主题", "how_explored": "探讨方式", "depth": "surface|moderate|deep"}],
    #     "moral_questions": ["道德问题"],
    #     "philosophical_elements": ["哲学思考"],
    #     "social_commentary": "社会评论"
    #   },
    #   "chapter_function": {
    #     "primary_function": "exposition|development|climax|transition|resolution",
    #     "story_contribution": "贡献",
    #     "can_be_skipped": false,
    #     "importance_score": 8,
    #     "dependencies": {"requires": ["前置章节"], "enables": ["后续章节"]}
    #   },
    #   "creation_context": {
    #     "continuation_points": ["续写点"],
    #     "unresolved_threads": ["未解决线索"],
    #     "setup_for_future": ["未来铺垫"],
    #     "creative_opportunities": ["创作机会"]
    #   }
    # }
    
    # 向量索引ID（Faiss）
    vector_id = Column(Integer, nullable=True, comment="Faiss向量索引ID")
    
    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")
    
    def __repr__(self):
        return f"<ChapterAbstract(chapter_id={self.chapter_id}, chapter_number={self.chapter_number})>"


class VolumeAbstract(Base):
    """卷级抽象表"""
    __tablename__ = "volume_abstracts"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    volume_id = Column(String(6), nullable=False, unique=True, index=True, comment="卷ID")
    volume_number = Column(Integer, nullable=False, comment="卷序号")
    work_id = Column(String(6), nullable=False, index=True, comment="作品ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="用户ID")
    
    # 抽象内容（JSON格式）
    abstract = Column(JSON, nullable=False, comment="卷级抽象数据")
    # 结构：
    # {
    #   "theme": "卷主题（50字）",
    #   "main_storyline": "主要情节线（200字）",
    #   "character_growth": {"角色名": "成长描述（100字）"},
    #   "conflict_evolution": {"矛盾名": "演变描述（100字）"},
    #   "key_turning_points": ["转折点1", "转折点2"],
    #   "role_in_story": "在全书中的位置（100字）"
    # }
    
    # 向量索引ID（Faiss）
    vector_id = Column(Integer, nullable=True, comment="Faiss向量索引ID")
    
    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")
    
    def __repr__(self):
        return f"<VolumeAbstract(volume_id={self.volume_id}, volume_number={self.volume_number})>"


class WorkAbstract(Base):
    """作品级抽象表"""
    __tablename__ = "work_abstracts"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    work_id = Column(String(6), nullable=False, unique=True, index=True, comment="作品ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="用户ID")
    
    # 抽象内容（JSON格式）
    abstract = Column(JSON, nullable=False, comment="作品级抽象数据")
    # 结构：
    # {
    #   "overall_summary": "整体概要（300字）",
    #   "core_themes": ["主题1", "主题2"],
    #   "main_characters": {
    #     "角色名": {
    #       "role": "角色定位",
    #       "arc": "角色弧光（100字）",
    #       "key_traits": ["特质1", "特质2"]
    #     }
    #   },
    #   "main_conflicts": {
    #     "内部矛盾": {"矛盾名": "描述"},
    #     "外部矛盾": {"矛盾名": "描述"}
    #   },
    #   "worldbuilding": {
    #     "修炼体系": "...",
    #     "地理设定": "...",
    #     "势力分布": "..."
    #   },
    #   "narrative_structure": "叙事结构"
    # }
    
    # 向量索引ID（Faiss）
    vector_id = Column(Integer, nullable=True, comment="Faiss向量索引ID")
    
    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")
    
    def __repr__(self):
        return f"<WorkAbstract(work_id={self.work_id})>"


class PlotStructureIndex(Base):
    """情节进展索引表"""
    __tablename__ = "plot_structure_indexes"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    work_id = Column(String(6), nullable=False, unique=True, index=True, comment="作品ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True, comment="用户ID")
    
    # 情节结构（JSON格式）
    plot_structure = Column(JSON, nullable=False, comment="情节进展结构")
    # 结构：
    # {
    #   "opening": {
    #     "chapters": [1, 20],
    #     "stage": "开端期",
    #     "summary": "阶段摘要（200字）",
    #     "key_events": ["关键事件1", "关键事件2"],
    #     "character_state": {"角色名": "状态描述"},
    #     "conflict_state": {"矛盾名": "状态描述"}
    #   },
    #   "development": {...},
    #   "climax": {...},
    #   "ending": {...}
    # }
    
    # 当前位置
    current_position = Column(JSON, nullable=True, comment="当前创作位置")
    # 结构：
    # {
    #   "chapter": 35,
    #   "stage": "发展期",
    #   "progress": 35,
    #   "stage_progress": "37.5%"
    # }
    
    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")
    
    def __repr__(self):
        return f"<PlotStructureIndex(work_id={self.work_id})>"

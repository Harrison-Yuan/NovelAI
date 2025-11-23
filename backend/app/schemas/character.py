from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime

# ===================== 人物塑造核心数据结构 =====================

class CharacterMotivation(BaseModel):
    """角色动机"""
    core_desire: Optional[str] = Field(None, description="核心欲望")
    deepest_fear: Optional[str] = Field(None, description="最深恐惧")
    driving_force: Optional[str] = Field(None, description="驱动力")
    motivation_description: Optional[str] = Field(None, description="动机描述")

class CharacterPersonality(BaseModel):
    """角色性格"""
    primary_traits: Optional[List[str]] = Field(default_factory=list, description="主要特质")
    secondary_traits: Optional[List[str]] = Field(default_factory=list, description="次要特质")
    behavior_patterns: Optional[List[str]] = Field(default_factory=list, description="行为模式")
    speech_style: Optional[str] = Field(None, description="说话风格")
    emotional_response: Optional[str] = Field(None, description="情感反应")

class CharacterArc(BaseModel):
    """角色弧线"""
    starting_point: Optional[str] = Field(None, description="起始点")
    growth_direction: Optional[str] = Field(None, description="成长方向")
    key_transformations: Optional[List[str]] = Field(default_factory=list, description="关键转变")
    final_state: Optional[str] = Field(None, description="最终状态")
    growth_catalyst: Optional[str] = Field(None, description="成长催化剂")

class CharacterIdentity(BaseModel):
    """角色身份"""
    name: Optional[str] = Field(None, description="姓名")
    age: Optional[int] = Field(None, description="年龄")
    gender: Optional[str] = Field(None, description="性别")
    occupation: Optional[str] = Field(None, description="职业")
    social_status: Optional[str] = Field(None, description="社会地位")
    family_background: Optional[str] = Field(None, description="家庭背景")
    growth_experience: Optional[str] = Field(None, description="成长经历")
    special_encounters: Optional[List[str]] = Field(default_factory=list, description="特殊遭遇")

class CharacterPainAndDesire(BaseModel):
    """角色痛苦与欲望"""
    pain_points: Optional[List[str]] = Field(default_factory=list, description="痛点")
    core_wound: Optional[str] = Field(None, description="核心创伤")
    unresolved_issues: Optional[List[str]] = Field(default_factory=list, description="未解决问题")
    desires: Optional[List[str]] = Field(default_factory=list, description="欲望")
    ultimate_goal: Optional[str] = Field(None, description="终极目标")

class CharacterTagsAndAbilities(BaseModel):
    """角色标签与能力"""
    unique_tags: Optional[List[str]] = Field(default_factory=list, description="独特标签")
    memorable_traits: Optional[List[str]] = Field(default_factory=list, description="记忆点")
    core_abilities: Optional[List[str]] = Field(default_factory=list, description="核心能力")
    special_talents: Optional[List[str]] = Field(default_factory=list, description="特殊天赋")
    golden_fingers: Optional[List[str]] = Field(default_factory=list, description="金手指")

class CharacterActionAndConflict(BaseModel):
    """角色行动与冲突"""
    typical_actions: Optional[List[str]] = Field(default_factory=list, description="典型行为")
    decision_patterns: Optional[List[str]] = Field(default_factory=list, description="决策模式")
    conflict_responses: Optional[List[str]] = Field(default_factory=list, description="冲突反应")
    moral_choices: Optional[List[str]] = Field(default_factory=list, description="道德选择")
    crisis_behaviors: Optional[List[str]] = Field(default_factory=list, description="危机行为")

class RelationshipPatterns(BaseModel):
    """关系模式"""
    with_allies: Optional[str] = Field(None, description="与盟友的关系")
    with_enemies: Optional[str] = Field(None, description="与敌人的关系")
    with_lovers: Optional[str] = Field(None, description="与恋人的关系")
    with_family: Optional[str] = Field(None, description="与家人的关系")

class CharacterDialogueAndRelations(BaseModel):
    """角色对话与关系"""
    speaking_style: Optional[str] = Field(None, description="说话风格")
    catchphrases: Optional[List[str]] = Field(default_factory=list, description="口头禅")
    vocabulary_style: Optional[str] = Field(None, description="词汇风格")
    relationship_patterns: Optional[RelationshipPatterns] = Field(None, description="关系模式")

class HighlightMoment(BaseModel):
    """高光时刻"""
    description: Optional[str] = Field(None, description="描述")
    impact: Optional[str] = Field(None, description="影响")
    reader_emotion: Optional[str] = Field(None, description="读者情感")

class LowValleyMoment(BaseModel):
    """低谷时刻"""
    description: Optional[str] = Field(None, description="描述")
    growth_trigger: Optional[str] = Field(None, description="成长触发")
    recovery_method: Optional[str] = Field(None, description="恢复方法")

class CharacterHighsAndLows(BaseModel):
    """角色高光与低谷"""
    highlight_moments: Optional[List[HighlightMoment]] = Field(default_factory=list, description="高光时刻")
    low_valley_moments: Optional[List[LowValleyMoment]] = Field(default_factory=list, description="低谷时刻")
    emotional_curve: Optional[str] = Field(None, description="情感曲线")

class CharacterChange(BaseModel):
    """角色变化"""
    before: Optional[str] = Field(None, description="变化前")
    after: Optional[str] = Field(None, description="变化后")
    evidence: Optional[str] = Field(None, description="证据")

class CharacterTransformation(BaseModel):
    """角色转变成长"""
    growth_completion: Optional[str] = Field(None, description="成长完成度")
    pain_resolution: Optional[str] = Field(None, description="痛苦解决")
    desire_fulfillment: Optional[str] = Field(None, description="欲望实现")
    character_changes: Optional[List[CharacterChange]] = Field(default_factory=list, description="角色变化")
    final_realization: Optional[str] = Field(None, description="最终领悟")

class CharacterProfile(BaseModel):
    """完整的角色档案"""
    character_type: Optional[str] = Field(None, description="角色类型")
    motivation: Optional[CharacterMotivation] = Field(None, description="动机系统")
    personality: Optional[CharacterPersonality] = Field(None, description="性格特质")
    arc: Optional[CharacterArc] = Field(None, description="人物弧线")
    identity: Optional[CharacterIdentity] = Field(None, description="身份信息")
    pain_and_desire: Optional[CharacterPainAndDesire] = Field(None, description="痛苦与欲望")
    tags_and_abilities: Optional[CharacterTagsAndAbilities] = Field(None, description="标签与能力")
    action_and_conflict: Optional[CharacterActionAndConflict] = Field(None, description="行动与冲突")
    dialogue_and_relations: Optional[CharacterDialogueAndRelations] = Field(None, description="对话与关系")
    highs_and_lows: Optional[CharacterHighsAndLows] = Field(None, description="高光与低谷")
    transformation: Optional[CharacterTransformation] = Field(None, description="转变成长")
    version: Optional[int] = Field(1, description="版本号")
    
    class Config:
        extra = "ignore"  # 忽略额外字段，避免验证错误

# ===================== 元数据结构 =====================

class CompletionStatus(BaseModel):
    """完成状态"""
    motivation: bool = Field(False, description="动机完成状态")
    personality: bool = Field(False, description="性格完成状态")
    arc: bool = Field(False, description="弧线完成状态")
    identity: bool = Field(False, description="身份完成状态")
    pain_and_desire: bool = Field(False, description="痛苦与欲望完成状态")
    tags_and_abilities: bool = Field(False, description="标签与能力完成状态")
    action_and_conflict: bool = Field(False, description="行动与冲突完成状态")
    dialogue_and_relations: bool = Field(False, description="对话与关系完成状态")
    highs_and_lows: bool = Field(False, description="高光与低谷完成状态")
    transformation: bool = Field(False, description="转变成长完成状态")

class AIGenerationHistory(BaseModel):
    """AI生成历史"""
    section: str = Field(..., description="生成的部分")
    generated_at: datetime = Field(..., description="生成时间")
    prompt_used: str = Field(..., description="使用的提示词")

class CharacterMetadata(BaseModel):
    """角色元数据"""
    completion_status: Optional[CompletionStatus] = Field(None, description="完成状态")
    completeness_score: Optional[float] = Field(0.0, description="完整度评分")
    last_edited_section: Optional[str] = Field(None, description="最后编辑的部分")
    ai_generation_history: Optional[List[AIGenerationHistory]] = Field(default_factory=list, description="AI生成历史")

# ===================== API请求/响应模型 =====================

class CharacterCreateRequest(BaseModel):
    """创建角色请求"""
    name: str = Field(..., description="角色名称")
    work_id: Optional[str] = Field(None, description="所属作品ID")
    category_id: Optional[str] = Field(None, description="所属分类ID")
    description: Optional[str] = Field(None, description="角色描述")
    character_profile: Optional[CharacterProfile] = Field(None, description="角色档案")

class CharacterUpdateRequest(BaseModel):
    """更新角色请求"""
    name: Optional[str] = Field(None, description="角色名称")
    description: Optional[str] = Field(None, description="角色描述")
    character_profile: Optional[CharacterProfile] = Field(None, description="角色档案")

class CharacterSectionUpdateRequest(BaseModel):
    """角色部分更新请求"""
    section_data: Dict[str, Any] = Field(..., description="部分数据")

class CharacterResponse(BaseModel):
    """角色响应"""
    id: int = Field(..., description="角色ID")
    name: str = Field(..., description="角色名称")
    work_id: Optional[str] = Field(None, description="所属作品ID")
    description: Optional[str] = Field(None, description="角色描述")
    personality: Optional[str] = Field(None, description="性格特征")
    background: Optional[str] = Field(None, description="背景故事")
    character_profile: Optional[CharacterProfile] = Field(None, description="角色档案")
    completion_status: Optional[CompletionStatus] = Field(None, description="完成状态")
    completeness_score: Optional[float] = Field(None, description="完整度评分")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="更新时间")

class CharacterListItem(BaseModel):
    """角色列表项"""
    id: int = Field(..., description="角色ID")
    name: str = Field(..., description="角色名称")
    work_id: Optional[str] = Field(None, description="所属作品ID")
    completeness_score: Optional[float] = Field(None, description="完整度评分")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="更新时间")

class CharacterAnalysisRequest(BaseModel):
    """角色分析请求"""
    character_id: int = Field(..., description="角色ID")
    analysis_type: str = Field(..., description="分析类型")

class CharacterAnalysisResponse(BaseModel):
    """角色分析响应"""
    character_id: int = Field(..., description="角色ID")
    analysis_type: str = Field(..., description="分析类型")
    analysis_result: Dict[str, Any] = Field(..., description="分析结果")
    suggestions: List[str] = Field(default_factory=list, description="改进建议")

class CharacterConfigResponse(BaseModel):
    """角色配置响应"""
    sections: List[str] = Field(..., description="可用的部分")
    driving_forces: List[str] = Field(..., description="驱动力选项")
    personality_traits: List[str] = Field(..., description="性格特质选项")
    speech_styles: List[str] = Field(..., description="说话风格选项")
    relationship_types: List[str] = Field(..., description="关系类型选项")

class CharacterGenerationRequest(BaseModel):
    """角色生成请求"""
    character_id: int = Field(..., description="角色ID")
    section: str = Field(..., description="要生成的部分")
    context: Optional[Dict[str, Any]] = Field(None, description="生成上下文")
    prompt: Optional[str] = Field(None, description="自定义提示词")

class CharacterGenerationResponse(BaseModel):
    """角色生成响应"""
    character_id: int = Field(..., description="角色ID")
    section: str = Field(..., description="生成的部分")
    generated_content: Dict[str, Any] = Field(..., description="生成的内容")
    prompt_used: str = Field(..., description="使用的提示词")
    generated_at: datetime = Field(..., description="生成时间")
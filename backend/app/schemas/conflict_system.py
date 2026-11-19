from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.base import ApiResponse

# ======================== 矛盾体系相关Schema ========================

class ConflictBase(BaseModel):
    """单个冲突基础模式"""
    id: Optional[str] = Field(None, description="冲突ID")
    title: str = Field(..., description="冲突标题")
    description: str = Field(..., description="冲突描述")
    intensity: str = Field(default="medium", description="冲突强度: low, medium, high")
    tags: List[str] = Field(default_factory=list, description="冲突标签")

class MainPlotConflict(ConflictBase):
    """主线冲突模式"""
    conflict_type: str = Field(..., description="冲突类型: character, environment, obstacle")
    start_chapter: Optional[int] = Field(None, description="开始章节")
    peak_chapter: Optional[int] = Field(None, description="高潮章节")
    end_chapter: Optional[int] = Field(None, description="结束章节")

class EpisodicConflict(ConflictBase):
    """情景冲突模式"""
    scene_type: str = Field(..., description="场景类型")
    duration: str = Field(default="single", description="持续时间: single, short, medium, long")

class InternalConflict(ConflictBase):
    """内在冲突模式"""
    character_id: Optional[str] = Field(None, description="关联角色ID")
    character_name: Optional[str] = Field(None, description="关联角色名称")
    conflict_source: str = Field(..., description="冲突来源: values, goals, fears, past")
    resolution_type: str = Field(default="growth", description="解决方式: growth, acceptance, change")

class StoryStructureConflict(BaseModel):
    """故事结构冲突设置"""
    act1_conflicts: List[str] = Field(default_factory=list, description="第一幕冲突设置")
    act2_conflicts: List[str] = Field(default_factory=list, description="第二幕冲突设置")
    act3_conflicts: List[str] = Field(default_factory=list, description="第三幕冲突设置")
    climax_conflict: Optional[str] = Field(None, description="高潮冲突")
    resolution_strategy: Optional[str] = Field(None, description="解决策略")

class ConflictDistributionStrategy(BaseModel):
    """矛盾分布策略"""
    chapter_conflict_density: Dict[str, float] = Field(
        default_factory=lambda: {"act1": 0.3, "act2": 0.7, "act3": 0.5},
        description="章节矛盾密度控制"
    )
    conflict_type_distribution: Dict[str, float] = Field(
        default_factory=lambda: {"character": 0.4, "environment": 0.3, "obstacle": 0.3},
        description="矛盾类型分布"
    )
    intensity_curve: Dict[str, Any] = Field(
        default_factory=lambda: {
            "pattern": "wave",
            "peaks": [],
            "valleys": []
        },
        description="矛盾强度曲线"
    )
    main_conflict_mapping: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="主线冲突映射"
    )

class ConflictSystemBase(BaseModel):
    """矛盾体系基础模式"""
    core_conflict: Optional[str] = Field(None, description="核心冲突描述")
    core_conflict_theme: Optional[str] = Field(None, description="核心冲突主题")
    main_plot_conflicts: List[MainPlotConflict] = Field(default_factory=list, description="主线冲突列表")
    episodic_conflicts: List[EpisodicConflict] = Field(default_factory=list, description="情景冲突列表")
    internal_conflicts: List[InternalConflict] = Field(default_factory=list, description="内在冲突列表")
    story_structure: Optional[StoryStructureConflict] = Field(None, description="故事结构冲突设置")
    conflict_distribution: Optional[ConflictDistributionStrategy] = Field(None, description="矛盾分布策略")
    conflict_extra: Optional[Dict[str, Any]] = Field(default_factory=dict, description="扩展字段")

class ConflictSystemCreate(ConflictSystemBase):
    """矛盾体系创建模式"""
    work_id: str = Field(..., description="所属作品ID")

class ConflictSystemUpdate(ConflictSystemBase):
    """矛盾体系更新模式"""
    pass

class ConflictSystemResponse(ConflictSystemBase):
    """矛盾体系响应模式"""
    id: int
    work_id: str
    user_id: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ======================== 简化的矛盾体系数据格式 ========================

class SimplifiedConflictData(BaseModel):
    """简化的矛盾体系数据格式 - 与前端ConflictData接口对应"""
    coreConflict: str = Field(default="", description="核心冲突")
    coreConflictTheme: str = Field(default="人与自我", description="核心冲突主题")
    
    # 主线冲突
    characterConflict: str = Field(default="", description="角色冲突")
    environmentConflict: str = Field(default="", description="环境冲突")
    obstacleConflict: str = Field(default="", description="障碍冲突")
    
    # 情景冲突
    episodicConflicts: List[str] = Field(default_factory=list, description="情景冲突列表")
    
    # 内在冲突
    internalConflicts: List[str] = Field(default_factory=list, description="内在冲突列表")
    
    # 故事结构中的冲突设置
    storyStructure: Dict[str, Any] = Field(
        default_factory=lambda: {
            "act1": {
                "conflicts": [],
                "intensity": "low"
            },
            "act2": {
                "conflicts": [],
                "intensity": "high"
            },
            "act3": {
                "conflicts": [],
                "intensity": "medium"
            }
        },
        description="故事结构冲突设置"
    )

class SimplifiedConflictSystemUpdate(BaseModel):
    """简化的矛盾体系更新模式"""
    coreConflict: Optional[str] = Field(None, description="核心冲突")
    coreConflictTheme: Optional[str] = Field(None, description="核心冲突主题")
    characterConflict: Optional[str] = Field(None, description="角色冲突")
    environmentConflict: Optional[str] = Field(None, description="环境冲突")
    obstacleConflict: Optional[str] = Field(None, description="障碍冲突")
    episodicConflicts: Optional[List[str]] = Field(None, description="情景冲突列表")
    internalConflicts: Optional[List[str]] = Field(None, description="内在冲突列表")
    storyStructure: Optional[Dict[str, Any]] = Field(None, description="故事结构冲突设置")

class SimplifiedConflictSystemResponse(BaseModel):
    """简化的矛盾体系响应模式"""
    coreConflict: str = Field(default="", description="核心冲突")
    coreConflictTheme: str = Field(default="人与自我", description="核心冲突主题")
    characterConflict: str = Field(default="", description="角色冲突")
    environmentConflict: str = Field(default="", description="环境冲突")
    obstacleConflict: str = Field(default="", description="障碍冲突")
    episodicConflicts: List[str] = Field(default_factory=list, description="情景冲突列表")
    internalConflicts: List[str] = Field(default_factory=list, description="内在冲突列表")
    storyStructure: Dict[str, Any] = Field(default_factory=dict, description="故事结构冲突设置")

# ======================== 矛盾分析相关Schema ========================

class ConflictAnalysisResult(BaseModel):
    """矛盾分析结果"""
    completeness_score: float = Field(..., description="完整性评分 (0-100)")
    core_conflict_strength: float = Field(..., description="核心冲突强度评分 (0-10)")
    conflict_layer_balance: float = Field(..., description="冲突层次平衡度 (0-10)")
    structural_integration: float = Field(..., description="结构整合度 (0-10)")
    suggestions: List[str] = Field(default_factory=list, description="优化建议")
    distribution_suggestion: Optional[ConflictDistributionStrategy] = Field(None, description="分布建议")

class ConflictIssue(BaseModel):
    """矛盾冲突问题"""
    issue_type: str = Field(..., description="问题类型")
    severity: str = Field(..., description="严重程度: low, medium, high")
    description: str = Field(..., description="问题描述")
    suggestion: str = Field(..., description="解决建议")
    affected_conflicts: List[str] = Field(default_factory=list, description="受影响的冲突")

# ======================== API响应Schema ========================

class ConflictSystemApiResponse(ApiResponse):
    """矛盾体系API响应"""
    data: Optional[Union[ConflictSystemResponse, Dict[str, Any], None]] = None

class SimplifiedConflictSystemApiResponse(ApiResponse):
    """简化矛盾体系API响应"""
    data: Optional[Union[SimplifiedConflictSystemResponse, Dict[str, Any], None]] = None

class ConflictAnalysisApiResponse(ApiResponse):
    """矛盾分析API响应"""
    data: Optional[Union[ConflictAnalysisResult, Dict[str, Any], None]] = None

class ConflictSystemListResponse(ApiResponse):
    """矛盾体系列表响应"""
    data: Optional[Union[List[ConflictSystemResponse], Dict[str, Any], None]] = None

# ======================== 大纲生成增强相关Schema ========================

class ConflictEnhancedOutlineRequest(BaseModel):
    """包含矛盾体系的大纲生成请求"""
    work_id: str = Field(..., description="作品ID")
    narrative_structure: str = Field(..., description="叙事结构")
    chapter_count: int = Field(..., description="章节数量")
    use_conflict_system: bool = Field(default=True, description="是否使用矛盾体系")
    conflict_integration_level: str = Field(default="medium", description="矛盾融入程度: low, medium, high")
    additional_requirements: Optional[str] = Field(None, description="额外要求")

class ChapterConflictInfo(BaseModel):
    """章节冲突信息"""
    primary_conflict: Dict[str, Any] = Field(..., description="主要冲突")
    secondary_conflicts: List[Dict[str, Any]] = Field(default_factory=list, description="次要冲突")
    conflict_resolution: Dict[str, List[str]] = Field(
        default_factory=lambda: {"resolved": [], "escalated": [], "introduced": []},
        description="冲突解决情况"
    )

class ChapterPacingInfo(BaseModel):
    """章节节奏信息"""
    tension_level: int = Field(..., description="紧张度 (0-10)")
    conflict_density: float = Field(..., description="冲突密度 (0-1)")
    emotional_impact: str = Field(..., description="情感冲击: low, medium, high, climax")

class EnhancedChapterOutline(BaseModel):
    """增强的章节大纲"""
    chapter_number: int = Field(..., description="章节号")
    title: str = Field(..., description="章节标题")
    summary: str = Field(..., description="章节概要")
    word_count_target: int = Field(..., description="目标字数")
    notes: Optional[str] = Field(None, description="备注")
    
    # 新增矛盾相关字段
    conflicts: Optional[ChapterConflictInfo] = Field(None, description="冲突信息")
    pacing: Optional[ChapterPacingInfo] = Field(None, description="节奏信息")

class ConflictEnhancedOutlineResponse(BaseModel):
    """包含矛盾体系的大纲生成响应"""
    chapters: List[EnhancedChapterOutline] = Field(..., description="章节列表")
    conflict_distribution_summary: Optional[Dict[str, Any]] = Field(None, description="矛盾分布总结")
    overall_conflict_arc: Optional[Dict[str, Any]] = Field(None, description="整体冲突弧光")
    generation_metadata: Optional[Dict[str, Any]] = Field(None, description="生成元数据")
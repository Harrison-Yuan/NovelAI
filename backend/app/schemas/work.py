from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.base import ApiResponse

# ======================== 卷相关Schema ========================

class VolumeCreate(BaseModel):
    """卷创建模式"""
    title: str = Field(..., min_length=1, max_length=255, description="卷标题")

class VolumeUpdate(BaseModel):
    """卷更新模式"""
    title: Optional[str] = Field(None, min_length=1, max_length=255, description="卷标题")
    order: Optional[int] = Field(None, description="卷顺序")

class VolumeResponse(BaseModel):
    """卷响应模式"""
    id: str  # 6位UUID
    work_id: str
    title: str
    order: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ======================== 章节相关Schema ========================

class ChapterCreate(BaseModel):
    """章节创建模式"""
    title: str = Field(..., min_length=1, max_length=255, description="章节标题")
    volume_id: Optional[str] = Field(None, description="所属卷ID (6位UUID)")
    content: Optional[str] = Field("", description="章节内容")
    insert_after_order: Optional[int] = Field(None, description="插入位置：在全书第几章之后插入（不指定则追加到末尾）")
    insert_after_order_in_volume: Optional[int] = Field(None, description="插入位置：在卷内第几章之后插入（不指定则追加到卷末尾）")

class ChapterUpdate(BaseModel):
    """章节更新模式"""
    title: Optional[str] = Field(None, min_length=1, max_length=255, description="章节标题")
    content: Optional[str] = Field(None, description="章节内容")
    volume_id: Optional[str] = Field(None, description="所属卷ID (6位UUID)")
    order: Optional[int] = Field(None, description="章节顺序")

class ChapterResponse(BaseModel):
    """章节响应模式"""
    id: str  # 6位UUID
    work_id: str
    volume_id: Optional[str] = None  # 6位UUID
    title: str
    content: str
    order: int
    word_count: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class VolumeDetailResponse(BaseModel):
    """卷详情响应模式（包含章节）"""
    id: str  # 6位UUID
    work_id: str
    title: str
    order: int
    chapters: List[ChapterResponse] = Field(default_factory=list)
    total_chapters: Optional[int] = Field(None, description="该卷的总章节数")
    chapters_loaded: Optional[int] = Field(None, description="已加载的章节数")
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ======================== 世界观构建相关Schema ========================

class WorldBuildingBase(BaseModel):
    """世界观构建基础模式"""
    environment_setting: Optional[str] = Field(None, description="环境设定")
    social_structure: Optional[str] = Field(None, description="社会结构")
    rule_system: Optional[str] = Field(None, description="规则体系")
    historical_background: Optional[str] = Field(None, description="历史背景")
    worldbuilding_extra: Optional[Dict[str, Any]] = Field(default_factory=dict, description="扩展字段")

class WorldBuildingCreate(WorldBuildingBase):
    """世界观构建创建模式"""
    pass

class SimplifiedSocialData(BaseModel):
    """简化的社会数据格式"""
    env: List[str] = Field(default_factory=list, description="环境设定内容数组")
    soc: List[str] = Field(default_factory=list, description="社会结构内容数组")
    rules: List[str] = Field(default_factory=list, description="规则体系内容数组")
    history: List[str] = Field(default_factory=list, description="历史背景内容数组")

class SimplifiedWorldbuildingData(BaseModel):
    """简化的世界观数据格式 - 用户需要的数据结构"""
    env: List[str] = Field(default_factory=list, description="环境设定内容数组")
    soc: List[str] = Field(default_factory=list, description="社会结构内容数组")
    rules: List[str] = Field(default_factory=list, description="规则体系内容数组")
    history: List[str] = Field(default_factory=list, description="历史背景内容数组")

# 简化的世界观更新和响应模式
class SimplifiedWorldbuildingUpdate(BaseModel):
    """简化的世界观更新模式 - 只包含必要字段"""
    env: List[str] = Field(default_factory=list, description="环境设定内容数组")
    soc: List[str] = Field(default_factory=list, description="社会结构内容数组")
    rules: List[str] = Field(default_factory=list, description="规则体系内容数组")
    history: List[str] = Field(default_factory=list, description="历史背景内容数组")

class SimplifiedWorldbuildingResponse(BaseModel):
    """简化的世界观响应模式"""
    env: List[str] = Field(default_factory=list, description="环境设定内容数组")
    soc: List[str] = Field(default_factory=list, description="社会结构内容数组")
    rules: List[str] = Field(default_factory=list, description="规则体系内容数组")
    history: List[str] = Field(default_factory=list, description="历史背景内容数组")

class WorldBuildingUpdate(BaseModel):
    """世界观构建更新模式"""
    environment_setting: Optional[str] = Field(None, description="环境设定")
    social_structure: Optional[str] = Field(None, description="社会结构")
    rule_system: Optional[str] = Field(None, description="规则体系")
    historical_background: Optional[str] = Field(None, description="历史背景")
    worldbuilding_extra: Optional[Dict[str, Any]] = Field(None, description="扩展字段")
    simplified_data: Optional[SimplifiedWorldbuildingData] = Field(None, description="简化数据格式，根据关键词个数生成")

class WorldBuildingResponse(BaseModel):
    """世界观构建响应模式"""
    id: int
    work_id: str
    environment_setting: Optional[str] = None
    social_structure: Optional[str] = None
    rule_system: Optional[str] = None
    historical_background: Optional[str] = None
    worldbuilding_extra: Dict[str, Any] = Field(default_factory=dict)
    simplified_data: Optional[SimplifiedWorldbuildingData] = None  # 新增简化数据格式
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ======================== 基本配置相关Schema ========================

class StepBasicConfig(BaseModel):
    """基本配置步骤数据模型"""
    novel_genre: str = Field(..., description="小说类型") 
    writing_style: str = Field(..., description="写作风格")
    core_selling_point: str = Field(..., description="核心卖点")
    target_audience: str = Field(..., description="目标读者")



# ======================== 作品相关Schema ========================

class WorkCreate(BaseModel):
    """作品创建模式"""
    work_name: str = Field(..., min_length=1, max_length=255, description="作品名称")
    novel_genre: str = Field(..., min_length=1, max_length=50, description="小说类型")
    writing_style: str = Field(..., min_length=1, max_length=50, description="写作风格")
    core_selling_point: Optional[str] = Field(None, max_length=500, description="核心卖点")
    target_audience: Optional[str] = Field(None, max_length=500, description="目标读者")
    protagonist_archetype: Optional[str] = Field(None, max_length=500, description="主角原型")
    core_theme: Optional[str] = Field(None, max_length=500, description="核心主题")
    basic_info_extra: Optional[Dict[str, Any]] = Field(default_factory=dict, description="基本信息扩展字段")
    
    # 世界观构建信息
    worldbuilding: Optional[WorldBuildingCreate] = Field(None, description="世界观构建信息")
    
class WorkUpdate(BaseModel):
    """作品更新模式"""
    work_name: Optional[str] = Field(None, min_length=1, max_length=255, description="作品名称")
    novel_genre: Optional[str] = Field(None, min_length=1, max_length=50, description="小说类型")
    writing_style: Optional[str] = Field(None, min_length=1, max_length=50, description="写作风格")
    core_selling_point: Optional[str] = Field(None, max_length=500, description="核心卖点")
    target_audience: Optional[str] = Field(None, max_length=500, description="目标读者")
    protagonist_archetype: Optional[str] = Field(None, max_length=500, description="主角原型")
    core_theme: Optional[str] = Field(None, max_length=500, description="核心主题")
    basic_info_extra: Optional[Dict[str, Any]] = Field(None, description="基本信息扩展字段")
    
    # 世界观构建信息
    worldbuilding: Optional[WorldBuildingUpdate] = Field(None, description="世界观构建信息")

class WorkSimpleResponse(BaseModel):
    """作品简化响应模式（用于列表和基础操作）"""
    id: str
    work_name: str
    novel_genre: str
    writing_style: str
    user_id: str  # 6位UUID字符串
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class WorkResponse(BaseModel):
    """作品响应模式"""
    id: str
    work_name: str
    novel_genre: str
    writing_style: str
    core_selling_point: Optional[str] = None
    target_audience: Optional[str] = None
    protagonist_archetype: Optional[str] = None
    core_theme: Optional[str] = None
    cover_image: Optional[str] = None  # 封面图片URL
    total_words: int = 0  # 总字数（从章节统计）
    basic_info_extra: Dict[str, Any] = Field(default_factory=dict)
    user_id: str  # 6位UUID字符串
    created_at: datetime
    updated_at: datetime
    
    # 世界观构建信息
    worldbuilding: Optional[WorldBuildingResponse] = None
    
    class Config:
        from_attributes = True

# ======================== 拆分后的配置响应 Schema ========================

class StepThemeConfig(BaseModel):
    """主题配置步骤数据模型"""
    work_name: str = Field(..., description="作品名称")
    protagonist_archetype: Optional[str] = Field(None, description="主角原型")
    core_theme: Optional[str] = Field(None, description="核心主题")

class StepBasicConfigResponse(ApiResponse):
    """基本配置响应"""
    data: Optional[Union[StepBasicConfig, Dict[str, Any], None]] = None

class WorkThemeConfigResponse(ApiResponse):
    """主题配置响应"""
    data: Optional[Union[StepThemeConfig, Dict[str, Any], None]] = None

class StepWorldConfig(BaseModel):
    """世界观配置数据 - 使用简化格式"""
    env: List[str] = Field(default_factory=list, description="环境设定内容数组")
    soc: List[str] = Field(default_factory=list, description="社会结构内容数组") 
    rules: List[str] = Field(default_factory=list, description="规则体系内容数组")
    history: List[str] = Field(default_factory=list, description="历史背景内容数组")

class WorkWorldConfigResponse(ApiResponse):
    """作品世界观配置API响应"""
    data: Optional[Union[StepWorldConfig, Dict[str, Any], None]] = None

class StepCharacterConfig(BaseModel):
    """人物塑造配置数据"""
    characters: List[Dict[str, Any]] = Field(default_factory=list, description="角色列表")
    character_count: int = Field(default=0, description="角色数量")
    main_characters: List[Dict[str, Any]] = Field(default_factory=list, description="主要角色列表")
    supporting_characters: List[Dict[str, Any]] = Field(default_factory=list, description="配角列表")

class WorkCharacterConfigResponse(ApiResponse):
    """作品人物塑造配置API响应"""
    data: Optional[Union[StepCharacterConfig, Dict[str, Any], None]] = None

# ======================== 兼容性保留 Schema ========================

class WorkBasicConfig(BaseModel):
    """作品基础配置数据（按步骤分组）- 保留用于兼容性"""
    stepTheme: StepThemeConfig
    stepWorld: StepWorldConfig
    stepCharacter: StepCharacterConfig
    
    class Config:
        from_attributes = True

class WorkBasicConfigResponse(ApiResponse):
    """作品基础配置API响应 - 保留用于兼容性"""
    data: Optional[Union[WorkBasicConfig, Dict[str, Any], None]] = None

# ======================== 通用响应 Schema ========================

class WorkListResponse(ApiResponse):
    """作品列表响应模式"""
    data: Optional[Union[Dict[str, Any], List[WorkResponse], None]] = None

class WorkDetailResponse(ApiResponse):
    """作品详情响应模式"""
    data: Optional[Union[WorkResponse, Dict[str, Any], None]] = None

class WorkSimpleUpdateResponse(ApiResponse):
    """作品简化更新响应模式（用于基础操作）"""
    data: Optional[Union[WorkSimpleResponse, Dict[str, Any], None]] = None

class WorldBuildingApiResponse(ApiResponse):
    """世界观构建API响应模式"""
    data: Optional[Union[WorldBuildingResponse, Dict[str, Any], None]] = None

# ======================== 作品配置状态管理 Schema ========================

class StepConfigStatus(BaseModel):
    """单个步骤的配置状态"""
    genre: bool = False           # 类型主题配置
    worldbuilding: bool = False   # 世界观构建配置
    characters: bool = False      # 角色配置
    conflicts: bool = False       # 矛盾体系配置
    outline: bool = False         # 大纲配置
    chapters: bool = False        # 章节配置
    draft: bool = False          # 初稿配置
    logic: bool = False          # 逻辑检查配置
    style: bool = False          # 文学性配置

class WorkStepStatus(BaseModel):
    """作品步骤完成状态"""
    current_step: int = 0         # 当前步骤 (0-3)
    step_configs: StepConfigStatus = Field(default_factory=StepConfigStatus)
    steps_completed: List[bool] = Field(default_factory=lambda: [False, False, False, False])

# ======================== 占位数据结构 (为未来扩展预留) ========================

class CharacterBasic(BaseModel):
    """角色基础信息 (占位结构)"""
    id: Optional[int] = None
    name: Optional[str] = None
    description: Optional[str] = None
    # 预留：未来可扩展为完整的角色模型

class OutlineBasic(BaseModel):
    """大纲基础信息 (占位结构)"""
    id: Optional[int] = None
    title: Optional[str] = None
    content: Optional[str] = None
    # 预留：未来可扩展为完整的大纲模型

class ChapterBasic(BaseModel):
    """章节基础信息 (占位结构)"""
    id: Optional[int] = None
    title: Optional[str] = None
    summary: Optional[str] = None
    # 预留：未来可扩展为完整的章节模型

# ======================== 完整配置响应 Schema ========================

class WorkCompleteConfig(BaseModel):
    """作品完整配置数据"""
    # 核心信息 (已实现)
    basic_info: WorkResponse
    
    # 扩展信息 (未来实现，当前为占位)
    characters: List[CharacterBasic] = Field(default_factory=list, description="角色列表")
    outlines: List[OutlineBasic] = Field(default_factory=list, description="大纲列表") 
    chapters: List[ChapterBasic] = Field(default_factory=list, description="章节列表")
    
    # 步骤状态管理
    step_status: WorkStepStatus = Field(default_factory=WorkStepStatus)
    
    # 元数据
    config_version: str = Field(default="1.0", description="配置数据版本，用于未来升级兼容")
    last_updated: datetime = Field(default_factory=datetime.utcnow)

class WorkCompleteConfigResponse(ApiResponse):
    """作品完整配置API响应"""
    data: Optional[Union[WorkCompleteConfig, Dict[str, Any], None]] = None

# ======================== 配置更新 Schema ========================

class WorkConfigUpdate(BaseModel):
    """作品配置更新 (支持部分更新)"""
    basic_info: Optional[WorkUpdate] = None
    step_status: Optional[WorkStepStatus] = None
    # 预留：未来可添加其他模块的更新

class WorkConfigUpdateResponse(ApiResponse):
    """配置更新响应"""
    data: Optional[Union[Dict[str, Any], None]] = None

# ======================== 简化世界观API响应 ========================

# ======================== 简化的作品创建 Schema ========================

class SimpleWorkCreate(BaseModel):
    """简化的作品创建模式（用于前端快速创建）"""
    title: str = Field(..., min_length=1, max_length=255, description="作品名称")
    description: Optional[str] = Field(None, max_length=1000, description="作品描述")
    genre: Optional[str] = Field(None, max_length=50, description="作品类型")
    status: str = Field(default="draft", description="作品状态：draft/published/completed")

class SimpleWorkResponse(BaseModel):
    """简化的作品响应模式（用于列表和基础操作）"""
    id: str  # 使用 6 位字符串 ID
    title: str
    description: Optional[str] = None
    genre: Optional[str] = None
    status: str
    totalWords: int = 0
    coverImage: Optional[str] = None
    volumes: List[VolumeResponse] = Field(default_factory=list, description="卷列表")
    chapters: List[ChapterResponse] = Field(default_factory=list, description="章节列表")
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class SimpleWorkListResponse(ApiResponse):
    """简化的作品列表响应"""
    data: Optional[List[SimpleWorkResponse]] = None

class SimpleWorkDetailResponse(ApiResponse):
    """简化的作品详情响应"""
    data: Optional[SimpleWorkResponse] = None

class SimplifiedWorldbuildingApiResponse(ApiResponse):
    """简化世界观API响应模式 - 用户需要的数据结构"""
    data: Optional[Union[SimplifiedWorldbuildingResponse, Dict[str, Any], None]] = None
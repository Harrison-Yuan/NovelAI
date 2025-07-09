from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.base import ApiResponse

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

class WorldBuildingUpdate(BaseModel):
    """世界观构建更新模式"""
    environment_setting: Optional[str] = Field(None, description="环境设定")
    social_structure: Optional[str] = Field(None, description="社会结构")
    rule_system: Optional[str] = Field(None, description="规则体系")
    historical_background: Optional[str] = Field(None, description="历史背景")
    worldbuilding_extra: Optional[Dict[str, Any]] = Field(None, description="扩展字段")

class WorldBuildingResponse(BaseModel):
    """世界观构建响应模式"""
    id: int
    work_id: str
    environment_setting: Optional[str] = None
    social_structure: Optional[str] = None
    rule_system: Optional[str] = None
    historical_background: Optional[str] = None
    worldbuilding_extra: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ======================== 作品相关Schema ========================

class WorkCreate(BaseModel):
    """作品创建模式"""
    # 作品基本信息三个核心字段
    work_name: str = Field(..., min_length=1, max_length=255, description="作品名称")
    novel_genre: str = Field(..., min_length=1, max_length=50, description="小说类型")
    writing_style: str = Field(..., min_length=1, max_length=50, description="写作风格")
    basic_info_extra: Optional[Dict[str, Any]] = Field(default_factory=dict, description="基本信息扩展字段")
    
    # 世界观构建信息
    worldbuilding: Optional[WorldBuildingCreate] = Field(None, description="世界观构建信息")
    
class WorkUpdate(BaseModel):
    """作品更新模式"""
    # 作品基本信息
    work_name: Optional[str] = Field(None, min_length=1, max_length=255, description="作品名称")
    novel_genre: Optional[str] = Field(None, min_length=1, max_length=50, description="小说类型")
    writing_style: Optional[str] = Field(None, min_length=1, max_length=50, description="写作风格")
    basic_info_extra: Optional[Dict[str, Any]] = Field(None, description="基本信息扩展字段")
    
    # 世界观构建信息
    worldbuilding: Optional[WorldBuildingUpdate] = Field(None, description="世界观构建信息")

class WorkResponse(BaseModel):
    """Work模型序列化Schema"""
    id: str
    work_name: str
    novel_genre: str
    writing_style: str
    basic_info_extra: Dict[str, Any] = Field(default_factory=dict)
    user_id: int
    created_at: datetime
    updated_at: datetime
    
    # 世界观构建信息
    worldbuilding: Optional[WorldBuildingResponse] = None
    
    class Config:
        from_attributes = True

class WorkListResponse(ApiResponse):
    """作品列表响应模式"""
    data: Optional[Union[Dict[str, Any], List[WorkResponse], None]] = None

class WorkDetailResponse(ApiResponse):
    """作品详情响应模式"""
    data: Optional[Union[WorkResponse, Dict[str, Any], None]] = None

class WorldBuildingApiResponse(ApiResponse):
    """世界观构建API响应模式"""
    data: Optional[Union[WorldBuildingResponse, Dict[str, Any], None]] = None
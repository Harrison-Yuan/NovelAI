from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field, EmailStr

from app.schemas.base import ApiResponse

class WorkBase(BaseModel):
    """作品基础模式"""
    title: str = Field(..., min_length=1, max_length=100, description="作品标题")
    genre: Optional[str] = Field(None, max_length=50, description="作品类型/风格")
    description: Optional[str] = Field(None, max_length=2000, description="作品简介")

class WorkCreate(WorkBase):
    """作品创建模式"""
    tags: Optional[List[str]] = Field(None, description="作品标签")
    cover_image: Optional[str] = Field(None, description="封面图片URL")
    word_count_goal: Optional[int] = Field(None, ge=0, description="目标字数")
    
class WorkUpdate(BaseModel):
    """作品更新模式"""
    title: Optional[str] = Field(None, min_length=1, max_length=100, description="作品标题")
    genre: Optional[str] = Field(None, max_length=50, description="作品类型/风格")
    description: Optional[str] = Field(None, max_length=2000, description="作品简介")
    tags: Optional[List[str]] = Field(None, description="作品标签")
    cover_image: Optional[str] = Field(None, description="封面图片URL")
    word_count_goal: Optional[int] = Field(None, ge=0, description="目标字数")
    status: Optional[str] = Field(None, description="作品状态")

class WorkDBModel(BaseModel):
    """Work模型序列化Schema"""
    id: str  # 修改为字符串类型，6位字母数字组合的哈希ID
    title: str
    type: str
    style: str
    concept: Optional[str] = None
    outline: Optional[str] = None
    content: Optional[str] = None
    user_id: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class WorkInDB(WorkBase):
    """数据库中的作品模式"""
    id: str  # 修改为字符串类型
    user_id: int
    tags: List[str] = Field(default_factory=list)
    cover_image: Optional[str] = None
    word_count: int = 0
    word_count_goal: Optional[int] = None
    status: str = "draft"  # draft, ongoing, completed, published
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class WorkResponse(ApiResponse):
    """作品响应模式"""
    data: Optional[Union[WorkDBModel, Dict[str, Any], List[WorkDBModel], None]] = None
"""
设定相关的 Pydantic Schema
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

# ===================== 设定分类 Schema =====================

class SettingCategoryCreate(BaseModel):
    """创建设定分类"""
    name: str = Field(..., description="分类名称")
    work_id: str = Field(..., description="所属作品ID")
    order: int = Field(default=0, description="排序顺序")

class SettingCategoryUpdate(BaseModel):
    """更新设定分类"""
    name: str = Field(..., description="分类名称")

class SettingCategoryResponse(BaseModel):
    """设定分类响应"""
    id: str
    name: str
    work_id: Optional[str]
    order: int
    user_id: str  # 修改为str (6位UUID)
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

# ===================== 设定 Schema =====================

class SettingCreate(BaseModel):
    """创建设定"""
    name: str = Field(..., description="设定名称")
    work_id: str = Field(..., description="所属作品ID")
    category_id: str = Field(..., description="所属分类ID")
    content: Optional[str] = Field(None, description="设定内容")

class SettingUpdate(BaseModel):
    """更新设定"""
    name: Optional[str] = Field(None, description="设定名称")
    content: Optional[str] = Field(None, description="设定内容")

class SettingResponse(BaseModel):
    """设定响应"""
    id: str
    name: str
    work_id: Optional[str]
    category_id: Optional[str]
    content: Optional[str]
    user_id: str  # 修改为str (6位UUID)
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class SettingListResponse(BaseModel):
    """设定列表响应"""
    items: list[SettingResponse]
    total: int

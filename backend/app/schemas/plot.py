"""
情节体系 Schema
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


# ======================== 情节相关 Schema ========================

class PlotCreate(BaseModel):
    """创建情节请求"""
    name: str = Field(..., min_length=1, max_length=255, description="情节线名称")
    type: str = Field(..., description="情节类型: main/sub/background")
    description: Optional[str] = Field(None, description="情节描述")
    status: str = Field(default="planning", description="状态: planning/ongoing/completed")
    start_chapter_id: Optional[str] = Field(None, description="开始章节ID")
    characters: List[str] = Field(default_factory=list, description="涉及角色ID列表")
    locations: Optional[List[str]] = Field(default_factory=list, description="涉及地点ID列表")
    drives_conflicts: Optional[List[str]] = Field(default_factory=list, description="推动的矛盾ID列表")
    resolves_conflicts: Optional[List[str]] = Field(default_factory=list, description="解决的矛盾ID列表")


class PlotUpdate(BaseModel):
    """更新情节请求"""
    name: Optional[str] = Field(None, min_length=1, max_length=255, description="情节线名称")
    type: Optional[str] = Field(None, description="情节类型")
    description: Optional[str] = Field(None, description="情节描述")
    status: Optional[str] = Field(None, description="状态")
    start_chapter_id: Optional[str] = Field(None, description="开始章节ID")
    end_chapter_id: Optional[str] = Field(None, description="结束章节ID")
    characters: Optional[List[str]] = Field(None, description="涉及角色ID列表")
    locations: Optional[List[str]] = Field(None, description="涉及地点ID列表")
    drives_conflicts: Optional[List[str]] = Field(None, description="推动的矛盾ID列表")
    resolves_conflicts: Optional[List[str]] = Field(None, description="解决的矛盾ID列表")


class PlotResponse(BaseModel):
    """情节响应"""
    id: str
    work_id: str
    user_id: int
    name: str
    type: str
    description: Optional[str] = None
    status: str
    start_chapter_id: Optional[str] = None
    end_chapter_id: Optional[str] = None
    characters: List[str]
    locations: Optional[List[str]] = None
    drives_conflicts: Optional[List[str]] = None
    resolves_conflicts: Optional[List[str]] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class PlotListResponse(BaseModel):
    """情节列表响应"""
    items: List[PlotResponse]
    total: int


# ======================== 情节事件 Schema ========================

class PlotEventCreate(BaseModel):
    """创建情节事件请求"""
    plot_id: str = Field(..., description="情节ID")
    chapter_id: str = Field(..., description="章节ID")
    event_description: str = Field(..., description="事件描述")
    event_type: str = Field(..., description="事件类型: introduction/development/climax/resolution")
    is_turning_point: bool = Field(default=False, description="是否转折点")
    related_conflicts: Optional[List[str]] = Field(default_factory=list, description="相关矛盾ID列表")
    conflict_actions: Optional[List[Dict[str, str]]] = Field(default_factory=list, description="对矛盾的影响")


class PlotEventUpdate(BaseModel):
    """更新情节事件请求"""
    event_description: Optional[str] = Field(None, description="事件描述")
    event_type: Optional[str] = Field(None, description="事件类型")
    is_turning_point: Optional[bool] = Field(None, description="是否转折点")
    related_conflicts: Optional[List[str]] = Field(None, description="相关矛盾ID列表")
    conflict_actions: Optional[List[Dict[str, str]]] = Field(None, description="对矛盾的影响")


class PlotEventResponse(BaseModel):
    """情节事件响应"""
    id: str
    plot_id: str
    chapter_id: str
    event_description: str
    event_type: str
    is_turning_point: bool
    related_conflicts: Optional[List[str]] = None
    conflict_actions: Optional[List[Dict[str, Any]]] = None
    content_blocks: Optional[Dict[str, Any]] = None
    created_at: datetime
    
    class Config:
        from_attributes = True


# ======================== 情节-矛盾关联 Schema ========================

class PlotConflictAssociationCreate(BaseModel):
    """创建情节-矛盾关联请求"""
    plot_id: str = Field(..., description="情节ID")
    conflict_id: str = Field(..., description="矛盾ID")
    association_type: str = Field(..., description="关联类型: drives/resolves/affected_by")
    strength: int = Field(default=5, ge=1, le=10, description="关联强度")
    description: Optional[str] = Field(None, description="关联描述")
    start_chapter_id: Optional[str] = Field(None, description="开始章节ID")
    end_chapter_id: Optional[str] = Field(None, description="结束章节ID")


class PlotConflictAssociationResponse(BaseModel):
    """情节-矛盾关联响应"""
    id: str
    plot_id: str
    conflict_id: str
    association_type: str
    strength: int
    description: Optional[str] = None
    start_chapter_id: Optional[str] = None
    end_chapter_id: Optional[str] = None
    created_at: datetime
    
    class Config:
        from_attributes = True

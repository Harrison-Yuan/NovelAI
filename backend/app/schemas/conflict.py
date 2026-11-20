"""
矛盾体系 Schema
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


# ======================== 矛盾相关 Schema ========================

class ConflictParticipants(BaseModel):
    """矛盾参与方"""
    character_ids: List[str] = Field(default_factory=list, description="角色ID列表")
    faction_ids: Optional[List[str]] = Field(default_factory=list, description="阵营ID列表")


class ConflictCreate(BaseModel):
    """创建矛盾请求"""
    name: str = Field(..., min_length=1, max_length=255, description="矛盾名称")
    type: str = Field(..., description="矛盾类型: main/sub/micro")
    category: str = Field(..., description="矛盾分类")
    description: Optional[str] = Field(None, description="矛盾描述")
    root_cause: Optional[str] = Field(None, description="根本原因")
    stakes: Optional[str] = Field(None, description="利害关系")
    goal_a: Optional[str] = Field(None, description="一方的目标")
    goal_b: Optional[str] = Field(None, description="另一方的目标")
    participants: ConflictParticipants = Field(default_factory=ConflictParticipants, description="参与方")
    intensity: int = Field(default=5, ge=1, le=10, description="强度等级 1-10")
    status: str = Field(default="brewing", description="状态")
    introduced_at: Optional[str] = Field(None, description="引入章节ID")
    parent_conflict_id: Optional[str] = Field(None, description="父矛盾ID")


class ConflictUpdate(BaseModel):
    """更新矛盾请求"""
    name: Optional[str] = Field(None, min_length=1, max_length=255, description="矛盾名称")
    type: Optional[str] = Field(None, description="矛盾类型")
    category: Optional[str] = Field(None, description="矛盾分类")
    description: Optional[str] = Field(None, description="矛盾描述")
    root_cause: Optional[str] = Field(None, description="根本原因")
    stakes: Optional[str] = Field(None, description="利害关系")
    goal_a: Optional[str] = Field(None, description="一方的目标")
    goal_b: Optional[str] = Field(None, description="另一方的目标")
    participants: Optional[ConflictParticipants] = Field(None, description="参与方")
    intensity: Optional[int] = Field(None, ge=1, le=10, description="强度等级")
    status: Optional[str] = Field(None, description="状态")
    resolved_at: Optional[str] = Field(None, description="解决章节ID")
    resolution: Optional[str] = Field(None, description="解决方式")


class ConflictResponse(BaseModel):
    """矛盾响应"""
    id: str
    work_id: str
    user_id: int
    name: str
    type: str
    category: str
    description: Optional[str] = None
    root_cause: Optional[str] = None
    stakes: Optional[str] = None
    goal_a: Optional[str] = None
    goal_b: Optional[str] = None
    participants: Dict[str, Any]
    intensity: int
    status: str
    introduced_at: Optional[str] = None
    resolved_at: Optional[str] = None
    resolution: Optional[str] = None
    parent_conflict_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class ConflictListResponse(BaseModel):
    """矛盾列表响应"""
    items: List[ConflictResponse]
    total: int


# ======================== 矛盾关键时刻 Schema ========================

class ConflictMomentCreate(BaseModel):
    """创建矛盾关键时刻请求"""
    chapter_id: str = Field(..., description="章节ID")
    event_description: str = Field(..., description="事件描述")
    intensity_before: int = Field(..., ge=1, le=10, description="之前强度")
    intensity_after: int = Field(..., ge=1, le=10, description="之后强度")
    is_turning_point: bool = Field(default=False, description="是否转折点")


class ConflictMomentResponse(BaseModel):
    """矛盾关键时刻响应"""
    id: str
    conflict_id: str
    chapter_id: str
    event_description: str
    intensity_before: int
    intensity_after: int
    is_turning_point: bool
    content_blocks: Optional[Dict[str, Any]] = None
    created_at: datetime
    
    class Config:
        from_attributes = True


# ======================== 矛盾关系 Schema ========================

class ConflictRelationshipCreate(BaseModel):
    """创建矛盾关系请求"""
    conflict_a_id: str = Field(..., description="矛盾A的ID")
    conflict_b_id: str = Field(..., description="矛盾B的ID")
    relationship_type: str = Field(..., description="关系类型")
    strength: int = Field(default=5, ge=1, le=10, description="关系强度")
    description: Optional[str] = Field(None, description="关系描述")


class ConflictRelationshipResponse(BaseModel):
    """矛盾关系响应"""
    id: str
    conflict_a_id: str
    conflict_b_id: str
    relationship_type: str
    strength: int
    description: Optional[str] = None
    created_at: datetime
    
    class Config:
        from_attributes = True

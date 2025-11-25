"""
角色关系相关的 Pydantic Schema
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

# ===================== 角色关系 Schema =====================

class CharacterRelationshipCreate(BaseModel):
    """创建角色关系"""
    work_id: str = Field(..., description="所属作品ID")
    source_character_id: str = Field(..., description="源角色ID")
    target_character_id: str = Field(..., description="目标角色ID")
    relationship_type: str = Field(..., description="关系类型: family, friend, enemy, mentor, lover, other")
    relationship_label: str = Field(..., description="关系标签，如：父子、师徒、情侣")
    description: Optional[str] = Field(None, description="关系详细描述")
    strength: int = Field(default=5, ge=1, le=10, description="关系强度 1-10")
    is_bidirectional: bool = Field(default=True, description="是否双向关系")

class CharacterRelationshipUpdate(BaseModel):
    """更新角色关系"""
    relationship_type: Optional[str] = Field(None, description="关系类型")
    relationship_label: Optional[str] = Field(None, description="关系标签")
    description: Optional[str] = Field(None, description="关系详细描述")
    strength: Optional[int] = Field(None, ge=1, le=10, description="关系强度")
    is_bidirectional: Optional[bool] = Field(None, description="是否双向关系")

class CharacterRelationshipResponse(BaseModel):
    """角色关系响应"""
    id: str
    work_id: str
    source_character_id: str
    target_character_id: str
    relationship_type: str
    relationship_label: str
    description: Optional[str]
    strength: int
    is_bidirectional: bool
    is_auto_detected: bool
    confidence_score: Optional[float]
    user_id: int
    created_at: datetime
    updated_at: datetime
    
    # 关联的角色信息（可选）
    source_character_name: Optional[str] = None
    target_character_name: Optional[str] = None

    class Config:
        from_attributes = True

class CharacterRelationshipListResponse(BaseModel):
    """角色关系列表响应"""
    items: list[CharacterRelationshipResponse]
    total: int

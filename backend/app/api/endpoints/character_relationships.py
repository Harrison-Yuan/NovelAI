"""
角色关系管理 API 端点
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List
from app.api.deps import get_db, get_current_user
from app.models import User, Character, CharacterRelationship
from app.schemas.base import ApiResponse
from app.schemas.character_relationship import (
    CharacterRelationshipCreate,
    CharacterRelationshipUpdate,
    CharacterRelationshipResponse,
    CharacterRelationshipListResponse
)

router = APIRouter()

@router.get("/works/{work_id}/character-relationships", response_model=ApiResponse)
async def get_character_relationships(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """获取作品的所有角色关系"""
    try:
        relationships = db.query(CharacterRelationship).filter(
            CharacterRelationship.work_id == work_id,
            CharacterRelationship.user_id == current_user.id
        ).all()
        
        # 附加角色名称信息
        result = []
        for rel in relationships:
            source_char = db.query(Character).filter(Character.id == rel.source_character_id).first()
            target_char = db.query(Character).filter(Character.id == rel.target_character_id).first()
            
            rel_dict = CharacterRelationshipResponse.model_validate(rel).model_dump()
            rel_dict['source_character_name'] = source_char.name if source_char else None
            rel_dict['target_character_name'] = target_char.name if target_char else None
            result.append(rel_dict)
        
        return ApiResponse(
            success=True,
            message="获取角色关系列表成功",
            data={
                "items": result,
                "total": len(result)
            }
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"获取角色关系列表失败: {str(e)}"
        )

@router.post("/character-relationships", response_model=ApiResponse)
async def create_character_relationship(
    relationship: CharacterRelationshipCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """创建角色关系"""
    try:
        # 验证角色是否存在且属于当前用户
        source_char = db.query(Character).filter(
            Character.id == relationship.source_character_id,
            Character.user_id == current_user.id
        ).first()
        target_char = db.query(Character).filter(
            Character.id == relationship.target_character_id,
            Character.user_id == current_user.id
        ).first()
        
        if not source_char or not target_char:
            raise HTTPException(status_code=404, detail="角色不存在")
        
        # 检查是否已存在相同的关系
        existing = db.query(CharacterRelationship).filter(
            CharacterRelationship.source_character_id == relationship.source_character_id,
            CharacterRelationship.target_character_id == relationship.target_character_id,
            CharacterRelationship.user_id == current_user.id
        ).first()
        
        if existing:
            raise HTTPException(status_code=400, detail="该关系已存在")
        
        # 创建关系
        db_relationship = CharacterRelationship(
            work_id=relationship.work_id,
            source_character_id=relationship.source_character_id,
            target_character_id=relationship.target_character_id,
            relationship_type=relationship.relationship_type,
            relationship_label=relationship.relationship_label,
            description=relationship.description,
            strength=relationship.strength,
            is_bidirectional=relationship.is_bidirectional,
            user_id=current_user.id
        )
        
        db.add(db_relationship)
        db.commit()
        db.refresh(db_relationship)
        
        return ApiResponse(
            success=True,
            message="创建角色关系成功",
            data=CharacterRelationshipResponse.model_validate(db_relationship)
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"创建角色关系失败: {str(e)}"
        )

@router.put("/character-relationships/{relationship_id}", response_model=ApiResponse)
async def update_character_relationship(
    relationship_id: str,
    relationship: CharacterRelationshipUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """更新角色关系"""
    try:
        db_relationship = db.query(CharacterRelationship).filter(
            CharacterRelationship.id == relationship_id,
            CharacterRelationship.user_id == current_user.id
        ).first()
        
        if not db_relationship:
            raise HTTPException(status_code=404, detail="关系不存在")
        
        # 更新字段
        update_data = relationship.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_relationship, field, value)
        
        db.commit()
        db.refresh(db_relationship)
        
        return ApiResponse(
            success=True,
            message="更新角色关系成功",
            data=CharacterRelationshipResponse.model_validate(db_relationship)
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"更新角色关系失败: {str(e)}"
        )

@router.delete("/character-relationships/{relationship_id}", response_model=ApiResponse)
async def delete_character_relationship(
    relationship_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """删除角色关系"""
    try:
        db_relationship = db.query(CharacterRelationship).filter(
            CharacterRelationship.id == relationship_id,
            CharacterRelationship.user_id == current_user.id
        ).first()
        
        if not db_relationship:
            raise HTTPException(status_code=404, detail="关系不存在")
        
        db.delete(db_relationship)
        db.commit()
        
        return ApiResponse(
            success=True,
            message="删除角色关系成功",
            data=None
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"删除角色关系失败: {str(e)}"
        )

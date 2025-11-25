"""
角色关系管理 API 端点
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List
from app.api.deps import get_db, get_current_user
from app.models import User, Character, CharacterRelationship
from app.schemas.base import ApiResponse
from app.services.search.character_index_service import get_character_index_service
from app.services.search.character_relationship_index_service import get_relationship_index_service
from app.core.logging_config import get_logger
import asyncio

logger = get_logger(__name__)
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
        
        # 异步索引关系
        try:
            relationship_index = get_relationship_index_service()
            asyncio.create_task(relationship_index.index_relationship(
                relationship_id=db_relationship.id,
                work_id=db_relationship.work_id,
                user_id=current_user.id,
                relationship_data={
                    'source_character_id': db_relationship.source_character_id,
                    'target_character_id': db_relationship.target_character_id,
                    'source_character_name': source_char.name,
                    'target_character_name': target_char.name,
                    'relationship_type': db_relationship.relationship_type,
                    'relationship_label': db_relationship.relationship_label,
                    'description': db_relationship.description,
                    'strength': db_relationship.strength,
                    'is_bidirectional': db_relationship.is_bidirectional
                }
            ))
        except Exception as e:
            logger.warning(f"关系索引失败: {e}")
        
        # 异步更新相关角色的索引（包含新关系）
        try:
            character_index = get_character_index_service()
            for char in [source_char, target_char]:
                # 获取角色的所有关系
                char_relationships = db.query(CharacterRelationship).filter(
                    (CharacterRelationship.source_character_id == char.id) |
                    (CharacterRelationship.target_character_id == char.id),
                    CharacterRelationship.user_id == current_user.id
                ).all()
                
                # 构建关系数据
                rel_data = []
                for rel in char_relationships:
                    src = db.query(Character).filter(Character.id == rel.source_character_id).first()
                    tgt = db.query(Character).filter(Character.id == rel.target_character_id).first()
                    rel_data.append({
                        'id': rel.id,
                        'source_character_id': rel.source_character_id,
                        'target_character_id': rel.target_character_id,
                        'source_character_name': src.name if src else '',
                        'target_character_name': tgt.name if tgt else '',
                        'relationship_type': rel.relationship_type,
                        'relationship_label': rel.relationship_label,
                        'description': rel.description,
                        'strength': rel.strength,
                        'is_bidirectional': rel.is_bidirectional
                    })
                
                asyncio.create_task(character_index.index_character(
                    character_id=char.id,
                    work_id=char.work_id or '',
                    user_id=current_user.id,
                    character_data={
                        'name': char.name,
                        'background': char.description,
                        'personality': char.personality,
                        'appearance': char.appearance,
                        'relationship': char.character_relationship,
                        'status': char.character_status,
                        'other': char.other
                    },
                    relationships=rel_data
                ))
        except Exception as e:
            logger.warning(f"更新角色索引失败: {e}")
        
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
        
        # 异步更新关系索引
        try:
            source_char = db.query(Character).filter(Character.id == db_relationship.source_character_id).first()
            target_char = db.query(Character).filter(Character.id == db_relationship.target_character_id).first()
            
            relationship_index = get_relationship_index_service()
            asyncio.create_task(relationship_index.index_relationship(
                relationship_id=db_relationship.id,
                work_id=db_relationship.work_id,
                user_id=current_user.id,
                relationship_data={
                    'source_character_id': db_relationship.source_character_id,
                    'target_character_id': db_relationship.target_character_id,
                    'source_character_name': source_char.name if source_char else '',
                    'target_character_name': target_char.name if target_char else '',
                    'relationship_type': db_relationship.relationship_type,
                    'relationship_label': db_relationship.relationship_label,
                    'description': db_relationship.description,
                    'strength': db_relationship.strength,
                    'is_bidirectional': db_relationship.is_bidirectional
                }
            ))
            
            # 更新相关角色的索引
            character_index = get_character_index_service()
            for char in [source_char, target_char]:
                if not char:
                    continue
                char_relationships = db.query(CharacterRelationship).filter(
                    (CharacterRelationship.source_character_id == char.id) |
                    (CharacterRelationship.target_character_id == char.id),
                    CharacterRelationship.user_id == current_user.id
                ).all()
                
                rel_data = []
                for rel in char_relationships:
                    src = db.query(Character).filter(Character.id == rel.source_character_id).first()
                    tgt = db.query(Character).filter(Character.id == rel.target_character_id).first()
                    rel_data.append({
                        'id': rel.id,
                        'source_character_id': rel.source_character_id,
                        'target_character_id': rel.target_character_id,
                        'source_character_name': src.name if src else '',
                        'target_character_name': tgt.name if tgt else '',
                        'relationship_type': rel.relationship_type,
                        'relationship_label': rel.relationship_label,
                        'description': rel.description,
                        'strength': rel.strength,
                        'is_bidirectional': rel.is_bidirectional
                    })
                
                asyncio.create_task(character_index.index_character(
                    character_id=char.id,
                    work_id=char.work_id or '',
                    user_id=current_user.id,
                    character_data={
                        'name': char.name,
                        'background': char.description,
                        'personality': char.personality,
                        'appearance': char.appearance,
                        'relationship': char.character_relationship,
                        'status': char.character_status,
                        'other': char.other
                    },
                    relationships=rel_data
                ))
        except Exception as e:
            logger.warning(f"更新索引失败: {e}")
        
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
        
        # 保存相关角色ID，用于后续索引更新
        source_char_id = db_relationship.source_character_id
        target_char_id = db_relationship.target_character_id
        work_id = db_relationship.work_id
        
        db.delete(db_relationship)
        db.commit()
        
        # 异步删除关系索引
        try:
            relationship_index = get_relationship_index_service()
            asyncio.create_task(relationship_index.delete_relationship(
                relationship_id=relationship_id,
                user_id=current_user.id
            ))
            
            # 更新相关角色的索引（移除已删除的关系）
            character_index = get_character_index_service()
            for char_id in [source_char_id, target_char_id]:
                char = db.query(Character).filter(Character.id == char_id).first()
                if not char:
                    continue
                    
                char_relationships = db.query(CharacterRelationship).filter(
                    (CharacterRelationship.source_character_id == char.id) |
                    (CharacterRelationship.target_character_id == char.id),
                    CharacterRelationship.user_id == current_user.id
                ).all()
                
                rel_data = []
                for rel in char_relationships:
                    src = db.query(Character).filter(Character.id == rel.source_character_id).first()
                    tgt = db.query(Character).filter(Character.id == rel.target_character_id).first()
                    rel_data.append({
                        'id': rel.id,
                        'source_character_id': rel.source_character_id,
                        'target_character_id': rel.target_character_id,
                        'source_character_name': src.name if src else '',
                        'target_character_name': tgt.name if tgt else '',
                        'relationship_type': rel.relationship_type,
                        'relationship_label': rel.relationship_label,
                        'description': rel.description,
                        'strength': rel.strength,
                        'is_bidirectional': rel.is_bidirectional
                    })
                
                asyncio.create_task(character_index.index_character(
                    character_id=char.id,
                    work_id=char.work_id or '',
                    user_id=current_user.id,
                    character_data={
                        'name': char.name,
                        'background': char.description,
                        'personality': char.personality,
                        'appearance': char.appearance,
                        'relationship': char.character_relationship,
                        'status': char.character_status,
                        'other': char.other
                    },
                    relationships=rel_data
                ))
        except Exception as e:
            logger.warning(f"更新索引失败: {e}")
        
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

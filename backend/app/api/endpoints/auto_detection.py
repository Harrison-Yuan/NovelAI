"""
自动识别 API 端点

提供角色和关系自动识别的管理接口
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.api.deps import get_db, get_current_user, TokenUser
from app.models import User, Character, CharacterRelationship
from app.schemas.base import ApiResponse

logger = get_logger(__name__)
router = APIRouter()


@router.get("/works/{work_id}/auto-detected-characters", response_model=ApiResponse)
def get_auto_detected_characters(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取自动识别的角色列表
    
    - **work_id**: 作品ID
    """
    try:
        characters = db.query(Character).filter(
            Character.work_id == work_id,
            Character.user_id == current_user.id,
            Character.is_auto_detected == True
        ).order_by(Character.confidence_score.desc()).all()
        
        result = []
        for char in characters:
            result.append({
                'id': char.id,
                'name': char.name,
                'description': char.description,
                'confidence_score': char.confidence_score,
                'created_at': char.created_at.isoformat() if char.created_at else None
            })
        
        return {
            "success": True,
            "message": f"找到 {len(result)} 个自动识别的角色",
            "data": result
        }
        
    except Exception as e:
        logger.error(f"Failed to get auto-detected characters: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取自动识别角色失败: {str(e)}"
        )


@router.get("/works/{work_id}/auto-detected-relationships", response_model=ApiResponse)
def get_auto_detected_relationships(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取自动识别的关系列表
    
    - **work_id**: 作品ID
    """
    try:
        relationships = db.query(CharacterRelationship).filter(
            CharacterRelationship.work_id == work_id,
            CharacterRelationship.user_id == current_user.id,
            CharacterRelationship.is_auto_detected == True
        ).order_by(CharacterRelationship.confidence_score.desc()).all()
        
        result = []
        for rel in relationships:
            result.append({
                'id': rel.id,
                'source_character': {
                    'id': rel.source_character.id,
                    'name': rel.source_character.name
                },
                'target_character': {
                    'id': rel.target_character.id,
                    'name': rel.target_character.name
                },
                'relationship_type': rel.relationship_type,
                'relationship_label': rel.relationship_label,
                'description': rel.description,
                'confidence_score': rel.confidence_score,
                'created_at': rel.created_at.isoformat() if rel.created_at else None
            })
        
        return {
            "success": True,
            "message": f"找到 {len(result)} 个自动识别的关系",
            "data": result
        }
        
    except Exception as e:
        logger.error(f"Failed to get auto-detected relationships: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取自动识别关系失败: {str(e)}"
        )


@router.post("/works/{work_id}/characters/{character_id}/confirm", response_model=ApiResponse)
def confirm_auto_detected_character(
    work_id: str,
    character_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    确认自动识别的角色（将 is_auto_detected 标记为 False）
    
    - **work_id**: 作品ID
    - **character_id**: 角色ID
    """
    try:
        character = db.query(Character).filter(
            Character.id == character_id,
            Character.work_id == work_id,
            Character.user_id == current_user.id
        ).first()
        
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在或无权访问"
            )
        
        character.is_auto_detected = False
        db.commit()
        
        logger.info(f"Confirmed auto-detected character: {character_id}")
        
        return {
            "success": True,
            "message": "角色已确认",
            "data": {
                'id': character.id,
                'name': character.name
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to confirm character: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"确认角色失败: {str(e)}"
        )


@router.post("/works/{work_id}/relationships/{relationship_id}/confirm", response_model=ApiResponse)
def confirm_auto_detected_relationship(
    work_id: str,
    relationship_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    确认自动识别的关系（将 is_auto_detected 标记为 False）
    
    - **work_id**: 作品ID
    - **relationship_id**: 关系ID
    """
    try:
        relationship = db.query(CharacterRelationship).filter(
            CharacterRelationship.id == relationship_id,
            CharacterRelationship.work_id == work_id,
            CharacterRelationship.user_id == current_user.id
        ).first()
        
        if not relationship:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="关系不存在或无权访问"
            )
        
        relationship.is_auto_detected = False
        db.commit()
        
        logger.info(f"Confirmed auto-detected relationship: {relationship_id}")
        
        return {
            "success": True,
            "message": "关系已确认",
            "data": {
                'id': relationship.id,
                'source': relationship.source_character.name,
                'target': relationship.target_character.name
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to confirm relationship: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"确认关系失败: {str(e)}"
        )

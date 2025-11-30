"""
矛盾体系 API 端点
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from loguru import logger

from app.api.deps import get_db, get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.schemas.conflict import (
    ConflictCreate, ConflictUpdate, ConflictResponse, ConflictListResponse,
    ConflictMomentCreate, ConflictMomentResponse,
    ConflictRelationshipCreate, ConflictRelationshipResponse
)
from app.models import User, Conflict, ConflictMoment, ConflictRelationship, Work
from app.middlewares.resource_ownership import validate_resource_ownership

router = APIRouter()

# 创建资源所有权验证器
validate_conflict_ownership = validate_resource_ownership(Conflict)
validate_work_ownership = validate_resource_ownership(Work)


@router.get("/{work_id}/conflicts", response_model=ApiResponse[ConflictListResponse])
def get_conflicts(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    validated_work_id: str = Depends(validate_work_ownership)
):
    """获取作品的矛盾列表"""
    try:
        
        # 查询矛盾列表
        conflicts = db.query(Conflict).filter(
            Conflict.work_id == work_id,
            Conflict.user_id == current_user.id
        ).order_by(Conflict.created_at.desc()).all()
        
        return ApiResponse(
            success=True,
            message="获取矛盾列表成功",
            data=ConflictListResponse(
                items=[ConflictResponse.from_orm(conflict) for conflict in conflicts],
                total=len(conflicts)
            )
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取矛盾列表失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取矛盾列表失败"
        )


@router.get("/{work_id}/conflicts/{conflict_id}", response_model=ApiResponse[ConflictResponse])
def get_conflict(
    work_id: str,
    conflict_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    validated_conflict_id: str = Depends(validate_conflict_ownership)
):
    """获取矛盾详情"""
    try:
        # 获取矛盾
        conflict = db.query(Conflict).filter(
            Conflict.id == conflict_id,
            Conflict.user_id == current_user.id,
            Conflict.work_id == work_id
        ).first()
        
        if not conflict:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        return ApiResponse(
            success=True,
            message="获取矛盾详情成功",
            data=ConflictResponse.from_orm(conflict)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取矛盾详情失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取矛盾详情失败"
        )


@router.post("/{work_id}/conflicts", response_model=ApiResponse[ConflictResponse])
def create_conflict(
    work_id: str,
    conflict_data: ConflictCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    validated_work_id: str = Depends(validate_work_ownership)
):
    """创建矛盾"""
    try:
        
        # 检查同名矛盾
        existing = db.query(Conflict).filter(
            Conflict.work_id == work_id,
            Conflict.user_id == current_user.id,
            Conflict.name == conflict_data.name
        ).first()
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"矛盾名称「{conflict_data.name}」已存在"
            )
        
        # 创建矛盾
        conflict = Conflict(
            work_id=work_id,
            user_id=current_user.id,
            name=conflict_data.name,
            type=conflict_data.type,
            category=conflict_data.category,
            description=conflict_data.description,
            root_cause=conflict_data.root_cause,
            stakes=conflict_data.stakes,
            goal_a=conflict_data.goal_a,
            goal_b=conflict_data.goal_b,
            participants=conflict_data.participants.dict(),
            intensity=conflict_data.intensity,
            status=conflict_data.status,
            introduced_at=conflict_data.introduced_at,
            parent_conflict_id=conflict_data.parent_conflict_id
        )
        
        db.add(conflict)
        db.commit()
        db.refresh(conflict)
        
        logger.info(f"用户 {current_user.id} 创建矛盾: {conflict.id}")
        
        return ApiResponse(
            success=True,
            message="创建矛盾成功",
            data=ConflictResponse.from_orm(conflict)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建矛盾失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="创建矛盾失败"
        )


@router.put("/{work_id}/conflicts/{conflict_id}", response_model=ApiResponse[ConflictResponse])
def update_conflict(
    work_id: str,
    conflict_id: str,
    conflict_data: ConflictUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    validated_conflict_id: str = Depends(validate_conflict_ownership)
):
    """更新矛盾"""
    try:
        # 获取矛盾
        conflict = db.query(Conflict).filter(
            Conflict.id == conflict_id,
            Conflict.user_id == current_user.id,
            Conflict.work_id == work_id
        ).first()
        
        if not conflict:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        # 检查名称冲突
        if conflict_data.name and conflict_data.name != conflict.name:
            existing = db.query(Conflict).filter(
                Conflict.work_id == work_id,
                Conflict.user_id == current_user.id,
                Conflict.name == conflict_data.name,
                Conflict.id != conflict_id
            ).first()
            
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"矛盾名称「{conflict_data.name}」已存在"
                )
        
        # 更新字段
        update_data = conflict_data.dict(exclude_unset=True)
        if 'participants' in update_data:
            update_data['participants'] = update_data['participants'].dict()
        
        for field, value in update_data.items():
            setattr(conflict, field, value)
        
        db.commit()
        db.refresh(conflict)
        
        logger.info(f"用户 {current_user.id} 更新矛盾: {conflict.id}")
        
        return ApiResponse(
            success=True,
            message="更新矛盾成功",
            data=ConflictResponse.from_orm(conflict)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新矛盾失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="更新矛盾失败"
        )


@router.delete("/{work_id}/conflicts/{conflict_id}", response_model=ApiResponse)
def delete_conflict(
    work_id: str,
    conflict_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    validated_conflict_id: str = Depends(validate_conflict_ownership)
):
    """删除矛盾"""
    try:
        # 获取矛盾
        conflict = db.query(Conflict).filter(
            Conflict.id == conflict_id,
            Conflict.user_id == current_user.id,
            Conflict.work_id == work_id
        ).first()
        
        if not conflict:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        # 删除相关的关键时刻
        db.query(ConflictMoment).filter(
            ConflictMoment.conflict_id == conflict_id,
            ConflictMoment.user_id == current_user.id
        ).delete()
        
        # 删除相关的矛盾关系
        db.query(ConflictRelationship).filter(
            (ConflictRelationship.conflict_a_id == conflict_id) |
            (ConflictRelationship.conflict_b_id == conflict_id),
            ConflictRelationship.user_id == current_user.id
        ).delete()
        
        # 删除矛盾
        db.delete(conflict)
        db.commit()
        
        logger.info(f"用户 {current_user.id} 删除矛盾: {conflict_id}")
        
        return ApiResponse(
            success=True,
            message="删除矛盾成功"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除矛盾失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="删除矛盾失败"
        )


# ======================== 矛盾关键时刻 API ========================

@router.get("/{work_id}/conflicts/{conflict_id}/moments", response_model=ApiResponse[List[ConflictMomentResponse]])
def get_conflict_moments(
    work_id: str,
    conflict_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取矛盾的关键时刻"""
    try:
        # 验证矛盾所有权
        conflict = validate_conflict_ownership(db, conflict_id, current_user.id)
        
        if conflict.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        moments = db.query(ConflictMoment).filter(
            ConflictMoment.conflict_id == conflict_id,
            ConflictMoment.user_id == current_user.id
        ).order_by(ConflictMoment.created_at.asc()).all()
        
        return ApiResponse(
            success=True,
            message="获取关键时刻成功",
            data=[ConflictMomentResponse.from_orm(moment) for moment in moments]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取关键时刻失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取关键时刻失败"
        )


@router.post("/{work_id}/conflicts/{conflict_id}/moments", response_model=ApiResponse[ConflictMomentResponse])
def create_conflict_moment(
    work_id: str,
    conflict_id: str,
    moment_data: ConflictMomentCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """创建矛盾关键时刻"""
    try:
        # 验证矛盾所有权
        conflict = validate_conflict_ownership(db, conflict_id, current_user.id)
        
        if conflict.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        moment = ConflictMoment(
            conflict_id=conflict_id,
            chapter_id=moment_data.chapter_id,
            event_description=moment_data.event_description,
            intensity_before=moment_data.intensity_before,
            intensity_after=moment_data.intensity_after,
            is_turning_point=moment_data.is_turning_point,
            user_id=current_user.id
        )
        
        db.add(moment)
        db.commit()
        db.refresh(moment)
        
        return ApiResponse(
            success=True,
            message="创建关键时刻成功",
            data=ConflictMomentResponse.from_orm(moment)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建关键时刻失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="创建关键时刻失败"
        )


# ======================== 矛盾关系 API ========================

@router.get("/{work_id}/conflict-relationships", response_model=ApiResponse[List[ConflictRelationshipResponse]])
def get_conflict_relationships(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取作品的矛盾关系"""
    try:
        # 验证作品所有权
        work = validate_work_ownership(db, work_id, current_user.id)
        
        relationships = db.query(ConflictRelationship).join(
            Conflict, ConflictRelationship.conflict_a_id == Conflict.id
        ).filter(
            Conflict.work_id == work_id,
            ConflictRelationship.user_id == current_user.id
        ).all()
        
        return ApiResponse(
            success=True,
            message="获取矛盾关系成功",
            data=[ConflictRelationshipResponse.from_orm(rel) for rel in relationships]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取矛盾关系失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取矛盾关系失败"
        )


@router.post("/{work_id}/conflict-relationships", response_model=ApiResponse[ConflictRelationshipResponse])
def create_conflict_relationship(
    work_id: str,
    relationship_data: ConflictRelationshipCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """创建矛盾关系"""
    try:
        # 验证作品所有权
        work = validate_work_ownership(db, work_id, current_user.id)
        
        # 验证两个矛盾都存在且属于当前用户
        conflict_a = validate_conflict_ownership(db, relationship_data.conflict_a_id, current_user.id)
        conflict_b = validate_conflict_ownership(db, relationship_data.conflict_b_id, current_user.id)
        
        if conflict_a.work_id != work_id or conflict_b.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="矛盾不属于指定作品"
            )
        
        relationship = ConflictRelationship(
            conflict_a_id=relationship_data.conflict_a_id,
            conflict_b_id=relationship_data.conflict_b_id,
            relationship_type=relationship_data.relationship_type,
            strength=relationship_data.strength,
            description=relationship_data.description,
            user_id=current_user.id
        )
        
        db.add(relationship)
        db.commit()
        db.refresh(relationship)
        
        return ApiResponse(
            success=True,
            message="创建矛盾关系成功",
            data=ConflictRelationshipResponse.from_orm(relationship)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建矛盾关系失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="创建矛盾关系失败"
        )


@router.delete("/{work_id}/conflict-relationships/{relationship_id}", response_model=ApiResponse)
def delete_conflict_relationship(
    work_id: str,
    relationship_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除矛盾关系"""
    try:
        relationship = db.query(ConflictRelationship).filter(
            ConflictRelationship.id == relationship_id,
            ConflictRelationship.user_id == current_user.id
        ).first()
        
        if not relationship:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾关系不存在"
            )
        
        db.delete(relationship)
        db.commit()
        
        return ApiResponse(
            success=True,
            message="删除矛盾关系成功"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除矛盾关系失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="删除矛盾关系失败"
        )

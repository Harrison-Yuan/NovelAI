"""
情节体系 API 端点
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from loguru import logger

from app.api.deps import get_db, get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.schemas.plot import (
    PlotCreate, PlotUpdate, PlotResponse, PlotListResponse,
    PlotEventCreate, PlotEventUpdate, PlotEventResponse,
    PlotConflictAssociationCreate, PlotConflictAssociationResponse
)
from app.models import User, Plot, PlotEvent, PlotConflictAssociation, Work
from app.middlewares.resource_ownership import validate_resource_ownership

router = APIRouter()

# 创建资源所有权验证器
validate_plot_ownership = validate_resource_ownership(Plot)
validate_work_ownership = validate_resource_ownership(Work)


@router.get("/{work_id}/plots", response_model=ApiResponse[PlotListResponse])
def get_plots(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    validated_work_id: str = Depends(validate_work_ownership)
):
    """获取作品的情节列表"""
    try:
        
        # 查询情节列表
        plots = db.query(Plot).filter(
            Plot.work_id == work_id,
            Plot.user_id == current_user.id
        ).order_by(Plot.created_at.desc()).all()
        
        return ApiResponse(
            success=True,
            message="获取情节列表成功",
            data=PlotListResponse(
                items=[PlotResponse.from_orm(plot) for plot in plots],
                total=len(plots)
            )
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取情节列表失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取情节列表失败"
        )


@router.get("/{work_id}/plots/{plot_id}", response_model=ApiResponse[PlotResponse])
def get_plot(
    work_id: str,
    plot_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取情节详情"""
    try:
        # 验证情节所有权
        plot = validate_plot_ownership(db, plot_id, current_user.id)
        
        # 验证情节属于指定作品
        if plot.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="情节不存在"
            )
        
        return ApiResponse(
            success=True,
            message="获取情节详情成功",
            data=PlotResponse.from_orm(plot)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取情节详情失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取情节详情失败"
        )


@router.post("/{work_id}/plots", response_model=ApiResponse[PlotResponse])
def create_plot(
    work_id: str,
    plot_data: PlotCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    validated_work_id: str = Depends(validate_work_ownership)
):
    """创建情节"""
    try:
        
        # 检查同名情节
        existing = db.query(Plot).filter(
            Plot.work_id == work_id,
            Plot.user_id == current_user.id,
            Plot.name == plot_data.name
        ).first()
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"情节名称「{plot_data.name}」已存在"
            )
        
        # 创建情节
        plot = Plot(
            work_id=work_id,
            user_id=current_user.id,
            name=plot_data.name,
            type=plot_data.type,
            description=plot_data.description,
            status=plot_data.status,
            start_chapter_id=plot_data.start_chapter_id,
            characters=plot_data.characters,
            locations=plot_data.locations or [],
            drives_conflicts=plot_data.drives_conflicts or [],
            resolves_conflicts=plot_data.resolves_conflicts or []
        )
        
        db.add(plot)
        db.commit()
        db.refresh(plot)
        
        logger.info(f"用户 {current_user.id} 创建情节: {plot.id}")
        
        return ApiResponse(
            success=True,
            message="创建情节成功",
            data=PlotResponse.from_orm(plot)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建情节失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="创建情节失败"
        )


@router.put("/{work_id}/plots/{plot_id}", response_model=ApiResponse[PlotResponse])
def update_plot(
    work_id: str,
    plot_id: str,
    plot_data: PlotUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """更新情节"""
    try:
        # 验证情节所有权
        plot = validate_plot_ownership(db, plot_id, current_user.id)
        
        # 验证情节属于指定作品
        if plot.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="情节不存在"
            )
        
        # 检查名称冲突
        if plot_data.name and plot_data.name != plot.name:
            existing = db.query(Plot).filter(
                Plot.work_id == work_id,
                Plot.user_id == current_user.id,
                Plot.name == plot_data.name,
                Plot.id != plot_id
            ).first()
            
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"情节名称「{plot_data.name}」已存在"
                )
        
        # 更新字段
        update_data = plot_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(plot, field, value)
        
        db.commit()
        db.refresh(plot)
        
        logger.info(f"用户 {current_user.id} 更新情节: {plot.id}")
        
        return ApiResponse(
            success=True,
            message="更新情节成功",
            data=PlotResponse.from_orm(plot)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新情节失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="更新情节失败"
        )


@router.delete("/{work_id}/plots/{plot_id}", response_model=ApiResponse)
def delete_plot(
    work_id: str,
    plot_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除情节"""
    try:
        # 验证情节所有权
        plot = validate_plot_ownership(db, plot_id, current_user.id)
        
        # 验证情节属于指定作品
        if plot.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="情节不存在"
            )
        
        # 删除相关的情节事件
        db.query(PlotEvent).filter(
            PlotEvent.plot_id == plot_id,
            PlotEvent.user_id == current_user.id
        ).delete()
        
        # 删除相关的情节-矛盾关联
        db.query(PlotConflictAssociation).filter(
            PlotConflictAssociation.plot_id == plot_id,
            PlotConflictAssociation.user_id == current_user.id
        ).delete()
        
        # 删除情节
        db.delete(plot)
        db.commit()
        
        logger.info(f"用户 {current_user.id} 删除情节: {plot_id}")
        
        return ApiResponse(
            success=True,
            message="删除情节成功"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除情节失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="删除情节失败"
        )


# ======================== 情节事件 API ========================

@router.get("/{work_id}/plots/{plot_id}/events", response_model=ApiResponse[List[PlotEventResponse]])
def get_plot_events(
    work_id: str,
    plot_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取情节的事件列表"""
    try:
        # 验证情节所有权
        plot = validate_plot_ownership(db, plot_id, current_user.id)
        
        if plot.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="情节不存在"
            )
        
        events = db.query(PlotEvent).filter(
            PlotEvent.plot_id == plot_id,
            PlotEvent.user_id == current_user.id
        ).order_by(PlotEvent.created_at.asc()).all()
        
        return ApiResponse(
            success=True,
            message="获取情节事件成功",
            data=[PlotEventResponse.from_orm(event) for event in events]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取情节事件失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取情节事件失败"
        )


@router.post("/{work_id}/plot-events", response_model=ApiResponse[PlotEventResponse])
def create_plot_event(
    work_id: str,
    event_data: PlotEventCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """创建情节事件"""
    try:
        # 验证情节所有权
        plot = validate_plot_ownership(db, event_data.plot_id, current_user.id)
        
        if plot.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="情节不属于指定作品"
            )
        
        event = PlotEvent(
            plot_id=event_data.plot_id,
            chapter_id=event_data.chapter_id,
            event_description=event_data.event_description,
            event_type=event_data.event_type,
            is_turning_point=event_data.is_turning_point,
            related_conflicts=event_data.related_conflicts or [],
            conflict_actions=event_data.conflict_actions or [],
            user_id=current_user.id
        )
        
        db.add(event)
        db.commit()
        db.refresh(event)
        
        return ApiResponse(
            success=True,
            message="创建情节事件成功",
            data=PlotEventResponse.from_orm(event)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建情节事件失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="创建情节事件失败"
        )


@router.put("/{work_id}/plot-events/{event_id}", response_model=ApiResponse[PlotEventResponse])
def update_plot_event(
    work_id: str,
    event_id: str,
    event_data: PlotEventUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """更新情节事件"""
    try:
        event = db.query(PlotEvent).filter(
            PlotEvent.id == event_id,
            PlotEvent.user_id == current_user.id
        ).first()
        
        if not event:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="情节事件不存在"
            )
        
        # 验证事件属于指定作品
        plot = validate_plot_ownership(db, event.plot_id, current_user.id)
        if plot.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="情节事件不存在"
            )
        
        # 更新字段
        update_data = event_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(event, field, value)
        
        db.commit()
        db.refresh(event)
        
        return ApiResponse(
            success=True,
            message="更新情节事件成功",
            data=PlotEventResponse.from_orm(event)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新情节事件失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="更新情节事件失败"
        )


@router.delete("/{work_id}/plot-events/{event_id}", response_model=ApiResponse)
def delete_plot_event(
    work_id: str,
    event_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除情节事件"""
    try:
        event = db.query(PlotEvent).filter(
            PlotEvent.id == event_id,
            PlotEvent.user_id == current_user.id
        ).first()
        
        if not event:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="情节事件不存在"
            )
        
        db.delete(event)
        db.commit()
        
        return ApiResponse(
            success=True,
            message="删除情节事件成功"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除情节事件失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="删除情节事件失败"
        )


# ======================== 情节-矛盾关联 API ========================

@router.get("/{work_id}/plots/{plot_id}/conflicts", response_model=ApiResponse[List[PlotConflictAssociationResponse]])
def get_plot_conflict_associations(
    work_id: str,
    plot_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取情节的矛盾关联"""
    try:
        # 验证情节所有权
        plot = validate_plot_ownership(db, plot_id, current_user.id)
        
        if plot.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="情节不存在"
            )
        
        associations = db.query(PlotConflictAssociation).filter(
            PlotConflictAssociation.plot_id == plot_id,
            PlotConflictAssociation.user_id == current_user.id
        ).all()
        
        return ApiResponse(
            success=True,
            message="获取情节矛盾关联成功",
            data=[PlotConflictAssociationResponse.from_orm(assoc) for assoc in associations]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取情节矛盾关联失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取情节矛盾关联失败"
        )


@router.post("/{work_id}/plot-conflict-associations", response_model=ApiResponse[PlotConflictAssociationResponse])
def create_plot_conflict_association(
    work_id: str,
    association_data: PlotConflictAssociationCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """创建情节-矛盾关联"""
    try:
        # 验证情节和矛盾所有权
        plot = validate_plot_ownership(db, association_data.plot_id, current_user.id)
        
        if plot.work_id != work_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="情节不属于指定作品"
            )
        
        association = PlotConflictAssociation(
            plot_id=association_data.plot_id,
            conflict_id=association_data.conflict_id,
            association_type=association_data.association_type,
            strength=association_data.strength,
            description=association_data.description,
            start_chapter_id=association_data.start_chapter_id,
            end_chapter_id=association_data.end_chapter_id,
            user_id=current_user.id
        )
        
        db.add(association)
        db.commit()
        db.refresh(association)
        
        return ApiResponse(
            success=True,
            message="创建情节矛盾关联成功",
            data=PlotConflictAssociationResponse.from_orm(association)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建情节矛盾关联失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="创建情节矛盾关联失败"
        )


@router.delete("/{work_id}/plot-conflict-associations/{association_id}", response_model=ApiResponse)
def delete_plot_conflict_association(
    work_id: str,
    association_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除情节-矛盾关联"""
    try:
        association = db.query(PlotConflictAssociation).filter(
            PlotConflictAssociation.id == association_id,
            PlotConflictAssociation.user_id == current_user.id
        ).first()
        
        if not association:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="情节矛盾关联不存在"
            )
        
        db.delete(association)
        db.commit()
        
        return ApiResponse(
            success=True,
            message="删除情节矛盾关联成功"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除情节矛盾关联失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="删除情节矛盾关联失败"
        )

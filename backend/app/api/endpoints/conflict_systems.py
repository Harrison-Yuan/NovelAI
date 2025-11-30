from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.orm import Session
from fastapi.responses import StreamingResponse
import json
import asyncio

from app.core.logging_config import get_logger
from app.api.deps import get_db, get_current_user, TokenUser
from app.schemas.conflict_system import (
    ConflictSystemCreate, ConflictSystemUpdate, ConflictSystemResponse,
    ConflictSystemApiResponse, ConflictSystemListResponse,
    SimplifiedConflictSystemUpdate, SimplifiedConflictSystemResponse, SimplifiedConflictSystemApiResponse,
    ConflictAnalysisResult, ConflictAnalysisApiResponse,
    ConflictEnhancedOutlineRequest, ConflictEnhancedOutlineResponse
)
from app.models import User, Work, WorkConflictSystem, CallType
from app.middlewares import validate_resource_ownership
from app.services.deepseek_service import DeepSeekService
from app.schemas.deepseek import DeepSeekCallRequest

logger = get_logger(__name__)

router = APIRouter()

# 创建资源所有权验证器
validate_work_ownership = validate_resource_ownership(Work)
validate_conflict_system_ownership = validate_resource_ownership(WorkConflictSystem)

@router.post("/create", response_model=ConflictSystemApiResponse, status_code=status.HTTP_201_CREATED)
def create_conflict_system(
    conflict_data: ConflictSystemCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    创建新的矛盾体系
    """
    try:
        # 验证作品是否存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == conflict_data.work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        # 检查是否已存在矛盾体系
        existing_system = db.query(WorkConflictSystem).filter(
            WorkConflictSystem.work_id == conflict_data.work_id
        ).first()
        
        if existing_system:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该作品已存在矛盾体系"
            )
        
        # 创建矛盾体系
        conflict_system = WorkConflictSystem(
            work_id=conflict_data.work_id,
            core_conflict=conflict_data.core_conflict,
            core_conflict_theme=conflict_data.core_conflict_theme,
            main_plot_conflicts=[conflict.dict() for conflict in conflict_data.main_plot_conflicts],
            episodic_conflicts=[conflict.dict() for conflict in conflict_data.episodic_conflicts],
            internal_conflicts=[conflict.dict() for conflict in conflict_data.internal_conflicts],
            story_structure=conflict_data.story_structure.dict() if conflict_data.story_structure else {},
            conflict_distribution=conflict_data.conflict_distribution.dict() if conflict_data.conflict_distribution else {},
            conflict_extra=conflict_data.conflict_extra,
            user_id=current_user.id
        )
        
        db.add(conflict_system)
        db.commit()
        db.refresh(conflict_system)
        
        logger.info(f"用户 {current_user.id} 为作品 {conflict_data.work_id} 创建了矛盾体系")
        
        return ConflictSystemApiResponse(
            success=True,
            message="矛盾体系创建成功",
            data=conflict_system
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建矛盾体系失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="创建矛盾体系失败"
        )

@router.get("/work/{work_id}", response_model=ConflictSystemApiResponse)
def get_work_conflict_system(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品的矛盾体系
    """
    try:
        # 验证作品是否存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        # 获取矛盾体系
        conflict_system = db.query(WorkConflictSystem).filter(
            WorkConflictSystem.work_id == work_id
        ).first()
        
        if not conflict_system:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾体系不存在"
            )
        
        return ConflictSystemApiResponse(
            success=True,
            message="获取矛盾体系成功",
            data=conflict_system
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取矛盾体系失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取矛盾体系失败"
        )

@router.put("/{system_id}", response_model=ConflictSystemApiResponse)
def update_conflict_system(
    system_id: int,
    conflict_data: ConflictSystemUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    更新矛盾体系
    """
    try:
        # 获取矛盾体系
        conflict_system = db.query(WorkConflictSystem).filter(
            WorkConflictSystem.id == system_id,
            WorkConflictSystem.user_id == current_user.id
        ).first()
        
        if not conflict_system:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾体系不存在或无权限访问"
            )
        
        # 更新字段
        update_data = conflict_data.dict(exclude_unset=True)
        
        for field, value in update_data.items():
            if field == "main_plot_conflicts" and value is not None:
                setattr(conflict_system, field, [conflict.dict() for conflict in value])
            elif field == "episodic_conflicts" and value is not None:
                setattr(conflict_system, field, [conflict.dict() for conflict in value])
            elif field == "internal_conflicts" and value is not None:
                setattr(conflict_system, field, [conflict.dict() for conflict in value])
            elif field == "story_structure" and value is not None:
                setattr(conflict_system, field, value.dict())
            elif field == "conflict_distribution" and value is not None:
                setattr(conflict_system, field, value.dict())
            elif value is not None:
                setattr(conflict_system, field, value)
        
        db.commit()
        db.refresh(conflict_system)
        
        logger.info(f"用户 {current_user.id} 更新了矛盾体系 {system_id}")
        
        return ConflictSystemApiResponse(
            success=True,
            message="矛盾体系更新成功",
            data=conflict_system
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新矛盾体系失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="更新矛盾体系失败"
        )

@router.delete("/{system_id}", response_model=ConflictSystemApiResponse)
def delete_conflict_system(
    system_id: int,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    删除矛盾体系
    """
    try:
        # 获取矛盾体系
        conflict_system = db.query(WorkConflictSystem).filter(
            WorkConflictSystem.id == system_id,
            WorkConflictSystem.user_id == current_user.id
        ).first()
        
        if not conflict_system:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾体系不存在或无权限访问"
            )
        
        db.delete(conflict_system)
        db.commit()
        
        logger.info(f"用户 {current_user.id} 删除了矛盾体系 {system_id}")
        
        return ConflictSystemApiResponse(
            success=True,
            message="矛盾体系删除成功",
            data=None
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除矛盾体系失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="删除矛盾体系失败"
        )

# ======================== 简化的矛盾体系API ========================

@router.put("/work/{work_id}/simple", response_model=SimplifiedConflictSystemApiResponse)
def save_simplified_conflict_system(
    work_id: str,
    conflict_data: SimplifiedConflictSystemUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    保存简化的矛盾体系数据（与前端ConflictData接口对应）
    """
    try:
        # 验证作品是否存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        # 查找或创建矛盾体系
        conflict_system = db.query(WorkConflictSystem).filter(
            WorkConflictSystem.work_id == work_id
        ).first()
        
        if not conflict_system:
            # 创建新的矛盾体系
            conflict_system = WorkConflictSystem(
                work_id=work_id,
                user_id=current_user.id
            )
            db.add(conflict_system)
        
        # 更新字段
        update_data = conflict_data.dict(exclude_unset=True)
        
        # 映射简化字段到数据库字段
        field_mapping = {
            "coreConflict": "core_conflict",
            "characterConflict": "character_conflict",
            "environmentConflict": "environment_conflict", 
            "obstacleConflict": "obstacle_conflict"
        }
        
        # 构建主线冲突数据
        main_plot_conflicts = []
        if "characterConflict" in update_data and update_data["characterConflict"]:
            main_plot_conflicts.append({
                "id": "character_conflict",
                "title": "角色冲突",
                "description": update_data["characterConflict"],
                "conflict_type": "character",
                "intensity": "medium"
            })
        
        if "environmentConflict" in update_data and update_data["environmentConflict"]:
            main_plot_conflicts.append({
                "id": "environment_conflict",
                "title": "环境冲突",
                "description": update_data["environmentConflict"],
                "conflict_type": "environment",
                "intensity": "medium"
            })
        
        if "obstacleConflict" in update_data and update_data["obstacleConflict"]:
            main_plot_conflicts.append({
                "id": "obstacle_conflict",
                "title": "障碍冲突",
                "description": update_data["obstacleConflict"],
                "conflict_type": "obstacle",
                "intensity": "medium"
            })
        
        # 更新数据库字段
        for frontend_field, db_field in field_mapping.items():
            if frontend_field in update_data:
                value = update_data[frontend_field]
                if value is not None:
                    setattr(conflict_system, db_field, value)
        
        # 设置主线冲突
        if main_plot_conflicts:
            conflict_system.main_plot_conflicts = main_plot_conflicts
        
        db.commit()
        db.refresh(conflict_system)
        
        logger.info(f"用户 {current_user.id} 保存了作品 {work_id} 的简化矛盾体系")
        
        # 构建响应数据
        response_data = {
            "coreConflict": conflict_system.core_conflict or "",
            "characterConflict": "",
            "environmentConflict": "",
            "obstacleConflict": ""
        }
        
        # 从主线冲突中提取简化字段
        if conflict_system.main_plot_conflicts:
            for conflict in conflict_system.main_plot_conflicts:
                if conflict.get("conflict_type") == "character":
                    response_data["characterConflict"] = conflict.get("description", "")
                elif conflict.get("conflict_type") == "environment":
                    response_data["environmentConflict"] = conflict.get("description", "")
                elif conflict.get("conflict_type") == "obstacle":
                    response_data["obstacleConflict"] = conflict.get("description", "")
        
        return SimplifiedConflictSystemApiResponse(
            success=True,
            message="矛盾体系保存成功",
            data=response_data
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"保存简化矛盾体系失败: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="保存矛盾体系失败"
        )

@router.get("/work/{work_id}/simple", response_model=SimplifiedConflictSystemApiResponse)
def get_simplified_conflict_system(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取简化的矛盾体系数据（与前端ConflictData接口对应）
    """
    try:
        # 验证作品是否存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        # 获取矛盾体系
        conflict_system = db.query(WorkConflictSystem).filter(
            WorkConflictSystem.work_id == work_id
        ).first()
        
        # 构建响应数据（如果不存在则返回默认值）
        response_data = {
            "coreConflict": "",
            "characterConflict": "",
            "environmentConflict": "",
            "obstacleConflict": ""
        }
        
        if conflict_system:
            response_data.update({
                "coreConflict": conflict_system.core_conflict or ""
            })
            
            # 从主线冲突中提取简化字段
            if conflict_system.main_plot_conflicts:
                for conflict in conflict_system.main_plot_conflicts:
                    if conflict.get("conflict_type") == "character":
                        response_data["characterConflict"] = conflict.get("description", "")
                    elif conflict.get("conflict_type") == "environment":
                        response_data["environmentConflict"] = conflict.get("description", "")
                    elif conflict.get("conflict_type") == "obstacle":
                        response_data["obstacleConflict"] = conflict.get("description", "")
        
        return SimplifiedConflictSystemApiResponse(
            success=True,
            message="获取矛盾体系成功",
            data=response_data
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取简化矛盾体系失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取矛盾体系失败"
        )

# ======================== 矛盾分析API ========================

@router.post("/work/{work_id}/analyze", response_model=ConflictAnalysisApiResponse)
def analyze_conflict_system(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    分析矛盾体系的完整性和质量
    """
    try:
        # 验证作品是否存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        # 获取矛盾体系
        conflict_system = db.query(WorkConflictSystem).filter(
            WorkConflictSystem.work_id == work_id
        ).first()
        
        if not conflict_system:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾体系不存在"
            )
        
        # TODO: 实现矛盾分析逻辑
        # 这里应该调用矛盾分析服务
        analysis_result = {
            "completeness_score": 75.0,
            "core_conflict_strength": 8.0,
            "conflict_layer_balance": 7.5,
            "structural_integration": 6.8,
            "suggestions": [
                "建议增强核心冲突的具体描述",
                "情景冲突可以更多样化",
                "内在冲突需要与角色成长更紧密结合"
            ],
            "distribution_suggestion": None
        }
        
        return ConflictAnalysisApiResponse(
            success=True,
            message="矛盾分析完成",
            data=analysis_result
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"矛盾分析失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="矛盾分析失败"
        )
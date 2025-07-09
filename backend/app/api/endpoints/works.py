from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
import logging

from app.api.deps import get_db, get_current_user
from app.schemas.work import (
    WorkCreate, WorkUpdate, WorkResponse,
    WorkListResponse, WorkDetailResponse, WorldBuildingApiResponse,
    WorldBuildingUpdate, WorldBuildingResponse
)
from app.models import User, Work, WorkWorldBuilding  # 导入模型
from app.middlewares import validate_resource_ownership

# 设置日志记录
logger = logging.getLogger(__name__)

router = APIRouter()

# 创建资源所有权验证器
validate_work_ownership = validate_resource_ownership(Work)

@router.post("/create", response_model=WorkDetailResponse, status_code=status.HTTP_201_CREATED)
def create_work(
    work_data: WorkCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    创建新作品（包含基本信息和世界观构建）
    """
    try:
        # 创建作品基本信息
        work = Work(
            work_name=work_data.work_name,
            novel_genre=work_data.novel_genre,
            writing_style=work_data.writing_style,
            basic_info_extra=work_data.basic_info_extra or {},
            user_id=current_user.id
        )
        db.add(work)
        db.flush()  # 获取work的ID但不提交事务
        
        # 如果提供了世界观构建信息，创建世界观记录
        worldbuilding = None
        if work_data.worldbuilding:
            worldbuilding = WorkWorldBuilding(
                work_id=work.id,
                environment_setting=work_data.worldbuilding.environment_setting,
                social_structure=work_data.worldbuilding.social_structure,
                rule_system=work_data.worldbuilding.rule_system,
                historical_background=work_data.worldbuilding.historical_background,
                worldbuilding_extra=work_data.worldbuilding.worldbuilding_extra or {},
                user_id=current_user.id
            )
            db.add(worldbuilding)
        
        db.commit()
        db.refresh(work)
        
        # 构建响应数据
        worldbuilding_response = None
        if worldbuilding:
            db.refresh(worldbuilding)
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        return WorkDetailResponse(
            success=True,
            message="作品创建成功",
            data=work_response
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"创建作品失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建作品失败: {str(e)}"
        )

@router.get("/list", response_model=WorkListResponse)
def list_works(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    work_name: Optional[str] = None,
    novel_genre: Optional[str] = None,
    writing_style: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取当前用户的作品列表
    """
    try:
        # 查询作品，包含世界观构建信息
        query = db.query(Work).filter(Work.user_id == current_user.id)
        
        # 添加筛选条件
        if work_name:
            query = query.filter(Work.work_name.ilike(f"%{work_name}%"))
        if novel_genre:
            query = query.filter(Work.novel_genre == novel_genre)
        if writing_style:
            query = query.filter(Work.writing_style == writing_style)
        
        # 计算总数
        total = query.count()
        
        # 分页查询
        works = query.offset(skip).limit(limit).all()
        
        # 批量获取世界观构建信息
        work_ids = [work.id for work in works]
        worldbuildings = {}
        if work_ids:
            worldbuilding_list = db.query(WorkWorldBuilding).filter(
                WorkWorldBuilding.work_id.in_(work_ids)
            ).all()
            for wb in worldbuilding_list:
                worldbuildings[wb.work_id] = WorldBuildingResponse.model_validate(wb)
        
        # 构建响应数据
        works_data = []
        for work in works:
            work_response = WorkResponse.model_validate(work)
            work_response.worldbuilding = worldbuildings.get(work.id)
            works_data.append(work_response)
        
        return WorkListResponse(
            success=True,
            message="获取作品列表成功",
            data={"items": works_data, "total": total}
        )
        
    except Exception as e:
        logger.error(f"获取作品列表失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品列表失败: {str(e)}"
        )

@router.get("/{work_id}", response_model=WorkDetailResponse)
def get_work(
    work: Work = Depends(validate_work_ownership),
    db: Session = Depends(get_db)
):
    """
    获取指定作品详情（包含世界观构建信息）
    """
    try:
        # 获取世界观构建信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建响应数据
        worldbuilding_response = None
        if worldbuilding:
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        return WorkDetailResponse(
            success=True,
            message="获取作品详情成功",
            data=work_response
        )
        
    except Exception as e:
        logger.error(f"获取作品详情失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品详情失败: {str(e)}"
        )

@router.put("/{work_id}", response_model=WorkDetailResponse)
def update_work(
    work_data: WorkUpdate,
    work: Work = Depends(validate_work_ownership),
    db: Session = Depends(get_db)
):
    """
    更新作品信息（包含基本信息和世界观构建）
    """
    try:
        # 更新作品基本信息
        if work_data.work_name:
            work.work_name = work_data.work_name
        if work_data.novel_genre:
            work.novel_genre = work_data.novel_genre
        if work_data.writing_style:
            work.writing_style = work_data.writing_style
        if work_data.basic_info_extra is not None:
            work.basic_info_extra = work_data.basic_info_extra
        
        # 更新世界观构建信息
        if work_data.worldbuilding:
            # 查找现有的世界观记录
            worldbuilding = db.query(WorkWorldBuilding).filter(
                WorkWorldBuilding.work_id == work.id
            ).first()
            
            if worldbuilding:
                # 更新现有记录
                if work_data.worldbuilding.environment_setting is not None:
                    worldbuilding.environment_setting = work_data.worldbuilding.environment_setting
                if work_data.worldbuilding.social_structure is not None:
                    worldbuilding.social_structure = work_data.worldbuilding.social_structure
                if work_data.worldbuilding.rule_system is not None:
                    worldbuilding.rule_system = work_data.worldbuilding.rule_system
                if work_data.worldbuilding.historical_background is not None:
                    worldbuilding.historical_background = work_data.worldbuilding.historical_background
                if work_data.worldbuilding.worldbuilding_extra is not None:
                    worldbuilding.worldbuilding_extra = work_data.worldbuilding.worldbuilding_extra
            else:
                # 创建新的世界观记录
                worldbuilding = WorkWorldBuilding(
                    work_id=work.id,
                    environment_setting=work_data.worldbuilding.environment_setting,
                    social_structure=work_data.worldbuilding.social_structure,
                    rule_system=work_data.worldbuilding.rule_system,
                    historical_background=work_data.worldbuilding.historical_background,
                    worldbuilding_extra=work_data.worldbuilding.worldbuilding_extra or {},
                    user_id=work.user_id
                )
                db.add(worldbuilding)
        
        db.commit()
        db.refresh(work)
        
        # 获取最新的世界观构建信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建响应数据
        worldbuilding_response = None
        if worldbuilding:
            db.refresh(worldbuilding)
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        return WorkDetailResponse(
            success=True,
            message="更新作品成功",
            data=work_response
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"更新作品失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品失败: {str(e)}"
        )

@router.delete("/{work_id}", response_model=WorkDetailResponse)
def delete_work(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    删除作品（级联删除世界观构建信息）
    """
    logger.info(f"尝试删除作品，ID: {work_id}，用户ID: {current_user.id}")
    
    try:
        # 首先检查作品是否存在且属于当前用户
        work = db.query(Work).filter(Work.id == work_id, Work.user_id == current_user.id).first()
        
        if not work:
            logger.warning(f"删除失败: 作品不存在或不属于当前用户，作品ID: {work_id}，用户ID: {current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权删除"
            )
        
        # 记录要删除的作品信息
        logger.info(f"找到要删除的作品: ID={work.id}, 名称='{work.work_name}', 用户ID={work.user_id}")
        
        # 由于设置了cascade="all, delete-orphan"，删除作品时会自动删除关联的世界观构建信息
        db.delete(work)
        db.commit()
        
        logger.info(f"成功删除作品，ID: {work_id}")
        
        return WorkDetailResponse(
            success=True,
            message="删除作品成功",
            data={"id": work_id}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除作品时发生错误，作品ID: {work_id}，错误: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除作品失败: {str(e)}"
        )
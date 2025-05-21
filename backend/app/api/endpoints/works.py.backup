from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
import logging

from app.api.deps import get_db, get_current_user
from app.schemas.work import WorkCreate, WorkUpdate, WorkResponse, WorkDBModel
from app.models import User, Work  # 导入Work模型
from app.middlewares import validate_resource_ownership

# 设置日志记录
logger = logging.getLogger(__name__)

router = APIRouter()

# 创建资源所有权验证器
validate_work_ownership = validate_resource_ownership(Work)

@router.post("/create", response_model=WorkResponse, status_code=status.HTTP_201_CREATED)
def create_work(
    work_data: WorkCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    创建新作品
    """
    # 直接创建作品，不使用WorkService
    work = Work(
        title=work_data.title,
        type=work_data.genre or "小说",  # 默认类型为小说
        style=work_data.genre or "其他",  # 使用genre作为风格
        concept=work_data.description or "",
        user_id=current_user.id
    )
    db.add(work)
    db.commit()
    db.refresh(work)
    
    # 将SQLAlchemy模型转换为Pydantic模型
    work_data = WorkDBModel.model_validate(work)
    
    return WorkResponse(
        success=True,
        message="作品创建成功",
        data=work_data
    )

@router.get("/list", response_model=WorkResponse)
def list_works(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    title: Optional[str] = None,
    genre: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取当前用户的作品列表
    """
    # 直接查询数据库，不使用WorkService
    query = db.query(Work).filter(Work.user_id == current_user.id)
    
    # 添加筛选条件
    if title:
        query = query.filter(Work.title.ilike(f"%{title}%"))
    if genre:
        query = query.filter((Work.type == genre) | (Work.style == genre))
    
    # 计算总数
    total = query.count()
    
    # 分页
    works = query.offset(skip).limit(limit).all()
    
    # 将SQLAlchemy模型列表转换为Pydantic模型列表
    works_data = [WorkDBModel.model_validate(work) for work in works]
    
    return WorkResponse(
        success=True,
        message="获取作品列表成功",
        data={"items": works_data, "total": total}
    )

@router.get("/{work_id}", response_model=WorkResponse)
def get_work(
    work: Work = Depends(validate_work_ownership)
):
    """
    获取指定作品详情
    """
    # 将SQLAlchemy模型转换为Pydantic模型
    work_data = WorkDBModel.model_validate(work)
    
    return WorkResponse(
        success=True,
        message="获取作品详情成功",
        data=work_data
    )

@router.put("/{work_id}", response_model=WorkResponse)
def update_work(
    work_data: WorkUpdate,
    work: Work = Depends(validate_work_ownership),
    db: Session = Depends(get_db)
):
    """
    更新作品信息
    """
    # 更新字段
    if work_data.title:
        work.title = work_data.title
    if work_data.genre:
        work.type = work_data.genre
        work.style = work_data.genre
    if work_data.description:
        work.concept = work_data.description
    
    db.commit()
    db.refresh(work)
    
    # 将SQLAlchemy模型转换为Pydantic模型
    work_data = WorkDBModel.model_validate(work)
    
    return WorkResponse(
        success=True,
        message="更新作品成功",
        data=work_data
    )

@router.delete("/{work_id}", response_model=WorkResponse)
def delete_work(
    work_id: str,  # 修改为字符串类型
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    删除作品
    """
    logger.info(f"尝试删除作品，ID: {work_id}，用户ID: {current_user.id}")
    
    try:
        # 首先检查作品是否存在且属于当前用户
        work = db.query(Work).filter(Work.id == work_id, Work.user_id == current_user.id).first()
        
        if not work:
            logger.warning(f"删除失败: 作品不存在或不属于当前用户，作品ID: {work_id}，用户ID: {current_user.id}")
            return WorkResponse(
                success=False,
                message="作品不存在或您无权删除",
                data=None
            )
        
        # 记录要删除的作品信息，有助于调试
        logger.info(f"找到要删除的作品: ID={work.id}, 标题='{work.title}', 用户ID={work.user_id}")
        
        # 执行删除操作
        db.delete(work)
        db.commit()
        
        logger.info(f"成功删除作品，ID: {work_id}")
        
        return WorkResponse(
            success=True,
            message="删除作品成功",
            data=None
        )
    except Exception as e:
        logger.error(f"删除作品时发生错误，作品ID: {work_id}，错误: {str(e)}")
        db.rollback()
        return WorkResponse(
            success=False,
            message=f"删除作品失败: {str(e)}",
            data=None
        )
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.schemas.work import WorkCreate, WorkUpdate, WorkResponse, WorkDBModel
from app.models import User, Work  # 导入Work模型

router = APIRouter()

@router.post("/", response_model=WorkResponse, status_code=status.HTTP_201_CREATED)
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

@router.get("/", response_model=WorkResponse)
def get_works(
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
    work_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取指定作品详情
    """
    # 直接查询数据库，不使用WorkService
    work = db.query(Work).filter(Work.id == work_id).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="作品不存在"
        )
    
    if work.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问该作品"
        )
    
    # 将SQLAlchemy模型转换为Pydantic模型
    work_data = WorkDBModel.model_validate(work)
    
    return WorkResponse(
        success=True,
        message="获取作品详情成功",
        data=work_data
    )

@router.put("/{work_id}", response_model=WorkResponse)
def update_work(
    work_id: int,
    work_data: WorkUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    更新作品信息
    """
    # 直接查询数据库，不使用WorkService
    work = db.query(Work).filter(Work.id == work_id).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="作品不存在"
        )
    
    if work.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权修改该作品"
        )
    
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
    work_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    删除作品
    """
    # 直接查询数据库，不使用WorkService
    work = db.query(Work).filter(Work.id == work_id).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="作品不存在"
        )
    
    if work.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权删除该作品"
        )
    
    db.delete(work)
    db.commit()
    
    return WorkResponse(
        success=True,
        message="删除作品成功",
        data=None
    )
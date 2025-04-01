from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Dict, Any
from app.database import get_db
from app.models import Work, User
from app.routes.auth import get_current_user

router = APIRouter()

@router.post("/create")
async def create_work(
    title: str,
    type: str,
    style: str,
    concept: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """创建新作品"""
    work = Work(
        title=title,
        type=type,
        style=style,
        concept=concept,
        user_id=current_user.id
    )
    
    db.add(work)
    db.commit()
    db.refresh(work)
    
    return {
        "message": "Work created successfully",
        "work_id": work.id
    }

@router.get("/all")
async def get_all_works(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """获取用户的所有作品"""
    works = db.query(Work).filter(Work.user_id == current_user.id).all()
    
    result = []
    for work in works:
        result.append({
            "id": work.id,
            "title": work.title,
            "type": work.type,
            "style": work.style,
            "created_at": work.created_at,
            "updated_at": work.updated_at
        })
    
    return result

@router.get("/{work_id}")
async def get_work(
    work_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """获取作品详情"""
    work = db.query(Work).filter(Work.id == work_id).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Work not found"
        )
    
    # 检查权限
    if work.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this work"
        )
    
    return {
        "id": work.id,
        "title": work.title,
        "type": work.type,
        "style": work.style,
        "concept": work.concept,
        "outline": work.outline,
        "content": work.content,
        "created_at": work.created_at,
        "updated_at": work.updated_at
    }

@router.put("/{work_id}")
async def update_work(
    work_id: int,
    title: str = None,
    concept: str = None,
    outline: str = None,
    content: str = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """更新作品"""
    work = db.query(Work).filter(Work.id == work_id).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Work not found"
        )
    
    # 检查权限
    if work.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this work"
        )
    
    # 更新作品字段
    if title:
        work.title = title
    if concept:
        work.concept = concept
    if outline:
        work.outline = outline
    if content:
        work.content = content
    
    work.updated_at = db.func.now()
    db.commit()
    
    return {
        "message": "Work updated successfully"
    }

@router.post("/{work_id}/generate-outline")
async def generate_outline(
    work_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """生成作品大纲"""
    work = db.query(Work).filter(Work.id == work_id).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Work not found"
        )
    
    # 检查权限
    if work.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this work"
        )
    
    # 生成大纲，这里简化处理，实际应调用AI服务
    outline = f"这是为《{work.title}》自动生成的大纲，基于{work.concept}。\n\n第一章：引子\n第二章：展开\n第三章：高潮\n第四章：结局"
    
    # 更新作品
    work.outline = outline
    db.commit()
    
    return {
        "outline": outline
    }

@router.post("/{work_id}/generate-content")
async def generate_content(
    work_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """生成作品内容"""
    work = db.query(Work).filter(Work.id == work_id).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Work not found"
        )
    
    # 检查权限
    if work.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this work"
        )
    
    if not work.outline:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Outline must be generated first"
        )
    
    # 生成内容，这里简化处理，实际应调用AI服务
    content = f"这是为《{work.title}》自动生成的内容，基于大纲：\n\n{work.outline}\n\n正文开始：\n这是一个美丽的早晨，阳光透过窗户洒在了地板上..."
    
    # 更新作品
    work.content = content
    db.commit()
    
    return {
        "content": content
    }

@router.delete("/{work_id}")
async def delete_work(
    work_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """删除作品"""
    work = db.query(Work).filter(Work.id == work_id).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Work not found"
        )
    
    # 检查权限
    if work.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this work"
        )
    
    # 删除作品
    db.delete(work)
    db.commit()
    
    return {
        "message": "Work deleted successfully"
    } 
"""
简化的作品管理接口 - 用于前端快速创建和列表展示
支持卷和章节的关联
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from datetime import datetime

from app.core.logging_config import get_logger
from app.api.deps import get_db, get_current_user, TokenUser
from app.schemas.work import (
    SimpleWorkCreate, SimpleWorkResponse, SimpleWorkListResponse, 
    SimpleWorkDetailResponse, VolumeResponse, ChapterResponse
)
from app.models import User, Work, Volume, Chapter

logger = get_logger(__name__)

router = APIRouter()


@router.post("", response_model=SimpleWorkDetailResponse, status_code=status.HTTP_201_CREATED)
def create_work(
    work_data: SimpleWorkCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    创建新作品（简化版本，关联卷和章节）
    
    请求体：
    {
        "title": "作品名称",
        "description": "作品描述（可选）",
        "genre": "作品类型（可选）",
        "status": "draft"（可选，默认为draft）
    }
    """
    try:
        # 创建作品
        work = Work(
            work_name=work_data.title,
            novel_genre=work_data.genre or "未分类",
            writing_style="",  # 简化版本不需要
            user_id=current_user.id,
            # 扩展字段存储描述和状态
            basic_info_extra={
                "description": work_data.description,
                "status": work_data.status,
                "cover_image": None,
                "total_words": 0
            }
        )
        
        db.add(work)
        db.commit()
        db.refresh(work)
        
        logger.info(f"Created work: {work.id} for user: {current_user.id}")
        
        # 构建响应
        response_data = SimpleWorkResponse(
            id=work.id,
            title=work.work_name,
            description=work.basic_info_extra.get("description"),
            genre=work.novel_genre,
            status=work.basic_info_extra.get("status", "draft"),
            totalWords=work.basic_info_extra.get("total_words", 0),
            coverImage=work.basic_info_extra.get("cover_image"),
            volumes=[],
            chapters=[],
            created_at=work.created_at,
            updated_at=work.updated_at
        )
        
        return SimpleWorkDetailResponse(
            success=True,
            message="作品创建成功",
            data=response_data
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to create work: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建作品失败: {str(e)}"
        )


@router.get("", response_model=SimpleWorkListResponse)
def list_works(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取当前用户的作品列表（包含卷和章节）
    
    查询参数：
    - skip: 跳过的记录数（分页）
    - limit: 返回的最大记录数
    - search: 搜索关键词（按作品名称搜索）
    """
    try:
        # 查询作品
        query = db.query(Work).filter(Work.user_id == current_user.id)
        
        # 搜索过滤
        if search:
            query = query.filter(Work.work_name.ilike(f"%{search}%"))
        
        # 计算总数
        total = query.count()
        
        # 分页查询
        works = query.offset(skip).limit(limit).all()
        
        # ✅ 性能优化：批量查询所有作品的卷和章节，避免 N+1 查询
        work_ids = [work.id for work in works]
        
        # 批量查询所有卷
        all_volumes = db.query(Volume).filter(
            Volume.work_id.in_(work_ids),
            Volume.user_id == current_user.id
        ).order_by(Volume.work_id, Volume.order).all()
        
        # 批量查询所有章节
        all_chapters = db.query(Chapter).filter(
            Chapter.work_id.in_(work_ids),
            Chapter.user_id == current_user.id
        ).order_by(Chapter.work_id, Chapter.order).all()
        
        # 构建索引：work_id -> volumes/chapters
        volumes_by_work = {}
        for v in all_volumes:
            if v.work_id not in volumes_by_work:
                volumes_by_work[v.work_id] = []
            volumes_by_work[v.work_id].append(v)
        
        chapters_by_work = {}
        for c in all_chapters:
            if c.work_id not in chapters_by_work:
                chapters_by_work[c.work_id] = []
            chapters_by_work[c.work_id].append(c)
        
        # 构建响应数据
        works_data = []
        for work in works:
            # 从索引中获取卷和章节
            volumes = volumes_by_work.get(work.id, [])
            chapters = chapters_by_work.get(work.id, [])
            
            # 转换为响应格式
            volume_responses = [
                VolumeResponse(
                    id=v.id,
                    work_id=v.work_id,
                    title=v.title,
                    order=v.order,
                    created_at=v.created_at,
                    updated_at=v.updated_at
                )
                for v in volumes
            ]
            
            chapter_responses = [
                ChapterResponse(
                    id=c.id,
                    work_id=c.work_id,
                    volume_id=c.volume_id,
                    title=c.title,
                    content=c.content,
                    order=c.order,
                    word_count=c.word_count,
                    created_at=c.created_at,
                    updated_at=c.updated_at
                )
                for c in chapters
            ]
            
            # 计算总字数
            total_words = sum(c.word_count for c in chapters)
            
            work_response = SimpleWorkResponse(
                id=work.id,
                title=work.work_name,
                description=work.basic_info_extra.get("description") if work.basic_info_extra else None,
                genre=work.novel_genre,
                status=work.basic_info_extra.get("status", "draft") if work.basic_info_extra else "draft",
                totalWords=total_words,
                coverImage=work.basic_info_extra.get("cover_image") if work.basic_info_extra else None,
                volumes=volume_responses,
                chapters=chapter_responses,
                created_at=work.created_at,
                updated_at=work.updated_at
            )
            works_data.append(work_response)
        
        return SimpleWorkListResponse(
            success=True,
            message="获取作品列表成功",
            data=works_data
        )
        
    except Exception as e:
        logger.error(f"Failed to list works: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品列表失败: {str(e)}"
        )


@router.get("/{work_id}", response_model=SimpleWorkDetailResponse)
def get_work(
    work_id: int,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品详情（包含卷和章节）
    """
    try:
        # 查询作品
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 获取卷列表
        volumes = db.query(Volume).filter(
            Volume.work_id == work.id,
            Volume.user_id == current_user.id
        ).order_by(Volume.order).all()
        
        # 获取章节列表
        chapters = db.query(Chapter).filter(
            Chapter.work_id == work.id,
            Chapter.user_id == current_user.id
        ).order_by(Chapter.order).all()
        
        # 转换为响应格式
        volume_responses = [
            VolumeResponse(
                id=v.id,
                work_id=v.work_id,
                title=v.title,
                order=v.order,
                created_at=v.created_at,
                updated_at=v.updated_at
            )
            for v in volumes
        ]
        
        chapter_responses = [
            ChapterResponse(
                id=c.id,
                work_id=c.work_id,
                volume_id=c.volume_id,
                title=c.title,
                content=c.content,
                order=c.order,
                word_count=c.word_count,
                created_at=c.created_at,
                updated_at=c.updated_at
            )
            for c in chapters
        ]
        
        # 计算总字数
        total_words = sum(c.word_count for c in chapters)
        
        work_response = SimpleWorkResponse(
            id=work.id,
            title=work.work_name,
            description=work.basic_info_extra.get("description") if work.basic_info_extra else None,
            genre=work.novel_genre,
            status=work.basic_info_extra.get("status", "draft") if work.basic_info_extra else "draft",
            totalWords=total_words,
            coverImage=work.basic_info_extra.get("cover_image") if work.basic_info_extra else None,
            volumes=volume_responses,
            chapters=chapter_responses,
            created_at=work.created_at,
            updated_at=work.updated_at
        )
        
        return SimpleWorkDetailResponse(
            success=True,
            message="获取作品详情成功",
            data=work_response
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get work: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品详情失败: {str(e)}"
        )


@router.put("/{work_id}", response_model=SimpleWorkDetailResponse)
def update_work(
    work_id: int,
    work_data: SimpleWorkCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    更新作品信息
    """
    try:
        # 查询作品
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 更新作品信息
        work.work_name = work_data.title
        work.novel_genre = work_data.genre or work.novel_genre
        work.basic_info_extra = {
            "description": work_data.description,
            "status": work_data.status,
            "cover_image": work.basic_info_extra.get("cover_image") if work.basic_info_extra else None,
            "total_words": work.basic_info_extra.get("total_words", 0) if work.basic_info_extra else 0
        }
        work.updated_at = datetime.utcnow()
        
        db.commit()
        db.refresh(work)
        
        logger.info(f"Updated work: {work.id}")
        
        # 获取卷和章节
        volumes = db.query(Volume).filter(
            Volume.work_id == work.id,
            Volume.user_id == current_user.id
        ).order_by(Volume.order).all()
        
        chapters = db.query(Chapter).filter(
            Chapter.work_id == work.id,
            Chapter.user_id == current_user.id
        ).order_by(Chapter.order).all()
        
        # 转换为响应格式
        volume_responses = [
            VolumeResponse(
                id=v.id,
                work_id=v.work_id,
                title=v.title,
                order=v.order,
                created_at=v.created_at,
                updated_at=v.updated_at
            )
            for v in volumes
        ]
        
        chapter_responses = [
            ChapterResponse(
                id=c.id,
                work_id=c.work_id,
                volume_id=c.volume_id,
                title=c.title,
                content=c.content,
                order=c.order,
                word_count=c.word_count,
                created_at=c.created_at,
                updated_at=c.updated_at
            )
            for c in chapters
        ]
        
        total_words = sum(c.word_count for c in chapters)
        
        work_response = SimpleWorkResponse(
            id=work.id,
            title=work.work_name,
            description=work.basic_info_extra.get("description"),
            genre=work.novel_genre,
            status=work.basic_info_extra.get("status", "draft"),
            totalWords=total_words,
            coverImage=work.basic_info_extra.get("cover_image"),
            volumes=volume_responses,
            chapters=chapter_responses,
            created_at=work.created_at,
            updated_at=work.updated_at
        )
        
        return SimpleWorkDetailResponse(
            success=True,
            message="作品更新成功",
            data=work_response
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to update work: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品失败: {str(e)}"
        )


@router.delete("/{work_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_work(
    work_id: int,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    删除作品（同时删除相关的卷和章节）
    """
    try:
        # 查询作品
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 像 Cursor 一样：数据库级联删除，只需删除主记录
        # 所有相关数据（章节、卷、角色、矛盾、情节等）会自动被数据库删除
        db.delete(work)
        db.commit()
        
        logger.info(f"Deleted work: {work.id}")
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to delete work: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除作品失败: {str(e)}"
        )

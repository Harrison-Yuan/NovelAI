"""
章节和卷管理 API 端点
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, Body
from sqlalchemy.orm import Session
from datetime import datetime

from app.core.logging_config import get_logger
from app.api.deps import get_db, get_current_user
from app.models import User, Work, Volume, Chapter
from app.schemas.work import (
    VolumeCreate, VolumeUpdate, VolumeResponse, VolumeDetailResponse,
    ChapterCreate, ChapterUpdate, ChapterResponse
)
from app.schemas.base import ApiResponse

logger = get_logger(__name__)
router = APIRouter()

# ===================== 卷管理端点 =====================

@router.post("/works/{work_id}/volumes", response_model=ApiResponse, status_code=status.HTTP_201_CREATED)
def create_volume(
    work_id: str,
    volume_data: VolumeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    创建卷
    
    - **work_id**: 作品ID
    - **title**: 卷标题
    """
    try:
        # 验证作品存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权访问"
            )
        
        # 获取下一个顺序号（确保用户隔离）
        max_order = db.query(Volume).filter(
            Volume.work_id == work_id,
            Volume.user_id == current_user.id
        ).with_entities(Volume.order).order_by(Volume.order.desc()).first()
        
        next_order = (max_order[0] + 1) if max_order else 1
        
        # 创建卷
        volume = Volume(
            work_id=work_id,
            user_id=current_user.id,
            title=volume_data.title,
            order=next_order
        )
        
        db.add(volume)
        db.commit()
        db.refresh(volume)
        
        logger.info(f"Created volume: {volume.id} for work: {work_id}, user: {current_user.id}")
        
        return {
            "success": True,
            "message": "卷创建成功",
            "data": VolumeResponse.from_orm(volume)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to create volume: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建卷失败: {str(e)}"
        )

@router.get("/works/{work_id}/volumes", response_model=ApiResponse)
def get_volumes(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取作品的所有卷
    
    - **work_id**: 作品ID
    """
    try:
        # 验证作品存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权访问"
            )
        
        # 获取所有卷及其章节
        volumes = db.query(Volume).filter(
            Volume.work_id == work_id,
            Volume.user_id == current_user.id
        ).order_by(Volume.order).all()
        
        # 构建响应数据，包含章节
        volume_responses = []
        for volume in volumes:
            chapters = db.query(Chapter).filter(
                Chapter.volume_id == volume.id,
                Chapter.user_id == current_user.id
            ).order_by(Chapter.order).all()
            
            # 调试日志
            logger.info(f"Volume {volume.id} ({volume.title}) has {len(chapters)} chapters")
            for ch in chapters:
                logger.info(f"  Chapter {ch.id}: title={ch.title}, volume_id={ch.volume_id}")
            
            volume_data = VolumeDetailResponse.from_orm(volume)
            volume_data.chapters = [ChapterResponse.from_orm(ch) for ch in chapters]
            
            # 验证序列化后的数据
            for ch_response in volume_data.chapters:
                logger.info(f"  Serialized Chapter {ch_response.id}: volume_id={ch_response.volume_id}")
            
            volume_responses.append(volume_data)
        
        return {
            "success": True,
            "message": "获取卷列表成功",
            "data": volume_responses
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get volumes: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取卷列表失败: {str(e)}"
        )

@router.put("/works/{work_id}/volumes/{volume_id}", response_model=ApiResponse)
def update_volume(
    work_id: str,
    volume_id: int,
    volume_data: VolumeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    更新卷信息
    
    - **work_id**: 作品ID
    - **volume_id**: 卷ID
    """
    try:
        # 验证卷存在且属于当前用户
        volume = db.query(Volume).filter(
            Volume.id == volume_id,
            Volume.work_id == work_id,
            Volume.user_id == current_user.id
        ).first()
        
        if not volume:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="卷不存在或无权访问"
            )
        
        # 更新字段
        if volume_data.title is not None:
            volume.title = volume_data.title
        if volume_data.order is not None:
            volume.order = volume_data.order
        
        db.commit()
        db.refresh(volume)
        
        logger.info(f"Updated volume: {volume_id} for work: {work_id}")
        
        return {
            "success": True,
            "message": "卷更新成功",
            "data": VolumeResponse.from_orm(volume)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to update volume: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新卷失败: {str(e)}"
        )

@router.delete("/works/{work_id}/volumes/{volume_id}", response_model=ApiResponse)
def delete_volume(
    work_id: str,
    volume_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    删除卷（只有空卷才能删除）
    
    - **work_id**: 作品ID
    - **volume_id**: 卷ID
    """
    try:
        # 验证卷存在且属于当前用户
        volume = db.query(Volume).filter(
            Volume.id == volume_id,
            Volume.work_id == work_id,
            Volume.user_id == current_user.id
        ).first()
        
        if not volume:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="卷不存在或无权访问"
            )
        
        # 检查卷下是否有章节
        chapter_count = db.query(Chapter).filter(
            Chapter.volume_id == volume_id,
            Chapter.user_id == current_user.id
        ).count()
        
        if chapter_count > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"无法删除该卷：卷下还有 {chapter_count} 个章节，请先删除所有章节"
            )
        
        db.delete(volume)
        db.commit()
        
        logger.info(f"Deleted volume: {volume_id} for work: {work_id}")
        
        return {
            "success": True,
            "message": "卷删除成功"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to delete volume: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除卷失败: {str(e)}"
        )

# ===================== 章节管理端点 =====================

@router.post("/works/{work_id}/chapters", response_model=ApiResponse, status_code=status.HTTP_201_CREATED)
def create_chapter(
    work_id: str,
    chapter_data: ChapterCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    创建章节
    
    - **work_id**: 作品ID
    - **title**: 章节标题
    - **volume_id**: 所属卷ID（可选）
    - **content**: 章节内容（可选）
    """
    try:
        # 验证作品存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权访问"
            )
        
        # 如果指定了卷，验证卷存在且属于当前用户
        if chapter_data.volume_id:
            volume = db.query(Volume).filter(
                Volume.id == chapter_data.volume_id,
                Volume.work_id == work_id,
                Volume.user_id == current_user.id
            ).first()
            
            if not volume:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="卷不存在或无权访问"
                )
        
        # 获取下一个顺序号（确保用户隔离）
        if chapter_data.volume_id:
            # 如果指定了卷，获取该卷下的最大 order
            max_order = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.volume_id == chapter_data.volume_id,
                Chapter.user_id == current_user.id
            ).with_entities(Chapter.order).order_by(Chapter.order.desc()).first()
        else:
            # 如果没有指定卷，获取该作品下的最大 order
            max_order = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == current_user.id
            ).with_entities(Chapter.order).order_by(Chapter.order.desc()).first()
        
        next_order = (max_order[0] + 1) if max_order else 1
        
        # 创建章节
        chapter = Chapter(
            work_id=work_id,
            volume_id=chapter_data.volume_id,
            user_id=current_user.id,
            title=chapter_data.title,
            content=chapter_data.content or "",
            order=next_order,
            word_count=len(chapter_data.content or "")
        )
        
        db.add(chapter)
        db.commit()
        db.refresh(chapter)
        
        logger.info(f"Created chapter: {chapter.id} for work: {work_id}, user: {current_user.id}")
        
        return {
            "success": True,
            "message": "章节创建成功",
            "data": ChapterResponse.from_orm(chapter)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to create chapter: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建章节失败: {str(e)}"
        )

@router.get("/works/{work_id}/chapters", response_model=ApiResponse)
def get_chapters(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取作品的所有章节
    
    - **work_id**: 作品ID
    """
    try:
        # 验证作品存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权访问"
            )
        
        # 获取所有章节
        chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == current_user.id
        ).order_by(Chapter.order).all()
        
        return {
            "success": True,
            "message": "获取章节列表成功",
            "data": [ChapterResponse.from_orm(ch) for ch in chapters]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get chapters: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取章节列表失败: {str(e)}"
        )

@router.put("/works/{work_id}/chapters/{chapter_id}", response_model=ApiResponse)
def update_chapter(
    work_id: str,
    chapter_id: int,
    chapter_data: ChapterUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    更新章节信息
    
    - **work_id**: 作品ID
    - **chapter_id**: 章节ID
    """
    try:
        # 验证章节存在且属于当前用户
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == current_user.id
        ).first()
        
        if not chapter:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="章节不存在或无权访问"
            )
        
        # 更新字段
        if chapter_data.title is not None:
            chapter.title = chapter_data.title
        if chapter_data.content is not None:
            chapter.content = chapter_data.content
            chapter.word_count = len(chapter_data.content)
        if chapter_data.volume_id is not None:
            chapter.volume_id = chapter_data.volume_id
        if chapter_data.order is not None:
            chapter.order = chapter_data.order
        
        db.commit()
        db.refresh(chapter)
        
        logger.info(f"Updated chapter: {chapter_id} for work: {work_id}")
        
        return {
            "success": True,
            "message": "章节更新成功",
            "data": ChapterResponse.from_orm(chapter)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to update chapter: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新章节失败: {str(e)}"
        )

@router.patch("/works/{work_id}/chapters/{chapter_id}/content", response_model=ApiResponse)
def save_chapter_content(
    work_id: str,
    chapter_id: int,
    content: str = Body(..., embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    保存章节内容
    
    - **work_id**: 作品ID
    - **chapter_id**: 章节ID
    - **content**: 章节内容
    """
    try:
        # 验证章节存在且属于当前用户
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == current_user.id
        ).first()
        
        if not chapter:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="章节不存在或无权访问"
            )
        
        # 更新章节内容和字数
        chapter.content = content
        chapter.word_count = len(content)
        chapter.updated_at = datetime.utcnow()
        
        db.commit()
        db.refresh(chapter)
        
        logger.info(f"Saved chapter content: {chapter_id} for work: {work_id}, word_count: {chapter.word_count}")
        
        return {
            "success": True,
            "message": "章节内容保存成功",
            "data": ChapterResponse.from_orm(chapter)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to save chapter content: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存章节内容失败: {str(e)}"
        )

@router.delete("/works/{work_id}/chapters/{chapter_id}", response_model=ApiResponse)
def delete_chapter(
    work_id: str,
    chapter_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    删除章节
    
    - **work_id**: 作品ID
    - **chapter_id**: 章节ID
    """
    try:
        # 验证章节存在且属于当前用户
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == current_user.id
        ).first()
        
        if not chapter:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="章节不存在或无权访问"
            )
        
        db.delete(chapter)
        db.commit()
        
        logger.info(f"Deleted chapter: {chapter_id} for work: {work_id}")
        
        return {
            "success": True,
            "message": "章节删除成功"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to delete chapter: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除章节失败: {str(e)}"
        )

"""
章节和卷管理 API 端点
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks, Body
from sqlalchemy.orm import Session
from datetime import datetime

from app.core.logging_config import get_logger
from app.api.deps import get_db, get_current_user, TokenUser
from app.models import User, Work, Volume, Chapter
from app.schemas.work import (
    VolumeCreate, VolumeUpdate, VolumeResponse, VolumeDetailResponse,
    ChapterCreate, ChapterUpdate, ChapterResponse
)
from app.schemas.base import ApiResponse
from app.utils.paragraph_formatter import format_paragraphs

logger = get_logger(__name__)
router = APIRouter()


# ===================== 辅助函数 =====================

def reorder_volumes(db: Session, work_id: str, user_id: str):  # 6位UUID字符串
    """
    重新排序卷的 order 字段，确保连续性
    删除卷后调用此函数
    """
    volumes = db.query(Volume).filter(
        Volume.work_id == work_id,
        Volume.user_id == user_id
    ).order_by(Volume.order).all()
    
    for idx, volume in enumerate(volumes, 1):
        if volume.order != idx:
            volume.order = idx
    
    db.commit()
    logger.info(f"Reordered {len(volumes)} volumes for work {work_id}")


def reorder_chapters_in_volume(db: Session, volume_id: str, user_id: str):  # 6位UUID字符串
    """
    重新排序卷内章节的 order_in_volume 字段，确保连续性
    删除章节后调用此函数
    """
    chapters = db.query(Chapter).filter(
        Chapter.volume_id == volume_id,
        Chapter.user_id == user_id
    ).order_by(Chapter.order).all()
    
    for idx, chapter in enumerate(chapters, 1):
        if chapter.order_in_volume != idx:
            chapter.order_in_volume = idx
    
    db.commit()
    logger.info(f"Reordered {len(chapters)} chapters in volume {volume_id}")


def reorder_all_chapters(db: Session, work_id: str, user_id: str):  # 6位UUID字符串
    """
    重新排序整个作品的章节 order 字段，确保连续性
    删除章节后调用此函数
    """
    chapters = db.query(Chapter).filter(
        Chapter.work_id == work_id,
        Chapter.user_id == user_id
    ).order_by(Chapter.order).all()
    
    for idx, chapter in enumerate(chapters, 1):
        if chapter.order != idx:
            chapter.order = idx
    
    db.commit()
    logger.info(f"Reordered {len(chapters)} chapters for work {work_id}")


# ===================== 卷管理端点 =====================

@router.post("/works/{work_id}/volumes", response_model=ApiResponse, status_code=status.HTTP_201_CREATED)
def create_volume(
    work_id: str,
    volume_data: VolumeCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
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
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(10, ge=1, le=100, description="每页卷数，最大100"),
    include_chapters: bool = Query(True, description="是否包含章节"),
    chapters_per_volume: int = Query(50, ge=1, le=500, description="每卷返回的章节数，最大500"),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    分页获取作品的卷列表
    
    - **work_id**: 作品ID
    - **page**: 页码，从1开始
    - **page_size**: 每页卷数，默认10，最大100
    - **include_chapters**: 是否包含章节，默认true
    - **chapters_per_volume**: 每卷返回的章节数，默认50，最大500
    
    返回格式：
    {
        "volumes": [...],
        "pagination": {
            "page": 1,
            "page_size": 10,
            "total_volumes": 100,
            "total_pages": 10,
            "has_next": true,
            "has_prev": false
        }
    }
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
        
        # 获取总卷数
        total_volumes = db.query(Volume).filter(
            Volume.work_id == work_id,
            Volume.user_id == current_user.id
        ).count()
        
        # 计算分页
        total_pages = (total_volumes + page_size - 1) // page_size
        offset = (page - 1) * page_size
        
        # 分页获取卷
        volumes = db.query(Volume).filter(
            Volume.work_id == work_id,
            Volume.user_id == current_user.id
        ).order_by(Volume.order).offset(offset).limit(page_size).all()
        
        # 构建响应数据
        volume_responses = []
        for volume in volumes:
            volume_data = VolumeDetailResponse.from_orm(volume)
            
            if include_chapters:
                # 获取该卷的章节（支持限制数量）
                chapters_query = db.query(Chapter).filter(
                    Chapter.volume_id == volume.id,
                    Chapter.user_id == current_user.id
                ).order_by(Chapter.order)
                
                # 限制每卷返回的章节数
                chapters = chapters_query.limit(chapters_per_volume).all()
                total_chapters_in_volume = chapters_query.count()
                
                # 为每个章节添加 mentioned_characters
                chapter_responses = []
                for ch in chapters:
                    chapter_data = ChapterResponse.from_orm(ch).dict()
                    
                    # 获取章节中提及的角色
                    mentioned_characters = []
                    if ch.character_mentions:
                        from app.models import Character
                        character_ids = [mention.character_id for mention in ch.character_mentions]
                        characters = db.query(Character).filter(
                            Character.id.in_(character_ids)
                        ).all()
                        mentioned_characters = [
                            {"id": char.id, "name": char.name}
                            for char in characters
                        ]
                    
                    chapter_data["mentioned_characters"] = mentioned_characters
                    chapter_responses.append(chapter_data)
                
                volume_data.chapters = chapter_responses
                # 添加章节统计信息
                volume_data.total_chapters = total_chapters_in_volume
                volume_data.chapters_loaded = len(chapter_responses)
            else:
                # 不包含章节，只返回卷信息
                volume_data.chapters = []
                volume_data.total_chapters = db.query(Chapter).filter(
                    Chapter.volume_id == volume.id,
                    Chapter.user_id == current_user.id
                ).count()
                volume_data.chapters_loaded = 0
            
            volume_responses.append(volume_data)
        
        # 构建分页信息
        pagination = {
            "page": page,
            "page_size": page_size,
            "total_volumes": total_volumes,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1
        }
        
        # 成功：简洁日志
        total_chapters = sum(v.chapters_loaded for v in volume_responses)
        logger.info(f"✅ 获取卷列表成功 - 第{page}页, {len(volume_responses)} 卷, {total_chapters} 章节")
        
        return {
            "success": True,
            "data": {
                "volumes": volume_responses,
                "pagination": pagination
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        # 失败：详细日志
        logger.error(f"❌ 获取卷列表失败")
        logger.error(f"   work_id: {work_id}")
        logger.error(f"   错误: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取卷列表失败: {str(e)}"
        )

@router.get("/works/{work_id}/volumes/{volume_id}/chapters", response_model=ApiResponse)
def get_volume_chapters(
    work_id: str,
    volume_id: str,
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(50, ge=1, le=500, description="每页章节数，最大500"),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    分页获取指定卷的章节列表
    
    - **work_id**: 作品ID
    - **volume_id**: 卷ID
    - **page**: 页码，从1开始
    - **page_size**: 每页章节数，默认50，最大500
    
    返回格式：
    {
        "chapters": [...],
        "pagination": {
            "page": 1,
            "page_size": 50,
            "total_chapters": 1000,
            "total_pages": 20,
            "has_next": true,
            "has_prev": false
        },
        "volume_info": {
            "id": 1,
            "title": "第一卷",
            "order": 1
        }
    }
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
        
        # 获取总章节数
        total_chapters = db.query(Chapter).filter(
            Chapter.volume_id == volume_id,
            Chapter.user_id == current_user.id
        ).count()
        
        # 计算分页
        total_pages = (total_chapters + page_size - 1) // page_size
        offset = (page - 1) * page_size
        
        # 分页获取章节
        chapters = db.query(Chapter).filter(
            Chapter.volume_id == volume_id,
            Chapter.user_id == current_user.id
        ).order_by(Chapter.order).offset(offset).limit(page_size).all()
        
        # 构建章节响应
        chapter_responses = []
        for ch in chapters:
            chapter_data = ChapterResponse.from_orm(ch).dict()
            
            # 获取章节中提及的角色
            mentioned_characters = []
            if ch.character_mentions:
                from app.models import Character
                character_ids = [mention.character_id for mention in ch.character_mentions]
                characters = db.query(Character).filter(
                    Character.id.in_(character_ids)
                ).all()
                mentioned_characters = [
                    {"id": char.id, "name": char.name}
                    for char in characters
                ]
            
            chapter_data["mentioned_characters"] = mentioned_characters
            chapter_responses.append(chapter_data)
        
        # 构建分页信息
        pagination = {
            "page": page,
            "page_size": page_size,
            "total_chapters": total_chapters,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1
        }
        
        # 卷信息
        volume_info = {
            "id": volume.id,
            "title": volume.title,
            "order": volume.order
        }
        
        logger.info(f"✅ 获取卷章节成功 - 卷{volume_id}, 第{page}页, {len(chapter_responses)} 章节")
        
        return {
            "success": True,
            "data": {
                "chapters": chapter_responses,
                "pagination": pagination,
                "volume_info": volume_info
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 获取卷章节失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取卷章节失败: {str(e)}"
        )

@router.put("/works/{work_id}/volumes/{volume_id}", response_model=ApiResponse)
def update_volume(
    work_id: str,
    volume_id: int,
    volume_data: VolumeUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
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
    current_user: TokenUser = Depends(get_current_user)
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
        
        # 保存卷的 order，用于后续重排序
        deleted_order = volume.order
        
        db.delete(volume)
        db.commit()
        
        # 重新排序剩余的卷，确保 order 连续
        reorder_volumes(db, work_id, current_user.id)
        
        logger.info(f"Deleted volume: {volume_id} (order={deleted_order}) for work: {work_id}, reordered remaining volumes")
        
        return {
            "success": True,
            "message": "卷删除成功，已重新排序剩余卷"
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
    current_user: TokenUser = Depends(get_current_user)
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
        
        # 确定插入位置
        # 优先使用 insert_after_order_in_volume（卷内插入）
        if chapter_data.insert_after_order_in_volume is not None and chapter_data.volume_id:
            # 在卷内指定位置插入
            insert_position = chapter_data.insert_after_order_in_volume
            
            # 将该卷内后续章节的 order_in_volume 后移
            db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.volume_id == chapter_data.volume_id,
                Chapter.user_id == current_user.id,
                Chapter.order_in_volume > insert_position
            ).update(
                {Chapter.order_in_volume: Chapter.order_in_volume + 1},
                synchronize_session=False
            )
            
            next_order_in_volume = insert_position + 1
            
            # 获取全书顺序号（在该卷该位置对应的全书位置插入）
            ref_chapter = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.volume_id == chapter_data.volume_id,
                Chapter.user_id == current_user.id,
                Chapter.order_in_volume == insert_position
            ).first()
            
            if ref_chapter:
                # 将全书后续章节的 order 后移
                db.query(Chapter).filter(
                    Chapter.work_id == work_id,
                    Chapter.user_id == current_user.id,
                    Chapter.order > ref_chapter.order
                ).update(
                    {Chapter.order: Chapter.order + 1},
                    synchronize_session=False
                )
                next_order = ref_chapter.order + 1
            else:
                # 如果找不到参考章节，追加到末尾
                max_order = db.query(Chapter).filter(
                    Chapter.work_id == work_id,
                    Chapter.user_id == current_user.id
                ).with_entities(Chapter.order).order_by(Chapter.order.desc()).first()
                next_order = (max_order[0] + 1) if max_order else 1
        
        # 其次使用 insert_after_order（全书插入）
        elif chapter_data.insert_after_order is not None:
            insert_position = chapter_data.insert_after_order
            
            # 将全书后续章节的 order 后移
            db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == current_user.id,
                Chapter.order > insert_position
            ).update(
                {Chapter.order: Chapter.order + 1},
                synchronize_session=False
            )
            
            next_order = insert_position + 1
            
            # 如果指定了卷，计算卷内顺序号
            if chapter_data.volume_id:
                # 找到该卷在该全书位置对应的卷内位置
                ref_chapter = db.query(Chapter).filter(
                    Chapter.work_id == work_id,
                    Chapter.user_id == current_user.id,
                    Chapter.order == insert_position
                ).first()
                
                if ref_chapter and ref_chapter.volume_id == chapter_data.volume_id:
                    # 在同一卷内插入，将后续章节的 order_in_volume 后移
                    db.query(Chapter).filter(
                        Chapter.work_id == work_id,
                        Chapter.volume_id == chapter_data.volume_id,
                        Chapter.user_id == current_user.id,
                        Chapter.order_in_volume > ref_chapter.order_in_volume
                    ).update(
                        {Chapter.order_in_volume: Chapter.order_in_volume + 1},
                        synchronize_session=False
                    )
                    next_order_in_volume = ref_chapter.order_in_volume + 1
                else:
                    # 不在同一卷，追加到该卷末尾
                    max_order_in_volume = db.query(Chapter).filter(
                        Chapter.work_id == work_id,
                        Chapter.volume_id == chapter_data.volume_id,
                        Chapter.user_id == current_user.id
                    ).with_entities(Chapter.order_in_volume).order_by(Chapter.order_in_volume.desc()).first()
                    next_order_in_volume = (max_order_in_volume[0] + 1) if max_order_in_volume else 1
            else:
                next_order_in_volume = 1
        
        # 默认：追加到末尾
        else:
            # 获取下一个全书顺序号
            max_order = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == current_user.id
            ).with_entities(Chapter.order).order_by(Chapter.order.desc()).first()
            next_order = (max_order[0] + 1) if max_order else 1
            
            # 获取卷内顺序号
            if chapter_data.volume_id:
                max_order_in_volume = db.query(Chapter).filter(
                    Chapter.work_id == work_id,
                    Chapter.volume_id == chapter_data.volume_id,
                    Chapter.user_id == current_user.id
                ).with_entities(Chapter.order_in_volume).order_by(Chapter.order_in_volume.desc()).first()
                next_order_in_volume = (max_order_in_volume[0] + 1) if max_order_in_volume else 1
            else:
                next_order_in_volume = 1
        
        # 创建章节（字数默认为0，由前端更新）
        chapter = Chapter(
            work_id=work_id,
            volume_id=chapter_data.volume_id,
            user_id=current_user.id,
            title=chapter_data.title,
            content=chapter_data.content or "",
            order=next_order,
            order_in_volume=next_order_in_volume,
            word_count=0
        )
        
        db.add(chapter)
        db.commit()
        db.refresh(chapter)
        
        # 记录创建信息
        insert_info = ""
        if chapter_data.insert_after_order_in_volume is not None:
            insert_info = f", inserted after order_in_volume={chapter_data.insert_after_order_in_volume}"
        elif chapter_data.insert_after_order is not None:
            insert_info = f", inserted after order={chapter_data.insert_after_order}"
        else:
            insert_info = ", appended to end"
        
        logger.info(f"Created chapter: {chapter.id} (order={chapter.order}, order_in_volume={chapter.order_in_volume}) for work: {work_id}{insert_info}")
        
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
    current_user: TokenUser = Depends(get_current_user)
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
        
        # 获取所有章节（直接返回 Markdown 格式）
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

@router.get("/works/{work_id}/chapters/{chapter_id}", response_model=ApiResponse)
def get_chapter(
    work_id: str,
    chapter_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取单个章节的详细信息
    返回纯文本内容和角色列表，由前端动态添加高亮
    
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
        
        # 获取章节中提及的角色
        mentioned_characters = []
        if chapter.character_mentions:
            from app.models import Character
            character_ids = [mention.character_id for mention in chapter.character_mentions]
            characters = db.query(Character).filter(
                Character.id.in_(character_ids),
                Character.user_id == current_user.id
            ).all()
            mentioned_characters = [
                {"id": char.id, "name": char.name}
                for char in characters
            ]
        
        chapter_data = ChapterResponse.from_orm(chapter).dict()
        chapter_data["mentioned_characters"] = mentioned_characters
        
        return {
            "success": True,
            "message": "获取章节成功",
            "data": chapter_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get chapter: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取章节失败: {str(e)}"
        )

@router.put("/works/{work_id}/chapters/{chapter_id}", response_model=ApiResponse)
def update_chapter(
    work_id: str,
    chapter_id: str,
    chapter_data: ChapterUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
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
        
        # 更新字段（字数由前端通过 save_chapter_content 接口更新）
        if chapter_data.title is not None:
            chapter.title = chapter_data.title
        if chapter_data.content:
            # 轻量级分段优化（Markdown 格式）
            formatted_content = format_paragraphs(chapter_data.content)
            
            # 计算字数（与前端统一：中文字符 + 英文单词）
            from app.utils.word_counter import count_words
            calculated_word_count = count_words(formatted_content)
            
            chapter.content = formatted_content
            chapter.word_count = calculated_word_count
            logger.info(f"Markdown 分段优化完成: 章节 {chapter_id}, 字数: {calculated_word_count}")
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
async def save_chapter_content(
    work_id: str,
    chapter_id: str,
    content: str = Body(..., embed=True),
    nst_data: Optional[Dict[str, Any]] = Body(None, embed=True),
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    保存章节内容（异步索引）
    
    - **work_id**: 作品ID
    - **chapter_id**: 章节ID
    - **content**: 章节内容
    - **nst_data**: 可选的预生成 NST 数据（Agent 生成章节时提供）
    
    注意：
    - 字数由后端自动计算，前端无需传递
    - 如果提供了 nst_data，将直接使用，不会再次调用 LLM 抽象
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
        
        # 轻量级分段优化（Markdown 格式）
        formatted_content = format_paragraphs(content)
        logger.info(f"Markdown 分段优化完成: 章节 {chapter_id}, 段落数: {formatted_content.count(chr(10)) // 2 + 1}")
        
        # 计算字数（与前端统一：中文字符 + 英文单词）
        from app.utils.word_counter import count_words
        calculated_word_count = count_words(formatted_content)
        
        # 更新章节内容和字数（存储 Markdown）
        chapter.content = formatted_content
        chapter.word_count = calculated_word_count
        chapter.updated_at = datetime.utcnow()
        
        db.commit()
        db.refresh(chapter)
        
        logger.info(f"Saved chapter content: {chapter_id} for work: {work_id}, word_count: {chapter.word_count}")
        
        # 使用 NST 统一索引服务（新版，基于叙事结构树）
        try:
            from app.services.core.nst_unified_index import get_nst_unified_index
            from app.nst import NSTStructure
            
            # 如果提供了预生成的 NST 数据，直接使用
            if nst_data:
                logger.info(f"📦 使用预生成的 NST 数据（跳过 LLM 抽象）")
                try:
                    # 解析 NST 数据
                    nst = NSTStructure(**nst_data)
                    nst.source = "pregenerated"
                    nst.confidence = 0.95  # 预生成的置信度高
                    
                    # 直接索引
                    nst_index = await get_nst_unified_index()
                    index_result = await nst_index.index_chapter_with_nst(
                        chapter_id=chapter.id,
                        work_id=chapter.work_id,
                        user_id=current_user.id,
                        title=chapter.title,
                        content=formatted_content,
                        word_count=calculated_word_count,
                        nst=nst
                    )
                    
                    logger.info(f"✅ [NST 索引] 章节 {chapter.id} 使用预生成 NST 索引完成")
                    
                except Exception as e:
                    logger.error(f"❌ 预生成 NST 数据格式错误: {e}")
                    # 降级到 LLM 抽象
                    nst_data = None
            
            # 如果没有预生成的 NST，使用 LLM 抽象
            if not nst_data:
                logger.info(f"🤖 使用 LLM 进行 NST 抽象")
                
                # 获取 LLM 提供者（用于高质量 NST 编译）
                async def llm_provider(prompt: str, system_prompt: str) -> str:
                    from app.services.deepseek_service import DeepSeekService
                    deepseek = DeepSeekService(db)
                    response, _, _ = await deepseek.call_deepseek_api(
                        user_input=prompt,
                        system_prompt=system_prompt,
                        max_tokens=4000,  # NST JSON 结构较大，需要更多 tokens
                        temperature=0.7
                    )
                    return response
                
                # 获取 NST 索引服务
                nst_index = await get_nst_unified_index(llm_provider)
                
                # 索引章节（使用 LLM 按照 NST Schema 分析）
                index_result = await nst_index.index_chapter(
                    chapter_id=chapter.id,
                    work_id=chapter.work_id,
                    user_id=current_user.id,
                    title=chapter.title,
                    content=formatted_content,
                    word_count=calculated_word_count
                )
                
                if index_result.get('success'):
                    nst = index_result.get('nst')
                    logger.info(
                        f"✅ [NST 索引] 章节 {chapter.id} 索引完成 "
                        f"(方法: {nst.source}, 置信度: {nst.confidence:.2f})"
                    )
                else:
                    logger.warning(f"⚠️ [NST 索引] 章节 {chapter.id} 索引失败: {index_result.get('error')}")
            
        except Exception as e:
            logger.error(f"❌ NST 索引失败: {e}")
            # 索引失败不影响保存操作
            # 注意：不使用规则编译降级，因为规则无法处理不规则的小说文本
        
        # 角色提及检测（保存时同步检测）
        mentioned_character_ids = []
        try:
            from app.services.character_mention_detector import CharacterMentionDetector
            detector = CharacterMentionDetector(db)
            mentioned_character_ids = detector.detect_and_update(
                chapter_id=chapter.id,
                content=chapter.content,
                work_id=work_id,
                user_id=current_user.id
            )
            if mentioned_character_ids:
                logger.info(f"✅ 角色提及检测完成: 章节 {chapter.id}, 提及 {len(mentioned_character_ids)} 个角色")
        except Exception as e:
            logger.warning(f"⚠️ 角色提及检测失败: {e}")
        
        # 自动识别角色和关系（基于索引数据，异步后台任务）
        auto_detection_result = {}
        if background_tasks:
            try:
                from app.services.character.auto_relationship_detector_v2 import get_auto_relationship_detector_v2
                
                detector = get_auto_relationship_detector_v2()
                
                # 添加后台任务（分析整个作品）
                background_tasks.add_task(
                    detector.analyze_work_relationships,
                    work_id,
                    current_user.id,
                    db,
                    3,  # 最小共现次数
                    0.6  # 置信度阈值
                )
                
                logger.info(f"🤖 自动角色关系识别任务已添加（基于索引数据）: 作品 {work_id}")
                auto_detection_result = {"status": "pending", "message": "正在后台分析角色和关系（基于索引数据）"}
                
            except Exception as e:
                logger.warning(f"⚠️ 自动识别任务添加失败: {e}")
                auto_detection_result = {"status": "failed", "message": str(e)}
        
        return {
            "success": True,
            "message": "章节内容保存成功",
            "data": ChapterResponse.from_orm(chapter),
            "indexing": True,  # 告诉前端正在索引
            "mentioned_characters": mentioned_character_ids,  # 返回提及的角色ID列表
            "auto_detection": auto_detection_result  # 自动识别状态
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


async def index_chapter_background(
    chapter_id: str,
    work_id: str,
    user_id: int,
    title: str,
    content: str,
    word_count: int
):
    """后台索引任务（带错误处理，使用 NST）"""
    try:
        from app.services.core.unified_abstract_index import get_unified_abstract_index
        from app.db.session import SessionLocal
        
        # 创建数据库会话用于 LLM provider
        db = SessionLocal()
        try:
            unified_index = await get_unified_abstract_index(db=db)
            result = await unified_index.index_chapter(
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                title=title,
                content=content,
                word_count=word_count
            )
            logger.info(f"✅ 章节索引完成: {chapter_id}, 结果: {result.get('success')}")
        finally:
            db.close()
    except Exception as e:
        # 索引失败不影响章节保存，只记录错误
        logger.error(f"❌ 索引章节失败 {chapter_id}: {e}")
        # 不抛出异常，避免影响后续任务

@router.delete("/works/{work_id}/chapters/{chapter_id}", response_model=ApiResponse)
def delete_chapter(
    work_id: str,
    chapter_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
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
        
        # 保存章节信息，用于后续重排序
        deleted_volume_id = chapter.volume_id
        deleted_order = chapter.order
        deleted_order_in_volume = chapter.order_in_volume
        
        db.delete(chapter)
        db.commit()
        
        # 重新排序：
        # 1. 重排序全书的章节 order
        reorder_all_chapters(db, work_id, current_user.id)
        
        # 2. 如果章节属于某个卷，重排序该卷内的 order_in_volume
        if deleted_volume_id:
            reorder_chapters_in_volume(db, deleted_volume_id, current_user.id)
        
        logger.info(f"Deleted chapter: {chapter_id} (order={deleted_order}, order_in_volume={deleted_order_in_volume}) for work: {work_id}, reordered remaining chapters")
        
        return {
            "success": True,
            "message": "章节删除成功，已重新排序剩余章节"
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

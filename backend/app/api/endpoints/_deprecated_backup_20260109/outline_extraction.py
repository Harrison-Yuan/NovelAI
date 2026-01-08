"""
大纲提取API

从已有章节内容中逆向提取大纲
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional, List

from app.db.session import get_db
from app.models import User
from app.api.deps import get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.schemas.outline import OutlineStructure, OutlineCreate, OutlineResponse
from app.services.analysis.outline_extractor import get_outline_extractor
from app.models import Outline
from app.utils.id_generator import generate_unique_hash_id

import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/works/{work_id}/extract-outline", response_model=ApiResponse)
async def extract_outline_from_chapters(
    work_id: str,
    save_as_template: bool = False,
    template_title: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    从作品的章节内容中提取大纲
    
    Args:
        work_id: 作品ID
        save_as_template: 是否保存为大纲模板
        template_title: 模板标题（如果保存为模板）
        
    Returns:
        提取的大纲结构
    """
    try:
        logger.info(f"📖 用户 {current_user.id} 请求提取作品 {work_id} 的大纲")
        
        # 1. 获取大纲提取器
        extractor = get_outline_extractor()
        
        # 2. 提取大纲
        outline_structure = await extractor.extract_work_outline(
            db, work_id, current_user.id
        )
        
        # 3. 如果需要保存为模板
        outline_id = None
        if save_as_template:
            title = template_title or f"从《{work_id}》提取的大纲"
            
            # 创建大纲模板
            outline = Outline(
                id=generate_unique_hash_id(),
                title=title,
                structure=outline_structure.dict(),
                generation_prompt=f"从作品 {work_id} 的章节内容中提取",
                generation_context={
                    "source": "extracted",
                    "work_id": work_id,
                    "extracted_at": "now"  # TODO: 使用实际时间
                },
                user_id=current_user.id
            )
            
            db.add(outline)
            db.commit()
            db.refresh(outline)
            
            outline_id = outline.id
            logger.info(f"✅ 大纲已保存为模板: {outline_id}")
        
        return ApiResponse(
            success=True,
            message="大纲提取成功",
            data={
                "outline_structure": outline_structure.dict(),
                "outline_id": outline_id,
                "saved_as_template": save_as_template
            }
        )
        
    except ValueError as e:
        logger.error(f"提取大纲失败: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"提取大纲失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"提取大纲失败: {str(e)}")


@router.post("/works/{work_id}/extract-outline-batch", response_model=ApiResponse)
async def extract_outline_batch(
    work_id: str,
    chapter_ids: Optional[List[str]] = None,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    批量提取章节大纲（支持部分章节）
    
    Args:
        work_id: 作品ID
        chapter_ids: 指定章节ID列表（None表示全部）
        
    Returns:
        提取的章节大纲列表
    """
    try:
        logger.info(
            f"📦 用户 {current_user.id} 请求批量提取大纲: "
            f"work={work_id}, chapters={chapter_ids}"
        )
        
        # 获取大纲提取器
        extractor = get_outline_extractor()
        
        # 批量提取
        result = await extractor.extract_outline_batch(
            db, work_id, current_user.id, chapter_ids
        )
        
        return ApiResponse(
            success=True,
            message=f"成功提取 {result['total_chapters']} 个章节的大纲",
            data=result
        )
        
    except Exception as e:
        logger.error(f"批量提取大纲失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"批量提取大纲失败: {str(e)}")


@router.post("/works/{work_id}/update-outline-incremental", response_model=ApiResponse)
async def update_outline_incremental(
    work_id: str,
    changed_chapter_ids: List[str],
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    增量更新大纲（只更新变更的章节）
    
    Args:
        work_id: 作品ID
        changed_chapter_ids: 变更的章节ID列表
        
    Returns:
        更新结果
    """
    try:
        logger.info(
            f"🔄 用户 {current_user.id} 请求增量更新大纲: "
            f"{len(changed_chapter_ids)} 个章节"
        )
        
        # 获取大纲提取器
        extractor = get_outline_extractor()
        
        # 增量更新
        result = await extractor.update_outline_incremental(
            db, work_id, current_user.id, changed_chapter_ids
        )
        
        return ApiResponse(
            success=True,
            message=f"成功更新 {result['updated_chapters']} 个章节的大纲",
            data=result
        )
        
    except Exception as e:
        logger.error(f"增量更新大纲失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"增量更新大纲失败: {str(e)}")


@router.get("/works/{work_id}/chapters/{chapter_id}/extract-outline", response_model=ApiResponse)
async def extract_single_chapter_outline(
    work_id: str,
    chapter_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    提取单个章节的大纲
    
    Args:
        work_id: 作品ID
        chapter_id: 章节ID
        
    Returns:
        章节大纲
    """
    try:
        from app.models import Chapter
        
        # 获取章节
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == current_user.id
        ).first()
        
        if not chapter:
            raise HTTPException(status_code=404, detail="章节不存在")
        
        # 提取大纲
        extractor = get_outline_extractor()
        analysis = await extractor.extract_chapter_outline(chapter)
        
        return ApiResponse(
            success=True,
            message="章节大纲提取成功",
            data={
                "chapter_number": analysis.chapter_number,
                "title": analysis.title,
                "summary": analysis.summary,
                "word_count": analysis.word_count,
                "key_events": analysis.key_events,
                "characters_involved": analysis.characters_involved,
                "plot_progress": analysis.plot_progress,
                "conflicts": analysis.conflicts,
                "foreshadowing": analysis.foreshadowing
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"提取章节大纲失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"提取章节大纲失败: {str(e)}")

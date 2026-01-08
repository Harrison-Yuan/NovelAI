"""
知识图谱 API 端点
"""

from fastapi import APIRouter, Depends, HTTPException, status, Body
from sqlalchemy.orm import Session
from typing import List, Optional
from app.api.deps import get_db, get_current_user, TokenUser
from app.models import Work, Chapter
from app.schemas.base import ApiResponse
from app.services.knowledge_graph import get_kg_manager
from app.services.knowledge_graph.extraction_trigger import (
    trigger_single_extraction,
    trigger_batch_extraction
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.post("/works/{work_id}/chapters/{chapter_id}/extract", response_model=ApiResponse)
async def trigger_chapter_extraction_endpoint(
    work_id: str,
    chapter_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    手动触发单个章节的知识图谱提取
    
    - **work_id**: 作品ID
    - **chapter_id**: 章节ID
    """
    try:
        import asyncio
        loop = asyncio.get_running_loop()
        
        # ✅ 在线程池中执行同步数据库查询
        def _query_chapter():
            return db.query(Chapter).filter(
                Chapter.id == chapter_id,
                Chapter.work_id == work_id,
                Chapter.user_id == current_user.id
            ).first()
        
        chapter = await loop.run_in_executor(None, _query_chapter)
        
        if not chapter:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="章节不存在或无权访问"
            )
        
        # 触发提取
        task_id = await trigger_single_extraction(
            chapter_id=chapter_id,
            work_id=work_id,
            user_id=current_user.id,
            priority="high",
            trigger_source="manual"
        )
        
        logger.info(f"✅ 手动触发章节提取: chapter_id={chapter_id}, task_id={task_id}")
        
        return ApiResponse(
            success=True,
            message=f"已触发章节《{chapter.title}》的提取任务",
            data={"task_id": task_id}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 触发章节提取失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"触发提取失败: {str(e)}"
        )


@router.post("/works/{work_id}/extract-batch", response_model=ApiResponse)
async def trigger_batch_extraction_endpoint(
    work_id: str,
    chapter_ids: List[str] = Body(..., embed=True),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    批量触发章节提取
    
    - **work_id**: 作品ID
    - **chapter_ids**: 章节ID列表
    """
    try:
        import asyncio
        loop = asyncio.get_running_loop()
        
        # ✅ 在线程池中执行同步数据库查询
        def _query_work():
            return db.query(Work).filter(
                Work.id == work_id,
                Work.user_id == current_user.id
            ).first()
        
        work = await loop.run_in_executor(None, _query_work)
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权访问"
            )
        
        # 触发批量提取
        task_id = await trigger_batch_extraction(
            work_id=work_id,
            chapter_ids=chapter_ids,
            user_id=current_user.id,
            priority="high"
        )
        
        logger.info(f"✅ 批量触发提取: work_id={work_id}, chapters={len(chapter_ids)}, task_id={task_id}")
        
        return ApiResponse(
            success=True,
            message=f"已触发 {len(chapter_ids)} 个章节的批量提取任务",
            data={"task_id": task_id}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 批量触发提取失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"批量触发提取失败: {str(e)}"
        )


# 以下是原有的伏笔相关端点...
@router.get("/works/{work_id}/foreshadowing", response_model=ApiResponse)
async def get_foreshadowing_list(
    work_id: str,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取作品的伏笔列表"""
    try:
        kg_manager = get_kg_manager()
        
        if status:
            events = kg_manager.get_events(
                work_id=work_id,
                user_id=current_user.id,
                is_foreshadowing=True,
                status=status
            )
        else:
            events = kg_manager.get_events(
                work_id=work_id,
                user_id=current_user.id,
                is_foreshadowing=True
            )
        
        return ApiResponse(
            success=True,
            message=f"获取伏笔列表成功",
            data={
                "items": events,
                "total": len(events)
            }
        )
    except Exception as e:
        logger.error(f"获取伏笔列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取伏笔列表失败: {str(e)}"
        )

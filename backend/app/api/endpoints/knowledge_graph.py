"""
知识图谱 API 端点
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from app.api.deps import get_db, get_current_user, TokenUser
from app.models import User
from app.schemas.base import ApiResponse
from app.services.knowledge_graph import get_kg_manager
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.get("/works/{work_id}/foreshadowing", response_model=ApiResponse)
async def get_foreshadowing_list(
    work_id: str,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品的伏笔列表
    
    - **work_id**: 作品ID
    - **status**: 状态过滤 (unresolved/mentioned/resolved)
    """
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
            # 获取所有伏笔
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


@router.get("/works/{work_id}/foreshadowing/unresolved", response_model=ApiResponse)
async def get_unresolved_foreshadowing(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取未解决的伏笔
    
    - **work_id**: 作品ID
    """
    try:
        kg_manager = get_kg_manager()
        
        unresolved = kg_manager.get_unresolved_foreshadowing(
            work_id=work_id,
            user_id=current_user.id
        )
        
        return ApiResponse(
            success=True,
            message=f"获取未解决伏笔成功",
            data={
                "items": unresolved,
                "total": len(unresolved)
            }
        )
    except Exception as e:
        logger.error(f"获取未解决伏笔失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取未解决伏笔失败: {str(e)}"
        )


@router.get("/works/{work_id}/events/{event_id}/timeline", response_model=ApiResponse)
async def get_event_timeline(
    work_id: str,
    event_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取事件的完整时间线
    
    - **work_id**: 作品ID
    - **event_id**: 事件ID
    """
    try:
        kg_manager = get_kg_manager()
        
        timeline = kg_manager.get_event_timeline(
            work_id=work_id,
            user_id=current_user.id,
            event_id=event_id
        )
        
        if not timeline:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="事件不存在"
            )
        
        return ApiResponse(
            success=True,
            message="获取事件时间线成功",
            data=timeline
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取事件时间线失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取事件时间线失败: {str(e)}"
        )


@router.put("/works/{work_id}/events/{event_id}/resolve", response_model=ApiResponse)
async def mark_event_resolved(
    work_id: str,
    event_id: str,
    chapter_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    手动标记伏笔为已解决
    
    - **work_id**: 作品ID
    - **event_id**: 事件ID
    - **chapter_id**: 解决章节ID
    """
    try:
        kg_manager = get_kg_manager()
        
        # 手动更新事件状态
        import sqlite3
        from datetime import datetime
        
        conn = sqlite3.connect(str(kg_manager.db_path))
        cursor = conn.cursor()
        
        # 检查事件是否存在
        cursor.execute("""
            SELECT id FROM events 
            WHERE id = ? AND work_id = ? AND user_id = ?
        """, (event_id, work_id, current_user.id))
        
        if not cursor.fetchone():
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="事件不存在"
            )
        
        now = datetime.now().isoformat()
        
        # 更新事件状态
        cursor.execute("""
            UPDATE events 
            SET status = 'resolved',
                resolved_chapter_id = ?,
                updated_at = ?
            WHERE id = ?
        """, (chapter_id, now, event_id))
        
        # 添加章节关联
        cursor.execute("""
            INSERT OR IGNORE INTO event_chapter_mentions 
            (event_id, chapter_id, mention_type, created_at)
            VALUES (?, ?, 'resolved', ?)
        """, (event_id, chapter_id, now))
        
        conn.commit()
        conn.close()
        
        logger.info(f"✅ 手动标记伏笔已解决: {event_id} 在章节 {chapter_id}")
        
        return ApiResponse(
            success=True,
            message="伏笔已标记为已解决",
            data={"event_id": event_id, "chapter_id": chapter_id}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"标记伏笔失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"标记伏笔失败: {str(e)}"
        )


@router.get("/works/{work_id}/knowledge-graph/stats", response_model=ApiResponse)
async def get_knowledge_graph_stats(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取知识图谱统计信息
    
    - **work_id**: 作品ID
    """
    try:
        kg_manager = get_kg_manager()
        
        # 获取统计信息
        import sqlite3
        
        conn = sqlite3.connect(str(kg_manager.db_path))
        cursor = conn.cursor()
        
        # 实体数量
        cursor.execute("""
            SELECT COUNT(*) FROM nodes 
            WHERE work_id = ? AND user_id = ?
        """, (work_id, current_user.id))
        entity_count = cursor.fetchone()[0]
        
        # 关系数量
        cursor.execute("""
            SELECT COUNT(*) FROM edges 
            WHERE work_id = ? AND user_id = ?
        """, (work_id, current_user.id))
        relation_count = cursor.fetchone()[0]
        
        # 事件数量
        cursor.execute("""
            SELECT COUNT(*) FROM events 
            WHERE work_id = ? AND user_id = ?
        """, (work_id, current_user.id))
        event_count = cursor.fetchone()[0]
        
        # 未解决伏笔数量
        cursor.execute("""
            SELECT COUNT(*) FROM events 
            WHERE work_id = ? AND user_id = ? 
            AND is_foreshadowing = 1 
            AND status IN ('unresolved', 'mentioned')
        """, (work_id, current_user.id))
        unresolved_count = cursor.fetchone()[0]
        
        conn.close()
        
        return ApiResponse(
            success=True,
            message="获取统计信息成功",
            data={
                "entity_count": entity_count,
                "relation_count": relation_count,
                "event_count": event_count,
                "unresolved_foreshadowing_count": unresolved_count
            }
        )
    except Exception as e:
        logger.error(f"获取统计信息失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取统计信息失败: {str(e)}"
        )

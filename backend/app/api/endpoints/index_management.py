"""
索引管理 API 端点

提供索引清理和一致性检查的管理接口
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, TokenUser
from app.models import User
from app.schemas.base import ApiResponse
from app.services.search.faiss_local_search import get_faiss_search
from app.services.search.index_cleanup_service import get_cleanup_service
from app.core.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post("/cleanup/all", response_model=ApiResponse)
async def cleanup_all_indexes(
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    faiss_search = Depends(get_faiss_search)
):
    """
    完整的索引清理（管理员功能）
    
    清理所有孤立的索引数据：
    - 孤立的章节索引（章节已删除）
    - 孤立的作品索引（作品已删除）
    
    注意：这是一个耗时操作，建议在低峰期执行
    """
    try:
        # TODO: 添加管理员权限检查
        # if not current_user.is_admin:
        #     raise HTTPException(status_code=403, detail="需要管理员权限")
        
        logger.info(f"用户 {current_user.id} 触发完整索引清理")
        
        cleanup_service = await get_cleanup_service(db, faiss_search)
        stats = await cleanup_service.cleanup_all()
        
        return ApiResponse(
            success=True,
            message="索引清理完成",
            data=stats
        )
        
    except Exception as e:
        logger.error(f"索引清理失败: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"索引清理失败: {str(e)}"
        )


@router.post("/cleanup/orphan-chapters", response_model=ApiResponse)
async def cleanup_orphan_chapter_indexes(
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    faiss_search = Depends(get_faiss_search)
):
    """
    清理孤立的章节索引
    
    检查并删除数据库中不存在的章节索引
    """
    try:
        logger.info(f"用户 {current_user.id} 触发孤立章节索引清理")
        
        cleanup_service = await get_cleanup_service(db, faiss_search)
        cleaned_count = await cleanup_service.cleanup_orphan_chapter_indexes()
        
        return ApiResponse(
            success=True,
            message=f"清理完成，删除 {cleaned_count} 个孤立章节索引",
            data={"cleaned_count": cleaned_count}
        )
        
    except Exception as e:
        logger.error(f"清理孤立章节索引失败: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"清理失败: {str(e)}"
        )


@router.post("/cleanup/work/{work_id}", response_model=ApiResponse)
async def cleanup_work_indexes(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    faiss_search = Depends(get_faiss_search)
):
    """
    清理指定作品的所有索引
    
    用于作品删除后手动清理索引
    """
    try:
        # 验证作品所有权
        from app.models import Work
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权访问"
            )
        
        logger.info(f"用户 {current_user.id} 清理作品 {work_id} 的索引")
        
        cleanup_service = await get_cleanup_service(db, faiss_search)
        cleaned_count = await cleanup_service.cleanup_work_indexes(work_id)
        
        return ApiResponse(
            success=True,
            message=f"清理完成，删除 {cleaned_count} 个章节索引",
            data={"cleaned_count": cleaned_count}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"清理作品索引失败: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"清理失败: {str(e)}"
        )


@router.get("/verify-consistency", response_model=ApiResponse)
async def verify_index_consistency(
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    faiss_search = Depends(get_faiss_search)
):
    """
    验证索引一致性
    
    检查索引数据与数据库的一致性，但不执行清理
    
    返回：
    - total_indexed_chapters: 索引中的章节数
    - total_db_chapters: 数据库中的章节数
    - orphan_indexes: 孤立的索引ID列表
    - missing_indexes: 缺失的索引ID列表
    - consistent: 是否一致
    """
    try:
        logger.info(f"用户 {current_user.id} 触发索引一致性检查")
        
        cleanup_service = await get_cleanup_service(db, faiss_search)
        report = await cleanup_service.verify_index_consistency()
        
        return ApiResponse(
            success=True,
            message="一致性检查完成",
            data=report
        )
        
    except Exception as e:
        logger.error(f"一致性检查失败: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"检查失败: {str(e)}"
        )


@router.get("/stats", response_model=ApiResponse)
async def get_index_stats(
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    faiss_search = Depends(get_faiss_search)
):
    """
    获取索引统计信息
    
    返回：
    - total_indexed_chapters: 索引中的章节总数
    - total_db_chapters: 数据库中的章节总数
    - user_chapters: 当前用户的章节数
    - index_size: 索引大小（估算）
    """
    try:
        from app.models import Chapter
        
        # 获取索引统计
        indexed_ids = await faiss_search.get_all_content_ids()
        
        # 获取数据库统计
        total_db_chapters = db.query(Chapter).count()
        user_chapters = db.query(Chapter).filter(
            Chapter.user_id == current_user.id
        ).count()
        
        stats = {
            "total_indexed_chapters": len(indexed_ids),
            "total_db_chapters": total_db_chapters,
            "user_chapters": user_chapters,
            "index_size_mb": len(indexed_ids) * 0.1,  # 估算：每个章节约100KB
            "consistency": len(indexed_ids) == total_db_chapters
        }
        
        return ApiResponse(
            success=True,
            message="获取统计信息成功",
            data=stats
        )
        
    except Exception as e:
        logger.error(f"获取统计信息失败: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取失败: {str(e)}"
        )

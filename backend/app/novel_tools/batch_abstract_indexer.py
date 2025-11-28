"""
批量抽象索引工具

用于对现有章节进行批量抽象索引
"""

import logging
from typing import List, Dict, Any
from sqlalchemy.orm import Session

from app.models import Chapter
from app.services.abstraction.abstract_indexer import get_abstract_indexer

logger = logging.getLogger(__name__)


async def batch_index_chapters(
    work_id: str,
    user_id: int,
    db: Session,
    llm_service=None,
    faiss_service=None
) -> Dict[str, Any]:
    """
    批量索引作品的所有章节
    
    Args:
        work_id: 作品ID
        user_id: 用户ID
        db: 数据库会话
        llm_service: LLM服务
        faiss_service: Faiss服务
        
    Returns:
        索引结果统计
    """
    logger.info(f"🚀 开始批量索引作品 {work_id} 的章节")
    
    # 获取所有章节
    chapters = db.query(Chapter).filter(
        Chapter.work_id == work_id,
        Chapter.user_id == user_id
    ).order_by(Chapter.order).all()
    
    if not chapters:
        logger.warning(f"作品 {work_id} 没有章节")
        return {
            "success": False,
            "message": "没有章节需要索引",
            "total": 0,
            "success_count": 0,
            "failed_count": 0
        }
    
    logger.info(f"📊 共有 {len(chapters)} 章需要索引")
    
    # 获取索引器
    indexer = get_abstract_indexer(llm_service, faiss_service)
    
    # 批量索引
    success_count = 0
    failed_count = 0
    failed_chapters = []
    
    for i, chapter in enumerate(chapters, 1):
        try:
            logger.info(f"📝 索引第 {i}/{len(chapters)} 章：第{chapter.order}章 {chapter.title}")
            
            await indexer.index_chapter_on_save(chapter, db)
            
            success_count += 1
            
            # 每10章输出一次进度
            if i % 10 == 0:
                logger.info(f"📊 进度：{i}/{len(chapters)} ({i/len(chapters)*100:.1f}%)")
            
        except Exception as e:
            logger.error(f"❌ 索引章节 {chapter.id} 失败: {str(e)}")
            failed_count += 1
            failed_chapters.append({
                "chapter_id": chapter.id,
                "chapter_number": chapter.order,
                "error": str(e)
            })
    
    logger.info(f"✅ 批量索引完成：成功 {success_count} 章，失败 {failed_count} 章")
    
    return {
        "success": True,
        "message": f"批量索引完成：成功 {success_count} 章，失败 {failed_count} 章",
        "total": len(chapters),
        "success_count": success_count,
        "failed_count": failed_count,
        "failed_chapters": failed_chapters
    }


async def force_rebuild_abstracts(
    work_id: str,
    user_id: int,
    db: Session,
    llm_service=None,
    faiss_service=None
) -> Dict[str, Any]:
    """
    强制重建作品的所有抽象索引
    
    删除现有抽象，重新提取和索引
    
    Args:
        work_id: 作品ID
        user_id: 用户ID
        db: 数据库会话
        llm_service: LLM服务
        faiss_service: Faiss服务
        
    Returns:
        重建结果统计
    """
    logger.info(f"🔄 强制重建作品 {work_id} 的抽象索引")
    
    # 删除现有抽象
    from app.models.abstracts import ChapterAbstract, VolumeAbstract, WorkAbstract, PlotStructureIndex
    
    # 删除章节抽象
    deleted_chapters = db.query(ChapterAbstract).filter(
        ChapterAbstract.work_id == work_id,
        ChapterAbstract.user_id == user_id
    ).delete()
    
    # 删除卷级抽象
    deleted_volumes = db.query(VolumeAbstract).filter(
        VolumeAbstract.work_id == work_id,
        VolumeAbstract.user_id == user_id
    ).delete()
    
    # 删除作品级抽象
    deleted_work = db.query(WorkAbstract).filter(
        WorkAbstract.work_id == work_id,
        WorkAbstract.user_id == user_id
    ).delete()
    
    # 删除情节进展索引
    deleted_plot = db.query(PlotStructureIndex).filter(
        PlotStructureIndex.work_id == work_id,
        PlotStructureIndex.user_id == user_id
    ).delete()
    
    db.commit()
    
    logger.info(f"🗑️ 已删除：章节抽象 {deleted_chapters} 个，卷级抽象 {deleted_volumes} 个，作品级抽象 {deleted_work} 个，情节进展索引 {deleted_plot} 个")
    
    # 重新索引
    result = await batch_index_chapters(work_id, user_id, db, llm_service, faiss_service)
    
    result["message"] = f"强制重建完成：{result['message']}"
    
    return result


# 注册为Agent工具
def register_batch_abstract_tools(tools_registry: dict):
    """注册批量抽象索引工具"""
    
    tools_registry["batch_index_chapters"] = {
        "name": "batch_index_chapters",
        "description": "批量索引作品的所有章节，提取抽象并建立索引。适用于首次索引或增量索引。",
        "parameters": {
            "type": "object",
            "properties": {
                "work_id": {
                    "type": "string",
                    "description": "作品ID"
                }
            },
            "required": ["work_id"]
        },
        "function": batch_index_chapters
    }
    
    tools_registry["force_rebuild_abstracts"] = {
        "name": "force_rebuild_abstracts",
        "description": "强制重建作品的所有抽象索引。删除现有抽象，重新提取和索引。适用于修复损坏的索引或更新抽象提取逻辑后。",
        "parameters": {
            "type": "object",
            "properties": {
                "work_id": {
                    "type": "string",
                    "description": "作品ID"
                }
            },
            "required": ["work_id"]
        },
        "function": force_rebuild_abstracts
    }

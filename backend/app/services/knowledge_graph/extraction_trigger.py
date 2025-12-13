"""
双通道提取触发机制

职责:
1. 提供单章节提取触发(带防抖)
2. 提供批量提取触发
3. 集成BackgroundTaskManager后台队列
4. 实现左通道串行、右通道并发的策略
"""

import asyncio
from typing import List, Optional
from datetime import datetime, timedelta

from app.core.logging_config import get_logger
from app.services.background_tasks import task_manager, BackgroundTask
from app.services.knowledge_graph.dual_channel_extractor import get_dual_channel_extractor
from app.db.session import SessionLocal
from app.models import Chapter

logger = get_logger(__name__)

# 防抖缓存: {chapter_id: last_trigger_time}
_debounce_cache = {}


async def trigger_single_extraction(
    chapter_id: str,
    work_id: str,
    user_id: int,
    priority: str = "medium",
    trigger_source: str = "manual"
) -> str:
    """
    触发单个章节提取
    
    Args:
        chapter_id: 章节ID
        work_id: 作品ID
        user_id: 用户ID
        priority: 优先级(high/medium/low)
        trigger_source: 触发源(manual/ai_generation/user_edit/batch_import)
        
    Returns:
        任务ID
    """
    try:
        # 创建后台任务
        task_id = await task_manager.create_task(
            task_name=f"章节提取: {chapter_id[:8]}",
            user_id=user_id,
            task_func=_extract_chapter_task,
            chapter_id=chapter_id,
            work_id=work_id,
            trigger_source=trigger_source
        )
        
        logger.info(f"📋 触发章节提取: chapter_id={chapter_id}, source={trigger_source}, task_id={task_id}")
        return task_id
        
    except Exception as e:
        logger.error(f"❌ 触发章节提取失败: {e}")
        raise


async def trigger_single_extraction_debounced(
    chapter_id: str,
    work_id: str,
    user_id: int,
    priority: str = "low",
    trigger_source: str = "user_edit",
    debounce_seconds: int = 300
) -> Optional[str]:
    """
    触发单个章节提取(带防抖)
    
    Args:
        chapter_id: 章节ID
        work_id: 作品ID
        user_id: 用户ID
        priority: 优先级
        trigger_source: 触发源
        debounce_seconds: 防抖时间(秒),默认5分钟
        
    Returns:
        任务ID或None(被防抖跳过)
    """
    try:
        now = datetime.utcnow()
        last_trigger = _debounce_cache.get(chapter_id)
        
        # 检查防抖
        if last_trigger:
            elapsed = (now - last_trigger).total_seconds()
            if elapsed < debounce_seconds:
                logger.info(f"⏱️  防抖跳过: chapter_id={chapter_id}, elapsed={elapsed:.1f}s")
                return None
        
        # 更新防抖缓存
        _debounce_cache[chapter_id] = now
        
        # 触发提取
        return await trigger_single_extraction(
            chapter_id=chapter_id,
            work_id=work_id,
            user_id=user_id,
            priority=priority,
            trigger_source=trigger_source
        )
        
    except Exception as e:
        logger.error(f"❌ 触发章节提取(防抖)失败: {e}")
        return None


async def trigger_batch_extraction(
    work_id: str,
    chapter_ids: List[str],
    user_id: int,
    priority: str = "high"
) -> str:
    """
    触发批量章节提取(左通道串行,右通道并发)
    
    Args:
        work_id: 作品ID
        chapter_ids: 章节ID列表
        user_id: 用户ID
        priority: 优先级
        
    Returns:
        任务ID
    """
    try:
        task_id = await task_manager.create_task(
            task_name=f"批量提取: {len(chapter_ids)}章",
            user_id=user_id,
            task_func=_batch_extract_task,
            work_id=work_id,
            chapter_ids=chapter_ids
        )
        
        logger.info(f"📋 触发批量提取: work_id={work_id}, chapters={len(chapter_ids)}, task_id={task_id}")
        return task_id
        
    except Exception as e:
        logger.error(f"❌ 触发批量提取失败: {e}")
        raise


async def _extract_chapter_task(
    task: BackgroundTask,
    chapter_id: str,
    work_id: str,
    trigger_source: str
):
    """单个章节提取任务"""
    # 从 task 对象获取 user_id
    user_id = task.user_id
    
    db = SessionLocal()
    try:
        import asyncio
        loop = asyncio.get_running_loop()
        
        # ✅ 在线程池中执行同步数据库查询
        def _query_chapter():
            return db.query(Chapter).filter(
                Chapter.id == chapter_id,
                Chapter.user_id == user_id
            ).first()
        
        chapter = await loop.run_in_executor(None, _query_chapter)
        
        if not chapter:
            raise Exception(f"章节不存在: {chapter_id}")
        
        # 更新进度
        await task_manager.update_progress(task.task_id, 10, "准备提取...")
        
        # 创建提取器
        extractor = await get_dual_channel_extractor()
        
        # 执行双通道提取
        result = await extractor.extract_chapter(
            chapter_id=chapter.id,
            chapter_text=chapter.content,
            chapter_order=chapter.order,
            chapter_title=chapter.title,  # ✅ 传递标题
            work_id=work_id,
            user_id=user_id,
            progress_callback=lambda p, m: task_manager.update_progress(task.task_id, p, m)
        )
        
        await task_manager.update_progress(task.task_id, 100, "提取完成")
        
        return {
            "chapter_id": chapter_id,
            "entities_count": result.get("entities_count", 0),
            "relationships_count": result.get("relationships_count", 0),
            "events_count": result.get("events_count", 0),
            "chunks_count": result.get("chunks_count", 0)
        }
        
    finally:
        db.close()


async def _batch_extract_task(
    task: BackgroundTask,
    work_id: str,
    chapter_ids: List[str]
):
    """
    批量章节提取任务
    
    策略: 左通道串行,右通道并发,左右通道并行
    """
    user_id = task.user_id
    
    db = SessionLocal()
    try:
        import asyncio
        loop = asyncio.get_running_loop()
        
        # ✅ 在线程池中执行同步数据库查询
        def _query_chapters():
            return db.query(Chapter).filter(
                Chapter.id.in_(chapter_ids),
                Chapter.work_id == work_id,
                Chapter.user_id == user_id
            ).order_by(Chapter.order).all()
        
        chapters = await loop.run_in_executor(None, _query_chapters)
        
        if not chapters:
            raise Exception(f"未找到有效章节")
        
        total = len(chapters)
        await task_manager.update_progress(
            task.task_id, 0, f"准备提取 {total} 章..."
        )
        
        # 创建提取器
        extractor = await get_dual_channel_extractor()
        
        # 左通道: 串行提取逻辑
        async def left_channel_serial():
            for i, chapter in enumerate(chapters):
                progress = int((i / total) * 50)  # 0-50%
                await task_manager.update_progress(
                    task.task_id,
                    progress,
                    f"左通道: 提取第 {i+1}/{total} 章逻辑..."
                )
                
                # 只提取左通道
                await extractor._left_channel_extract(
                    chapter_id=chapter.id,
                    chapter_text=chapter.content,
                    chapter_order=chapter.order,
                    progress_callback=None
                )
        
        # 右通道: 并发提取文风
        async def right_channel_parallel():
            await task_manager.update_progress(
                task.task_id, 50, "右通道: 并发提取文风..."
            )
            
            # 并发提取所有章节的文风
            tasks = []
            for chapter in chapters:
                task_coro = extractor._right_channel_extract(
                    chapter_id=chapter.id,
                    chapter_text=chapter.content,
                    progress_callback=None
                )
                tasks.append(task_coro)
            
            await asyncio.gather(*tasks)
            
            await task_manager.update_progress(
                task.task_id, 100, "右通道: 完成"
            )
        
        # 左右通道并行执行
        await asyncio.gather(left_channel_serial(), right_channel_parallel())
        
        return {
            "total_chapters": total,
            "success": True
        }
        
    finally:
        db.close()

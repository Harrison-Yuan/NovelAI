"""
章节保存时自动触发索引更新

集成到章节保存流程
"""

from app.core.logging_config import get_logger
from app.services.summary.unified_index_extractor import UnifiedIndexExtractor

logger = get_logger(__name__)


async def auto_index_on_chapter_save(
    work_id: str,
    chapter_id: str,
    chapter_text: str,
    chapter_title: str,
    chapter_order: int
):
    """
    章节保存时自动更新索引
    
    Args:
        work_id: 作品ID
        chapter_id: 章节ID
        chapter_text: 章节内容
        chapter_title: 章节标题
        chapter_order: 章节顺序
    """
    try:
        logger.info(f"🔄 自动索引更新: work_id={work_id}, chapter_id={chapter_id}")
        
        # 1. 提取 L1
        extractor = UnifiedIndexExtractor(work_id, max_concurrency=1)
        await extractor.initialize()
        
        await extractor.extract_chapter_l1(
            chapter_id=chapter_id,
            chapter_text=chapter_text,
            chapter_title=chapter_title,
            chapter_order=chapter_order
        )
        
        logger.info(f"✅ 自动索引更新完成: {chapter_id}")
        
        # TODO: 触发 L2/L3 增量更新
        
    except Exception as e:
        logger.error(f"❌ 自动索引更新失败: {chapter_id}, 错误: {e}", exc_info=True)
        # 不抛出异常，避免影响章节保存

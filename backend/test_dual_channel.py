"""
测试双通道提取系统

对罗峰作品的第一章节进行提取测试
"""

import asyncio
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.knowledge_graph.dual_channel_extractor import DualChannelExtractor
from app.core.logging_config import get_logger
from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.models import Work, Chapter

logger = get_logger(__name__)


async def test_extraction():
    """测试提取罗峰作品的第一章"""
    
    db = SessionLocal()
    
    try:
        # 查找罗峰作品
        work = db.query(Work).filter(Work.work_name.like('%罗峰%')).first()
        
        if not work:
            logger.error("❌ 未找到罗峰相关作品")
            # 列出所有作品
            all_works = db.query(Work).limit(10).all()
            logger.info(f"📚 数据库中的作品:")
            for w in all_works:
                logger.info(f"   - {w.work_name} (ID: {w.id})")
            return
        
        logger.info(f"✅ 找到作品: {work.work_name} (ID: {work.id})")
        
        # 查找第一章
        first_chapter = db.query(Chapter).filter(
            Chapter.work_id == work.id
        ).order_by(Chapter.order).first()
        
        if not first_chapter:
            logger.error(f"❌ 作品 {work.work_name} 没有章节")
            return
        
        logger.info(f"✅ 找到第一章: {first_chapter.title} (ID: {first_chapter.id})")
        logger.info(f"   章节顺序: {first_chapter.order}")
        logger.info(f"   字数: {first_chapter.word_count}")
        
        # 创建提取器
        extractor = DualChannelExtractor()
        await extractor.initialize()
        
        logger.info(f"\n{'='*60}")
        logger.info(f"🚀 开始双通道提取测试")
        logger.info(f"{'='*60}\n")
        
        # 执行提取
        result = await extractor.extract_chapter(
            chapter_id=first_chapter.id,
            chapter_text=first_chapter.content,
            chapter_order=first_chapter.order,
            work_id=work.id,
            user_id=work.user_id
        )
        
        logger.info(f"\n{'='*60}")
        logger.info(f"✅ 提取完成!")
        logger.info(f"{'='*60}\n")
        
        # 输出结果
        logger.info(f"📊 提取结果统计:")
        logger.info(f"   实体数量: {result.get('entities_count', 0)}")
        logger.info(f"   关系数量: {result.get('relationships_count', 0)}")
        logger.info(f"   事件数量: {result.get('events_count', 0)}")
        logger.info(f"   矛盾数量: {result.get('conflicts_count', 0)}")
        logger.info(f"   设定数量: {result.get('settings_count', 0)}")
        logger.info(f"   伏笔埋设: {result.get('foreshadowing_planted', 0)}")
        logger.info(f"   伏笔回收: {result.get('foreshadowing_collected', 0)}")
        logger.info(f"   文风切片: {result.get('chunks_count', 0)}")
        
        logger.info(f"\n✅ 测试完成!")
        
    except Exception as e:
        logger.error(f"❌ 测试失败: {e}", exc_info=True)
    
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(test_extraction())

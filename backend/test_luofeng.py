"""
测试双通道提取系统 - 《吞噬星空》第一章"罗峰"
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.knowledge_graph.dual_channel_extractor import DualChannelExtractor
from app.db.session import SessionLocal
from app.models import Work, Chapter


async def test_luofeng_chapter():
    """测试提取《吞噬星空》第一章"罗峰"""
    
    db = SessionLocal()
    
    try:
        # 直接查找《吞噬星空》作品
        work_id = "yfvuqj"
        work = db.query(Work).filter(Work.id == work_id).first()
        
        if not work:
            print(f"❌ 未找到作品 ID: {work_id}")
            return
        
        print(f"✅ 找到作品: {work.work_name} (ID: {work.id})")
        
        # 查找第一章"罗峰"
        first_chapter = db.query(Chapter).filter(
            Chapter.work_id == work.id,
            Chapter.order == 1
        ).first()
        
        if not first_chapter:
            print(f"❌ 未找到第一章")
            return
        
        print(f"✅ 找到第一章: {first_chapter.title}")
        print(f"   章节ID: {first_chapter.id}")
        print(f"   章节顺序: {first_chapter.order}")
        print(f"   字数: {first_chapter.word_count}")
        print(f"   内容长度: {len(first_chapter.content)} 字符")
        
        # 创建提取器
        print(f"\n{'='*60}")
        print(f"🔧 初始化双通道提取器...")
        print(f"{'='*60}\n")
        
        extractor = DualChannelExtractor()
        await extractor.initialize()
        
        print(f"✅ 提取器初始化完成\n")
        
        print(f"{'='*60}")
        print(f"🚀 开始双通道提取: {first_chapter.title}")
        print(f"{'='*60}\n")
        
        # 执行提取
        result = await extractor.extract_chapter(
            chapter_id=first_chapter.id,
            chapter_text=first_chapter.content,
            chapter_order=first_chapter.order,
            work_id=work.id,
            user_id=work.user_id
        )
        
        print(f"\n{'='*60}")
        print(f"✅ 提取完成!")
        print(f"{'='*60}\n")
        
        # 输出结果
        print(f"📊 提取结果统计:")
        print(f"   ├─ 实体数量: {result.get('entities_count', 0)}")
        print(f"   ├─ 关系数量: {result.get('relationships_count', 0)}")
        print(f"   ├─ 事件数量: {result.get('events_count', 0)}")
        print(f"   ├─ 矛盾数量: {result.get('conflicts_count', 0)}")
        print(f"   ├─ 设定数量: {result.get('settings_count', 0)}")
        print(f"   ├─ 伏笔埋设: {result.get('foreshadowing_planted', 0)}")
        print(f"   ├─ 伏笔回收: {result.get('foreshadowing_collected', 0)}")
        print(f"   └─ 文风切片: {result.get('chunks_count', 0)}")
        
        print(f"\n✅ 测试完成!")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        db.close()


if __name__ == "__main__":
    print("\n" + "="*60)
    print("  双通道提取系统测试")
    print("  作品: 《吞噬星空》")
    print("  章节: 第一章 罗峰")
    print("="*60 + "\n")
    
    asyncio.run(test_luofeng_chapter())

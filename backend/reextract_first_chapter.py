"""
重新提取第一章数据测试脚本
"""

import asyncio
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent))

from app.db.session import SessionLocal
from app.models import Chapter  # 从 app.models.__init__ 导入
from app.services.knowledge_graph.dual_channel_extractor import get_dual_channel_extractor
from app.core.logging_config import setup_logging
import logging

# 配置日志输出到控制台
setup_logging()
logging.getLogger("app.services.knowledge_graph.dual_channel_extractor").setLevel(logging.DEBUG)
logging.getLogger("app.services.knowledge_graph.kuzu_client").setLevel(logging.DEBUG)

async def reextract_first_chapter():
    """重新提取第一章数据"""
    
    print("=" * 80)
    print("重新提取第一章数据")
    print("=" * 80)
    
    # 创建数据库会话
    db = SessionLocal()
    
    try:
        # 查找第一章
        first_chapter = db.query(Chapter).filter(
            Chapter.work_id == "Ckl67j"
        ).order_by(Chapter.order).first()
        
        if not first_chapter:
            print("❌ 未找到第一章")
            return
        
        print(f"\n📖 找到第一章:")
        print(f"   ID: {first_chapter.id}")
        print(f"   标题: {first_chapter.title}")
        print(f"   顺序: {first_chapter.order}")
        print(f"   内容长度: {len(first_chapter.content)} 字符")
        print(f"   内容预览: {first_chapter.content[:200]}...")
        
        # 获取提取器
        print(f"\n🔧 初始化提取器...")
        extractor = await get_dual_channel_extractor()
        
        # 提取章节
        print(f"\n🚀 开始提取...")
        result = await extractor.extract_chapter(
            chapter_id=first_chapter.id,
            chapter_text=first_chapter.content,
            chapter_order=first_chapter.order,
            work_id=first_chapter.work_id,
            user_id=1  # 假设用户ID为1
        )
        
        print(f"\n✅ 提取完成!")
        print(f"   实体数: {result['entities_count']}")
        print(f"   关系数: {result['relationships_count']}")
        print(f"   事件数: {result['events_count']}")
        print(f"   矛盾数: {result['conflicts_count']}")
        print(f"   设定数: {result['settings_count']}")
        print(f"   伏笔(埋): {result['foreshadowing_planted']}")
        print(f"   伏笔(收): {result['foreshadowing_collected']}")
        print(f"   文风切片: {result['chunks_count']}")
        
    except Exception as e:
        print(f"\n❌ 提取失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(reextract_first_chapter())

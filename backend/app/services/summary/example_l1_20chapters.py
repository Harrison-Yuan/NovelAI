"""
测试20章L1提取
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
from app.services.chapter_service import get_chapters_by_work_id
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_20_chapters():
    """测试20章L1提取"""
    
    work_id = "yfvuqj"
    
    print("=" * 80)
    print("20章L1提取测试")
    print("=" * 80)
    print()
    
    # 1. 获取章节
    print("Step 1: 获取章节数据...")
    chapters = await get_chapters_by_work_id(work_id)
    
    # 测试前20章
    test_chapters = chapters[:20]
    print(f"✅ 获取{len(test_chapters)}章用于测试")
    print()
    
    # 2. 初始化提取器
    print("Step 2: 初始化提取器...")
    extractor = UnifiedIndexExtractor(work_id, max_concurrency=5)
    await extractor.initialize()
    print("✅ 初始化完成")
    print()
    
    # 3. 并发提取20章
    print("Step 3: 并发提取20章L1...")
    print()
    
    tasks = []
    for chapter in test_chapters:
        task = extractor.extract_chapter_l1(
            chapter_id=chapter['id'],
            chapter_text=chapter['content'],
            chapter_title=chapter['title'],
            chapter_order=chapter['order']
        )
        tasks.append(task)
    
    # 并发执行
    atomic_units = await asyncio.gather(*tasks)
    
    print()
    print(f"✅ 提取完成：{len(atomic_units)}章")
    print()
    
    print("=" * 80)
    print("🎉 20章L1提取完成！")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_20_chapters())

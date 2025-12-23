"""
测试IndexBuilder（完整索引构建）
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from app.services.summary.index_builder import IndexBuilder
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_index_builder():
    """测试完整索引构建"""
    
    work_id = "yfvuqj"
    
    print("=" * 80)
    print("完整索引构建测试")
    print("=" * 80)
    print()
    
    # 创建索引构建器
    builder = IndexBuilder(work_id, max_concurrency=5)
    
    # 构建完整索引（支持断点续传）
    results = await builder.build_full_index(force_rebuild=False)
    
    # 展示结果
    print()
    print("=" * 80)
    print("📊 构建结果")
    print("=" * 80)
    print()
    
    if results['success']:
        print(f"【L1 - 章节级】")
        print(f"  总计: {results['l1']['total']}章")
        print(f"  成功: {results['l1']['success']}章")
        print(f"  失败: {results['l1']['failed']}章")
        print(f"  跳过: {results['l1'].get('skipped', 0)}章")
        print()
        
        print(f"【L2 - 剧情弧级】")
        print(f"  总计: {results['l2']['total']}个")
        print(f"  成功: {results['l2']['success']}个")
        print(f"  失败: {results['l2']['failed']}个")
        print(f"  跳过: {results['l2'].get('skipped', 0)}个")
        print()
        
        print(f"【L3 - 篇章级】")
        print(f"  总计: {results['l3']['total']}个")
        print(f"  成功: {results['l3']['success']}个")
        print(f"  失败: {results['l3']['failed']}个")
        print(f"  跳过: {results['l3'].get('skipped', 0)}个")
        print()
        
        print(f"【ROOT - 全局索引】")
        print(f"  总章节: {results['root']['statistics']['total_chapters']}")
        print(f"  总剧情弧: {results['root']['statistics']['total_arcs']}")
        print(f"  总篇章: {results['root']['statistics']['total_sections']}")
        print()
        
        print("=" * 80)
        print("🎉 索引构建成功！")
        print("=" * 80)
    else:
        print(f"❌ 索引构建失败: {results.get('error')}")


if __name__ == "__main__":
    asyncio.run(test_index_builder())

"""
测试L2剧情弧提取
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from app.services.summary.l2_arc_extractor import L2ArcExtractor
import json
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_l2_arc():
    """测试L2剧情弧提取"""
    
    work_id = "yfvuqj"
    
    print("=" * 80)
    print("L2剧情弧提取测试")
    print("=" * 80)
    print()
    
    # 1. 初始化提取器
    print("Step 1: 初始化L2提取器...")
    extractor = L2ArcExtractor(work_id)
    await extractor.initialize()
    print("✅ 初始化完成")
    print()
    
    # 2. 提取L2剧情弧（章节1-10）
    print("Step 2: 提取L2剧情弧（章节1-10）...")
    print("📚 从本地读取L1原子单元...")
    
    l2_arc = await extractor.extract_arc(
        start_chapter=1,
        end_chapter=10,
        arc_id="arc_001"
    )
    
    print("✅ L2提取完成")
    print()
    
    # 3. 展示结果
    print("=" * 80)
    print("📊 L2剧情弧数据")
    print("=" * 80)
    print()
    
    print(f"【剧情弧ID】{l2_arc['arc_id']}")
    print()
    
    print(f"【元数据】")
    print(f"  章节范围: {l2_arc['metadata']['start_chapter']}-{l2_arc['metadata']['end_chapter']}")
    print(f"  章节数: {l2_arc['metadata']['chapter_count']}")
    print()
    
    print(f"【剧情弧总结】")
    print(f"  {l2_arc['arc_summary']}")
    print()
    
    print(f"【关键剧情点】({len(l2_arc['key_plot_points'])}个)")
    for i, point in enumerate(l2_arc['key_plot_points'][:5], 1):
        print(f"  {i}. 第{point['chapter']}章: {point['point']}")
    print()
    
    print(f"【人物发展】({len(l2_arc['character_development'])}个)")
    for i, dev in enumerate(l2_arc['character_development'][:3], 1):
        print(f"  {i}. {dev['character']}: {dev['development']}")
    print()
    
    print(f"【主题】({len(l2_arc['themes'])}个)")
    for i, theme in enumerate(l2_arc['themes'], 1):
        print(f"  {i}. {theme}")
    print()
    
    print(f"【冲突】({len(l2_arc['conflicts'])}个)")
    for i, conflict in enumerate(l2_arc['conflicts'], 1):
        print(f"  {i}. [{conflict['type']}] {conflict['description']}")
    print()
    
    # 4. 保存位置
    print("=" * 80)
    print("💾 保存位置")
    print("=" * 80)
    print()
    
    from pathlib import Path
    home = Path.home()
    l2_path = home / ".novelai" / "works" / work_id / "l2_arcs" / f"{l2_arc['arc_id']}.json"
    print(f"✅ L2剧情弧已保存: {l2_path}")
    print()
    
    print("=" * 80)
    print("�� 测试完成！")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_l2_arc())

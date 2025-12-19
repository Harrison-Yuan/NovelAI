"""
全局索引构建示例

演示如何使用全局索引构建器
"""

import asyncio
from app.services.summary.global_index_builder import GlobalIndexBuilder
from app.services.chapter_service import get_chapters_by_work_id


async def example_build_complete_index(work_id: str):
    """示例：构建完整的全局索引"""
    
    print(f"🚀 示例：构建完整全局索引")
    print(f"   work_id: {work_id}\n")
    
    # 1. 加载所有章节
    chapters = await get_chapters_by_work_id(work_id)
    
    if not chapters:
        print(f"❌ 没有找到章节")
        return
    
    print(f"✅ 加载章节成功: {len(chapters)} 章\n")
    
    # 2. 初始化构建器
    builder = GlobalIndexBuilder(
        work_id=work_id,
        max_concurrency=50  # 50并发
    )
    
    # 3. 构建完整索引
    try:
        stats = await builder.build_complete_index(
            chapters=chapters,
            arc_size=10  # 每10章为一个剧情弧
        )
        
        print(f"\n✅ 索引构建成功!")
        print(f"\n📊 构建统计:")
        print(f"   总章节数: {stats['total_chapters']}")
        print(f"   L1 章节索引: {stats['l1_count']}")
        print(f"   L2 剧情弧: {stats['l2_count']}")
        print(f"   L3 总纲: {'已创建' if stats['l3_created'] else '未创建'}")
        print(f"   LLM 调用次数: {stats['llm_calls']}")
        print(f"   总耗时: {stats['duration_minutes']:.2f} 分钟")
        print(f"   完成时间: {stats['completed_at']}")
        
        return stats
        
    except Exception as e:
        print(f"\n❌ 索引构建失败: {e}")
        import traceback
        traceback.print_exc()
        return None


async def example_query_index(work_id: str):
    """示例：查询索引数据"""
    
    from app.services.summary.l1_index_store import L1IndexStore
    from app.services.summary.l2_arc_store import L2ArcStore
    from app.services.summary.l3_global_store import L3GlobalStore
    
    print(f"\n🔍 示例：查询索引数据")
    print(f"   work_id: {work_id}\n")
    
    # 1. 查询 L1 数据
    l1_store = L1IndexStore(work_id)
    l1_count = l1_store.get_indexed_count()
    print(f"L1 章节索引: {l1_count} 章")
    
    if l1_count > 0:
        chapter_ids = l1_store.get_all_chapter_ids()
        first_chapter = l1_store.get_l1(chapter_ids[0])
        if first_chapter:
            print(f"   第一章: {first_chapter['chapter_title']}")
            print(f"   核心冲突: {first_chapter['summary_data']['summary']['core_conflict']}")
    
    # 2. 查询 L2 数据
    l2_store = L2ArcStore(work_id)
    l2_count = l2_store.get_indexed_count()
    print(f"\nL2 剧情弧: {l2_count} 个")
    
    if l2_count > 0:
        arc_ids = l2_store.get_all_arc_ids()
        first_arc = l2_store.get_l2(arc_ids[0])
        if first_arc:
            print(f"   第一弧: {first_arc['arc_id']}")
            print(f"   章节范围: {first_arc['chapter_range']}")
            print(f"   关键事件数: {first_arc['statistics']['key_event_count']}")
    
    # 3. 查询 L3 数据
    l3_store = L3GlobalStore(work_id)
    if l3_store.exists():
        l3_data = l3_store.get_l3()
        print(f"\nL3 全局大纲: 已创建")
        print(f"   全局事件数: {l3_data['statistics']['global_event_count']}")
        print(f"   核心人物数: {l3_data['statistics']['core_person_count']}")
        print(f"   更新时间: {l3_data['updated_at']}")
    else:
        print(f"\nL3 全局大纲: 未创建")


async def example_incremental_update(work_id: str, new_chapter_id: str):
    """示例：增量更新（添加新章节后）"""
    
    print(f"\n🔄 示例：增量更新")
    print(f"   work_id: {work_id}")
    print(f"   new_chapter_id: {new_chapter_id}\n")
    
    # TODO: 实现增量更新逻辑
    # 1. 提取新章节的 L1
    # 2. 更新所属剧情弧的 L2
    # 3. 更新 L3
    
    print("⚠️  增量更新功能待实现")


async def test_20_chapters(work_id: str = "yfvuqj"):
    """测试20章的L1和L2提取"""
    
    print("=" * 80)
    print("🧪 测试：20章 L1+L2 提取")
    print("=" * 80)
    print(f"work_id: {work_id}")
    print(f"目标: 20章 → L1(20个) + L2(2个剧情弧)\n")
    
    # 1. 加载章节
    print("📖 Step 1: 加载章节...")
    chapters = await get_chapters_by_work_id(work_id)
    
    if not chapters:
        print("❌ 没有找到章节")
        return
    
    # 只取前20章
    chapters = chapters[:20]
    print(f"✅ 加载成功: {len(chapters)} 章")
    print(f"   章节范围: {chapters[0]['title']} ~ {chapters[-1]['title']}\n")
    
    # 2. 初始化构建器
    print("🔧 Step 2: 初始化GlobalIndexBuilder...")
    builder = GlobalIndexBuilder(
        work_id=work_id,
        max_concurrency=20  # 20并发
    )
    print("✅ 初始化完成\n")
    
    # 3. 构建索引
    print("🚀 Step 3: 开始构建索引...")
    print("-" * 80)
    
    try:
        import time
        start_time = time.time()
        
        stats = await builder.build_complete_index(
            chapters=chapters,
            arc_size=10  # 每10章为一个剧情弧
        )
        
        end_time = time.time()
        duration = end_time - start_time
        
        print("-" * 80)
        print("\n✅ 索引构建成功!\n")
        
        # 4. 显示统计
        print("=" * 80)
        print("📊 构建统计")
        print("=" * 80)
        print(f"总章节数: {stats['total_chapters']}")
        print(f"L1 章节索引: {stats['l1_count']}")
        print(f"L2 剧情弧: {stats['l2_count']}")
        print(f"L3 总纲: {'已创建' if stats['l3_created'] else '未创建'}")
        print(f"LLM 调用次数: {stats['llm_calls']}")
        print(f"总耗时: {duration:.2f} 秒 ({duration/60:.2f} 分钟)")
        print(f"平均每章: {duration/stats['total_chapters']:.2f} 秒\n")
        
        # 5. 查看L2提取结果
        print("=" * 80)
        print("📋 L2 剧情弧提取结果")
        print("=" * 80)
        
        from app.services.summary.l2_arc_store import L2ArcStore
        l2_store = L2ArcStore(work_id)
        
        arc_ids = l2_store.get_all_arc_ids()
        print(f"共 {len(arc_ids)} 个剧情弧\n")
        
        for arc_id in arc_ids:
            arc_data = l2_store.get_l2(arc_id)
            if arc_data:
                print(f"【{arc_data['arc_id']}】")
                print(f"  章节范围: {arc_data['chapter_range']}")
                print(f"  章节数: {arc_data['chapter_count']}")
                print(f"  核心冲突: {arc_data['text_summary']['arc_conflict']}")
                print(f"  关键事件数: {len(arc_data['text_summary']['key_events'])}")
                print(f"  核心关系数: {len(arc_data['graph_summary']['relationships'])}")
                print(f"  因果链数: {len(arc_data['graph_summary']['causality_chain'])}")
                
                # 显示核心事件
                if arc_data['text_summary']['key_events']:
                    print(f"  核心事件:")
                    for i, event in enumerate(arc_data['text_summary']['key_events'][:5], 1):
                        print(f"    {i}. {event}")
                
                print()
        
        # 6. 保存详细结果到JSON
        import json
        from pathlib import Path
        
        output_dir = Path("extraction_results") / work_id / "test_20_chapters"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存统计信息
        stats_file = output_dir / "stats.json"
        with open(stats_file, 'w', encoding='utf-8') as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)
        
        # 保存L2数据
        for arc_id in arc_ids:
            arc_data = l2_store.get_l2(arc_id)
            if arc_data:
                arc_file = output_dir / f"{arc_id}.json"
                with open(arc_file, 'w', encoding='utf-8') as f:
                    json.dump(arc_data, f, ensure_ascii=False, indent=2)
        
        print("=" * 80)
        print("💾 结果已保存")
        print("=" * 80)
        print(f"目录: {output_dir}")
        print(f"  - stats.json (构建统计)")
        for arc_id in arc_ids:
            print(f"  - {arc_id}.json (剧情弧数据)")
        print("=" * 80)
        
        return stats
        
    except Exception as e:
        print(f"\n❌ 构建失败: {e}")
        import traceback
        traceback.print_exc()
        return None


if __name__ == "__main__":
    # 运行20章测试
    asyncio.run(test_20_chapters("yfvuqj"))
    
    # 其他示例（注释掉）
    # asyncio.run(example_build_complete_index("yfvuqj"))
    # asyncio.run(example_query_index("yfvuqj"))

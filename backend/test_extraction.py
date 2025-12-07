"""
双通道提取系统测试脚本

测试完整的提取流程:
1. 初始化Kuzu和FAISS
2. 提取测试章节
3. 验证数据写入
"""

import asyncio
import uuid
from app.services.knowledge_graph.dual_channel_extractor import get_dual_channel_extractor
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.services.knowledge_graph.faiss_style_store import get_faiss_store
from app.services.knowledge_graph.sqlite_dao import SettingsDAO, ForeshadowingDAO


# 测试章节内容
TEST_CHAPTER_TEXT = """
郭靖和黄蓉在客栈相遇,两人一见如故。郭靖展示了他新学的降龙十八掌,黄蓉大为惊叹。

"这降龙十八掌果然名不虚传!"黄蓉赞叹道。

郭靖心中却有些矛盾,他既想报答师恩,又不愿与杨康为敌。毕竟他们曾是结拜兄弟。

此时,远处传来消息,蒙古大军即将南下,宋朝危在旦夕。郭靖和黄蓉决定前往襄阳,共同抗敌。

郭靖无意中得到一本古籍,似乎记载着某种失传已久的武学秘籍。他将这本书小心收好,打算日后细细研读。
"""


async def test_extraction():
    """测试提取流程"""
    
    print("=" * 60)
    print("🧪 双通道提取系统测试")
    print("=" * 60)
    
    # 1. 初始化提取器
    print("\n📋 步骤1: 初始化提取器...")
    extractor = await get_dual_channel_extractor()
    print("✅ 提取器初始化完成")
    
    # 2. 提取测试章节
    print("\n📋 步骤2: 提取测试章节...")
    
    test_chapter_id = str(uuid.uuid4())[:8]
    test_work_id = str(uuid.uuid4())[:8]
    
    result = await extractor.extract_chapter(
        chapter_id=test_chapter_id,
        chapter_text=TEST_CHAPTER_TEXT,
        chapter_order=1,
        work_id=test_work_id,
        user_id=1
    )
    
    print("\n✅ 提取完成!")
    print(f"   实体数量: {result['entities_count']}")
    print(f"   关系数量: {result['relationships_count']}")
    print(f"   事件数量: {result['events_count']}")
    print(f"   矛盾数量: {result['conflicts_count']}")
    print(f"   设定数量: {result['settings_count']}")
    print(f"   埋下伏笔: {result['foreshadowing_planted']}")
    print(f"   回收伏笔: {result['foreshadowing_collected']}")
    print(f"   文风切片: {result['chunks_count']}")
    
    # 3. 验证Kuzu数据
    print("\n📋 步骤3: 验证Kuzu图数据库...")
    kuzu = await get_kuzu_client()
    
    # 查询当前状态
    relationships = await kuzu.query_current_state(test_chapter_id)
    print(f"✅ Kuzu查询成功: {len(relationships)} 条关系")
    
    for rel in relationships[:3]:  # 只显示前3条
        print(f"   {rel['from_person']} -[{rel['relationship_type']}]-> {rel['to_person']}")
    
    # 4. 验证SQLite数据
    print("\n📋 步骤4: 验证SQLite数据库...")
    
    # 查询设定
    settings = await SettingsDAO.get_settings_by_work(test_work_id)
    print(f"✅ 设定查询成功: {len(settings)} 条设定")
    for setting in settings[:3]:
        print(f"   {setting['name']} ({setting['category']})")
    
    # 查询伏笔
    foreshadowing = await ForeshadowingDAO.get_uncollected_foreshadowing(test_work_id)
    print(f"✅ 伏笔查询成功: {len(foreshadowing)} 条未回收伏笔")
    for f in foreshadowing[:3]:
        print(f"   {f['name']} - {f['importance']}")
    
    # 5. 验证FAISS数据
    print("\n📋 步骤5: 验证FAISS向量库...")
    faiss = await get_faiss_store()
    stats = await faiss.get_stats()
    print(f"✅ FAISS统计: {stats['total_chunks']} 个文风切片")
    
    print("\n" + "=" * 60)
    print("🎉 测试完成!")
    print("=" * 60)
    
    return result


async def test_foreshadowing_collection():
    """测试伏笔回收功能"""
    
    print("\n" + "=" * 60)
    print("🧪 测试伏笔回收功能")
    print("=" * 60)
    
    test_work_id = str(uuid.uuid4())[:8]
    chapter1_id = str(uuid.uuid4())[:8]
    chapter2_id = str(uuid.uuid4())[:8]
    
    # 1. 埋下伏笔
    print("\n📋 步骤1: 埋下伏笔...")
    foreshadowing_id = await ForeshadowingDAO.plant_foreshadowing(
        work_id=test_work_id,
        name="神秘古籍",
        chapter_id=chapter1_id,
        content="郭靖得到一本古籍",
        foreshadowing_type="物品",
        importance="高",
        expected_impact="将来会学到强大武功"
    )
    print(f"✅ 伏笔已埋下: {foreshadowing_id}")
    
    # 2. 查询未回收伏笔
    print("\n📋 步骤2: 查询未回收伏笔...")
    uncollected = await ForeshadowingDAO.get_uncollected_foreshadowing(test_work_id)
    print(f"✅ 未回收伏笔: {len(uncollected)} 条")
    for f in uncollected:
        print(f"   {f['name']} - 状态: {f['status']}")
    
    # 3. 回收伏笔
    print("\n📋 步骤3: 回收伏笔...")
    success = await ForeshadowingDAO.collect_foreshadowing(
        work_id=test_work_id,
        foreshadowing_name="神秘古籍",
        chapter_id=chapter2_id,
        content="郭靖发现古籍是九阴真经",
        payoff_type="完全回收"
    )
    print(f"✅ 伏笔回收: {'成功' if success else '失败'}")
    
    # 4. 再次查询
    print("\n📋 步骤4: 再次查询未回收伏笔...")
    uncollected = await ForeshadowingDAO.get_uncollected_foreshadowing(test_work_id)
    print(f"✅ 未回收伏笔: {len(uncollected)} 条")
    
    print("\n" + "=" * 60)
    print("🎉 伏笔回收测试完成!")
    print("=" * 60)


async def main():
    """主测试函数"""
    try:
        # 测试1: 完整提取流程
        await test_extraction()
        
        # 测试2: 伏笔回收功能
        await test_foreshadowing_collection()
        
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())

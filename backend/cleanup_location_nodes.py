#!/usr/bin/env python3
"""
清理旧的 Location 节点和关系

由于我们已经将地点改为事件的属性，不再需要独立的 Location 节点
此脚本会删除所有 Location 节点及其相关关系
"""

import asyncio
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def cleanup_location_nodes():
    """清理所有 Location 节点和关系"""
    
    print("=" * 60)
    print("🗑️  清理旧的 Location 节点和关系")
    print("=" * 60)
    
    try:
        # 获取 Kuzu 客户端
        kuzu_client = await get_kuzu_client()
        
        # 1. 统计当前 Location 节点数量
        print("\n📊 统计 Location 节点...")
        count_query = """
        MATCH (l:Location)
        RETURN COUNT(l) as count
        """
        result = await kuzu_client._execute_async(count_query, {})
        location_count = 0
        if result:
            for row in result:
                location_count = row[0]
        
        print(f"   发现 {location_count} 个 Location 节点")
        
        if location_count == 0:
            print("\n✅ 没有 Location 节点需要清理")
            return
        
        # 2. 删除 Person-Location 关系
        print("\n🗑️  删除 Person-Location 关系...")
        delete_person_location_query = """
        MATCH (p:Person)-[r:AT]->(l:Location)
        DELETE r
        """
        await kuzu_client._execute_async(delete_person_location_query, {})
        print("   ✅ Person-Location 关系已删除")
        
        # 3. 删除 Event-Location 关系
        print("\n🗑️  删除 Event-Location 关系...")
        delete_event_location_query = """
        MATCH (e:Event)-[r:AT]->(l:Location)
        DELETE r
        """
        await kuzu_client._execute_async(delete_event_location_query, {})
        print("   ✅ Event-Location 关系已删除")
        
        # 4. 删除所有 Location 节点
        print("\n🗑️  删除所有 Location 节点...")
        delete_location_query = """
        MATCH (l:Location)
        DELETE l
        """
        await kuzu_client._execute_async(delete_location_query, {})
        print(f"   ✅ 已删除 {location_count} 个 Location 节点")
        
        # 5. 验证清理结果
        print("\n✅ 验证清理结果...")
        result = await kuzu_client._execute_async(count_query, {})
        remaining_count = 0
        if result:
            for row in result:
                remaining_count = row[0]
        
        if remaining_count == 0:
            print("   ✅ 所有 Location 节点已成功清理")
        else:
            print(f"   ⚠️  还剩余 {remaining_count} 个 Location 节点")
        
        print("\n" + "=" * 60)
        print("✅ 清理完成")
        print("=" * 60)
        
    except Exception as e:
        logger.error(f"❌ 清理失败: {e}", exc_info=True)
        print(f"\n❌ 清理失败: {e}")


if __name__ == "__main__":
    asyncio.run(cleanup_location_nodes())

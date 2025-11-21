"""重建搜索索引（Elasticsearch + Qdrant）"""

import asyncio
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent))

from app.services.search.elasticsearch_service import ElasticsearchService
from app.services.search.qdrant_service import QdrantService
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def rebuild_indexes():
    """重建所有搜索索引"""
    
    print("=" * 60)
    print("重建搜索索引")
    print("=" * 60)
    
    # 初始化服务
    es = ElasticsearchService()
    qdrant = QdrantService()
    
    # ==================== Elasticsearch ====================
    print("\n🔧 Elasticsearch 索引重建")
    print("-" * 60)
    
    try:
        # 1. 检查健康状态
        print("\n1️⃣  检查集群健康状态...")
        is_healthy = await es.health_check()
        if is_healthy:
            print("  ✅ Elasticsearch 集群健康")
        else:
            print("  ⚠️  Elasticsearch 集群不健康，尝试继续...")
        
        # 2. 删除旧索引
        print("\n2️⃣  删除旧索引...")
        try:
            exists = await es.client.indices.exists(index=es.chapters_index)
            if exists:
                await es.client.indices.delete(index=es.chapters_index)
                print(f"  ✅ 已删除旧索引: {es.chapters_index}")
            else:
                print(f"  ℹ️  索引不存在，跳过删除: {es.chapters_index}")
        except Exception as e:
            print(f"  ⚠️  删除索引失败: {e}")
        
        # 3. 创建新索引
        print("\n3️⃣  创建新索引...")
        await es.initialize()
        print(f"  ✅ 已创建新索引: {es.chapters_index}")
        
        # 4. 验证索引
        print("\n4️⃣  验证索引...")
        exists = await es.client.indices.exists(index=es.chapters_index)
        if exists:
            # 获取索引信息
            info = await es.client.indices.get(index=es.chapters_index)
            settings = info[es.chapters_index]['settings']['index']
            print(f"  ✅ 索引验证成功")
            print(f"    - 分片数: {settings.get('number_of_shards', 'N/A')}")
            print(f"    - 副本数: {settings.get('number_of_replicas', 'N/A')}")
        else:
            print(f"  ❌ 索引验证失败")
            
    except Exception as e:
        print(f"\n❌ Elasticsearch 索引重建失败: {e}")
        import traceback
        traceback.print_exc()
    
    # ==================== Qdrant ====================
    print("\n\n🔧 Qdrant 向量索引重建")
    print("-" * 60)
    
    try:
        # 1. 检查集合
        print("\n1️⃣  检查现有集合...")
        collections = qdrant.client.get_collections().collections
        collection_names = [c.name for c in collections]
        
        if qdrant.chapters_collection in collection_names:
            print(f"  ℹ️  集合已存在: {qdrant.chapters_collection}")
            
            # 2. 删除旧集合
            print("\n2️⃣  删除旧集合...")
            qdrant.client.delete_collection(collection_name=qdrant.chapters_collection)
            print(f"  ✅ 已删除旧集合: {qdrant.chapters_collection}")
        else:
            print(f"  ℹ️  集合不存在，跳过删除: {qdrant.chapters_collection}")
        
        # 3. 创建新集合
        print("\n3️⃣  创建新集合...")
        await qdrant.initialize()
        print(f"  ✅ 已创建新集合: {qdrant.chapters_collection}")
        
        # 4. 验证集合
        print("\n4️⃣  验证集合...")
        collection_info = qdrant.client.get_collection(collection_name=qdrant.chapters_collection)
        print(f"  ✅ 集合验证成功")
        print(f"    - 向量维度: {collection_info.config.params.vectors.size}")
        print(f"    - 距离度量: {collection_info.config.params.vectors.distance}")
        print(f"    - 点数量: {collection_info.points_count}")
        
    except Exception as e:
        print(f"\n❌ Qdrant 索引重建失败: {e}")
        import traceback
        traceback.print_exc()
    
    # ==================== 总结 ====================
    print("\n" + "=" * 60)
    print("✅ 索引重建完成！")
    print("=" * 60)
    
    print("\n📊 索引配置:")
    print(f"  Elasticsearch:")
    print(f"    - 索引名: {es.chapters_index}")
    print(f"    - 分片: 1 主分片, 0 副本")
    print(f"    - 分析器: chinese_analyzer")
    
    print(f"\n  Qdrant:")
    print(f"    - 集合名: {qdrant.chapters_collection}")
    print(f"    - 向量维度: {qdrant.vector_size} (OpenAI text-embedding-3-large)")
    print(f"    - 距离度量: COSINE")
    
    print("\n💡 下一步:")
    print("  - 重新索引现有章节数据")
    print("  - 或创建新章节时会自动索引")
    
    return True


if __name__ == "__main__":
    try:
        result = asyncio.run(rebuild_indexes())
        sys.exit(0 if result else 1)
    except KeyboardInterrupt:
        print("\n\n⚠️  操作被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ 操作失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

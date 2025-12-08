"""
检查 graph-relationships API 返回的数据
"""
import requests
import json

try:
    response = requests.get("http://localhost:8000/api/works/Ckl67j/graph-relationships")
    data = response.json()
    
    if data.get('success'):
        result = data.get('data', {})
        nodes = result.get('nodes', [])
        edges = result.get('edges', [])
        combos = result.get('combos', [])
        
        print("=" * 80)
        print("API 返回数据分析")
        print("=" * 80)
        
        print(f"\n总数据: {len(nodes) + len(edges) + len(combos)} 条")
        print(f"  - 节点: {len(nodes)} 个")
        print(f"  - 边: {len(edges)} 条")
        print(f"  - Combos: {len(combos)} 个")
        
        # 节点类型统计
        print("\n节点类型统计:")
        from collections import Counter
        node_types = Counter(n['type'] for n in nodes)
        for t, count in node_types.items():
            print(f"  - {t}: {count}")
        
        # Combo 详情
        print(f"\nCombo 详情 ({len(combos)} 个):")
        for combo in combos:
            print(f"  - ID: {combo['id']}, Label: {combo['label']}")
        
        # 带 comboId 的节点
        nodes_with_combo = [n for n in nodes if 'comboId' in n]
        print(f"\n带 comboId 的节点 ({len(nodes_with_combo)} 个):")
        for n in nodes_with_combo:
            print(f"  - {n['name']} (type={n['type']}, comboId={n.get('comboId')})")
        
        # 如果没有 Combo
        if len(combos) == 0:
            print("\n⚠️  警告：没有 Combo 数据！")
            print("可能原因：")
            print("1. Person-Location 关系不存在")
            print("2. 查询条件有问题")
            print("3. 数据库中没有 LocatedAt 关系")
        
        # 如果没有 comboId
        if len(nodes_with_combo) == 0:
            print("\n⚠️  警告：没有节点分配 comboId！")
            print("可能原因：")
            print("1. person_location_map 为空")
            print("2. comboId 分配逻辑有问题")
    else:
        print(f"❌ API 返回失败: {data.get('message')}")
        
except Exception as e:
    print(f"❌ 请求失败: {e}")

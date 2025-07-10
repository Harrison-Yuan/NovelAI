#!/usr/bin/env python3
"""
测试简化世界观API接口
"""

import requests
import json
import sys

# API基础URL
BASE_URL = "http://localhost:8000"

def test_simplified_worldbuilding_api():
    """测试简化世界观API接口"""
    print("🧪 开始测试简化世界观API接口...")
    
    # 测试数据
    test_data = {
        "env": [
            "地理环境：这片大陆被称作"雾霭之境"，由三块被翡翠海峡分割的巨型岛屿组成。",
            "自然风光：片大陆被称作"翡翠之冠"，因其令人惊叹的自然奇观而闻名于世。"
        ],
        "soc": [
            "政治制度：实行联邦制政府，各岛屿保持相对独立。",
            "社会阶层：贵族、商人、工匠、农民四大阶层。"
        ],
        "rules": [
            "魔法体系：基于元素平衡的古老魔法传统。",
            "法律制度：以传统习俗为基础的成文法体系。"
        ],
        "history": [
            "重要事件：千年前的大分裂事件塑造了现在的格局。",
            "传奇人物：传说中的海洋法师建立了翡翠海峡。"
        ]
    }
    
    # 假设的工作ID（需要先创建一个作品）
    work_id = "test123"  # 这里需要替换为实际的工作ID
    
    # 测试1: 保存简化世界观数据
    print(f"📝 测试保存简化世界观数据...")
    try:
        response = requests.put(
            f"{BASE_URL}/api/works/{work_id}/worldbuilding-simple",
            json=test_data,
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code == 200:
            print("✅ 保存简化世界观数据成功")
            print(f"响应数据: {json.dumps(response.json(), ensure_ascii=False, indent=2)}")
        else:
            print(f"❌ 保存失败，状态码: {response.status_code}")
            print(f"错误信息: {response.text}")
            
    except Exception as e:
        print(f"❌ 保存请求出错: {e}")
    
    # 测试2: 获取简化世界观数据
    print(f"\n📖 测试获取简化世界观数据...")
    try:
        response = requests.get(
            f"{BASE_URL}/api/works/{work_id}/worldbuilding-simple",
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code == 200:
            print("✅ 获取简化世界观数据成功")
            result = response.json()
            print(f"响应数据: {json.dumps(result, ensure_ascii=False, indent=2)}")
            
            # 验证数据格式
            if result.get('success') and result.get('data'):
                data = result['data']
                required_fields = ['env', 'soc', 'rules', 'history']
                all_fields_present = all(field in data for field in required_fields)
                
                if all_fields_present:
                    print("✅ 数据格式验证通过，包含所有必需字段")
                else:
                    missing_fields = [field for field in required_fields if field not in data]
                    print(f"❌ 数据格式验证失败，缺少字段: {missing_fields}")
            else:
                print("❌ 响应格式错误，缺少success或data字段")
                
        else:
            print(f"❌ 获取失败，状态码: {response.status_code}")
            print(f"错误信息: {response.text}")
            
    except Exception as e:
        print(f"❌ 获取请求出错: {e}")

def test_api_endpoints():
    """测试API端点是否存在"""
    print("🔍 检查API端点是否存在...")
    
    try:
        # 检查API文档
        response = requests.get(f"{BASE_URL}/docs")
        if response.status_code == 200:
            print("✅ 后端服务器正常运行")
        else:
            print(f"❌ 后端服务器响应异常: {response.status_code}")
    except Exception as e:
        print(f"❌ 无法连接到后端服务器: {e}")

if __name__ == "__main__":
    print("🚀 简化世界观API接口测试开始")
    print("=" * 50)
    
    # 首先检查服务器状态
    test_api_endpoints()
    print()
    
    # 然后测试具体的API功能
    test_simplified_worldbuilding_api()
    
    print("\n" + "=" * 50)
    print("🏁 测试完成") 
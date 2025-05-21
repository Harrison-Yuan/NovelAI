import requests
import json

# 配置
BASE_URL = 'http://localhost:8000'
API_ENDPOINT = '/api/v1/works'  # 使用v1版本端点
TOKEN = input("请输入有效的token: ")  # 从用户输入获取token

# 构建请求头
headers = {
    'Authorization': f'Bearer {TOKEN}',
    'Content-Type': 'application/json'
}

# 测试健康检查
print("\n=== 测试健康检查 ===")
try:
    response = requests.get(f"{BASE_URL}/health")
    print(f"状态码: {response.status_code}")
    print(f"响应: {response.text}")
except Exception as e:
    print(f"请求失败: {e}")

# 测试获取作品列表
print("\n=== 测试获取作品列表 ===")
try:
    response = requests.get(f"{BASE_URL}{API_ENDPOINT}", headers=headers)
    print(f"状态码: {response.status_code}")
    print(f"响应: {response.text}")
except Exception as e:
    print(f"请求失败: {e}") 
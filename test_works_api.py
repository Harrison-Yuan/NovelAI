import requests
import json

# 配置参数
BASE_URL = 'http://localhost:8000'  # 后端服务器地址
API_PATH = '/api/works'  # 尝试直接访问works接口
API_PATH_V1 = '/api/v1/works'  # 尝试访问v1版本works接口

# 测试无token访问
def test_without_token():
    print(f"\n测试无token访问作品接口:")
    
    # 测试直接访问works接口
    try:
        response = requests.get(f"{BASE_URL}{API_PATH}")
        print(f"API路径: {API_PATH}")
        print(f"状态码: {response.status_code}")
        print(f"响应内容: {response.text[:200]}...")
    except Exception as e:
        print(f"请求失败: {e}")
    
    # 测试访问v1版本works接口
    try:
        response = requests.get(f"{BASE_URL}{API_PATH_V1}")
        print(f"\nAPI路径: {API_PATH_V1}")
        print(f"状态码: {response.status_code}")
        print(f"响应内容: {response.text[:200]}...")
    except Exception as e:
        print(f"请求失败: {e}")

# 测试带token访问
def test_with_token():
    # 这里需要一个有效的token
    token = input("\n请输入有效的token: ")
    
    if not token:
        print("没有提供token，跳过测试")
        return
    
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }
    
    print(f"\n测试带token访问作品接口:")
    
    # 测试直接访问works接口
    try:
        response = requests.get(f"{BASE_URL}{API_PATH}", headers=headers)
        print(f"API路径: {API_PATH}")
        print(f"状态码: {response.status_code}")
        print(f"响应内容: {response.text[:200]}...")
    except Exception as e:
        print(f"请求失败: {e}")
    
    # 测试访问v1版本works接口
    try:
        response = requests.get(f"{BASE_URL}{API_PATH_V1}", headers=headers)
        print(f"\nAPI路径: {API_PATH_V1}")
        print(f"状态码: {response.status_code}")
        print(f"响应内容: {response.text[:200]}...")
    except Exception as e:
        print(f"请求失败: {e}")

if __name__ == "__main__":
    print("=== 作品API测试 ===")
    print(f"测试服务器: {BASE_URL}")
    
    # 测试服务器是否在线
    try:
        response = requests.get(f"{BASE_URL}/health")
        print(f"服务器状态: 在线 (状态码: {response.status_code})")
    except Exception as e:
        print(f"服务器状态: 离线 ({e})")
        print("请确保后端服务已启动")
        exit(1)
    
    # 运行测试
    test_without_token()
    test_with_token() 
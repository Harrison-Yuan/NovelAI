#!/usr/bin/env python3
"""
测试Auth-Service集成
验证backend是否正确接入auth-service
"""
import os
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def test_auth_validator_import():
    """测试auth_validator导入"""
    print("1. 测试auth_validator导入...")
    try:
        from app.core.auth_validator import auth_validator, TokenUser
        print("   ✅ auth_validator导入成功")
        return True
    except Exception as e:
        print(f"   ❌ auth_validator导入失败: {e}")
        return False

def test_sdk_import():
    """测试SDK导入"""
    print("2. 测试SDK导入...")
    try:
        from app.auth_sdk import AuthValidator, TokenUser, get_auth_validator
        print("   ✅ SDK导入成功")
        return True
    except Exception as e:
        print(f"   ❌ SDK导入失败: {e}")
        return False

def test_environment_variables():
    """测试环境变量配置"""
    print("3. 测试环境变量配置...")
    
    auth_service_url = os.getenv("AINOVEL_AUTH_SERVICE_URL")
    algorithm = os.getenv("AINOVEL_ALGORITHM", "RS256")
    
    if auth_service_url:
        print(f"   ✅ AINOVEL_AUTH_SERVICE_URL: {auth_service_url}")
    else:
        print("   ⚠️  AINOVEL_AUTH_SERVICE_URL 未设置（将使用默认值）")
    
    print(f"   ✅ AINOVEL_ALGORITHM: {algorithm}")
    
    return True

def test_auth_validator_initialization():
    """测试auth_validator初始化"""
    print("4. 测试auth_validator初始化...")
    try:
        from app.core.auth_validator import auth_validator
        
        # 检查auth_validator是否已初始化
        if auth_validator:
            print("   ✅ auth_validator初始化成功")
            print(f"   ✅ 验证模式: {getattr(auth_validator, 'verify_mode', 'unknown')}")
            print(f"   ✅ 算法: {getattr(auth_validator, 'algorithm', 'unknown')}")
            return True
        else:
            print("   ❌ auth_validator未初始化")
            return False
    except Exception as e:
        print(f"   ❌ auth_validator初始化失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_public_key_fetch():
    """测试公钥获取（如果配置了auth-service URL）"""
    print("5. 测试公钥获取...")
    
    auth_service_url = os.getenv("AINOVEL_AUTH_SERVICE_URL")
    if not auth_service_url:
        print("   ⚠️  跳过（AINOVEL_AUTH_SERVICE_URL未设置）")
        return True
    
    try:
        import httpx
        public_key_url = f"{auth_service_url}/api/config/public-key"
        
        response = httpx.get(public_key_url, timeout=5.0)
        if response.status_code == 200:
            data = response.json()
            if data.get("algorithm") == "RS256" and data.get("public_key"):
                print("   ✅ 成功从auth-service获取公钥")
                print(f"   ✅ 算法: {data.get('algorithm')}")
                return True
            else:
                print(f"   ⚠️  auth-service未使用RS256算法: {data.get('algorithm')}")
                return False
        else:
            print(f"   ⚠️  无法连接到auth-service: {response.status_code}")
            print("   ℹ️  请确保auth-service正在运行")
            return False
    except Exception as e:
        print(f"   ⚠️  公钥获取失败: {e}")
        print("   ℹ️  请确保auth-service正在运行")
        return False

def main():
    """主测试函数"""
    print("=" * 60)
    print("Backend Auth-Service 集成测试")
    print("=" * 60)
    print()
    
    # 加载环境变量
    from dotenv import load_dotenv
    load_dotenv()
    
    results = []
    
    results.append(("SDK导入", test_sdk_import()))
    results.append(("Auth Validator导入", test_auth_validator_import()))
    results.append(("环境变量配置", test_environment_variables()))
    results.append(("Auth Validator初始化", test_auth_validator_initialization()))
    results.append(("公钥获取", test_public_key_fetch()))
    
    print()
    print("=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{name}: {status}")
    
    print()
    print(f"总计: {passed}/{total} 通过")
    
    if passed == total:
        print("✅ 所有测试通过！Backend已成功接入auth-service")
        return 0
    else:
        print("⚠️  部分测试失败，请检查配置")
        return 1

if __name__ == "__main__":
    sys.exit(main())






#!/usr/bin/env python3
"""
测试 token 验证流程
用于调试 401 错误
"""
import os
import sys
import httpx

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

def test_public_key_fetch():
    """测试公钥获取"""
    print("=" * 60)
    print("1. 测试公钥获取")
    print("=" * 60)
    
    auth_service_url = os.getenv("AINOVEL_AUTH_SERVICE_URL", "http://localhost:8887")
    public_key_url = f"{auth_service_url}/api/config/public-key"
    
    try:
        response = httpx.get(public_key_url, timeout=5.0)
        print(f"✅ 公钥 API 响应: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            public_key = data.get("public_key", "")
            print(f"✅ 公钥获取成功，长度: {len(public_key)} 字符")
            print(f"公钥前50字符: {public_key[:50]}")
            return public_key
        else:
            print(f"❌ 公钥获取失败: {response.status_code}")
            print(response.text)
            return None
    except Exception as e:
        print(f"❌ 公钥获取异常: {e}")
        import traceback
        traceback.print_exc()
        return None

def test_sdk_initialization():
    """测试 SDK 初始化"""
    print("\n" + "=" * 60)
    print("2. 测试 SDK 初始化")
    print("=" * 60)
    
    try:
        from app.auth_sdk import get_auth_validator
        validator = get_auth_validator()
        print(f"✅ SDK 初始化成功")
        print(f"  算法: {validator.algorithm}")
        print(f"  验证模式: {validator.verify_mode}")
        print(f"  auth_service_url: {validator.auth_service_url}")
        print(f"  公钥已设置: {validator.public_key is not None}")
        if validator.public_key:
            print(f"  公钥长度: {len(validator.public_key)} 字符")
            print(f"  公钥前50字符: {validator.public_key[:50]}")
        return validator
    except Exception as e:
        print(f"❌ SDK 初始化失败: {e}")
        import traceback
        traceback.print_exc()
        return None

def test_token_verification(validator, token):
    """测试 token 验证"""
    print("\n" + "=" * 60)
    print("3. 测试 Token 验证")
    print("=" * 60)
    
    if not validator:
        print("❌ 验证器未初始化，跳过测试")
        return
    
    if not token:
        print("⚠️  未提供 token，跳过测试")
        print("提示: 请先登录获取 token，然后运行:")
        print("  python scripts/test_token_verification.py <your-token>")
        return
    
    try:
        print(f"Token 前20字符: {token[:20]}...")
        user = validator.verify_token(token)
        print(f"✅ Token 验证成功!")
        print(f"  用户ID: {user.id}")
        print(f"  邮箱: {user.email}")
        print(f"  姓名: {user.name}")
    except Exception as e:
        print(f"❌ Token 验证失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    # 测试公钥获取
    public_key = test_public_key_fetch()
    
    # 测试 SDK 初始化
    validator = test_sdk_initialization()
    
    # 测试 token 验证（如果提供了 token）
    token = sys.argv[1] if len(sys.argv) > 1 else None
    test_token_verification(validator, token)
    
    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)






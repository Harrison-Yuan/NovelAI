#!/usr/bin/env python3
"""
验证 backend 和 auth-service 的 SECRET_KEY 是否一致
"""

import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.settings import SECRET_KEY, ALGORITHM
from jose import jwt

print("=" * 60)
print("Backend SECRET_KEY 验证")
print("=" * 60)
print(f"SECRET_KEY: {SECRET_KEY}")
print(f"ALGORITHM: {ALGORITHM}")
print(f"SECRET_KEY 长度: {len(SECRET_KEY)}")
print()

# 测试解码（使用 auth-service 生成的 token）
# 注意：这里需要手动输入 auth-service 生成的 token
print("请从 auth-service 获取一个 token，然后运行:")
print("  python scripts/verify_secret_key.py <token>")
print()

if len(sys.argv) > 1:
    token = sys.argv[1]
    print(f"尝试解码 Token: {token[:50]}...")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        print("✅ Token 验证成功")
        print(f"Payload: {payload}")
    except Exception as e:
        print(f"❌ Token 验证失败: {e}")
        print()
        print("可能的原因:")
        print("  1. SECRET_KEY 不一致")
        print("  2. ALGORITHM 不一致")
        print("  3. Token 已过期")
        print("  4. Token 格式错误")

print()
print("=" * 60)


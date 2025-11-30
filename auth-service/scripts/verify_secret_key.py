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
print("Backend-Server SECRET_KEY 验证")
print("=" * 60)
print(f"SECRET_KEY: {SECRET_KEY}")
print(f"ALGORITHM: {ALGORITHM}")
print(f"SECRET_KEY 长度: {len(SECRET_KEY)}")
print()

# 创建一个测试 token
test_data = {"sub": "1", "email": "test@example.com"}
token = jwt.encode(test_data, SECRET_KEY, algorithm=ALGORITHM)
print(f"生成的测试 Token: {token[:50]}...")
print()

# 验证 token
try:
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    print("✅ Token 验证成功")
    print(f"Payload: {payload}")
except Exception as e:
    print(f"❌ Token 验证失败: {e}")

print()
print("=" * 60)
print("请确保 backend 服务使用相同的 SECRET_KEY")
print("=" * 60)


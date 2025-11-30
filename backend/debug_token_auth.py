#!/usr/bin/env python3
"""
调试脚本：检查 token 验证问题
"""

import os
import sys
from dotenv import load_dotenv

# 加载环境变量
load_dotenv('.env')

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jose import jwt, JWTError
from sqlalchemy.orm import Session
from app.core.settings import SECRET_KEY, ALGORITHM
from app.db.session import SessionLocal
from app.models import User

def decode_token(token: str):
    """解码 token"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError as e:
        print(f"❌ Token 解码失败: {str(e)}")
        return None

def check_user_in_db(user_id: int, db: Session):
    """检查用户是否在数据库中"""
    user = db.query(User).filter(User.id == user_id).first()
    return user

def main():
    print("=" * 60)
    print("Token 验证调试工具")
    print("=" * 60)
    print()
    
    # 检查配置
    print("📋 配置信息:")
    print(f"  SECRET_KEY: {SECRET_KEY[:20]}... (长度: {len(SECRET_KEY)})")
    print(f"  ALGORITHM: {ALGORITHM}")
    print()
    
    # 检查数据库中的用户
    db = SessionLocal()
    try:
        users = db.query(User.id, User.email, User.name).all()
        print(f"📊 数据库中的用户数量: {len(users)}")
        if users:
            print("  用户列表:")
            for u in users:
                print(f"    - ID: {u.id}, Email: {u.email}, Name: {u.name}")
        else:
            print("  ⚠️  数据库中没有用户")
        print()
        
        # 如果提供了 token，进行验证
        if len(sys.argv) > 1:
            token = sys.argv[1]
            print(f"🔍 验证 Token: {token[:30]}...")
            print()
            
            payload = decode_token(token)
            if payload:
                print("✅ Token 解码成功")
                print(f"  Payload: {payload}")
                print()
                
                sub = payload.get("sub")
                print(f"📝 Token 中的 sub 字段: {sub} (类型: {type(sub).__name__})")
                print()
                
                if sub:
                    try:
                        user_id = int(sub) if isinstance(sub, str) and sub.isdigit() else sub
                        print(f"🔍 查找用户 ID: {user_id}")
                        user = check_user_in_db(user_id, db)
                        if user:
                            print(f"✅ 找到用户: id={user.id}, email={user.email}, name={user.name}")
                        else:
                            print(f"❌ 未找到用户 ID: {user_id}")
                            print(f"   数据库中的用户ID: {[u.id for u in users]}")
                    except ValueError as e:
                        print(f"❌ 无法将 sub 转换为用户ID: {str(e)}")
        else:
            print("💡 使用方法: python debug_token_auth.py <token>")
            print("   例如: python debug_token_auth.py eyJhbGciOiJIUzI1NiIs...")
            
    finally:
        db.close()

if __name__ == "__main__":
    main()


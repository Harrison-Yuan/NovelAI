#!/usr/bin/env python3
"""
微信登录配置检查脚本

用于检查微信登录功能的生产环境配置是否正确
"""

import os
import sys
from urllib.parse import urlparse

def check_wechat_config():
    """检查微信登录配置"""
    print("=" * 60)
    print("微信登录配置检查")
    print("=" * 60)
    
    errors = []
    warnings = []
    
    # 检查 AppID
    app_id = os.getenv("AINOVEL_WECHAT_APP_ID", "").strip()
    if not app_id:
        errors.append("❌ AINOVEL_WECHAT_APP_ID 未配置")
        print("⚠️  将使用模拟模式，无法进行真实微信登录")
    else:
        print(f"✅ AINOVEL_WECHAT_APP_ID: {app_id[:4]}***")
    
    # 检查 AppSecret
    app_secret = os.getenv("AINOVEL_WECHAT_APP_SECRET", "").strip()
    if not app_secret:
        errors.append("❌ AINOVEL_WECHAT_APP_SECRET 未配置")
    else:
        print(f"✅ AINOVEL_WECHAT_APP_SECRET: {'*' * len(app_secret)}")
    
    # 检查回调地址
    redirect_uri = os.getenv("AINOVEL_WECHAT_LOGIN_REDIRECT_URI", "").strip()
    if not redirect_uri:
        errors.append("❌ AINOVEL_WECHAT_LOGIN_REDIRECT_URI 未配置")
        print("⚠️  使用默认值: http://localhost:8888/api/users/wechat/callback")
    else:
        print(f"✅ AINOVEL_WECHAT_LOGIN_REDIRECT_URI: {redirect_uri}")
        
        # 解析URL
        try:
            parsed = urlparse(redirect_uri)
            
            # 检查协议
            if parsed.scheme != "https":
                errors.append(f"❌ 回调地址必须使用HTTPS协议，当前: {parsed.scheme}")
            else:
                print("   ✅ 使用HTTPS协议")
            
            # 检查是否为localhost
            if parsed.hostname in ["localhost", "127.0.0.1"]:
                errors.append(f"❌ 回调地址不能使用localhost，当前: {parsed.hostname}")
            else:
                print(f"   ✅ 使用真实域名: {parsed.hostname}")
            
            # 检查路径
            if parsed.path != "/api/users/wechat/callback":
                warnings.append(f"⚠️  回调路径建议为 /api/users/wechat/callback，当前: {parsed.path}")
            else:
                print("   ✅ 回调路径正确")
                
        except Exception as e:
            errors.append(f"❌ 回调地址格式错误: {str(e)}")
    
    # 输出结果
    print("\n" + "=" * 60)
    if errors:
        print("❌ 发现配置错误：")
        for error in errors:
            print(f"   {error}")
        print("\n请参考部署指南修复配置：backend/微信登录生产环境部署指南.md")
        return False
    elif warnings:
        print("⚠️  发现配置警告：")
        for warning in warnings:
            print(f"   {warning}")
        print("\n配置基本正确，但建议修复上述警告")
        return True
    else:
        print("✅ 配置检查通过！")
        print("\n配置要点：")
        print("1. 确保在微信开放平台配置了授权回调域名")
        print("2. 回调域名必须与 AINOVEL_WECHAT_LOGIN_REDIRECT_URI 的域名一致")
        print("3. 确保服务器已部署并配置HTTPS")
        return True

if __name__ == "__main__":
    # 加载环境变量
    from dotenv import load_dotenv
    load_dotenv()
    
    success = check_wechat_config()
    sys.exit(0 if success else 1)


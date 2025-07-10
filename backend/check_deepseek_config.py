#!/usr/bin/env python
"""
DeepSeek 配置检查脚本
用于验证环境变量配置是否正确
"""
import os
import sys
import logging
from dotenv import load_dotenv

def check_deepseek_config():
    # 加载.env文件
    load_dotenv()
    """检查DeepSeek相关的环境变量配置"""
    
    print("🔍 检查 DeepSeek API 配置...")
    print("=" * 50)
    
    # 检查API密钥
    api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("VITE_DEEPSEEK_API_KEY")
    if api_key:
        print(f"✅ API密钥: 已配置 ({'DEEPSEEK_API_KEY' if os.getenv('DEEPSEEK_API_KEY') else 'VITE_DEEPSEEK_API_KEY'})")
        print(f"   密钥预览: {api_key[:8]}..." if len(api_key) > 8 else f"   密钥: {api_key}")
    else:
        print("❌ API密钥: 未配置")
        print("   请设置 DEEPSEEK_API_KEY 或 VITE_DEEPSEEK_API_KEY 环境变量")
    
    # 检查API基础URL
    api_url = (
        os.getenv("DEEPSEEK_API_BASE_URL") or 
        os.getenv("VITE_DEEPSEEK_API_URL") or 
        os.getenv("DEEPSEEK_API_URL")
    )
    if api_url:
        env_name = (
            "DEEPSEEK_API_BASE_URL" if os.getenv("DEEPSEEK_API_BASE_URL") else
            "VITE_DEEPSEEK_API_URL" if os.getenv("VITE_DEEPSEEK_API_URL") else
            "DEEPSEEK_API_URL"
        )
        print(f"✅ API地址: {api_url} ({env_name})")
    else:
        print("⚠️  API地址: 未配置，将使用默认值 https://api.deepseek.com")
    
    # 检查模型名称
    model_name = os.getenv("DEEPSEEK_MODEL_NAME")
    if model_name:
        print(f"✅ 模型名称: {model_name}")
    else:
        print("⚠️  模型名称: 未配置，将使用默认值 deepseek-chat")
    
    # 检查价格配置
    input_price = os.getenv("DEEPSEEK_INPUT_PRICE_1K")
    output_price = os.getenv("DEEPSEEK_OUTPUT_PRICE_1K")
    if input_price or output_price:
        print(f"✅ 价格配置: 输入=${input_price or '0.00014'}/1K, 输出=${output_price or '0.00028'}/1K")
    else:
        print("⚠️  价格配置: 未配置，将使用默认价格")
    
    print("=" * 50)
    
    # 测试导入
    try:
        from app.services.deepseek_service import DeepSeekService
        print("✅ DeepSeek服务模块导入成功")
    except ImportError as e:
        print(f"❌ DeepSeek服务模块导入失败: {e}")
        return False
    
    # 配置总结
    config_ok = bool(api_key)
    if config_ok:
        print("\n🎉 配置检查完成！DeepSeek API 已就绪")
        print("\n📝 使用说明:")
        print("1. 启动后端服务: python run.py")
        print("2. 访问API文档: http://localhost:8000/docs")
        print("3. 查看DeepSeek相关接口: /api/deepseek/*")
    else:
        print("\n❌ 配置不完整，请检查上述问题")
        print("\n💡 解决方案:")
        print("1. 在 backend/.env 文件中添加:")
        print("   DEEPSEEK_API_KEY=your_api_key_here")
        print("2. 或者设置系统环境变量:")
        print("   export DEEPSEEK_API_KEY=your_api_key_here")
    
    return config_ok

if __name__ == "__main__":
    success = check_deepseek_config()
    sys.exit(0 if success else 1) 
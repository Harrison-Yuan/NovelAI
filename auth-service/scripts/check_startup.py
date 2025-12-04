#!/usr/bin/env python3
"""
Auth-Service 启动问题诊断脚本
检查可能导致启动失败的原因
"""
import os
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def check_python_version():
    """检查Python版本"""
    print("1. 检查Python版本...")
    version = sys.version_info
    if version.major >= 3 and version.minor >= 12:
        print(f"   ✅ Python {version.major}.{version.minor}.{version.micro}")
        return True
    else:
        print(f"   ❌ Python版本过低: {version.major}.{version.minor}.{version.micro}")
        print("   ⚠️  需要Python 3.12或更高版本")
        return False

def check_dependencies():
    """检查依赖"""
    print("2. 检查依赖...")
    required_modules = [
        "fastapi",
        "uvicorn",
        "sqlalchemy",
        "jose",
        "cryptography",
        "slowapi",
        "redis",
        "httpx",
        "nanoid"
    ]
    
    missing = []
    for module in required_modules:
        try:
            if module == "jose":
                __import__("jose")
            elif module == "slowapi":
                __import__("slowapi")
            else:
                __import__(module)
            print(f"   ✅ {module}")
        except ImportError:
            print(f"   ❌ {module} 未安装")
            missing.append(module)
    
    if missing:
        print(f"\n   ⚠️  缺少依赖: {', '.join(missing)}")
        print("   💡 运行: uv sync")
        return False
    return True

def check_env_file():
    """检查.env文件"""
    print("3. 检查.env文件...")
    env_file = project_root / ".env"
    if env_file.exists():
        print("   ✅ .env文件存在")
        return True
    else:
        print("   ❌ .env文件不存在")
        print("   💡 运行: cp env.example .env")
        return False

def check_database_config():
    """检查数据库配置"""
    print("4. 检查数据库配置...")
    from dotenv import load_dotenv
    load_dotenv()
    
    db_type = os.getenv("AINOVEL_DATABASE_TYPE", "postgresql")
    print(f"   数据库类型: {db_type}")
    
    if db_type == "postgresql":
        server = os.getenv("AINOVEL_POSTGRES_SERVER", "localhost")
        user = os.getenv("AINOVEL_POSTGRES_USER", "ainovel_auth")
        db = os.getenv("AINOVEL_POSTGRES_DB", "ainovel_auth")
        print(f"   PostgreSQL服务器: {server}")
        print(f"   数据库: {db}")
        print(f"   用户: {user}")
        
        # 检查Docker容器
        import subprocess
        try:
            result = subprocess.run(
                ["docker", "ps", "--format", "{{.Names}}"],
                capture_output=True,
                text=True,
                timeout=5
            )
            containers = result.stdout.strip().split("\n")
            postgres_container = os.getenv("POSTGRES_CONTAINER_NAME", "ainovel-auth-postgres")
            if postgres_container in containers:
                print(f"   ✅ PostgreSQL容器正在运行: {postgres_container}")
            else:
                print(f"   ⚠️  PostgreSQL容器未运行: {postgres_container}")
                print("   💡 运行: ./start.sh 或 docker-compose up -d postgres")
        except Exception as e:
            print(f"   ⚠️  无法检查Docker容器: {e}")
    
    return True

def check_imports():
    """检查模块导入"""
    print("5. 检查模块导入...")
    try:
        from app.main import app
        print("   ✅ 所有模块导入成功")
        return True
    except Exception as e:
        print(f"   ❌ 导入失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def check_rsa_keys():
    """检查RSA密钥配置"""
    print("6. 检查RSA密钥配置...")
    from dotenv import load_dotenv
    load_dotenv()
    
    algorithm = os.getenv("AINOVEL_ALGORITHM", "RS256")
    print(f"   算法: {algorithm}")
    
    if algorithm == "RS256":
        try:
            from app.core.settings import PRIVATE_KEY_PATH, PUBLIC_KEY_PATH, RSA_KEYS_DIR
            print(f"   密钥目录: {RSA_KEYS_DIR}")
            print(f"   私钥路径: {PRIVATE_KEY_PATH}")
            print(f"   公钥路径: {PUBLIC_KEY_PATH}")
            
            # 检查密钥文件
            if os.path.exists(PRIVATE_KEY_PATH):
                print("   ✅ 私钥文件存在")
            else:
                print("   ℹ️  私钥文件不存在（启动时会自动生成）")
            
            if os.path.exists(PUBLIC_KEY_PATH):
                print("   ✅ 公钥文件存在")
            else:
                print("   ℹ️  公钥文件不存在（启动时会自动生成）")
            
            return True
        except Exception as e:
            print(f"   ⚠️  检查密钥配置失败: {e}")
            return False
    else:
        print("   ℹ️  使用HS256算法，不需要RSA密钥")
        return True

def check_port():
    """检查端口占用"""
    print("7. 检查端口占用...")
    port = 8887
    try:
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        result = sock.connect_ex(('localhost', port))
        sock.close()
        
        if result == 0:
            print(f"   ⚠️  端口 {port} 已被占用")
            print(f"   💡 运行: lsof -ti:{port} | xargs kill -9")
            return False
        else:
            print(f"   ✅ 端口 {port} 可用")
            return True
    except Exception as e:
        print(f"   ⚠️  无法检查端口: {e}")
        return True

def main():
    """主函数"""
    print("=" * 60)
    print("Auth-Service 启动问题诊断")
    print("=" * 60)
    print()
    
    results = []
    
    results.append(("Python版本", check_python_version()))
    results.append(("依赖检查", check_dependencies()))
    results.append(("环境文件", check_env_file()))
    results.append(("数据库配置", check_database_config()))
    results.append(("RSA密钥配置", check_rsa_keys()))
    results.append(("模块导入", check_imports()))
    results.append(("端口检查", check_port()))
    
    print()
    print("=" * 60)
    print("诊断结果汇总")
    print("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{name}: {status}")
    
    print()
    print(f"总计: {passed}/{total} 通过")
    
    if passed == total:
        print("\n✅ 所有检查通过！可以正常启动服务")
        print("💡 运行: ./start.sh 或 uv run uvicorn app.main:app --host 0.0.0.0 --port 8887")
        return 0
    else:
        print("\n⚠️  发现问题，请根据上述提示修复")
        return 1

if __name__ == "__main__":
    sys.exit(main())






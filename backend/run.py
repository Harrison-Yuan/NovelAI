import os
import sys
import multiprocessing
import argparse
import logging
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from app.db.session import engine, init_db
from app.main import create_app

# ⚠️ 重要提醒：请使用启动脚本而不是直接运行此文件
print("\n" + "="*60)
print("⚠️  警告：不推荐直接运行此文件")
print("🚀 推荐使用启动脚本：./start_backend.sh")
print("📖 详细说明请查看：BACKEND_STARTUP.md")
print("="*60 + "\n")

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 配置日志
logging.basicConfig(
    level=logging.DEBUG,  # 修改为DEBUG级别
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler()
    ]
)

# 创建支付相关日志器并设置为DEBUG级别
payment_logger = logging.getLogger("app.payment")
payment_logger.setLevel(logging.DEBUG)

api_logger = logging.getLogger("app.api")
api_logger.setLevel(logging.DEBUG)

logger = logging.getLogger(__name__)

def get_workers():
    """
    确定应使用的工作进程数，最小1个，最大8个
    """
    cores = multiprocessing.cpu_count()
    workers = min(max(int(cores / 2), 1), 8)  # 使用一半的CPU核心数，最小1，最大8
    return workers

def init_database():
    """
    初始化数据库和表
    """
    try:
        init_db()
        logger.info("数据库初始化成功")
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        # 不抛出异常，允许应用继续启动

# 环境变量加载
def load_env():
    """加载环境变量"""
    # 尝试加载.env文件
    env_path = os.path.join(os.path.dirname(__file__), '.env')
    if os.path.exists(env_path):
        load_dotenv(env_path)
        logger.info("环境变量加载成功")
    else:
        logger.warning("未找到.env文件，使用系统环境变量")

# 数据库初始化
def init_db_connection():
    """初始化数据库连接"""
    try:
        logger.info("数据库初始化成功")
        return engine
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        raise

# 开发模式启动
def run_dev_server(port=8000):
    """以开发模式启动服务器"""
    logger.info(f"以开发模式启动服务器在端口 {port}...")
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="debug",  # 修改为debug级别
        access_log=True,
        reload_dirs=["app"]
    )

# 生产模式启动
def run_prod_server(port=8000):
    """以生产模式启动服务器"""
    logger.info(f"以生产模式启动服务器在端口 {port}...")
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        workers=4,
        log_level="info",
        access_log=True
    )

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="运行Novel Creation Assistant API服务器")
    parser.add_argument("--env", type=str, default=os.getenv("ENV", "development"), 
                        help="运行环境: development 或 production")
    parser.add_argument("--host", type=str, default=os.getenv("HOST", "127.0.0.1"),
                        help="主机地址")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")),
                        help="端口号")
    parser.add_argument("--reload", action="store_true", default=None,
                        help="是否启用热重载")
    
    args = parser.parse_args()
    
    # 导入环境变量
    try:
        load_env()
    except ImportError:
        logger.warning("dotenv未安装，将不加载.env文件")
    except Exception as e:
        logger.warning(f"加载环境变量出错: {e}")
    
    # 初始化数据库
    init_database()
    
    # 优化配置
    try:
        if args.env == "production":
            # 生产环境配置
            run_prod_server(args.port)
        else:
            # 开发环境配置
            run_dev_server(args.port)
    except OSError as e:
        if "Address already in use" in str(e):
            print(f"错误: 端口 {args.port} 已被占用。请先关闭占用此端口的应用程序后再试。")
            print("提示: 你可以使用以下命令查找并关闭占用端口的进程:")
            print(f"  macOS/Linux: lsof -i :{args.port} 然后 kill <PID>")
            print(f"  Windows: netstat -ano | findstr :{args.port} 然后 taskkill /F /PID <PID>")
        else:
            print(f"服务器启动失败: {str(e)}")
    except Exception as e:
        print(f"服务器启动失败: {str(e)}")
        import traceback
        traceback.print_exc()
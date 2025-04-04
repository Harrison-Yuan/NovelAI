import os
import sys
import multiprocessing
import argparse
import logging
import uvicorn

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("app.log")
    ]
)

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
        from app.db.session import init_db
        init_db()
        logger.info("数据库初始化成功")
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        # 不抛出异常，允许应用继续启动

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
        from dotenv import load_dotenv
        load_dotenv()
        logger.info("环境变量加载成功")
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
            logger.info(f"以生产模式启动服务器在端口 {args.port}...")
            uvicorn.run(
                "app.main:app",
                host="0.0.0.0",  # 生产环境监听所有网络接口
                port=args.port,
                workers=get_workers(),
                log_level="warning",  # 减少日志输出
                limit_concurrency=200,  # 限制并发请求数
                limit_max_requests=2000,  # 处理2000请求后重启worker
                timeout_keep_alive=5,  # 减少连接保持时间
                access_log=False  # 禁用访问日志减少IO
            )
        else:
            # 开发环境配置
            logger.info(f"以开发模式启动服务器在端口 {args.port}...")
            reload_dirs = ["app"] if args.reload or args.reload is None else None
            uvicorn.run(
                "app.main:app",
                host=args.host,
                port=args.port,
                reload=args.reload if args.reload is not None else True,  # 默认启用热重载
                reload_dirs=reload_dirs,
                log_level="info",
                reload_delay=1.0  # 增加延时，减少重载太频繁占用CPU
            )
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
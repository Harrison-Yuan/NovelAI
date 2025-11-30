"""
AINovel 用户鉴权微服务 - 独立的用户认证服务
使用 6 位 UUID 作为用户 ID
"""
from typing import List
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
import json

from app.api.router import api_router
from app.core.settings import (
    PROJECT_NAME, DESCRIPTION, VERSION, API_V1_STR, 
    CORS_ORIGINS, CORS_ALLOW_METHODS, CORS_ALLOW_HEADERS, 
    CORS_ALLOW_CREDENTIALS, CORS_EXPOSE_HEADERS,
    DEBUG, ENV
)
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# 导入数据库模型以确保在启动时加载
from app.db.session import engine
from app.models import Base, User
from app.middlewares.security_middleware import SecurityMiddleware

# 导入异常处理器
from app.core.exceptions import setup_exception_handlers

# 导入日志配置
from app.core.logging_config import setup_logging, get_logger

# 初始化日志系统
setup_logging()
logger = get_logger(__name__)

# 确保数据库表存在
def setup_db():
    """设置数据库，确保所有表存在"""
    try:
        logger.info("检查数据库连接...")
        # 测试数据库连接（SQLAlchemy 2.0+ 需要使用 text()）
        from sqlalchemy import text
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("✓ 数据库连接成功")
        
        logger.info("创建数据库表...")
        Base.metadata.create_all(bind=engine)
        logger.info("✓ 数据库表创建完成")
        
        # 验证表是否创建
        from sqlalchemy import inspect
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        logger.info(f"已创建的表: {', '.join(tables) if tables else '无'}")
    except Exception as e:
        logger.error(f"✗ 数据库初始化失败: {e}")
        logger.error("请检查：")
        logger.error("  1. 数据库服务是否运行")
        logger.error("  2. 数据库配置是否正确（.env 文件）")
        logger.error("  3. 数据库和用户是否已创建")
        logger.error("  4. 运行初始化脚本: bash scripts/init_database.sh")
        # 在生产环境中，不抛出异常，让应用继续运行（可能数据库稍后可用）
        if ENV == "production":
            logger.warning("生产环境：继续启动，但数据库功能可能不可用")
        else:
            raise

# 请求体解析中间件
class RequestBodyMiddleware(BaseHTTPMiddleware):
    """解析请求体并将其添加到request.state.body中"""
    
    async def dispatch(self, request: Request, call_next):
        """处理请求并解析请求体"""
        # 只处理POST请求，且Content-Type为application/json
        if request.method == "POST":
            content_type = request.headers.get("content-type", "")
            
            # 只解析 JSON 请求，跳过 multipart/form-data 和其他类型
            if "application/json" in content_type:
                try:
                    # 读取请求体
                    body_bytes = await request.body()
                    if body_bytes:
                        # 尝试解析为JSON
                        body_str = body_bytes.decode()
                        body = json.loads(body_str)
                        # 将解析后的请求体存储在request.state中
                        request.state.json_body = body
                        logger.debug(f"已解析请求体: {body}")
                except Exception as e:
                    logger.error(f"解析JSON请求体失败: {str(e)}")
                    # 继续处理请求，即使解析失败
        
        # 调用下一个中间件或路由处理程序
        response = await call_next(request)
        return response

def create_app() -> FastAPI:
    """创建FastAPI应用实例"""
    
    # 初始化FastAPI应用
    app = FastAPI(
        title=PROJECT_NAME,
        description=DESCRIPTION,
        version=VERSION,
        docs_url="/docs" if ENV == "development" else None,
        redoc_url="/redoc" if ENV == "development" else None,
    )
    
    # 初始化速率限制器
    limiter = Limiter(key_func=get_remote_address)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    
    # 设置异常处理器
    setup_exception_handlers(app)
    
    # 添加安全防护中间件
    app.add_middleware(SecurityMiddleware)
    
    # 添加请求体解析中间件
    app.add_middleware(RequestBodyMiddleware)
    
    # 添加CORS中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=CORS_ALLOW_CREDENTIALS,
        allow_methods=CORS_ALLOW_METHODS,
        allow_headers=CORS_ALLOW_HEADERS,
        expose_headers=CORS_EXPOSE_HEADERS,
        max_age=86400,
    )
    
    # 注册API路由
    app.include_router(api_router, prefix=API_V1_STR)
    
    @app.get("/")
    async def root():
        """应用根路径响应"""
        return {
            "name": PROJECT_NAME,
            "version": VERSION,
            "message": "AINovel Authentication Service",
        }
    
    @app.get("/health")
    async def health_check():
        """健康检查端点"""
        return {"status": "ok", "version": VERSION}
    
    # 添加应用启动事件
    @app.on_event("startup")
    async def startup_event():
        """应用启动时执行的操作"""
        logger.info(f"应用启动中，环境：{ENV}")
        setup_db()
        logger.info("应用启动完成")
    
    # 添加应用关闭事件
    @app.on_event("shutdown")
    async def shutdown_event():
        """应用关闭时执行的操作"""
        logger.info("应用关闭中...")
        logger.info("应用关闭完成")
    
    return app

# 创建应用实例
app = create_app()

if __name__ == "__main__":
    import uvicorn
    import sys
    
    # 解析命令行参数
    host = "0.0.0.0"
    port = 8887
    reload = False
    
    # 简单的参数解析
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--host" and i + 1 < len(args):
            host = args[i + 1]
            i += 2
        elif args[i] == "--port" and i + 1 < len(args):
            port = int(args[i + 1])
            i += 2
        elif args[i] == "--reload":
            reload = True
            i += 1
        else:
            i += 1
    
    uvicorn.run("app.main:app", host=host, port=port, reload=reload)


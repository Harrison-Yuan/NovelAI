from typing import List
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
import json

from app.api.router import api_router
# 从新的设置模块导入配置
from app.core.settings import (
    PROJECT_NAME, DESCRIPTION, VERSION, API_V1_STR, 
    CORS_ORIGINS, CORS_ALLOW_METHODS, CORS_ALLOW_HEADERS, 
    CORS_ALLOW_CREDENTIALS, CORS_EXPOSE_HEADERS,
    DEBUG, ENV
)

# 导入数据库模型以确保在启动时加载
from app.db.session import engine
from app.models import Base, User, Work  # 从models.py导入Base和模型
from app.middlewares.audit_middleware import AuditMiddleware
from app.middlewares.security_middleware import SecurityMiddleware

# 导入新的异常处理器
from app.core.exceptions import setup_exception_handlers

# 导入日志配置
from app.core.logging_config import setup_logging, get_logger

# 导入 LangSmith 配置
from app.core.langsmith_config import init_langsmith

# 初始化日志系统
setup_logging()
logger = get_logger(__name__)

# 初始化 LangSmith 追踪
init_langsmith()

# 确保数据库表存在
def setup_db():
    """设置数据库，确保所有表存在"""
    if ENV == "development":
        logger.info("创建数据库表...")
        Base.metadata.create_all(bind=engine)
        logger.info("数据库表创建完成")

# 自定义中间件处理CORS
class CORSHeaderMiddleware(BaseHTTPMiddleware):
    """自定义CORS头中间件，确保CORS头设置正确"""
    
    async def dispatch(self, request: Request, call_next) -> Response:
        """处理请求并设置CORS头"""
        # 调用下一个中间件或路由处理程序
        response = await call_next(request)
        
        # 从请求中获取Origin头
        origin = request.headers.get("origin")
        
        # 如果Origin头存在且在允许的源列表中，则设置具体的Origin
        if origin and origin in CORS_ORIGINS:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true" if CORS_ALLOW_CREDENTIALS else "false"
            
            # 如果是预检请求，设置额外的头
            if request.method == "OPTIONS":
                response.headers["Access-Control-Allow-Methods"] = ", ".join(CORS_ALLOW_METHODS) if isinstance(CORS_ALLOW_METHODS, list) else CORS_ALLOW_METHODS
                response.headers["Access-Control-Allow-Headers"] = ", ".join(CORS_ALLOW_HEADERS) if isinstance(CORS_ALLOW_HEADERS, list) else CORS_ALLOW_HEADERS
                response.headers["Access-Control-Max-Age"] = "86400"  # 24小时缓存预检结果
                
        return response

# 请求体解析中间件
class RequestBodyMiddleware(BaseHTTPMiddleware):
    """解析请求体并将其添加到request.state.body中"""
    
    async def dispatch(self, request: Request, call_next) -> Response:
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
        docs_url="/docs" if ENV == "development" else None,  # 仅在开发环境启用文档
        redoc_url="/redoc" if ENV == "development" else None,  # 仅在开发环境启用ReDoc
    )
    
    # 设置异常处理器 - 必须在其他设置之前
    setup_exception_handlers(app)
    
    # 添加安全防护中间件 - 应该在请求处理的最前面
    app.add_middleware(SecurityMiddleware)
    
    # 添加请求体解析中间件
    app.add_middleware(RequestBodyMiddleware)
    
    # 添加自定义CORS中间件
    app.add_middleware(CORSHeaderMiddleware)
    
    # 添加审计日志中间件
    app.add_middleware(
        AuditMiddleware,
        exclude_paths=["/docs", "/redoc", "/openapi.json", "/health"],
        include_response=False
    )
    
    # 添加FastAPI的CORS中间件作为备份
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,  # 使用明确的源列表，不用通配符*
        allow_credentials=CORS_ALLOW_CREDENTIALS,
        allow_methods=CORS_ALLOW_METHODS,
        allow_headers=CORS_ALLOW_HEADERS,
        expose_headers=CORS_EXPOSE_HEADERS,
        max_age=86400,  # 24小时缓存预检结果
    )
    
    # 注册API路由
    app.include_router(api_router, prefix=API_V1_STR)
    
    @app.get("/")
    async def root():
        """应用根路径响应"""
        return {
            "name": PROJECT_NAME,
            "version": VERSION,
            "message": "Welcome to Novel Creation Assistant API",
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
        # 预热HTTP客户端连接池
        from app.core.http_client import get_http_manager
        http_manager = get_http_manager()
        logger.info("HTTP客户端管理器已初始化")
        
        # 启动异步任务服务
        from app.services.async_task_service import get_async_task_service
        async_task_service = get_async_task_service()
        await async_task_service.start()
        logger.info("异步任务服务已启动")
        
        # 初始化 Faiss 本地搜索服务 - Cursor 方案
        try:
            from app.services.search.faiss_local_search import get_faiss_search
            faiss_search = await get_faiss_search()
            logger.info("✅ Faiss 搜索服务初始化成功")
            
            # 初始化索引清理服务（启动定期清理任务）
            from app.services.search.index_cleanup_service import get_cleanup_service
            from app.db.session import SessionLocal
            
            db = SessionLocal()
            try:
                cleanup_service = await get_cleanup_service(db, faiss_search)
                logger.info("✅ 索引清理服务已启动（每天凌晨3点自动清理）")
                
                # 启动时执行一次一致性检查（不清理）
                report = await cleanup_service.verify_index_consistency()
                if not report["consistent"]:
                    orphan_count = len(report['orphan_indexes'])
                    missing_count = len(report['missing_indexes'])
                    
                    logger.warning(
                        f"⚠️  索引数据不一致：\n"
                        f"   孤立索引: {orphan_count} 个（索引存在但章节已删除）\n"
                        f"   缺失索引: {missing_count} 个（章节存在但未索引）\n"
                        f"   建议执行清理：POST /api/index-management/cleanup/all"
                    )
                    
                    # 如果孤立索引过多（超过100个），自动清理
                    if orphan_count > 100:
                        logger.info(f"🔄 检测到大量孤立索引（{orphan_count}个），开始自动清理...")
                        try:
                            stats = await cleanup_service.cleanup_all()
                            logger.info(
                                f"✅ 自动清理完成：\n"
                                f"   清理孤立章节索引: {stats['orphan_chapters']} 个\n"
                                f"   清理孤立作品索引: {stats['orphan_works']} 个\n"
                                f"   总计清理: {stats['total_cleaned']} 个"
                            )
                        except Exception as e:
                            logger.error(f"❌ 自动清理失败: {str(e)}")
                
                # 初始化统一索引协调器
                try:
                    from app.services.search.unified_index_coordinator import get_unified_index_coordinator
                    coordinator = await get_unified_index_coordinator()
                    logger.info("✅ 统一索引协调器已初始化")
                except Exception as e:
                    logger.warning(f"⚠️ 统一索引协调器初始化失败: {str(e)}")
                    
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"❌ 服务初始化失败: {str(e)}")
        
        # 初始化 Cursor-like 索引器
        try:
            from app.services.search.cursor_like_indexer import get_cursor_like_indexer
            cursor_indexer = await get_cursor_like_indexer()
            logger.info("Cursor-like 索引器已初始化")
        except Exception as e:
            logger.warning(f"Cursor-like 索引器初始化失败: {e}")
        
        # 初始化角色索引服务
        try:
            from app.services.search.character_index_service import get_character_index_service
            character_index = get_character_index_service()
            await character_index.initialize()
            logger.info("✅ 角色索引服务已初始化")
        except Exception as e:
            logger.warning(f"⚠️ 角色索引服务初始化失败: {e}")
        
        # 初始化角色关系网索引服务
        try:
            from app.services.search.character_relationship_index_service import get_relationship_index_service
            relationship_index = get_relationship_index_service()
            await relationship_index.initialize()
            logger.info("✅ 角色关系网索引服务已初始化")
        except Exception as e:
            logger.warning(f"⚠️ 角色关系网索引服务初始化失败: {e}")
        
        # 初始化设定（世界观）索引服务
        try:
            from app.services.search.worldbuilding_index_service import get_worldbuilding_index_service
            worldbuilding_index = await get_worldbuilding_index_service()
            if worldbuilding_index:
                logger.info("✅ 世界观索引服务已初始化")
            else:
                logger.warning("⚠️ 世界观索引服务初始化失败")
        except Exception as e:
            logger.warning(f"⚠️ 世界观索引服务初始化失败: {e}")
        
        logger.info("应用启动完成")
    
    # 添加应用关闭事件
    @app.on_event("shutdown")
    async def shutdown_event():
        """应用关闭时执行的操作"""
        logger.info("应用关闭中...")
        
        # 停止异步任务服务
        from app.services.async_task_service import get_async_task_service
        async_task_service = get_async_task_service()
        await async_task_service.stop()
        logger.info("异步任务服务已停止")
        
        # 清理 Cursor-like 索引器
        try:
            from app.services.search.cursor_like_indexer import get_cursor_like_indexer
            cursor_indexer = await get_cursor_like_indexer()
            await cursor_indexer.close()
            logger.info("Cursor-like 索引器已关闭")
        except Exception as e:
            logger.warning(f"Cursor-like 索引器关闭失败: {e}")
        
        # 清理HTTP客户端连接池
        from app.core.http_client import cleanup_http_manager
        await cleanup_http_manager()
        logger.info("应用关闭完成")
    
    return app

# 创建应用实例
app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
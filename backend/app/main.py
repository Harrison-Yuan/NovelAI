from typing import Optional
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
import json

from app.api.router import api_router, build_gateway_router
from app.api.endpoints.auth import page_router as auth_page_router
# 从新的设置模块导入配置
from app.core.settings import (
    PROJECT_NAME, DESCRIPTION, VERSION, API_V1_STR, 
    CORS_ORIGINS, CORS_ALLOW_METHODS, CORS_ALLOW_HEADERS, 
    CORS_ALLOW_CREDENTIALS, CORS_EXPOSE_HEADERS,
    ENV, ROLE, SERVER_PORT, USER_DATA_DIR
)

# 导入数据库模型以确保在启动时加载
from app.db.session import engine
from app.models import Base  # 从models.py导入Base和模型
from app.middlewares.audit_middleware import AuditMiddleware
from app.middlewares.security_middleware import SecurityMiddleware

# 导入新的异常处理器
from app.core.exceptions import setup_exception_handlers

# 用户数据目录的唯一入口：启动期验证可写（见 startup_event）
from app.core.paths import PROJECTS_ROOT, UserDataDirError, ensure_user_data_dirs

# 导入日志配置
from app.core.logging_config import setup_logging, get_logger

# 初始化日志系统
setup_logging()
logger = get_logger(__name__)

# 这里原先有一行 `init_langsmith()`：LangSmith 追踪整条通路已删（v4.6）。
# 删的理由不是"它把数据送出去了"，而是**它什么都送不出去**：全仓没有一个 `langchain`/`langgraph`
# 的 import（`app/langgraph_agent/` 是自研 agent），所以 `get_current_run_tree()` 恒为 None，
# 没有一次调用被追踪过。一条永远打印"✅ 追踪已启用"却零可观测性的通路，唯一的实际作用是
# 让读代码的人（和上一轮的我）以为这里有一套追踪——它甚至被写进过隐私政策的第三方清单。
# 真要接追踪的前提是：先有 LangChain 运行时，或换成显式的埋点（那是 L1-5 错误上报那一格）。

# 确保数据库表存在
def setup_db():
    """设置数据库，确保所有表存在（幂等：仅创建缺失表，不影响已有表）"""
    # 无条件执行：桌面端由 backend-manager 以 ENV=dev 启动，也必须能自动建表
    try:
        logger.info("创建数据库表（缺失表）...")
        Base.metadata.create_all(bind=engine)
        # 幂等补列：create_all 不修改已有表，新增列需显式 ALTER
        # （微信扫码会话 mode 字段：login 登录 / bind 绑定）
        from sqlalchemy import inspect, text
        inspector = inspect(engine)
        if "wechat_login_sessions" in inspector.get_table_names():
            cols = {c["name"] for c in inspector.get_columns("wechat_login_sessions")}
            if "mode" not in cols:
                with engine.begin() as conn:
                    conn.execute(text(
                        "ALTER TABLE wechat_login_sessions ADD COLUMN mode VARCHAR(8) DEFAULT 'login'"
                    ))
                logger.info("已为 wechat_login_sessions 补充 mode 列")
        # 本地模式先播种那个镜像用户：不播种，"谁来鉴权"这件事就落在每个请求的依赖里，
        # 而它是先查后插 —— 开机那一瞬的并发请求会撞在 users.email 的 UNIQUE 索引上，
        # 撞上的那一个直接把 POST /api/project/open 变成 500（作品打不开）。
        if ENV == "development":
            from app.api.deps import ensure_local_user
            from app.db.session import SessionLocal

            seed_db = SessionLocal()
            try:
                ensure_local_user(seed_db)
            finally:
                seed_db.close()
        logger.info("数据库表检查完成")
    except Exception as e:
        logger.warning(f"数据库建表检查失败: {e}")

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
    
    def _receive_factory(self, body_bytes: bytes):
        """创建请求体接收函数工厂，用于重置请求体"""
        _consumed = False  # 标记是否已消费，防止无限循环
        
        async def receive():
            nonlocal _consumed
            if _consumed:
                # 已经消费过，返回空数据表示结束
                return {"type": "http.request", "body": b""}
            _consumed = True
            # 返回数据并标记没有更多数据
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return receive
    
    async def dispatch(self, request: Request, call_next) -> Response:
        """处理请求并解析请求体"""
        # 只处理POST/PUT/PATCH请求，且Content-Type为application/json
        if request.method in ["POST", "PUT", "PATCH"]:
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
                        # 重置请求体，使其可以再次被读取
                        request._receive = self._receive_factory(body_bytes)
                except Exception as e:
                    logger.debug(f"解析JSON请求体失败: {str(e)}")
                    # 继续处理请求，即使解析失败
        
        # 调用下一个中间件或路由处理程序
        response = await call_next(request)
        return response

def routers_for_role(role: str) -> tuple[tuple[APIRouter, Optional[str]], ...]:
    """角色 → 该挂的路由（前缀为 None 表示不带 `/api` 前缀）。

    判断下沉成纯函数的理由：两种角色的路由面是**一次拼出来的**，写在这里就能直接对拍，
    不需要真起进程。网关角色拿到的是白名单（`router.py:GATEWAY_ROUTERS`），
    不是"全集减去几条"——少挂只是功能缺失，多挂是平台持有 key 的那个进程被人碰到。

    设备授权网页（`/device`）跟着桌面端：它是本机后端拉起浏览器用的，不属于网关。
    """
    if role == "gateway":
        return ((build_gateway_router(), API_V1_STR),)
    return ((api_router, API_V1_STR), (auth_page_router, None))


def should_load_local_tools(role: str) -> bool:
    """网关一个本地工具都不装。

    互斥不能只裁路由：装上工具就等于"这个进程能读写作品目录"在代码里成了事实，
    只是暂时没有入口——下一个加路由的人会当它可用。
    """
    return role != "gateway"


def gateway_needs_real_auth(role: str, env: str) -> bool:
    """这个组合必须拒绝启动：网关角色 + 开发态鉴权短路。

    `ENV=development` 下 `_verify_token` 是"Bearer 后面有东西就算登录"
    （`deps.py:112-113`，映射到本地镜像用户）。桌面端这么跑是本机单用户的既定形态，
    但**同一个进程持有平台的厂商 key** 时，它意味着：任何能连到这个端口的人——
    或任何在本机起起来的其它进程——都能白拿额度，而账单落在运营方头上。
    L0-3 会给出真正的验签路径；在那之前，网关就是不许以开发态起来。
    """
    return role == "gateway" and env == "development"


def create_app() -> FastAPI:
    """创建FastAPI应用实例"""

    # 网关角色 + 开发态鉴权短路 = 任何 Bearer 都能刷平台账户 ⇒ 拒绝起来，而不是打个 warning。
    # 这一条是 L0-3（真实验签）落地之前的临时闸门：它把"忘了配 ENV"变成"起不来"，
    # 而另一种选择是让一个能白拿额度的端口安静地跑着。
    if gateway_needs_real_auth(ROLE, ENV):
        raise RuntimeError(
            "gateway 角色不许在 ENV=development 下启动：该环境下任何 Bearer 都会被"
            "当成已登录（deps.py 的存在即信任短路），而这个进程持有平台的厂商 key。"
            "请以 ENV=production 启动，或先实现 L0-3 的真实验签路径。"
        )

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

    # 这里原来还有一层 `CredentialBindingMiddleware`（把 `Authorization` 绑进执行段，
    # 好让出网点把它递给网关）。BYOK（清单 v3.0 改判决策①）之后桌面出网要的是
    # **用户自己配的模型 key**，不是"这次运行是谁"，那条通路整体退役（见 `app/core/gateway.py`）。
    
    # 🔥 暂时禁用RequestBodyMiddleware - 会导致 "Unexpected message received: http.request" 错误
    # 这是BaseHTTPMiddleware的已知问题,FastAPI已经可以很好地处理请求体
    # app.add_middleware(RequestBodyMiddleware)
    
    # 禁用自定义CORS中间件（会导致500错误时没有CORS头）
    # app.add_middleware(CORSHeaderMiddleware)
    
    # 添加审计日志中间件
    # 排除认证相关路径，避免未认证请求的审计日志
    app.add_middleware(
        AuditMiddleware,
        exclude_paths=[
            "/docs", "/redoc", "/openapi.json", "/health",
            "/api/v1/users/login", "/api/v1/users/register",
            "/api/v1/users/forgot-password", "/api/v1/users/verify-email",
            "/api/v1/users/refresh", "/api/v1/users/wechat",
            "/api/auth/wechat"  # 微信扫码登录（qrcode/callback/status）
        ],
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
    
    # 注册API路由：**角色决定路由面**（判据见 routers_for_role，白名单见 router.py:GATEWAY_ROUTERS）
    for router, prefix in routers_for_role(ROLE):
        if prefix:
            app.include_router(router, prefix=prefix)
        else:
            app.include_router(router)
    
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
        # 静默启动，只在有问题时输出

        # 数据目录先验证再谈建表：目录不可写时，后面的 mkdir / SQLite 会以各种
        # 难懂的形式失败（WinError 5、"database is locked"、500 "数据库操作失败"），
        # 用户看到的却只是"新建作品失败"。这里一次性把话说清楚。
        try:
            ensure_user_data_dirs()
        except UserDataDirError as exc:
            logger.error(f"❌ 启动中止：{exc}")
            raise
        logger.info(f"📂 用户数据目录: {USER_DATA_DIR}")
        logger.info(f"📚 作品目录: {PROJECTS_ROOT}")

        setup_db()
        
        # 预热HTTP客户端连接池
        from app.core.http_client import get_http_manager
        http_manager = get_http_manager()
        
        # Qwen 服务已配置（懒加载）

        # 检索侧没有任何需要预热的东西：唯一的检索是章节正文关键词匹配（逐章扫盘，
        # 无常驻索引），L1 实体向量库那条死通道已摘除。


    # ❌ 已移除: 统一抽象索引中枢初始化(第250-258行)
    # 现在使用双通道提取系统替代
    
    # Cognee已移除，使用LangGraph原生记忆管理
    # try:
    #     from app.services.cognee_client import validate_cognee_config
    #     is_valid = validate_cognee_config()
    #     if not is_valid:
    #         logger.warning("⚠️ Cognee 配置无效，记忆功能将不可用")
    # except Exception as e:
    #     logger.warning(f"⚠️ Cognee 配置验证失败: {e}")

        
        # 全局索引服务已移除，只保留双通道索引
        # 双通道索引会在需要时自动初始化
        
        # 🔥 使用统一的工具加载器（兼容旧系统 + 新架构）
        # 不套 try/except：工具一个都没装上时，Agent 依然会正常应答，只是每个落盘动作
        # 都失败——这是最难查的静默降级（2026-10-13 实测：冻结产物里 app/tools 目录
        # 不存在，扫描抛 FileNotFoundError，被这段原来的 try 咽掉，日志只留一句
        # "工具加载失败"，然后照样打"应用启动完成"）。
        # auto_load_tools 现在自己抛 RuntimeError，让它把启动打断。
        #
        # 网关角色**一个本地工具都不装**（判据见 should_load_local_tools）：
        # 互斥不能只裁路由——装上就等于"这个进程能读写作品目录"在代码里成了事实，
        # 只是暂时没有入口。
        if should_load_local_tools(ROLE):
            from app.tools.loader import auto_load_tools
            tool_count = auto_load_tools()
            logger.info(f"✅ 工具系统初始化完成，共加载 {tool_count} 个工具")

            # 🔥 能力表与工具面必须严丝合缝（启动期不变量，不在每次渲染时判）。
            # 不套 try/except，与上面那条工具装载同一个立场：这条检查的存在理由就是
            # "提示词广告了一个调不动的东西"——而那件事静默发生时，症状是 agent 答非所问，
            # 是最难查的一种降级。工具名与 `prompts/capabilities/*.json` 里声明的名字
            # 对不上（幽灵），或注册了却没有任何一条能力引导模型去用它（孤儿），都在这里打断启动。
            from app.prompt_registry import get_prompt_registry
            from app.tools.registry import get_tool_registry

            get_prompt_registry().validate_capability_surface(
                {t.name for t in get_tool_registry().list_tools() if t.function}
            )
            logger.info("✅ 能力面校验通过：能力声明的工具 = 注册表装载的工具")
        else:
            logger.info("gateway 角色：跳过本地工具装配（网关不碰作品目录）")

        # 🔥 jobs 业务任务注册（chapter_audit 等 + 完成通知联动）
        try:
            from app.services.job_handlers import register_job_handlers
            register_job_handlers()
        except Exception as e:
            logger.warning(f"⚠️ jobs 业务任务注册失败: {e}")
        
        logger.info("应用启动完成")
    
    # 添加应用关闭事件
    @app.on_event("shutdown")
    async def shutdown_event():
        """应用关闭时执行的操作"""
        """应用关闭时执行"""
        logger.info("应用正在关闭...")
        
        # 清理HTTP客户端连接池
        from app.core.http_client import cleanup_http_manager
        await cleanup_http_manager()
        logger.info("应用关闭完成")
    
    return app

# 创建应用实例
app = create_app()

if __name__ == "__main__":
    import uvicorn
    import sys
    
    # 解析命令行参数
    host = "127.0.0.1"
    port = SERVER_PORT  # AINOVEL_PORT 控制的默认端口，见 core/settings.py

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
        else:
            i += 1

    # 传**对象**，不传 "app.main:app" 字符串。
    # 字符串形式在冻结产物里必然起不来：PyInstaller 把入口脚本编成 `__main__`，
    # 归档里没有 `app.main` 这个模块名（只有它 import 到的那些子模块），
    # uvicorn 于是打一句 "Error loading ASGI app. Could not import module \"app.main\""
    # 并把真正的 ImportError 咽掉——22MB 的产物一条 `/health` 都不响应，
    # 而源码态永远复现不了（源码态 `app/main.py` 就在磁盘上）。
    # 顺带修掉源码态的重复初始化：`python app/main.py` 原先先在本进程 import 一遍
    # （建出 app + engine + 一堆模块级单例），再让 uvicorn 按字符串**又** import 一遍，
    # 真正对外服务的是第二份，第一份白建。
    # reload 只能配 import 字符串，而它不属于这里：开发态走 start-dev.sh:211 的
    # `uv run uvicorn app.main:app --reload`，本文件 `__main__` 的唯一消费者是打包后的
    # 桌面后端（backend-manager.js:51-63 只传 --host/--port）。所以 `--reload` 一并去掉。
    uvicorn.run(app, host=host, port=port)
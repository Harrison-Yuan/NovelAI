from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes import auth, works, example_error_codes
from app.api.v1.endpoints import users
from app.database import engine
from app.models import Base
from app.middlewares.response_formatter import setup_middlewares
from app.config import settings
import logging

# 配置日志
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)
logger.info("初始化FastAPI应用")

# 创建数据库表
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
)

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],  # 允许的前端域名
    allow_credentials=True,  # 允许携带凭证
    allow_methods=["*"],    # 允许的 HTTP 方法
    allow_headers=["*"],    # 允许的 HTTP 头
)

# 设置响应格式化中间件
setup_middlewares(app)

# 注册路由
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(works.router, prefix="/api/works", tags=["works"])
app.include_router(example_error_codes.router, prefix="/api/examples", tags=["examples"])
app.include_router(users.router, prefix="/api/v1/users", tags=["users"])

@app.get("/")
async def root():
    return {"message": "Welcome to Novel Creation Assistant API"}

# 健康检查
@app.get("/health")
async def health_check():
    return {"status": "ok"} 
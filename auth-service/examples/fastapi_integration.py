"""
FastAPI 服务接入示例
演示如何将 FastAPI 服务接入 AINovel 鉴权系统
"""
from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import JSONResponse
from typing import Optional
import os
from dotenv import load_dotenv

# 方式一：使用 SDK（推荐）
# from ainovel_auth_sdk import create_auth_validator_from_env, TokenUser

# 方式二：直接导入（如果 SDK 在同一仓库）
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from app.middlewares.auth_validator import create_auth_validator_from_env, TokenUser

# 加载环境变量
load_dotenv()

# 创建 FastAPI 应用
app = FastAPI(
    title="My Service",
    description="接入 AINovel 鉴权系统的示例服务",
    version="1.0.0"
)

# 初始化认证验证器
try:
    auth_validator = create_auth_validator_from_env()
    print("✅ 认证验证器初始化成功")
except Exception as e:
    print(f"❌ 认证验证器初始化失败: {e}")
    print("请检查环境变量 AINOVEL_SECRET_KEY 是否设置")
    raise


# ========== 示例路由 ==========

@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "My Service - 已接入 AINovel 鉴权系统",
        "docs": "/docs"
    }


@app.get("/api/public")
async def public_endpoint():
    """公开端点（无需认证）"""
    return {
        "message": "这是公开端点，无需认证即可访问",
        "data": "public data"
    }


@app.get("/api/protected")
async def protected_endpoint(
    current_user: TokenUser = Depends(auth_validator.get_current_user)
):
    """受保护端点（需要认证）"""
    return {
        "message": "这是受保护端点，需要有效的 token",
        "user_id": current_user.id,
        "email": current_user.email,
        "name": current_user.name
    }


@app.get("/api/optional-auth")
async def optional_auth_endpoint(
    current_user: Optional[TokenUser] = Depends(auth_validator.get_optional_current_user)
):
    """可选认证端点（登录用户可看到更多信息）"""
    if current_user:
        return {
            "message": "欢迎回来！",
            "authenticated": True,
            "user_id": current_user.id,
            "premium_content": "这是仅登录用户可见的内容"
        }
    else:
        return {
            "message": "这是公开内容",
            "authenticated": False,
            "content": "这是所有用户可见的内容"
        }


@app.get("/api/user/{user_id}/resources")
async def user_resources(
    user_id: str,
    current_user_id: str = Depends(auth_validator.get_current_user_id)
):
    """用户资源端点（验证用户只能访问自己的资源）"""
    if user_id != current_user_id:
        raise HTTPException(
            status_code=403,
            detail="无权访问其他用户的资源"
        )
    
    return {
        "user_id": user_id,
        "resources": [
            {"id": "1", "name": "Resource 1"},
            {"id": "2", "name": "Resource 2"}
        ]
    }


# ========== 错误处理 ==========

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):
    """HTTP 异常处理器"""
    if exc.status_code == 401:
        return JSONResponse(
            status_code=401,
            content={
                "error": "认证失败",
                "message": "请检查 token 是否有效",
                "code": "AUTH_FAILED"
            }
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail}
    )


if __name__ == "__main__":
    import uvicorn
    
    # 启动服务
    uvicorn.run(
        "fastapi_integration:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )


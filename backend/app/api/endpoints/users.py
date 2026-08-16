from fastapi import APIRouter
from pydantic import BaseModel
from typing import Any, Dict
from datetime import datetime

from app.core.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()

class ApiResponse(BaseModel):
    """标准API响应格式"""
    success: bool
    message: str
    data: Dict = {}
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "操作成功",
                "data": {}
            }
        }
    }

class ErrorResponse(BaseModel):
    """标准错误响应格式"""
    success: bool = False
    message: str
    errors: Dict = {}
    code: int = 400
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": False,
                "message": "操作失败",
                "errors": {},
                "code": 400
            }
        }
    }

# 注意：登录、注册、微信登录等认证端点已由本地自建认证实现（app/api/endpoints/auth.py、wechat_login.py）

@router.get("/test", response_model=ApiResponse)
async def test_endpoint() -> Any:
    """
    测试API是否可以正常访问
    """
    logger.info("API测试端点被访问")
    return ApiResponse(
        success=True,
        message="API测试成功",
        data={"timestamp": str(datetime.now())}
    )

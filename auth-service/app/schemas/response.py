"""
统一的API响应格式定义
所有auth-service的API端点都应使用这些格式
"""
from pydantic import BaseModel
from typing import Any, Dict, Optional

class ApiResponse(BaseModel):
    """标准API成功响应格式"""
    success: bool = True
    message: str
    data: Dict[str, Any] = {}
    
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
    """标准API错误响应格式"""
    success: bool = False
    message: str
    errors: Dict[str, Any] = {}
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


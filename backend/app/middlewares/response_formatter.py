from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
import json
from typing import Any, Dict, Optional, Union

class ResponseFormatterMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        try:
            # 处理请求
            response = await call_next(request)
            
            # 检查是否已经是JSONResponse
            if isinstance(response, JSONResponse):
                # 获取响应内容
                body = response.body
                
                try:
                    # 解析响应内容
                    content = json.loads(body.decode())
                    
                    # 如果响应已经是标准格式，则直接返回，但确保成功响应使用200状态码
                    if content and isinstance(content, dict) and "success" in content:
                        # 如果是成功响应，确保状态码为200
                        if content["success"] and response.status_code != 200:
                            return JSONResponse(
                                status_code=200,
                                content=content
                            )
                        # 如果是错误响应，确保状态码与code一致
                        elif not content["success"] and response.status_code != content["code"]:
                            return JSONResponse(
                                status_code=content["code"],
                                content=content
                            )
                        return response
                    
                    # 标准化成功响应 - 所有成功响应使用200状态码
                    return JSONResponse(
                        status_code=200,
                        content={
                            "success": True,
                            "code": 200,
                            "message": "操作成功",
                            "data": content
                        }
                    )
                except json.JSONDecodeError:
                    # 如果不是有效的JSON，则原样返回
                    return response
            
            # 如果不是JSONResponse，则原样返回
            return response
            
        except Exception as exc:
            # 处理所有未捕获的异常
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "code": 500,
                    "message": f"系统异常: {str(exc)}",
                    "data": None
                }
            )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """处理请求验证错误 - 使用400错误码"""
    errors = exc.errors()
    error_messages = []
    
    for error in errors:
        # 更详细地构建错误信息
        loc = error.get("loc", [])
        loc_str = " > ".join(str(item) for item in loc)
        
        error_messages.append({
            "loc": loc_str,
            "msg": error.get("msg", "")
        })
    
    # 选择第一个错误消息作为主要消息
    main_message = error_messages[0]["msg"] if error_messages else "参数错误"
    
    return JSONResponse(
        status_code=400,
        content={
            "success": False,
            "code": 400,
            "message": main_message,
            "data": None,
            "errors": error_messages
        }
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """处理HTTP异常 - 使用对应的错误码"""
    status_code = exc.status_code
    
    # 将错误消息映射到统一格式
    message = str(exc.detail)
    
    # 默认消息映射
    default_messages = {
        400: "参数错误",
        401: "请先登录",
        403: "权限不足",
        404: "资源不存在",
        409: "资源冲突",
        429: "请求过于频繁",
        500: "系统异常",
        503: "服务不可用"
    }
    
    # 如果没有详细消息，使用默认消息
    if not message or message == "":
        message = default_messages.get(status_code, "操作失败")
    
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "code": status_code,
            "message": message,
            "data": None
        }
    )


def setup_middlewares(app):
    """设置中间件和异常处理器"""
    from fastapi.exceptions import RequestValidationError
    from starlette.exceptions import HTTPException
    
    # 添加响应格式化中间件
    app.add_middleware(ResponseFormatterMiddleware)
    
    # 添加异常处理器
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler) 
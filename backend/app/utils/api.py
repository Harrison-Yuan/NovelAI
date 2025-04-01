from fastapi.responses import JSONResponse
from typing import Any, Dict, Optional, Union

def success_response(data: Any = None, message: str = "操作成功", code: int = 200) -> Dict:
    """返回成功响应"""
    return {
        "success": True,
        "code": code,
        "message": message,
        "data": data
    }

def error_response(message: str = "操作失败", code: int = 400, data: Any = None) -> Dict:
    """返回错误响应"""
    return {
        "success": False,
        "code": code,
        "message": message,
        "data": data
    }

def json_response(data: Union[Dict, Any], status_code: int = 200) -> JSONResponse:
    """创建JSON响应"""
    # 检查是否已经是标准响应格式
    if isinstance(data, dict) and "success" in data and "code" in data and "message" in data:
        # 如果是错误响应，使用code作为状态码
        response_status_code = data["code"] if not data["success"] else 200
        return JSONResponse(content=data, status_code=response_status_code)
    
    # 如果不是，则格式化为成功响应
    return JSONResponse(
        content=success_response(data),
        status_code=status_code
    )

# 4xx: 客户端错误   
def bad_request(message: str = "参数错误") -> Dict:
    """400: 参数校验失败"""
    return error_response(message=message, code=400)
    
def unauthorized(message: str = "请先登录") -> Dict:
    """401: 未认证"""
    return error_response(message=message, code=401)

def forbidden(message: str = "权限不足") -> Dict:
    """403: 权限不足"""
    return error_response(message=message, code=403)

def not_found(message: str = "资源不存在") -> Dict:
    """404: 资源不存在"""
    return error_response(message=message, code=404)
    
def conflict(message: str = "资源冲突") -> Dict:
    """409: 资源冲突"""
    return error_response(message=message, code=409)
    
def too_many_requests(message: str = "请求过于频繁") -> Dict:
    """429: 请求限流"""
    return error_response(message=message, code=429)

# 5xx: 服务端错误
def server_error(message: str = "系统异常") -> Dict:
    """500: 服务器内部错误"""
    return error_response(message=message, code=500)
    
def service_unavailable(message: str = "服务不可用") -> Dict:
    """503: 服务不可用"""
    return error_response(message=message, code=503)
    
# 兼容以前的validation_error函数
def validation_error(message: str = "参数错误", errors: Optional[list] = None) -> Dict:
    """400: 参数校验失败（兼容旧版本）"""
    response = bad_request(message)
    if errors:
        response["errors"] = errors
    return response 
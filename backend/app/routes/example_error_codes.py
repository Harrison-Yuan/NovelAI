from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from typing import Optional, List
from app.utils.api import (
    success_response, 
    bad_request, 
    unauthorized, 
    forbidden, 
    not_found, 
    conflict, 
    too_many_requests, 
    server_error, 
    service_unavailable
)

router = APIRouter()

@router.get("/success-example")
async def success_example():
    """成功响应示例"""
    data = {"items": ["item1", "item2", "item3"]}
    return success_response(data=data, message="获取数据成功")

@router.get("/error-examples/400")
async def bad_request_example(param: Optional[str] = None):
    """400 参数错误示例"""
    if not param:
        return JSONResponse(
            status_code=400,
            content=bad_request(message="参数不能为空")
        )
    return success_response(data={"param": param})

@router.get("/error-examples/401")
async def unauthorized_example():
    """401 未认证示例"""
    return JSONResponse(
        status_code=401,
        content=unauthorized(message="请先登录")
    )

@router.get("/error-examples/403")
async def forbidden_example():
    """403 权限不足示例"""
    return JSONResponse(
        status_code=403,
        content=forbidden(message="只有管理员可以访问")
    )

@router.get("/error-examples/404")
async def not_found_example(item_id: int):
    """404 资源不存在示例"""
    if item_id <= 0:
        return JSONResponse(
            status_code=404,
            content=not_found(message=f"ID为{item_id}的资源不存在")
        )
    return success_response(data={"item_id": item_id})

@router.post("/error-examples/409")
async def conflict_example(name: str):
    """409 资源冲突示例"""
    if name == "existing_name":
        return JSONResponse(
            status_code=409,
            content=conflict(message=f"名称'{name}'已被使用")
        )
    return success_response(data={"name": name})

@router.get("/error-examples/429")
async def rate_limit_example():
    """429 请求限流示例"""
    return JSONResponse(
        status_code=429,
        content=too_many_requests(message="请求过于频繁，请1分钟后再试")
    )

@router.get("/error-examples/500")
async def server_error_example():
    """500 服务器错误示例"""
    return JSONResponse(
        status_code=500,
        content=server_error(message="系统异常，请稍后再试")
    )

@router.get("/error-examples/503")
async def service_unavailable_example():
    """503 服务不可用示例"""
    return JSONResponse(
        status_code=503,
        content=service_unavailable(message="AI生成服务维护中，请稍后再试")
    )

# 使用FastAPI内置异常的例子
@router.get("/error-examples/http-exception")
async def http_exception_example(error_type: str):
    """使用FastAPI的HTTPException示例"""
    if error_type == "not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="资源不存在"
        )
    elif error_type == "forbidden":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="权限不足"
        )
    elif error_type == "validation":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="参数错误"
        )
    return {"message": "没有触发错误"} 
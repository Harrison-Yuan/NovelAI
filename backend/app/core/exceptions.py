"""
全局异常处理器
用于统一处理应用中的各种异常，确保返回一致的错误响应格式
"""
import traceback
from typing import Union
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class AuthorAssetOutOfDate(HTTPException):
    """内存里那份作者资产（大纲/人物/矛盾/伏笔/设定）已经不是盘上内容的投影 —— 保存止步。

    为什么必须有这一格：`WorldBible` 按项目长期缓存，Agent 用 `write_file` / `json_edit`
    直接改掉 `outline.json` 之后，面板拿着改前那一份点"保存"就会把 Agent 的成果整份盖回去，
    而这件事既不报错也不留痕（launch-checklist 的 L0-8）。基线防线（`world_bible/assets.py`）
    让这次覆盖至少可复原；这一格让它在发生之前止步 —— 两条管的是不同的事，不互相替代。

    409 而不是 500：改动没有执行，也不是服务端的故障；客户端该做的是一次刷新，
    而不是把它当成崩溃、更不该照着 5xx 的惯例自动重试（重试只会再撞一次）。
    """

    def __init__(self, label: str):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"{label}已经被其他途径改掉（AI 或另一个窗口），你手上这一份是旧的。"
                "为了不把它整份盖回新版本上，这次保存没有执行 —— "
                "请刷新后在最新内容上重做这次修改。"
            ),
        )

async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    全局异常处理器 - 处理所有未被其他处理器捕获的异常
    
    Args:
        request: 请求对象
        exc: 异常对象
        
    Returns:
        JSONResponse: 标准化的错误响应
    """
    # 如果异常已经是JSONResponse，直接返回
    if isinstance(exc, JSONResponse):
        return exc
    
    # 记录异常详情
    logger.error(f"全局异常: {str(exc)}")
    logger.error(traceback.format_exc())
    
    # 根据异常类型返回不同的错误信息
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "code": exc.status_code,
                "message": str(exc.detail),
                "data": None
            }
        )
    elif isinstance(exc, SQLAlchemyError):
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "code": 500,
                "message": "数据库操作失败",
                "data": None
            }
        )
    else:
        # 通用服务器错误
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "code": 500,
                "message": "系统内部错误",
                "data": None
            }
        )

async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """
    请求验证异常处理器
    
    Args:
        request: 请求对象
        exc: 验证异常对象
        
    Returns:
        JSONResponse: 标准化的验证错误响应
    """
    errors = exc.errors()
    
    # 记录验证错误
    first_loc = errors[0]['loc']
    # 如果loc是以("body", "field")这种形式，取最后一个
    loc_str = " -> ".join(str(i) for i in first_loc)
    error_detail = f"{loc_str}: {errors[0]['msg']}" if errors else "参数验证失败"
    logger.warning(f"请求验证错误: {error_detail}")
    
    # 构建错误消息
    error_messages = []
    for error in errors:
        loc = error.get("loc", [])
        loc_str = " -> ".join(str(item) for item in loc)
        error_messages.append({
            "loc": loc_str,
            "msg": error.get("msg", "")
        })
    
    # 获取第一个错误作为主要消息
    main_message = error_messages[0]["msg"] if error_messages else "参数验证失败"
    
    # 确保返回的是dict而不是JSONResponse对象
    response_content = {
        "success": False,
        "code": 400,
        "message": main_message,
        "data": None,
        "errors": error_messages
    }
    
    return JSONResponse(
        status_code=400,
        content=response_content
    )

async def http_exception_handler(request: Request, exc: Union[HTTPException, StarletteHTTPException]) -> JSONResponse:
    """
    HTTP异常处理器
    
    Args:
        request: 请求对象
        exc: HTTP异常对象
        
    Returns:
        JSONResponse: 标准化的HTTP错误响应
    """
    status_code = exc.status_code
    
    # 默认错误消息映射
    default_messages = {
        400: "请求参数错误",
        401: "认证失败，请先登录",
        403: "权限不足，无法访问",
        404: "请求的资源不存在",
        409: "资源冲突",
        422: "请求数据格式错误",
        429: "请求过于频繁，请稍后重试",
        500: "服务器内部错误",
        502: "网关错误",
        503: "服务暂时不可用"
    }
    
    # 获取错误消息
    # 优先使用 exc.detail，如果没有则使用默认消息
    if hasattr(exc, 'detail') and exc.detail:
        message = str(exc.detail)
        # 调试：记录详细的异常信息（使用ERROR级别确保输出）
        if status_code == 401:
            logger.error(f"🔵 HTTP 401异常详情: detail={exc.detail}, type={type(exc.detail)}, hasattr={hasattr(exc, 'detail')}")
    else:
        message = default_messages.get(status_code, "请求处理失败")
        # 调试：记录为什么使用了默认消息（使用ERROR级别确保输出）
        if status_code == 401:
            logger.error(f"🔵 HTTP 401使用默认消息: has_detail={hasattr(exc, 'detail')}, detail_value={getattr(exc, 'detail', None)}, exc_type={type(exc)}")
    
    # 记录错误日志（带上方法与路径，否则 404 只留下 "Not Found" 无法定位调用方）
    location = f"{request.method} {request.url.path}"
    if status_code >= 500:
        logger.error(f"HTTP {status_code}错误 [{location}]: {message}")
    elif status_code == 499:
        # 499 = 客户端自己挂断（Client Closed Request）。不是服务端的错，
        # 记 WARNING 会让每一次页面切换都看着像故障；调用方已经在 INFO 里留过痕了。
        logger.info(f"HTTP {status_code} [{location}]: {message}")
    else:
        logger.warning(f"HTTP {status_code}错误 [{location}]: {message}")
    
    # 确保返回的是dict而不是JSONResponse对象
    response_content = {
        "success": False,
        "code": status_code,
        "message": message,
        "data": None
    }
    
    return JSONResponse(
        status_code=status_code,
        content=response_content
    )

def setup_exception_handlers(app):
    """
    设置应用的异常处理器
    
    Args:
        app: FastAPI应用实例
    """
    # 注册异常处理器，按照优先级顺序
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, global_exception_handler)
    
    logger.info("异常处理器已注册完成") 
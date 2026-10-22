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

def humanize_detail(detail):
    """端点抛的 `detail` → **(能念给作者听的那一句, 给客户端分支的结构化附注)**。

    实测（TestClient 打注册了本处理器的真路由）：这里原来做的是 `str(exc.detail)`，
    而章侧那族 409 的 detail 是**字典**（`{reason, chapter_id, message}`，见
    `api/endpoints/project.py::_backup_refusal`），于是作者屏幕上出现的是
    `{'reason': 'version_backup_failed', 'chapter_id': 1, 'message': '…'}` 这样一个
    Python 字面量。`_backup_refusal_text` 特意分开的两种被拒（"腾出空间再来一次" vs
    "先把已有历史整体备份、别再按 ⌘S"）在最后一公里一并作废 —— 分开说的判据没人能读。

    三条规则，每一条都不许把"我们读不懂"说成"没有内容"：
    · 字符串 → 原样（那是我们自己写给作者的那句中文）；
    · 字典且有非空 `message` → 只取那句上屏，其余键（`reason` 这种代码名）进附注给客户端分支，
      **永不上屏**（同 `lib/saveRejection.ts` 的"只有 reason 没有 message 时不许把代码名说给作者"）；
    · 其它（字典里没有 message、列表、空白串）→ 返回 None，由调用方换成这个状态码的默认句子。
      宁可泛泛一句，也不许把 repr 当人话。
    """
    if isinstance(detail, str):
        return (detail if detail.strip() else None), None
    if isinstance(detail, dict):
        extras = {k: v for k, v in detail.items() if k != "message"} or None
        message = detail.get("message")
        if isinstance(message, str) and message.strip():
            return message, extras
        return None, extras
    return None, None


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
    
    # 获取错误消息：上屏的永远是人话（`humanize_detail` 的三条规则），
    # 代码名（reason / chapter_id 这类）走 `data`，客户端按它分支、界面不许念它。
    message, extras = humanize_detail(getattr(exc, 'detail', None))
    if message is None:
        message = default_messages.get(status_code, "请求处理失败")
        # 一次"端点写了 detail、但那里面没有可上屏的那句人话"——留痕，否则这种漏法
        # 与"端点根本没写 detail"在盘上长得一模一样，而前者的作者看到的是泛泛一句。
        if hasattr(exc, 'detail') and exc.detail:
            logger.warning(f"HTTP {status_code} 的 detail 里没有可上屏的那句人话，已换成默认消息"
                           f"（detail 结构={type(exc.detail).__name__}）")
        if status_code == 401:
            logger.error(f"🔵 HTTP 401使用默认消息: has_detail={hasattr(exc, 'detail')}, detail_value={getattr(exc, 'detail', None)}, exc_type={type(exc)}")
    elif status_code == 401:
        logger.error(f"🔵 HTTP 401异常详情: detail={exc.detail}, type={type(exc.detail)}, hasattr={hasattr(exc, 'detail')}")
    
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
        # 结构化附注（`reason` 等代码名）在这里，**不是**给作者读的那一句
        "data": extras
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
"""
审计日志中间件
自动记录API请求
"""

import json
import re
from typing import Dict, Optional, Pattern, List, Callable, Any
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.services.audit_service import audit_service
from app.models import ActionType, ResourceType
from app.core.logging_config import get_logger

logger = get_logger(__name__)

#: 这些字段名一旦出现在请求体/响应体里，值**不进审计**。
#:
#: 为什么按**字段名**而不是按路径清单：路径清单要求"每新增一个收凭据的端点，有人记得来这里
#: 加一行"，而那条纪律从来没有被自动执行过——`PUT /api/model-config` 收的是作者自己的模型 key
#: （BYOK，清单 L0-2 b2），一旦漏加，key 就随 `details` 写进 sqlite，而 sqlite 正是作品备份
#: 带走的那个文件：一份"备份作品"于是成了一份"备份凭据"。按字段名认则反过来——**新端点默认被保护**，
#: 只有故意改字段名才会漏，而那会在评审里显眼。
#:
#: 顺手补上的两个既成事实：`password` 与 `access_token` 早就在这条链的射程里（登录/注册的请求体、
#: 认证响应的 token 对）。今天它们没被记下来，不是因为设计对了，而是因为这条链**目前是死的**
#: （`_get_user_id` 读 `request.state.user`，而它全仓零赋值点 ⇒ 一律不记）。
#: 也就是说：L0-3 把鉴权接通的那一刻，这批洞会一起通电。现在封住，是为了不给那时留一个"看起来是新 bug"的现场。
SENSITIVE_FIELDS: frozenset = frozenset(
    {
        "api_key",
        "apikey",
        "access_token",
        "refresh_token",
        "token",
        "password",
        "new_password",
        "current_password",
        "secret",
        "client_secret",
        "authorization",
    }
)

#: 脱敏后留在审计里的占位值。刻意不是空串：空串看着像"这个字段本来就没填"，
#: 会让人以为请求缺参数，而真相是参数有、但被扣下了。
REDACTED = "[已脱敏]"


def redact_credentials(payload: Any) -> Any:
    """递归地把敏感字段的值换成占位符。纯函数，只认字段名。

    结构原样保留（键还在、层级还在）：审计还要能回答"这次调用带了哪几个参数"，
    它不能回答的只有"那个参数的值是什么"。
    """
    if isinstance(payload, dict):
        return {
            key: (REDACTED if isinstance(key, str) and key.lower() in SENSITIVE_FIELDS
                  else redact_credentials(value))
            for key, value in payload.items()
        }
    if isinstance(payload, list):
        return [redact_credentials(item) for item in payload]
    return payload


def _redact_raw_text(text: str) -> str:
    """正文不是 JSON 时，审计里**只留长度**，不留内容。

    没有可靠的办法在一段自由文本里认出"这串是不是凭据"——而这条分支恰恰最容易碰上
    自由文本（收 key 的口被误调成 `text/plain`、或厂商错误正文被原样回传）。
    宁可让审计少一条正文，也不能"因为解析失败所以整串记下"。
    """
    return f"[非 JSON 正文，已省略 {len(text or '')} 字符]"


# 资源ID解析正则表达式
API_PATTERN: Dict[str, Dict[str, Any]] = {
    r"/api/v1/works/(\d+)": {
        "resource_type": ResourceType.WORK,
        "id_group": 1
    },
    r"/api/v1/characters/(\d+)": {
        "resource_type": ResourceType.CHARACTER,
        "id_group": 1
    },
    r"/api/v1/outlines/(\d+)": {
        "resource_type": ResourceType.OUTLINE,
        "id_group": 1
    },
    r"/api/v1/materials/(\d+)": {
        "resource_type": ResourceType.MATERIAL,
        "id_group": 1
    },
    r"/api/v1/worldbuilding/(\d+)": {
        "resource_type": ResourceType.WORLDBUILDING,
        "id_group": 1
    },
    r"/api/v1/files/(.+)": {
        "resource_type": ResourceType.FILE,
        "id_group": 1
    },
}

# 方法到操作类型的映射
METHOD_TO_ACTION = {
    "GET": ActionType.READ,
    "POST": ActionType.CREATE,
    "PUT": ActionType.UPDATE,
    "PATCH": ActionType.UPDATE,
    "DELETE": ActionType.DELETE
}

class AuditMiddleware(BaseHTTPMiddleware):
    """
    审计日志中间件
    """
    
    def __init__(
        self, 
        app: ASGIApp, 
        exclude_paths: Optional[List[str]] = None,
        include_response: bool = False
    ):
        """
        初始化审计中间件
        
        Args:
            app: ASGI应用
            exclude_paths: 排除的路径列表
            include_response: 是否记录响应内容
        """
        super().__init__(app)
        self.exclude_paths = exclude_paths or []
        self.include_response = include_response
        
        # 预编译正则表达式
        self.api_patterns = {
            re.compile(pattern): config for pattern, config in API_PATTERN.items()
        }
    
    async def dispatch(self, request: Request, call_next):
        """
        处理请求
        
        Args:
            request: FastAPI请求对象
            call_next: 下一个中间件或路由处理函数
            
        Returns:
            响应对象
        """
        # 检查是否需要排除
        path = request.url.path
        # 检查路径是否匹配排除列表中的任何路径
        if any(exclude in path for exclude in self.exclude_paths):
            return await call_next(request)
            
        # 获取用户ID
        user_id = await self._get_user_id(request)
        if not user_id:
            # 未认证的请求不记录审计日志
            return await call_next(request)
        
        # 提取请求信息
        method = request.method
        action = METHOD_TO_ACTION.get(method, ActionType.OTHER)
        
        # 解析资源类型和ID
        resource_type, resource_id = self._parse_resource_info(path)
        
        # 记录请求体
        # 优先使用 RequestBodyMiddleware 解析的请求体，避免重复读取
        request_body = None
        if method in ["POST", "PUT", "PATCH"]:
            try:
                # 优先使用中间件解析的请求体
                if hasattr(request.state, 'json_body'):
                    request_body = json.dumps(request.state.json_body)
                else:
                    # 如果没有中间件解析的请求体，则读取并重置
                    body_bytes = await request.body()
                    request_body = body_bytes.decode()
                    # 重置请求体，使其可以再次被读取
                    request._receive = self._receive_factory(body_bytes)
            except Exception as e:
                logger.debug(f"获取请求体失败: {str(e)}")
                pass
        
        # 准备详细信息
        details = {
            "path": path,
            "method": method,
            "query": dict(request.query_params)
        }
        
        if request_body:
            try:
                details["body"] = redact_credentials(json.loads(request_body))
            except:
                # 不是 JSON 的正文照样要过一遍：**整串原始文本本身就可能是个凭据**
                # （收 key 的口被误调成 text/plain 时就是这个形状）。宁可让审计少一条正文，
                # 也不能在这里"因为解析失败所以原样记下"。
                details["body"] = _redact_raw_text(request_body)
        
        # 获取客户端信息
        ip_address = self._get_client_ip(request)
        user_agent = request.headers.get("user-agent")
        
        # 执行下一个处理函数
        response = await call_next(request)
        
        # 添加响应状态码
        details["status_code"] = response.status_code
        
        # 如果配置了记录响应内容
        if self.include_response and hasattr(response, "body"):
            try:
                response_body = response.body.decode()
                # 响应一样要过：**认证类端点的响应体整个就是凭据**（access/refresh token 对）。
                # 今天它没被记，同样只是因为这条链是死的。
                details["response"] = redact_credentials(json.loads(response_body))
            except:
                pass
        
        # 异步记录审计日志
        await self._log_action(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        return response
    
    def _receive_factory(self, body_bytes: bytes) -> Callable:
        """创建请求体接收函数工厂"""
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
    
    def _parse_resource_info(self, path: str) -> tuple:
        """
        解析资源类型和ID
        
        Args:
            path: 请求路径
            
        Returns:
            (资源类型, 资源ID)
        """
        for pattern, config in self.api_patterns.items():
            match = pattern.match(path)
            if match:
                resource_type = config["resource_type"]
                resource_id = match.group(config["id_group"])
                return resource_type, resource_id
                
        # 默认为其他资源类型
        return ResourceType.OTHER, None
    
    def _get_client_ip(self, request: Request) -> str:
        """获取客户端IP"""
        x_forwarded_for = request.headers.get("x-forwarded-for")
        if x_forwarded_for:
            return x_forwarded_for.split(",")[0].strip()
        else:
            client = request.client
            if client:
                return client.host
        return ""
    
    async def _get_user_id(self, request: Request) -> Optional[int]:
        """
        从请求中获取用户ID
        
        Args:
            request: FastAPI请求对象
            
        Returns:
            用户ID或None
        """
        user_id = None
        
        # 尝试从请求状态中获取用户
        if hasattr(request, "state") and hasattr(request.state, "user"):
            user = request.state.user
            user_id = getattr(user, "id", None)
            
        # 如果请求状态中没有用户，尝试从授权头中获取
        if not user_id and "authorization" in request.headers:
            # 在实际应用中，这里需要解析JWT并获取用户ID
            # 由于这是中间件，为避免重复验证，通常只在用户访问需要认证的
            # 路由时才会验证令牌，因此中间件中简单略过
            pass
            
        return user_id
    
    async def _log_action(self, **kwargs):
        """异步记录审计日志"""
        # 在实际应用中，这里应该使用异步方式记录日志，避免阻塞请求
        # 由于当前audit_service不支持异步，这里简单包装一下
        try:
            audit_service.log_action(**kwargs)
        except Exception as e:
            # 记录日志失败不应影响正常请求
            logger.error(f"记录审计日志失败: {str(e)}")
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
                details["body"] = json.loads(request_body)
            except:
                details["body"] = request_body
        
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
                details["response"] = json.loads(response_body)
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
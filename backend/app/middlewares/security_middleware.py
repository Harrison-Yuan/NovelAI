"""
安全中间件
用于检测和阻止常见的安全攻击，包括SQL注入、XSS等
"""
import re
from typing import Set
from fastapi import Request, Response, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from urllib.parse import unquote

from app.core.logging_config import get_logger

logger = get_logger(__name__)

class SecurityMiddleware(BaseHTTPMiddleware):
    """安全防护中间件"""
    
    def __init__(self, app, enable_sql_injection_protection: bool = True, enable_xss_protection: bool = True):
        super().__init__(app)
        self.enable_sql_injection_protection = enable_sql_injection_protection
        self.enable_xss_protection = enable_xss_protection
        
        # SQL注入常见模式
        self.sql_injection_patterns = [
            r"(\s|^)(union|select|insert|update|delete|drop|create|alter|exec|execute)\s",
            r"(\s|^)(or|and)\s+\d+\s*=\s*\d+",
            r"(\s|^)(or|and)\s+['\"].*['\"].*=.*['\"].*['\"]",
            r"--\s*$",
            r"/\*.*\*/",
            r";\s*(drop|delete|update|insert|create|alter)",
            r"(\s|^)(concat|char|ascii|substring|length)\s*\(",
            r"0x[0-9a-f]+",
            r"(\s|^)(benchmark|sleep|waitfor)\s*\(",
        ]
        
        # XSS攻击常见模式
        self.xss_patterns = [
            r"<script[^>]*>.*?</script>",
            r"javascript:",
            r"on\w+\s*=",
            r"<iframe[^>]*>",
            r"<object[^>]*>",
            r"<embed[^>]*>",
        ]
        
        # 需要检查的参数（可根据需要扩展）
        self.check_params: Set[str] = {
            "page", "size", "id", "user_id", "work_id", "search", "query", "filter"
        }
    
    async def dispatch(self, request: Request, call_next) -> Response:
        """处理请求安全检查

        结构与责任必须分清：**检查**出错可以放行（那是防护能力的降级），
        **业务**出错绝不能在这里重试。旧实现在同一个 try 里包住 call_next，
        except 分支又 `return await call_next(request)` —— 等于每个抛异常的业务请求
        都被完整执行两遍（连带两遍写入、两遍自动记账），
        实测旁证：一次 UNIQUE 冲突先在 dispatch 记一条 ERROR、紧接着在全局处理器又记一条。
        """
        try:
            # 检查查询参数
            if request.query_params:
                for param_name, param_value in request.query_params.items():
                    if self._is_suspicious_parameter(param_name, param_value):
                        logger.warning(f"检测到可疑请求: {request.client.host} - {param_name}={param_value}")
                        return self._create_security_error_response(
                            f"检测到可疑参数: {param_name}"
                        )
            
            # 检查URL路径
            if self._is_suspicious_path(str(request.url.path)):
                logger.warning(f"检测到可疑路径: {request.client.host} - {request.url.path}")
                return self._create_security_error_response("检测到可疑请求路径")
            
            # 检查User-Agent（基本检查）
            user_agent = request.headers.get("user-agent", "")
            if self._is_suspicious_user_agent(user_agent):
                logger.warning(f"检测到可疑User-Agent: {request.client.host} - {user_agent}")
                return self._create_security_error_response("检测到可疑请求来源")

        except Exception as e:
            # 安全检查自身出错（例如 ASGI scope 里没有 client）→ 放行，不因此拦下请求
            logger.error(f"安全中间件处理异常: {str(e)}")

        # 业务只跑一次；它抛的异常照常向上冒，交给全局异常处理器定性成 500
        return await call_next(request)
    
    def _is_suspicious_parameter(self, param_name: str, param_value: str) -> bool:
        """检查参数是否包含可疑内容"""
        if not param_value:
            return False
        
        # URL解码
        try:
            decoded_value = unquote(param_value)
        except Exception:
            decoded_value = param_value
        
        # 转换为小写进行检查
        lower_value = decoded_value.lower()
        
        # SQL注入检查
        if self.enable_sql_injection_protection:
            for pattern in self.sql_injection_patterns:
                if re.search(pattern, lower_value, re.IGNORECASE):
                    return True
        
        # XSS攻击检查
        if self.enable_xss_protection:
            for pattern in self.xss_patterns:
                if re.search(pattern, lower_value, re.IGNORECASE):
                    return True
        
        # 检查常见的数值型参数
        if param_name in {"page", "size", "user_id"}:
            # 这些参数应该是纯数字
            if not re.match(r"^\d+$", param_value.strip()):
                return True
        
        # 检查哈希ID参数（6-8位字母数字组合）
        if param_name in {"id", "work_id", "character_id", "volume_id", "category_id", "outline_id"}:
            # 这些参数应该是6-8位字母数字组合
            if not re.match(r"^[a-zA-Z0-9]{6,8}$", param_value.strip()):
                return True
        
        # chapter_id 特殊处理：允许 chapter_xxx_标题 格式
        if param_name == "chapter_id":
            # chapter_id 格式：chapter_数字_标题（可选）
            # 不进行严格检查，只检查是否以 chapter_ 开头
            if not param_value.startswith("chapter_"):
                return True
        
        return False
    
    def _is_suspicious_path(self, path: str) -> bool:
        """检查URL路径是否可疑"""
        # 基本路径遍历检查
        suspicious_paths = [
            "../", "..\\", "/..", "\\..","etc/passwd", "windows/system32"
        ]
        
        lower_path = path.lower()
        for suspicious in suspicious_paths:
            if suspicious in lower_path:
                return True
        
        return False
    
    def _is_suspicious_user_agent(self, user_agent: str) -> bool:
        """检查User-Agent是否可疑"""
        if not user_agent:
            # 允许空User-Agent（某些工具可能不设置）
            return False
        
        # 常见的攻击工具User-Agent
        suspicious_agents = [
            "sqlmap", "nikto", "nmap", "masscan", "nessus", "burp", "dirbuster"
        ]
        
        lower_agent = user_agent.lower()
        for suspicious in suspicious_agents:
            if suspicious in lower_agent:
                return True
        
        return False
    
    def _create_security_error_response(self, message: str) -> JSONResponse:
        """创建安全错误响应"""
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "success": False,
                "code": 400,
                "message": "请求被安全策略拒绝",
                "data": None
            }
        ) 
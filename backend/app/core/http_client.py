"""
HTTP客户端管理器
提供全局连接池、重试机制和异步非阻塞HTTP调用
"""
import asyncio
from typing import Optional, Dict, Any
import httpx
from contextlib import asynccontextmanager

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class HTTPClientManager:
    """全局HTTP客户端管理器，提供连接池和重试机制"""
    
    def __init__(self):
        self._client: Optional[httpx.AsyncClient] = None
        self._lock = asyncio.Lock()
        
        # 连接池配置 - 优化为更高性能
        self.limits = httpx.Limits(
            max_keepalive_connections=100,  # 增加最大保持连接数
            max_connections=200,            # 增加最大连接数
            keepalive_expiry=60.0          # 增加保持连接时间
        )
        
        # 超时配置 - 优化为更快响应
        self.timeout = httpx.Timeout(
            connect=5.0,     # 减少连接超时
            read=60.0,       # 减少读取超时
            write=5.0,       # 减少写入超时
            pool=3.0         # 减少连接池超时
        )
        
        # 重试配置
        self.max_retries = 3
        self.retry_delay = 1.0
        
    async def get_client(self) -> httpx.AsyncClient:
        """获取全局HTTP客户端实例（懒加载）"""
        if self._client is None:
            async with self._lock:
                if self._client is None:
                    self._client = httpx.AsyncClient(
                        limits=self.limits,
                        timeout=self.timeout,
                        follow_redirects=True,
                        verify=True
                    )
                    logger.info(f"创建全局HTTP客户端: max_connections={self.limits.max_connections}, keepalive={self.limits.max_keepalive_connections}")
        return self._client
    
    async def close(self):
        """关闭HTTP客户端"""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            logger.info("已关闭全局HTTP客户端")
    
    @asynccontextmanager
    async def request(self, method: str, url: str, **kwargs):
        """
        带重试机制的HTTP请求上下文管理器
        
        Args:
            method: HTTP方法
            url: 请求URL
            **kwargs: 其他请求参数
            
        Yields:
            httpx.Response: HTTP响应
        """
        client = await self.get_client()
        
        # 从kwargs中提取重试相关参数
        max_retries = kwargs.pop('max_retries', self.max_retries)
        retry_delay = kwargs.pop('retry_delay', self.retry_delay)
        
        last_exception = None
        
        for attempt in range(max_retries + 1):
            try:
                response = await client.request(method, url, **kwargs)
                yield response
                return
                
            except (
                httpx.ConnectError, 
                httpx.TimeoutException, 
                httpx.NetworkError,
                httpx.RemoteProtocolError,  # 🔥 捕获连接断开错误
                httpx.ReadError,            # 🔥 捕获读取错误
            ) as e:
                last_exception = e
                if attempt < max_retries:
                    wait_time = retry_delay * (2 ** attempt)  # 指数退避
                    logger.warning(f"HTTP请求失败 (尝试 {attempt + 1}/{max_retries + 1}): {e}, {wait_time:.1f}秒后重试")
                    await asyncio.sleep(wait_time)
                    continue
                else:
                    logger.error(f"HTTP请求最终失败 (已重试{max_retries}次): {e}")
                    raise e
                    
            except Exception as e:
                # 🔥 对于"incomplete chunked read"等错误也尝试重试
                error_msg = str(e).lower()
                if "incomplete" in error_msg or "peer closed" in error_msg or "connection" in error_msg:
                    last_exception = e
                    if attempt < max_retries:
                        wait_time = retry_delay * (2 ** attempt)
                        logger.warning(f"HTTP连接异常 (尝试 {attempt + 1}/{max_retries + 1}): {e}, {wait_time:.1f}秒后重试")
                        await asyncio.sleep(wait_time)
                        continue
                
                logger.error(f"HTTP请求发生未预期错误: {e}")
                raise e
    
    async def post_json(
        self, 
        url: str, 
        json_data: Dict[str, Any], 
        headers: Optional[Dict[str, str]] = None,
        **kwargs
    ) -> httpx.Response:
        """
        POST JSON请求的便捷方法
        
        Args:
            url: 请求URL
            json_data: JSON数据
            headers: 请求头
            **kwargs: 其他参数
            
        Returns:
            httpx.Response: HTTP响应
        """
        async with self.request('POST', url, json=json_data, headers=headers, **kwargs) as response:
            return response
    
    async def stream_post(
        self, 
        url: str, 
        json_data: Dict[str, Any], 
        headers: Optional[Dict[str, str]] = None,
        **kwargs
    ):
        """
        流式POST请求
        
        Args:
            url: 请求URL
            json_data: JSON数据
            headers: 请求头
            **kwargs: 其他参数
            
        Yields:
            响应数据流
        """
        client = await self.get_client()
        
        try:
            async with client.stream('POST', url, json=json_data, headers=headers, **kwargs) as response:
                response.raise_for_status()
                yield response
                
        except Exception as e:
            logger.error(f"流式请求失败: {e}")
            raise e


# 全局HTTP客户端管理器实例
_http_manager: Optional[HTTPClientManager] = None


def get_http_manager() -> HTTPClientManager:
    """获取全局HTTP客户端管理器实例"""
    global _http_manager
    if _http_manager is None:
        _http_manager = HTTPClientManager()
    return _http_manager


async def cleanup_http_manager():
    """清理HTTP客户端管理器（应用关闭时调用）"""
    global _http_manager
    if _http_manager is not None:
        await _http_manager.close()
        _http_manager = None
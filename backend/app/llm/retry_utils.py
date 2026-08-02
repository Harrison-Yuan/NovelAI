"""LLM API 调用自动重试（对齐 trae-agent retry_utils）

trae-agent 对所有 provider 的 API 调用应用随机退避重试（3-30s），
这是单次 API 调用鲁棒性的关键——瞬时故障（429/5xx/网络抖动）
不应让整个 agent 循环失败。

此处提供异步版（asyncio.sleep 退避），仅对可重试错误重试：
- HTTP 429（限流）/ 5xx（服务端瞬时错误）
- httpx 网络类错误（连接失败/超时/读中断）

确定性错误（400/401/403/404 等）直接抛出，不浪费重试。
"""
from typing import Awaitable, Callable, Optional, TypeVar

import httpx

from app.core.logging_config import get_logger

logger = get_logger(__name__)

T = TypeVar("T")

# 默认重试参数（对齐 trae：最多 max_retries 次重试，即总尝试 max_retries + 1 次）
DEFAULT_MAX_RETRIES = 2
# 随机退避区间（秒）
RETRY_BACKOFF_SECONDS = (3, 30)


def is_retryable_error(exc: Exception) -> bool:
    """判断错误是否值得重试（瞬时故障特征）"""
    if isinstance(exc, httpx.TimeoutException):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return status == 429 or 500 <= status < 600
    if isinstance(
        exc,
        (
            httpx.ConnectError,
            httpx.ConnectTimeout,
            httpx.ReadError,
            httpx.RemoteProtocolError,
            httpx.NetworkError,
        ),
    ):
        return True
    return False


async def retry_async(
    factory: Callable[[], Awaitable[T]],
    max_retries: int = DEFAULT_MAX_RETRIES,
    provider: str = "DeepSeek",
) -> T:
    """异步重试包装

    Args:
        factory: 每次调用返回新的 awaitable（必须可重入——内部新建客户端/流）
        max_retries: 最大重试次数（默认 2，即总尝试 3 次）
        provider: 提供商名（日志用）

    Returns:
        factory 的结果

    Raises:
        重试耗尽或不可重试错误时，抛出最后一次异常
    """
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            return await factory()
        except Exception as e:
            last_exc = e
            if attempt >= max_retries or not is_retryable_error(e):
                raise
            import asyncio
            import random

            sleep_seconds = random.randint(*RETRY_BACKOFF_SECONDS)
            logger.warning(
                f"⏳ {provider} API 调用失败（第 {attempt + 1}/{max_retries} 次重试）: "
                f"{type(e).__name__}: {e}，{sleep_seconds}s 后重试"
            )
            await asyncio.sleep(sleep_seconds)
    # 理论不可达（最后一次失败会 raise）
    assert last_exc is not None
    raise last_exc

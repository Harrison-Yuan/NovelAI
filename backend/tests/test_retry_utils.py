"""LLM 调用自动重试单元测试（对齐 trae-agent retry_utils）

覆盖：
1. 可重试错误（429/5xx）→ 退避重试后成功
2. 不可重试错误（400）→ 直接抛出，不浪费重试
3. 重试耗尽 → 抛出最后一次异常
4. is_retryable_error 分类判断
"""
import sys
import asyncio

import httpx

sys.path.insert(0, '.')

import app.llm.retry_utils as ru
from app.llm.retry_utils import retry_async, is_retryable_error


def _http_error(status_code: int) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", "https://api.example.com/chat/completions")
    resp = httpx.Response(status_code, request=req)
    return httpx.HTTPStatusError(f"HTTP {status_code}", request=req, response=resp)


def _zero_backoff():
    """测试时禁用退避等待"""
    ru.RETRY_BACKOFF_SECONDS = (0, 0)


def test_retry_retryable_then_success():
    """可重试错误（429）→ 重试后成功"""
    _zero_backoff()
    err = _http_error(429)

    calls = {"n": 0}

    async def factory():
        calls["n"] += 1
        if calls["n"] <= 2:
            raise err
        return "ok"

    result = asyncio.run(retry_async(factory, max_retries=3))
    assert result == "ok"
    assert calls["n"] == 3


def test_retry_non_retryable_raises_immediately():
    """不可重试错误（400）→ 直接抛出，不重试"""
    err = _http_error(400)

    calls = {"n": 0}

    async def factory():
        calls["n"] += 1
        raise err

    try:
        asyncio.run(retry_async(factory, max_retries=3))
        assert False, "400 不应被重试"
    except httpx.HTTPStatusError:
        pass
    assert calls["n"] == 1


def test_retry_exhausted_raises():
    """重试耗尽（5xx 持续失败）→ 抛出最后一次异常"""
    _zero_backoff()
    err = _http_error(503)

    calls = {"n": 0}

    async def factory():
        calls["n"] += 1
        raise err

    try:
        asyncio.run(retry_async(factory, max_retries=2))
        assert False, "重试耗尽应抛出"
    except httpx.HTTPStatusError:
        pass
    assert calls["n"] == 3  # 总尝试 = max_retries + 1


def test_is_retryable_classification():
    """错误分类：429/5xx/网络错误可重试，4xx 不可重试"""
    assert is_retryable_error(_http_error(429))
    assert is_retryable_error(_http_error(500))
    assert is_retryable_error(_http_error(502))
    assert is_retryable_error(_http_error(503))
    assert not is_retryable_error(_http_error(400))
    assert not is_retryable_error(_http_error(401))
    assert not is_retryable_error(_http_error(404))
    # 网络类异常
    assert is_retryable_error(httpx.ConnectError("conn refused"))
    assert is_retryable_error(httpx.ReadTimeout("timeout"))


if __name__ == "__main__":
    tests = [
        test_retry_retryable_then_success,
        test_retry_non_retryable_raises_immediately,
        test_retry_exhausted_raises,
        test_is_retryable_classification,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 重试逻辑测试全部通过！")

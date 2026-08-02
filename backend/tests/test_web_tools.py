"""web 网络工具测试：provider 注册表 / 安全层 / web_search / web_fetch

覆盖：
1. provider 注册表（默认选择、未注册报错）
2. 用量守卫（默认 8 次上限、reset 恢复）
3. 域名过滤（白名单/黑名单/子域名匹配）
4. web_search 工具（mock provider：参数校验/结果结构/注入防御/域名过滤/用量超限）
5. web_fetch 参数校验（协议白名单）
"""
import sys
import asyncio

sys.path.insert(0, '.')

from app.tools.web.base import SearchProvider, SearchResult, get_provider, _PROVIDERS
from app.tools.web.security import (
    INJECTION_GUARD,
    consume_search_usage,
    filter_domains,
    global_allowed_domains,
    reset_search_usage,
)
from app.tools.web import web_tools
from app.tools.web.web_tools import _web_search_fn, _web_fetch_fn


class FakeProvider(SearchProvider):
    name = "fake"

    def __init__(self, results=None):
        self._results = results or []

    async def search(self, query, max_results=5, allowed_domains=None, blocked_domains=None):
        return self._results[:max_results]


def _run(coro):
    return asyncio.run(coro)


# ═══════════════════════ Provider 注册表 ═══════════════════════

def test_get_provider_unregistered_raises():
    saved = dict(_PROVIDERS)
    _PROVIDERS.clear()
    try:
        try:
            get_provider("not_exist")
            assert False, "应抛出 ValueError"
        except ValueError:
            pass
    finally:
        _PROVIDERS.clear()
        _PROVIDERS.update(saved)


def test_get_provider_by_name():
    saved = dict(_PROVIDERS)
    _PROVIDERS.clear()
    try:
        register = FakeProvider()
        _PROVIDERS["fake"] = register
        assert get_provider("fake") is register
    finally:
        _PROVIDERS.clear()
        _PROVIDERS.update(saved)


# ═══════════════════════ 用量守卫 ═══════════════════════

def test_usage_limit_blocks_after_max():
    reset_search_usage()
    for _ in range(8):
        assert consume_search_usage() is None
    err = consume_search_usage()
    assert err is not None
    assert "上限" in err


def test_usage_reset_recovers():
    reset_search_usage()
    for _ in range(8):
        consume_search_usage()
    assert consume_search_usage() is not None
    reset_search_usage()
    assert consume_search_usage() is None


# ═══════════════════════ 域名过滤 ═══════════════════════

def test_filter_allowed_domains():
    rs = [
        SearchResult("a", "https://www.qidian.com/x", "s"),
        SearchResult("b", "https://www.example.com/y", "s"),
    ]
    out = filter_domains(rs, allowed=["qidian.com"])
    assert len(out) == 1 and out[0].url.startswith("https://www.qidian.com")


def test_filter_blocked_domains_subdomain():
    rs = [
        SearchResult("a", "https://sub.qidian.com/x", "s"),
        SearchResult("b", "https://www.example.com/y", "s"),
    ]
    out = filter_domains(rs, blocked=["qidian.com"])
    assert len(out) == 1 and "example.com" in out[0].url  # 子域名被黑名单拦截


# ═══════════════════════ web_search 工具 ═══════════════════════

def test_web_search_empty_query():
    r = _run(_web_search_fn(query=""))
    assert not r.success
    assert r.error_code == "INVALID_INPUT"


def test_web_search_success_with_injection_guard(monkeypatch):
    reset_search_usage()
    fake = FakeProvider([
        SearchResult("标题A", "https://a.com/1", "摘要A"),
        SearchResult("标题B", "https://b.com/2", "摘要B"),
    ])
    monkeypatch.setattr(web_tools, "get_provider_chain", lambda primary=None: [fake])

    r = _run(_web_search_fn(query="玄幻小说", max_results=2))
    assert r.success
    assert len(r.data["results"]) == 2
    assert r.data["results"][0]["title"] == "标题A"
    # 注入防御：message 必须带外部内容标记
    assert INJECTION_GUARD in r.message
    assert "玄幻小说" in r.message


def test_web_search_domain_filter(monkeypatch):
    reset_search_usage()
    fake = FakeProvider([
        SearchResult("起点", "https://www.qidian.com/rank/", "s"),
        SearchResult("其他", "https://www.example.com/", "s"),
    ])
    monkeypatch.setattr(web_tools, "get_provider_chain", lambda primary=None: [fake])

    r = _run(_web_search_fn(query="排行榜", allowed_domains=["qidian.com"]))
    assert r.success
    urls = [i["url"] for i in r.data["results"]]
    assert urls == ["https://www.qidian.com/rank/"]  # 白名单过滤生效


def test_web_search_fallback_to_next_provider(monkeypatch):
    """首个 provider 抛异常 → 自动降级到下一个（DDG 失败 → Tavily 兜底）"""
    reset_search_usage()

    class BrokenProvider(SearchProvider):
        name = "broken"

        async def search(self, query, max_results=5, allowed_domains=None, blocked_domains=None):
            raise RuntimeError("连接被重置")

    fake = FakeProvider([SearchResult("兜底结果", "https://ok.com/", "s")])
    monkeypatch.setattr(
        web_tools, "get_provider_chain",
        lambda primary=None: [BrokenProvider(), fake],
    )

    r = _run(_web_search_fn(query="q"))
    assert r.success
    assert r.data["results"][0]["title"] == "兜底结果"  # 已降级到第二个 provider


def test_web_search_all_providers_failed(monkeypatch):
    """所有 provider 失败 → INTERNAL + 错误信息含修复指引"""
    reset_search_usage()

    class BrokenProvider(SearchProvider):
        name = "broken"

        async def search(self, query, max_results=5, allowed_domains=None, blocked_domains=None):
            raise RuntimeError("连接被重置")

    monkeypatch.setattr(web_tools, "get_provider_chain", lambda primary=None: [BrokenProvider()])

    r = _run(_web_search_fn(query="q"))
    assert not r.success
    assert r.error_code == "INTERNAL"
    assert "TAVILY_API_KEY" in r.error  # 错误消息含修复指引


# ═══════════════════════ web_fetch 参数校验 ═══════════════════════

def test_web_fetch_rejects_non_http():
    r = _run(_web_fetch_fn(url="file:///etc/passwd"))
    assert not r.success
    assert r.error_code == "INVALID_INPUT"


def test_web_fetch_rejects_empty_url():
    r = _run(_web_fetch_fn(url=""))
    assert not r.success
    assert r.error_code == "INVALID_INPUT"


def test_web_search_usage_limit_conflict(monkeypatch):
    fake = FakeProvider([SearchResult("a", "https://a.com/", "s")])
    monkeypatch.setattr(web_tools, "get_provider_chain", lambda primary=None: [fake])

    async def _main():
        # 注意：必须在同一事件循环内循环调用——contextvar 配额随 asyncio.run 隔离
        reset_search_usage()
        for _ in range(8):
            r = await _web_search_fn(query="q")
            assert r.success
        return await _web_search_fn(query="q")

    r = asyncio.run(_main())
    assert not r.success
    assert r.error_code == "CONFLICT"
    reset_search_usage()


if __name__ == "__main__":
    # 快速手动运行（不依赖 pytest）
    print("请在 pytest 中运行：python -m pytest tests/test_web_tools.py -v")

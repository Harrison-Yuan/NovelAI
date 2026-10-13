"""搜索引擎 Provider 实现 — DuckDuckGo（免 key，默认）/ Tavily（需 key，生产推荐）

扩展方式：新增搜索引擎 → 实现 SearchProvider 接口 → register_provider 注册，
工具层（web_tools.py）与安全层（security.py）零改动。

均复用 app.core.http_client 的全局连接池，短超时（15s）保证 agent 循环不卡死。
"""
import re
import json
from typing import List, Optional
from urllib.parse import quote, parse_qs, urlparse

from app.tools.web.base import SearchProvider, SearchResult

_REQUEST_TIMEOUT = 15.0  # 搜索请求短超时，防 agent 循环卡死
_SNIPPET_MAX = 200  # 摘要截断长度（token 效率：结果只带关键信息进上下文）


async def _get_http_client():
    from app.core.http_client import HTTPClientManager
    return await HTTPClientManager().get_client()


class DuckDuckGoProvider(SearchProvider):
    """DuckDuckGo HTML 端点（免 API key）

    实验性 provider：端点结构可能变化，失败时返回空结果（不抛异常）。
    """

    name = "duckduckgo"

    async def search(
        self,
        query: str,
        max_results: int = 5,
        allowed_domains: Optional[List[str]] = None,
        blocked_domains: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        url = f"https://html.duckduckgo.com/html/?q={quote(query)}"
        client = await _get_http_client()
        resp = await client.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; novelai-agent/1.0)"},
            timeout=_REQUEST_TIMEOUT,
        )
        if resp.status_code != 200:
            return []

        html = resp.text
        results: List[SearchResult] = []
        # DDG HTML：每条结果以 <div class="result ..."> 开头，
        # 内含 result__a（标题/链接）+ result__snippet（摘要）。
        # 注意用 'result '（带空格）精确切分，避免误匹配外层 class="results" 容器。
        blocks = html.split('<div class="result ')
        for block in blocks[1:]:
            if len(results) >= max_results:
                break
            m_title = re.search(r'<a[^>]*class="[^"]*result__a[^"]*"[^>]*>(.*?)</a>', block, re.DOTALL)
            m_snippet = re.search(r'class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>', block, re.DOTALL)
            if not m_title:
                continue
            title = _strip_html(m_title.group(1)).strip()
            raw_url = _attr_href(m_title.group(0))
            url = _extract_ddg_url(raw_url)
            if not url:
                continue
            snippet = _strip_html(m_snippet.group(1)).strip() if m_snippet else ""
            results.append(SearchResult(
                title=title[:150], url=url, snippet=snippet[:_SNIPPET_MAX],
            ))
        return results


class TavilyProvider(SearchProvider):
    """Tavily Search API（需 TAVILY_API_KEY，生产推荐）

    API 稳定、结果质量高、支持域名过滤，作为默认 DDG 的升级替代。
    """

    name = "tavily"

    async def search(
        self,
        query: str,
        max_results: int = 5,
        allowed_domains: Optional[List[str]] = None,
        blocked_domains: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        api_key = _get_tavily_api_key()
        if not api_key:
            raise RuntimeError("Tavily provider 需要配置 TAVILY_API_KEY（见 .env.example）")

        payload = {
            "api_key": api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": "basic",
        }
        client = await _get_http_client()
        resp = await client.post(
            "https://api.tavily.com/search",
            json=payload,
            timeout=_REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        results: List[SearchResult] = []
        for item in data.get("results", [])[:max_results]:
            results.append(SearchResult(
                title=(item.get("title") or "")[:150],
                url=item.get("url") or "",
                snippet=(item.get("content") or "")[:_SNIPPET_MAX],
            ))
        return results


# ═══════════════════════════════════════════════════════════
# 解析辅助
# ═══════════════════════════════════════════════════════════

def _strip_html(text: str) -> str:
    """去 HTML 标签 + 完整实体反转义（html.unescape 处理全部实体，防 &nbsp; 等残留）"""
    import html as _html
    text = re.sub(r"<[^>]+>", "", text)
    return _html.unescape(text)


def _attr_href(tag: str) -> str:
    m = re.search(r'href="([^"]+)"', tag)
    return m.group(1) if m else ""


# ═══════════════════════════════════════════════════════════
# 配置读取
# ═══════════════════════════════════════════════════════════

def _get_tavily_api_key() -> str:
    """读取 TAVILY_API_KEY：**只有 `app.core.settings` 这一个来源**。

    这里原来还有一条"环境变量没有就实时去读 `backend/.env` 文件"的回退
    （`Path(__file__).parents[3]/.env` + `dotenv_values`）。它被去掉不是因为不好用，
    而是因为它是**第二个配置产地**：`settings` 在 import 时已经把同一个 `.env` 灌进
    进程环境了，两处读同一个文件却各有各的时机与解析细节，于是"我改完配置为什么没生效"
    这类问题没有唯一答案。
    更要紧的是：发布包里没有 `backend/.env`，这条路径在冻结态指向包内目录——
    留着它，"分发包不许碰原始配置文件"这条规则就有一个随时能走通的例外。
    """
    from app.core.settings import AppSettings

    return (AppSettings().get("TAVILY_API_KEY") or "").strip()


def _extract_ddg_url(href: str) -> str:
    """DDG 链接是 //duckduckgo.com/l/?uddg=<真实URL>&rut=...，需解出真实 URL"""
    if "duckduckgo.com/l/" in href and "uddg=" in href:
        q = parse_qs(urlparse(href).query)
        return q.get("uddg", [""])[0]
    return href


# ═══════════════════════════════════════════════════════════
# 注册内置 provider（模块导入时执行；web_tools.py 显式导入本模块保证注册）
# ═══════════════════════════════════════════════════════════

from app.tools.web.base import register_provider  # noqa: E402

register_provider(DuckDuckGoProvider())
register_provider(TavilyProvider())

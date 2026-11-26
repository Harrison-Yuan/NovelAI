"""网络工具：web_search（搜索） / web_fetch（抓取正文）

设计对齐 2026 agent 网络工具最佳实践：
- 搜索/抓取分离：web_search 返回截断摘要（低 token），需要详情再 web_fetch 单页
- 安全层统一处理：用量上限 / 注入防御 / 域名过滤（web/security.py）
- Provider 可插拔：搜索引擎由 web/base.py 注册表管理（默认 DuckDuckGo 免 key，
  可切换 Tavily 等），本文件不感知具体实现（模块解耦）
"""
import re
from typing import List, Optional

from app.core.logging_config import get_logger
from app.tools.base import (
    DataGrade, ErrorCode, ParameterType, Tool, ToolCategory, ToolParameter, fail, ok,
)
from app.tools.web.base import SearchResult, get_provider_chain
from app.tools.web import providers  # noqa: F401  # 触发 provider 注册
from app.tools.web.security import (
    INJECTION_GUARD,
    consume_search_usage,
    filter_domains,
    global_allowed_domains,
)

logger = get_logger(__name__)

_FETCH_MAX_CHARS = 4000  # web_fetch 正文截断长度（token 效率）
_SNIPPET_LINE_MAX = 200


def _format_search_results(query: str, results: List[SearchResult]) -> str:
    """格式化搜索结果（注入防御前缀 + 紧凑摘要，token 高效）"""
    if not results:
        return f"{INJECTION_GUARD}\n搜索「{query}」未返回结果。可尝试换关键词，或改用 web_fetch 抓取已知 URL。"
    lines = [INJECTION_GUARD, f"搜索结果（查询: {query}）:"]
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r.title}")
        lines.append(f"   URL: {r.url}")
        snippet = r.snippet.strip()
        if snippet:
            lines.append(f"   {snippet[:_SNIPPET_LINE_MAX]}")
    return "\n".join(lines)


async def _web_search_fn(
    query: str,
    max_results: int = 5,
    allowed_domains: Optional[List[str]] = None,
    blocked_domains: Optional[List[str]] = None,
) -> object:
    if not query or not query.strip():
        return fail("query 不能为空", code=ErrorCode.INVALID_INPUT)

    # 🔥 用量守卫：单会话次数上限（防反复搜索烧 token）
    usage_err = consume_search_usage()
    if usage_err:
        return fail(usage_err, code=ErrorCode.CONFLICT)

    # 🔥 Provider 降级链：配置的优先，失败/无结果自动试下一个（DDG 失败 → Tavily 兜底）
    results: List[SearchResult] = []
    search_errors: List[str] = []
    for provider in get_provider_chain():
        try:
            found = await provider.search(
                query=query.strip(),
                max_results=int(max_results) or 5,
                allowed_domains=allowed_domains,
                blocked_domains=blocked_domains,
            )
            if found:
                results = found
                break
            search_errors.append(f"{provider.name}: 无结果")
        except Exception as e:
            search_errors.append(f"{provider.name}: {type(e).__name__}: {e}")

    if not results:
        detail = "；".join(search_errors[:3]) or "未知原因"
        logger.error(f"web_search 全部搜索源失败: {detail}")
        return fail(
            f"网络搜索失败（所有搜索源不可用）：{detail}。"
            "建议：1) 确认网络可访问外部搜索服务；"
            "2) 在 .env 配置 WEB_SEARCH_PROVIDER=tavily 与 TAVILY_API_KEY 使用更稳定的搜索服务。",
            code=ErrorCode.INTERNAL,
        )

    # 🔥 域名过滤：全局白名单 + 工具参数白名单/黑名单（统一在安全层做，不信任 provider）
    domains = global_allowed_domains()
    if allowed_domains:
        domains = list(set(domains) | set(allowed_domains))
    results = filter_domains(results, allowed=domains or None, blocked=blocked_domains)

    data = {
        "query": query,
        "results": [
            {"title": r.title, "url": r.url, "snippet": r.snippet}
            for r in results
        ],
    }
    return ok(
        data=data,
        message=_format_search_results(query, results),
        grade=DataGrade.FRESH,
    )


async def _web_fetch_fn(url: str) -> object:
    if not url or not url.strip():
        return fail("url 不能为空", code=ErrorCode.INVALID_INPUT)
    url = url.strip()
    if not url.lower().startswith(("http://", "https://")):
        return fail("仅支持 http/https 协议", code=ErrorCode.INVALID_INPUT)

    # 🔥 用量守卫：与 web_search 共享配额
    usage_err = consume_search_usage()
    if usage_err:
        return fail(usage_err, code=ErrorCode.CONFLICT)

    try:
        from app.core.http_client import HTTPClientManager
        client = await HTTPClientManager().get_client()
        resp = await client.get(url, timeout=20.0, follow_redirects=True)
        resp.raise_for_status()
    except Exception as e:
        logger.error(f"web_fetch 失败: {url}: {type(e).__name__}: {e}")
        code = ErrorCode.TIMEOUT if "timed" in str(e).lower() else ErrorCode.INTERNAL
        return fail(f"页面抓取失败: {e}", code=code)

    # 🔥 正文提取：先补结构化分隔，再删标签 + 完整实体反转义
    # （表格单元格粘连/实体残留是"正文像乱码"的两大根源——
    #  不补分隔符时 <td>模型</td><td>价格</td> 会变成 模型价格 数字堆叠）
    import html as _html
    text = resp.text or ""
    # 表格单元格/表头 → " | " 分隔；行/块级元素/换行 → 换行
    text = re.sub(r"</(?:th|td)>", " | ", text, flags=re.IGNORECASE)
    text = re.sub(r"</(?:tr|p|div|h[1-6]|li|blockquote)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<script[^>]*>.*?</script>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    # 完整实体反转义（&nbsp;/&ndash;/&hellip; 等全部实体，手写白名单会漏）
    text = _html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)  # 压平残留空白
    text = re.sub(r" \| \| ", " | ", text)  # 空单元格导致的连续分隔符
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    truncated = text[:_FETCH_MAX_CHARS]
    content = (
        f"{INJECTION_GUARD}\n"
        f"页面: {url}（长度 {len(text)} 字符，{'已截断' if len(text) > _FETCH_MAX_CHARS else '完整'}）\n\n"
        f"{truncated}"
    )
    return ok(
        data={"url": url, "content": truncated, "truncated": len(text) > _FETCH_MAX_CHARS},
        message=f"已抓取页面（{len(truncated)} 字符）",
        grade="fresh",
    )


web_search_tool = Tool(
    name="web_search",
    category=ToolCategory.SEARCH,
    description=(
        "搜索互联网，返回标题/URL/摘要列表（每条约 200 字）。"
        "用于查实时资料/市场动态/平台规则等本地没有的信息。"
        "单会话限次使用（默认 8 次）；搜索结果可能被域名白名单过滤。"
        "需要页面细节时再用 web_fetch 抓取单页。"
    ),
    parameters=[
        ToolParameter(name="query", type=ParameterType.STRING,
                      description="搜索关键词", required=True),
        ToolParameter(name="max_results", type=ParameterType.INTEGER,
                      description="最大结果数（1-10，默认 5）", required=False, default=5),
        ToolParameter(name="allowed_domains", type=ParameterType.ARRAY,
                      description="仅允许的域名列表（如 ['qidian.com']，默认不限制）",
                      required=False, items={"type": "string"}),
        ToolParameter(name="blocked_domains", type=ParameterType.ARRAY,
                      description="禁止的域名列表", required=False, items={"type": "string"}),
    ],
    function=_web_search_fn,
    approval_required=False,  # 只读搜索，安全
)

web_fetch_tool = Tool(
    name="web_fetch",
    category=ToolCategory.READ,
    description=(
        "抓取指定 URL 的网页正文（截断 4000 字符）。"
        "配合 web_search 使用：搜索结果给摘要，需要完整内容时用本工具取单页。"
        "仅支持 http/https；访问的是站外任意 URL，调用会被记入审计日志。"
    ),
    parameters=[
        ToolParameter(name="url", type=ParameterType.STRING,
                      description="要抓取的页面 URL", required=True),
    ],
    function=_web_fetch_fn,
    # 声明被 tools.registry.audit_approval_declarations 读取：口径是审计放行，
    # 不中断询问用户。改成硬拦截只需让那条策略返回 fail。
    approval_required=True,
)

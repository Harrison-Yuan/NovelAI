"""网络搜索 Provider 抽象层 — 模块解耦 + 可扩展

设计（对齐 trae-agent 的 provider 模式）：
- SearchProvider 抽象接口：所有搜索引擎实现统一契约
- 注册表 + 配置选择：新增搜索引擎只需实现接口并 register，工具层零改动
- 工具层（web_tools.py）只依赖本抽象，不感知具体 provider

provider 选择由配置 WEB_SEARCH_PROVIDER 决定（默认 duckduckgo，免 key）。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class SearchResult:
    """标准化搜索结果（跨 provider 统一结构）"""
    title: str
    url: str
    snippet: str


class SearchProvider(ABC):
    """搜索引擎抽象接口"""

    name: str = ""

    @abstractmethod
    async def search(
        self,
        query: str,
        max_results: int = 5,
        allowed_domains: Optional[List[str]] = None,
        blocked_domains: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        """执行搜索，返回标准化结果列表

        Args:
            query: 搜索关键词
            max_results: 最大结果数
            allowed_domains: 仅允许这些域名（子域名匹配）；None/空 = 不限制
            blocked_domains: 禁止这些域名（子域名匹配）
        """
        raise NotImplementedError


# ═══════════════════════════════════════════════════════════
# Provider 注册表
# ═══════════════════════════════════════════════════════════

_PROVIDERS: Dict[str, SearchProvider] = {}


def register_provider(provider: SearchProvider) -> None:
    """注册 provider（新增搜索引擎时调用）"""
    _PROVIDERS[provider.name] = provider


def get_provider(name: Optional[str] = None) -> SearchProvider:
    """按名称获取 provider；未指定时按配置 WEB_SEARCH_PROVIDER 选择，默认 duckduckgo"""
    if name is None:
        from app.core.settings import AppSettings
        name = AppSettings().get("WEB_SEARCH_PROVIDER", "duckduckgo")
    provider = _PROVIDERS.get(name)
    if provider is None:
        raise ValueError(
            f"未注册的搜索 provider: {name!r}，可用: {sorted(_PROVIDERS)}"
        )
    return provider


def get_provider_chain(primary: Optional[str] = None) -> List[SearchProvider]:
    """获取 provider 降级链：配置指定的优先，其余按注册顺序（失败时逐个降级）"""
    if primary is None:
        from app.core.settings import AppSettings
        primary = AppSettings().get("WEB_SEARCH_PROVIDER", "duckduckgo")
    ordered: List[SearchProvider] = []
    if primary in _PROVIDERS:
        ordered.append(_PROVIDERS[primary])
    for name, p in _PROVIDERS.items():
        if name != primary:
            ordered.append(p)
    return ordered

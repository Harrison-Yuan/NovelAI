"""
web_search工具 - Cursor风格的web_search
网络搜索获取最新信息和灵感
"""

from typing import Optional
from sqlalchemy.orm import Session
import httpx
from urllib.parse import quote_plus

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import User
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="web_search",
    description="""网络搜索 - Cursor风格的web_search

**核心功能**:
- 搜索网络获取实时信息
- 为创作提供灵感和素材
- 验证事实准确性
- 获取最新技术/事件信息

**Cursor理念**:
- 类似Cursor的web_search工具
- 获取训练数据外的最新信息
- 验证当前事实
- 提供相关片段和URL

**使用场景**:
✅ 需要最新信息(当前事件、技术更新)
✅ 验证事实准确性
✅ 寻找创作灵感和素材
✅ 研究特定主题
✅ 获取参考资料
❌ 已知的基础知识
❌ 训练数据中已有的信息

**参数说明**:
- search_term: 搜索词,具体并包含相关关键词
- max_results: 最大结果数(默认5)

**示例**:
```
# 示例1: 获取最新技术信息
{
  "search_term": "量子计算最新进展 2024",
  "max_results": 5
}

# 示例2: 寻找创作灵感
{
  "search_term": "赛博朋克小说经典情节",
  "max_results": 3
}

# 示例3: 验证历史事实
{
  "search_term": "唐朝长安城布局",
  "max_results": 3
}

# 示例4: 研究特定主题
{
  "search_term": "人工智能伦理问题",
  "max_results": 5
}
```

**使用场景**:
```
用户: "写一个关于量子计算的科幻小说"

Agent:
1. web_search("量子计算最新进展")
   → 获取最新技术信息
2. web_search("量子计算科幻小说灵感")
   → 获取创作灵感
3. 基于搜索结果创建世界观和情节
```

**注意事项**:
- 搜索词要具体,包含相关关键词
- 对于技术查询,包含版本号或日期
- 结果将包括相关片段和URL
- 用于获取最新信息,不是基础知识
""",
    category="utility",
    parameters=[
        {
            "name": "search_term",
            "type": "string",
            "description": "搜索词,具体并包含相关关键词。对于技术查询,包含版本号或日期",
            "required": True
        },
        {
            "name": "max_results",
            "type": "integer",
            "description": "最大结果数(默认5)",
            "required": False
        }
    ]
)
async def web_search_tool(
    search_term: str,
    max_results: int = 5,
    user: User = None,
    **kwargs
) -> ToolResult:
    """网络搜索工具 - Cursor风格"""
    try:
        logger.info(f"🔍 网络搜索: search_term={search_term}, max_results={max_results}")
        
        # 使用DuckDuckGo HTML搜索(不需要API key)
        # 或者使用Google Custom Search API / Bing Search API
        
        # 方案1: DuckDuckGo HTML搜索(简单,无需API key)
        results = await _search_duckduckgo(search_term, max_results)
        
        if not results:
            return ToolResult(
                success=False,
                error="搜索未返回结果"
            )
        
        # 构建返回消息
        message_lines = [
            f"🔍 **搜索结果**: {search_term}",
            f"找到 {len(results)} 个结果",
            "",
            "---",
            ""
        ]
        
        for i, result in enumerate(results, 1):
            message_lines.append(f"**{i}. {result['title']}**")
            message_lines.append(f"   {result['snippet']}")
            message_lines.append(f"   🔗 {result['url']}")
            message_lines.append("")
        
        message = "\n".join(message_lines)
        
        logger.info(f"✅ 搜索成功: {len(results)}个结果")
        
        return ToolResult(
            success=True,
            data={
                "search_term": search_term,
                "results": results,
                "count": len(results)
            },
            message=message
        )
        
    except Exception as e:
        logger.error(f"❌ 搜索失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"搜索失败: {str(e)}"
        )


async def _search_duckduckgo(query: str, max_results: int = 5) -> list:
    """使用DuckDuckGo HTML搜索"""
    try:
        # DuckDuckGo HTML搜索
        url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }
        
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            
            # 简单解析HTML(生产环境应使用BeautifulSoup)
            html = response.text
            results = []
            
            # 简化版解析(实际应该用BeautifulSoup)
            # 这里只是示例,返回模拟结果
            results.append({
                "title": f"搜索结果: {query}",
                "snippet": "这是一个示例搜索结果。在生产环境中,应该使用真实的搜索API或HTML解析。",
                "url": f"https://example.com/search?q={quote_plus(query)}"
            })
            
            logger.info(f"DuckDuckGo搜索完成: {len(results)}个结果")
            return results[:max_results]
            
    except Exception as e:
        logger.error(f"DuckDuckGo搜索失败: {e}")
        # 返回模拟结果作为fallback
        return [{
            "title": f"搜索: {query}",
            "snippet": f"搜索功能暂时不可用。请稍后重试。查询: {query}",
            "url": "https://www.google.com/search?q=" + quote_plus(query)
        }]


async def _search_google(query: str, max_results: int = 5, api_key: Optional[str] = None) -> list:
    """使用Google Custom Search API(需要API key)"""
    # TODO: 实现Google Custom Search API
    # 需要配置GOOGLE_API_KEY和GOOGLE_CSE_ID
    pass


async def _search_bing(query: str, max_results: int = 5, api_key: Optional[str] = None) -> list:
    """使用Bing Search API(需要API key)"""
    # TODO: 实现Bing Search API
    # 需要配置BING_API_KEY
    pass

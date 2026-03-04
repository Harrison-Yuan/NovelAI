"""
LLM 直接回答工具 - 用于通用知识查询

当查询的是通用知识（历史、文化、常识等）而非小说内容时，
直接使用 LLM 回答，无需查询知识图谱。
"""

from typing import Dict, Any
from app.tools.base import Tool, ToolResult
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def _llm_answer_impl(
    query: str,
    context: str = "为网文创作提供参考",
    model: str = "deepseek"
) -> Dict[str, Any]:
    """
    LLM 直接回答通用知识查询的实现
    
    Args:
        query: 查询内容
        context: 上下文说明（用途）
        model: 使用的模型
        
    Returns:
        {
            "success": bool,
            "answer": str,
            "source": "llm",
            "query": str
        }
    """
    try:
        llm = get_llm_provider(model)
        
        system_prompt = f"""你是知识顾问，专门为网文作者提供创作参考。

## 要求
1. 提供准确的知识
2. 简洁明了，适合创作参考
3. 如果有多种说法，提供主流观点
4. 可以适当简化，便于作者理解和使用

## 上下文
{context}

## 回答格式
- **核心信息**（2-3 段简洁说明）
- **关键要点**（列表形式）
- **创作建议**（可选，如何在小说中使用）

请直接回答，不要说"根据您的要求"之类的开场白。
"""
        
        response = await llm.chat([
            Message(role="system", content=system_prompt),
            Message(role="user", content=query)
        ], temperature=0.3, max_tokens=2000)
        
        answer = response.content.strip()
        
        logger.info(f"✅ LLM 回答通用知识: {query[:50]}...")
        logger.debug(f"   回答长度: {len(answer)} 字符")
        
        return {
            "success": True,
            "answer": answer,
            "source": "llm",
            "query": query
        }
        
    except Exception as e:
        logger.error(f"❌ LLM 回答失败: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            "query": query,
            "answer": f"抱歉，无法回答该问题：{str(e)}"
        }


# 创建 Tool 对象（用于自动加载）
from app.tools.base import ToolParameter, ParameterType

llm_answer_tool = Tool(
    name="llm_answer",
    description="LLM 直接回答通用知识查询（历史、文化、常识等），适用于非小说内容的查询",
    category="knowledge",
    parameters=[
        ToolParameter(
            name="query",
            type=ParameterType.STRING,
            description="查询内容",
            required=True
        ),
        ToolParameter(
            name="context",
            type=ParameterType.STRING,
            description="上下文说明（查询用途）",
            required=False,
            default="为网文创作提供参考"
        ),
        ToolParameter(
            name="model",
            type=ParameterType.STRING,
            description="使用的模型",
            required=False,
            default="deepseek"
        )
    ],
    function=_llm_answer_impl
)

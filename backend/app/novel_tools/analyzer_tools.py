"""
分析工具集
提供内容分析功能
"""

from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="analyze_consistency",
    description="分析作品设定的一致性，检查是否有矛盾",
    category="analyzer",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "scope",
            "type": "string",
            "description": "分析范围（full/chapter/section）",
            "required": False
        }
    ]
)
async def analyze_consistency_tool(
    work_id: str,
    scope: str = "full",
    **kwargs
) -> ToolResult:
    """分析一致性工具"""
    try:
        logger.info(f"Analyzing consistency: work_id={work_id}, scope={scope}")
        
        llm = get_llm_provider()
        
        system_prompt = """你是一个专业的小说编辑。分析作品的设定一致性。

检查要点:
1. 角色性格前后是否一致
2. 世界观设定是否有矛盾
3. 时间线是否合理
4. 角色能力是否有突变
5. 情节逻辑是否通顺
"""
        
        user_prompt = f"""作品ID: {work_id}
分析范围: {scope}

请分析作品的设定一致性，指出可能存在的矛盾和问题:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        response = await llm.chat(messages, temperature=0.3, max_tokens=800)
        analysis = response.content.strip()
        
        logger.info(f"Consistency analysis completed")
        
        return ToolResult(
            success=True,
            data={
                "analysis": analysis,
                "scope": scope,
                "work_id": work_id
            },
            metadata={"action": "analyze_consistency"}
        )
        
    except Exception as e:
        logger.error(f"Analyze consistency failed: {e}")
        return ToolResult(
            success=False,
            error=f"分析一致性失败: {str(e)}"
        )


@tool(
    name="analyze_pacing",
    description="分析情节节奏",
    category="analyzer",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "chapter",
            "type": "integer",
            "description": "章节号（可选）",
            "required": False
        }
    ]
)
async def analyze_pacing_tool(
    work_id: str,
    chapter: Optional[int] = None,
    **kwargs
) -> ToolResult:
    """分析节奏工具"""
    try:
        logger.info(f"Analyzing pacing: work_id={work_id}, chapter={chapter}")
        
        llm = get_llm_provider()
        
        system_prompt = """你是一个专业的小说编辑。分析作品的情节节奏。

分析要点:
1. 冲突的密度和强度
2. 高潮和低谷的分布
3. 信息量的控制
4. 张弛有度
5. 读者期待值管理
"""
        
        target = f"第{chapter}章" if chapter else "整体"
        user_prompt = f"""作品ID: {work_id}
分析对象: {target}

请分析情节节奏，给出优化建议:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        response = await llm.chat(messages, temperature=0.3, max_tokens=700)
        analysis = response.content.strip()
        
        logger.info(f"Pacing analysis completed")
        
        return ToolResult(
            success=True,
            data={
                "analysis": analysis,
                "chapter": chapter,
                "work_id": work_id
            },
            metadata={"action": "analyze_pacing"}
        )
        
    except Exception as e:
        logger.error(f"Analyze pacing failed: {e}")
        return ToolResult(
            success=False,
            error=f"分析节奏失败: {str(e)}"
        )


@tool(
    name="analyze_content",
    description="通用内容分析工具",
    category="analyzer",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "query",
            "type": "string",
            "description": "分析请求",
            "required": True
        }
    ]
)
async def analyze_content_tool(
    work_id: str,
    query: str,
    **kwargs
) -> ToolResult:
    """通用内容分析工具"""
    try:
        logger.info(f"Analyzing content: work_id={work_id}, query={query[:50]}")
        
        llm = get_llm_provider()
        
        system_prompt = """你是一个专业的文学评论家。根据用户的问题分析作品内容。"""
        
        user_prompt = f"""作品ID: {work_id}

分析请求: {query}

请提供专业的分析:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        response = await llm.chat(messages, temperature=0.5, max_tokens=800)
        analysis = response.content.strip()
        
        logger.info(f"Content analysis completed")
        
        return ToolResult(
            success=True,
            data={
                "analysis": analysis,
                "query": query,
                "work_id": work_id
            },
            metadata={"action": "analyze_content"}
        )
        
    except Exception as e:
        logger.error(f"Analyze content failed: {e}")
        return ToolResult(
            success=False,
            error=f"分析内容失败: {str(e)}"
        )


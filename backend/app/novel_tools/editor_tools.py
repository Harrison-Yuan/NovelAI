"""
编辑工具集
提供文本编辑功能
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
    name="edit_text",
    description="根据指令编辑选中的文本",
    category="editor",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "position",
            "type": "object",
            "description": "编辑位置 {line, column, offset}",
            "required": False
        },
        {
            "name": "old_text",
            "type": "string",
            "description": "要编辑的原文本",
            "required": True
        },
        {
            "name": "instruction",
            "type": "string",
            "description": "编辑指令（如：改得更生动、简化、扩展等）",
            "required": True
        },
        {
            "name": "style",
            "type": "string",
            "description": "写作风格",
            "required": False
        }
    ]
)
async def edit_text_tool(
    work_id: str,
    old_text: str,
    instruction: str,
    position: Optional[Dict] = None,
    style: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """编辑文本工具"""
    try:
        logger.info(f"Editing text: work_id={work_id}, instruction={instruction[:50]}...")
        
        # 获取 LLM
        llm = get_llm_provider()
        
        # 构建提示词
        system_prompt = f"""你是一个专业的文本编辑助手。根据用户的指令编辑文本。

要求:
1. 保持原文的风格和语气
2. 只修改需要修改的部分
3. 确保修改后的文本通顺自然
4. 不要添加不必要的内容
"""
        if style:
            system_prompt += f"\n写作风格: {style}"
        
        user_prompt = f"""原文本:
{old_text}

编辑指令: {instruction}

请提供修改后的文本（只返回文本内容，不要解释）:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        # 调用 LLM
        response = await llm.chat(messages, temperature=0.7, max_tokens=1000)
        new_text = response.content.strip()
        
        logger.info(f"Text edited successfully: {len(old_text)} → {len(new_text)} chars")
        
        return ToolResult(
            success=True,
            data={
                "old_text": old_text,
                "new_text": new_text,
                "instruction": instruction
            },
            metadata={
                "action": "edit_text",
                "edit_operation": {
                    "type": "replace",
                    "position": position or {},
                    "old_text": old_text,
                    "new_text": new_text,
                    "reasoning": instruction,
                    "confidence": 0.9
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Edit text failed: {e}")
        return ToolResult(
            success=False,
            error=f"编辑文本失败: {str(e)}"
        )


@tool(
    name="insert_text",
    description="在指定位置插入文本",
    category="editor",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "position",
            "type": "object",
            "description": "插入位置 {line, column, offset}",
            "required": False
        },
        {
            "name": "instruction",
            "type": "string",
            "description": "插入内容的描述（如：添加一段场景描写）",
            "required": True
        },
        {
            "name": "context",
            "type": "string",
            "description": "上下文",
            "required": False
        }
    ]
)
async def insert_text_tool(
    work_id: str,
    instruction: str,
    position: Optional[Dict] = None,
    context: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """插入文本工具"""
    try:
        logger.info(f"Inserting text: work_id={work_id}, instruction={instruction[:50]}...")
        
        llm = get_llm_provider()
        
        system_prompt = """你是一个专业的内容生成助手。根据指令生成要插入的文本。

要求:
1. 确保与上下文衔接自然
2. 保持统一的写作风格
3. 内容简洁精炼
4. 只返回要插入的文本，不要解释
"""
        
        user_prompt = f"""插入指令: {instruction}"""
        
        if context:
            user_prompt += f"\n\n上下文:\n{context}"
        
        user_prompt += "\n\n请生成要插入的文本:"
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        response = await llm.chat(messages, temperature=0.8, max_tokens=500)
        new_text = response.content.strip()
        
        logger.info(f"Text generated for insertion: {len(new_text)} chars")
        
        return ToolResult(
            success=True,
            data={
                "new_text": new_text,
                "instruction": instruction
            },
            metadata={
                "action": "insert_text",
                "edit_operation": {
                    "type": "insert",
                    "position": position or {},
                    "old_text": None,
                    "new_text": new_text,
                    "reasoning": instruction,
                    "confidence": 0.85
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Insert text failed: {e}")
        return ToolResult(
            success=False,
            error=f"插入文本失败: {str(e)}"
        )


@tool(
    name="replace_text",
    description="替换指定的文本",
    category="editor",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "old_text",
            "type": "string",
            "description": "要替换的文本",
            "required": True
        },
        {
            "name": "new_text",
            "type": "string",
            "description": "新文本",
            "required": True
        },
        {
            "name": "position",
            "type": "object",
            "description": "位置信息",
            "required": False
        }
    ]
)
async def replace_text_tool(
    work_id: str,
    old_text: str,
    new_text: str,
    position: Optional[Dict] = None,
    **kwargs
) -> ToolResult:
    """替换文本工具"""
    try:
        logger.info(f"Replacing text: work_id={work_id}, {len(old_text)} → {len(new_text)} chars")
        
        return ToolResult(
            success=True,
            data={
                "old_text": old_text,
                "new_text": new_text
            },
            metadata={
                "action": "replace_text",
                "edit_operation": {
                    "type": "replace",
                    "position": position or {},
                    "old_text": old_text,
                    "new_text": new_text,
                    "reasoning": "直接替换",
                    "confidence": 1.0
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Replace text failed: {e}")
        return ToolResult(
            success=False,
            error=f"替换文本失败: {str(e)}"
        )


@tool(
    name="delete_text",
    description="删除指定的文本",
    category="editor",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "old_text",
            "type": "string",
            "description": "要删除的文本",
            "required": True
        },
        {
            "name": "position",
            "type": "object",
            "description": "位置信息",
            "required": False
        }
    ]
)
async def delete_text_tool(
    work_id: str,
    old_text: str,
    position: Optional[Dict] = None,
    **kwargs
) -> ToolResult:
    """删除文本工具"""
    try:
        logger.info(f"Deleting text: work_id={work_id}, {len(old_text)} chars")
        
        return ToolResult(
            success=True,
            data={
                "old_text": old_text,
                "deleted": True
            },
            metadata={
                "action": "delete_text",
                "edit_operation": {
                    "type": "delete",
                    "position": position or {},
                    "old_text": old_text,
                    "new_text": "",
                    "reasoning": "删除内容",
                    "confidence": 1.0
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Delete text failed: {e}")
        return ToolResult(
            success=False,
            error=f"删除文本失败: {str(e)}"
        )


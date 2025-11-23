"""
生成工具集
提供内容生成功能
"""

from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="generate_dialogue",
    description="生成角色之间的对话",
    category="generator",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "characters",
            "type": "array",
            "description": "参与对话的角色列表",
            "required": True
        },
        {
            "name": "context",
            "type": "string",
            "description": "对话场景和背景",
            "required": True
        },
        {
            "name": "style",
            "type": "string",
            "description": "写作风格",
            "required": False
        },
        {
            "name": "length",
            "type": "string",
            "description": "对话长度（short/medium/long）",
            "required": False
        }
    ]
)
async def generate_dialogue_tool(
    work_id: str,
    characters: List[Dict],
    context: str,
    style: Optional[str] = None,
    length: str = "medium",
    **kwargs
) -> ToolResult:
    """生成对话工具"""
    try:
        logger.info(f"Generating dialogue: work_id={work_id}, {len(characters)} characters")
        
        llm = get_llm_provider()
        
        # 构建角色信息
        char_info = []
        for char in characters:
            char_name = char.get('name', '未知')
            char_role = char.get('role', '')
            char_info.append(f"- {char_name}: {char_role}")
        
        length_guide = {
            "short": "简短（3-5句对话）",
            "medium": "中等（8-12句对话）",
            "long": "较长（15-20句对话）"
        }
        
        system_prompt = f"""你是一个专业的对话编写助手。根据场景和角色生成自然的对话。

要求:
1. 符合角色性格和身份
2. 对话要推动情节发展
3. 语言要自然生动
4. 适当使用动作和表情描写
5. 对话长度: {length_guide.get(length, '中等')}
"""
        if style:
            system_prompt += f"\n写作风格: {style}"
        
        user_prompt = f"""场景: {context}

角色:
{chr(10).join(char_info)}

请生成这些角色之间的对话:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        max_tokens = {"short": 300, "medium": 600, "long": 1000}.get(length, 600)
        response = await llm.chat(messages, temperature=0.9, max_tokens=max_tokens)
        dialogue = response.content.strip()
        
        logger.info(f"Dialogue generated: {len(dialogue)} chars")
        
        return ToolResult(
            success=True,
            data={
                "dialogue": dialogue,
                "characters": [c.get('name') for c in characters],
                "word_count": len(dialogue)
            },
            metadata={
                "action": "generate_dialogue",
                "edit_operation": {
                    "type": "insert",
                    "position": {},
                    "old_text": None,
                    "new_text": dialogue,
                    "reasoning": f"生成 {len(characters)} 个角色的对话",
                    "confidence": 0.85
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Generate dialogue failed: {e}")
        return ToolResult(
            success=False,
            error=f"生成对话失败: {str(e)}"
        )


@tool(
    name="generate_chapter",
    description="生成章节内容",
    category="generator",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "chapter_number",
            "type": "integer",
            "description": "章节号",
            "required": False
        },
        {
            "name": "outline",
            "type": "object",
            "description": "大纲信息",
            "required": False
        },
        {
            "name": "style",
            "type": "string",
            "description": "写作风格",
            "required": False
        },
        {
            "name": "target_words",
            "type": "integer",
            "description": "目标字数",
            "required": False
        }
    ]
)
async def generate_chapter_tool(
    work_id: str,
    chapter_number: Optional[int] = None,
    outline: Optional[Dict] = None,
    style: Optional[str] = None,
    target_words: int = 2000,
    **kwargs
) -> ToolResult:
    """生成章节工具"""
    try:
        logger.info(f"Generating chapter: work_id={work_id}, chapter={chapter_number}")
        
        llm = get_llm_provider()
        
        system_prompt = f"""你是一位专业的网文作家。根据大纲生成章节内容，严格遵循网文分段最佳实践。

**内容要求**:
1. 符合大纲设定
2. 情节连贯自然
3. 人物塑造生动
4. 节奏把控得当
5. 目标字数: 约{target_words}字

**分段黄金法则**:
- 每段 100-150 字，最多 200 字
- 纯对话独立成段
- 对话+动作必须同段
- 不同人物对话必须换行
- 时间/场景转换独立成段
- 禁止引号和内容分离
- 禁止超过 200 字的段落

**符号完整性规范**:
- 引号 " " 必须成对且在同一段
- 括号 （ ） 必须成对且在同一段
- 对话内容和引号必须在同一行
- 使用中文标点：。，！？；：""（）《》
- 省略号用……（6个点），不用...
- 段落必须是完整的语义单元

段落之间用空行（\\n\\n）分隔。
"""
        if style:
            system_prompt += f"\n写作风格: {style}"
        
        user_prompt = f"""章节号: 第{chapter_number}章

"""
        
        if outline:
            user_prompt += f"""大纲:
{outline.get('content', '暂无大纲')}

"""
        
        user_prompt += f"请生成第{chapter_number}章的内容（约{target_words}字）:"
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        response = await llm.chat(messages, temperature=0.8, max_tokens=target_words * 2)
        chapter_content = response.content.strip()
        
        logger.info(f"Chapter generated: {len(chapter_content)} chars")
        
        return ToolResult(
            success=True,
            data={
                "chapter_content": chapter_content,
                "chapter_number": chapter_number,
                "word_count": len(chapter_content)
            },
            metadata={"action": "generate_chapter"}
        )
        
    except Exception as e:
        logger.error(f"Generate chapter failed: {e}")
        return ToolResult(
            success=False,
            error=f"生成章节失败: {str(e)}"
        )


@tool(
    name="generate_description",
    description="生成场景或人物描写",
    category="generator",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "subject",
            "type": "string",
            "description": "描写对象（场景、人物、物品等）",
            "required": True
        },
        {
            "name": "style",
            "type": "string",
            "description": "写作风格",
            "required": False
        },
        {
            "name": "length",
            "type": "string",
            "description": "描写长度（short/medium/long）",
            "required": False
        }
    ]
)
async def generate_description_tool(
    work_id: str,
    subject: str,
    style: Optional[str] = None,
    length: str = "medium",
    **kwargs
) -> ToolResult:
    """生成描写工具"""
    try:
        logger.info(f"Generating description: work_id={work_id}, subject={subject[:30]}")
        
        llm = get_llm_provider()
        
        length_guide = {
            "short": "简短（50-100字）",
            "medium": "中等（150-250字）",
            "long": "详细（300-500字）"
        }
        
        system_prompt = f"""你是一个专业的描写写手。生成生动的场景或人物描写。

要求:
1. 细节丰富，画面感强
2. 运用多种修辞手法
3. 调动多种感官描写
4. 描写长度: {length_guide.get(length, '中等')}
"""
        if style:
            system_prompt += f"\n写作风格: {style}"
        
        user_prompt = f"""请描写: {subject}

生成描写文字:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        max_tokens = {"short": 150, "medium": 400, "long": 800}.get(length, 400)
        response = await llm.chat(messages, temperature=0.85, max_tokens=max_tokens)
        description = response.content.strip()
        
        logger.info(f"Description generated: {len(description)} chars")
        
        return ToolResult(
            success=True,
            data={
                "description": description,
                "subject": subject,
                "word_count": len(description)
            },
            metadata={
                "action": "generate_description",
                "edit_operation": {
                    "type": "insert",
                    "position": {},
                    "old_text": None,
                    "new_text": description,
                    "reasoning": f"生成{subject}的描写",
                    "confidence": 0.85
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Generate description failed: {e}")
        return ToolResult(
            success=False,
            error=f"生成描写失败: {str(e)}"
        )


@tool(
    name="generate_content",
    description="通用内容生成工具",
    category="generator",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "prompt",
            "type": "string",
            "description": "生成提示",
            "required": True
        },
        {
            "name": "context",
            "type": "object",
            "description": "上下文信息",
            "required": False
        }
    ]
)
async def generate_content_tool(
    work_id: str,
    prompt: str,
    context: Optional[Dict] = None,
    **kwargs
) -> ToolResult:
    """通用内容生成工具"""
    try:
        logger.info(f"Generating content: work_id={work_id}, prompt={prompt[:50]}")
        
        llm = get_llm_provider()
        
        system_prompt = """你是一个专业的内容生成助手。根据用户需求生成合适的内容。"""
        
        user_prompt = prompt
        
        if context:
            user_prompt += f"\n\n上下文信息: {context}"
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        response = await llm.chat(messages, temperature=0.8, max_tokens=1000)
        content = response.content.strip()
        
        logger.info(f"Content generated: {len(content)} chars")
        
        return ToolResult(
            success=True,
            data={
                "content": content,
                "prompt": prompt,
                "word_count": len(content)
            },
            metadata={"action": "generate_content"}
        )
        
    except Exception as e:
        logger.error(f"Generate content failed: {e}")
        return ToolResult(
            success=False,
            error=f"生成内容失败: {str(e)}"
        )


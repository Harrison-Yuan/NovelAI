"""
统一章节操作工具
遵循 Cursor 设计理念：查询-操作分离，工具最小化
"""

import re
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, Volume, Chapter, User
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message

logger = get_logger(__name__)


@tool(
    name="modify_chapter",
    description="""统一的章节修改工具（删除、更新、移动）。

**🚨 使用前提**：必须先调用 get_chapter_tree 获取章节信息

**支持的操作**：
1. **delete**：删除章节
2. **update**：更新章节（标题、内容）
3. **move**：移动章节位置

**使用场景**：
- 删除第六章 → action="delete", chapter_id="从get_chapter_tree获取"
- 修改章节标题 → action="update", chapter_id="...", title="新标题"
- 更新章节内容 → action="update", chapter_id="...", content="新内容"
- 移动章节 → action="move", chapter_id="...", new_order=3

**参数说明**：
- action: 操作类型（delete/update/move）
- chapter_id: 章节ID（必须从 get_chapter_tree 结果中获取）
- title: 新标题（action=update时可选）
- content: 新内容（action=update时可选）
- new_order: 新位置（action=move时必填）

**注意**：
- chapter_id 必须是真实存在的章节ID
- 不要使用 absolute_order 或章节标题来定位
- 删除后会自动重排序后续章节""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "action",
            "type": "string",
            "description": "操作类型：delete（删除）、update（更新）、move（移动）",
            "required": True
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID（必须从 get_chapter_tree 结果中获取）",
            "required": True
        },
        {
            "name": "title",
            "type": "string",
            "description": "新标题（action=update时可选）",
            "required": False
        },
        {
            "name": "content",
            "type": "string",
            "description": "新内容（action=update时可选）",
            "required": False
        },
        {
            "name": "new_order",
            "type": "integer",
            "description": "新位置（action=move时必填，全书序号）",
            "required": False
        }
    ]
)
async def modify_chapter_tool(
    work_id: str,
    action: str,
    chapter_id: str,
    title: Optional[str] = None,
    content: Optional[str] = None,
    new_order: Optional[int] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """统一的章节修改工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user.id
        ).first()
        
        if not work:
            return ToolResult(
                success=False,
                error="作品不存在或无权访问"
            )
        
        # 查找章节
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        ).first()
        
        if not chapter:
            # 提供更详细的错误信息
            all_chapters = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user.id
            ).all()
            
            if all_chapters:
                chapter_list = [f"'{ch.id}': {ch.title}" for ch in all_chapters[:5]]
                error_msg = f"未找到章节 ID: {chapter_id}\n\n"
                error_msg += f"当前作品的可用章节 ID：\n" + "\n".join(chapter_list)
                if len(all_chapters) > 5:
                    error_msg += f"\n... 还有 {len(all_chapters) - 5} 个章节"
            else:
                error_msg = f"未找到章节 ID: {chapter_id}。当前作品还没有任何章节。"
            
            return ToolResult(
                success=False,
                error=error_msg + "\n\n请先调用 get_chapter_tree 获取正确的章节ID"
            )
        
        # 执行操作
        if action == "delete":
            return await _delete_chapter(db, chapter, user.id)
        elif action == "update":
            return await _update_chapter(db, chapter, title, content)
        elif action == "move":
            if new_order is None:
                return ToolResult(
                    success=False,
                    error="移动章节需要提供 new_order 参数"
                )
            return await _move_chapter(db, chapter, new_order, user.id)
        else:
            return ToolResult(
                success=False,
                error=f"不支持的操作类型: {action}。支持的操作：delete, update, move"
            )
        
    except Exception as e:
        logger.error(f"章节操作失败: {e}")
        return ToolResult(
            success=False,
            error=f"章节操作失败: {str(e)}"
        )


async def _delete_chapter(db: Session, chapter: Chapter, user_id: int) -> ToolResult:
    """删除章节"""
    deleted_title = chapter.title
    deleted_order = chapter.order
    work_id = chapter.work_id
    volume_id = chapter.volume_id
    
    # 删除章节
    db.delete(chapter)
    db.commit()
    
    # 重新排序
    from app.api.endpoints.chapters import reorder_all_chapters, reorder_chapters_in_volume
    reorder_all_chapters(db, work_id, user_id)
    if volume_id:
        reorder_chapters_in_volume(db, volume_id, user_id)
    
    logger.info(f"✅ 删除章节成功: '{deleted_title}' (order={deleted_order})")
    
    return ToolResult(
        success=True,
        message=f"成功删除章节《{deleted_title}》（第{deleted_order}章），已自动重排序后续章节",
        data={
            "deleted_chapter": {
                "title": deleted_title,
                "order": deleted_order
            }
        }
    )


async def _update_chapter(
    db: Session,
    chapter: Chapter,
    title: Optional[str],
    content: Optional[str]
) -> ToolResult:
    """更新章节"""
    updated_fields = []
    
    if title is not None:
        old_title = chapter.title
        chapter.title = title
        updated_fields.append(f"标题: '{old_title}' → '{title}'")
    
    if content is not None:
        old_word_count = chapter.word_count or 0
        chapter.content = content
        chapter.word_count = len(content)
        updated_fields.append(f"内容: {old_word_count}字 → {len(content)}字")
    
    if not updated_fields:
        return ToolResult(
            success=False,
            error="没有提供要更新的字段（title 或 content）"
        )
    
    db.commit()
    
    logger.info(f"✅ 更新章节成功: '{chapter.title}'")
    
    return ToolResult(
        success=True,
        message=f"成功更新章节《{chapter.title}》\n更新内容：\n" + "\n".join(updated_fields),
        data={
            "chapter_id": chapter.id,
            "title": chapter.title,
            "word_count": chapter.word_count
        }
    )


async def _move_chapter(
    db: Session,
    chapter: Chapter,
    new_order: int,
    user_id: int
) -> ToolResult:
    """移动章节"""
    old_order = chapter.order
    work_id = chapter.work_id
    
    # 更新顺序
    chapter.order = new_order
    db.commit()
    
    # 重新排序
    from app.api.endpoints.chapters import reorder_all_chapters
    reorder_all_chapters(db, work_id, user_id)
    
    logger.info(f"✅ 移动章节成功: '{chapter.title}' {old_order} → {new_order}")
    
    return ToolResult(
        success=True,
        message=f"成功移动章节《{chapter.title}》：第{old_order}章 → 第{new_order}章",
        data={
            "chapter_id": chapter.id,
            "title": chapter.title,
            "old_order": old_order,
            "new_order": new_order
        }
    )


@tool(
    name="generate_content",
    description="""统一的内容生成工具（章节、对话、描述）。

**🚨 使用前提**：必须先调用 get_chapter_tree 获取章节信息

**支持的内容类型**：
1. **chapter**：生成完整章节内容
2. **dialogue**：生成对话片段
3. **description**：生成场景描述

**使用场景**：
- 为第六章生成内容 → content_type="chapter", chapter_id="从get_chapter_tree获取"
- 生成对话 → content_type="dialogue", chapter_id="...", requirements="两人争吵的对话"
- 生成场景描述 → content_type="description", chapter_id="...", requirements="森林场景"

**参数说明**：
- content_type: 内容类型（chapter/dialogue/description）
- chapter_id: 目标章节ID（必须从 get_chapter_tree 结果中获取）
- target_word_count: 目标字数（可选，默认2000）
- requirements: 生成要求（可选，如"悬疑氛围"、"快节奏"）
- context: 额外上下文（可选）

**注意**：
- 生成的内容会自动保存到指定章节
- 如果章节已有内容，会覆盖原内容""",
    category="content",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "content_type",
            "type": "string",
            "description": "内容类型：chapter（章节）、dialogue（对话）、description（描述）",
            "required": True
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "目标章节ID（必须从 get_chapter_tree 结果中获取）",
            "required": True
        },
        {
            "name": "target_word_count",
            "type": "integer",
            "description": "目标字数（默认2000）",
            "required": False
        },
        {
            "name": "requirements",
            "type": "string",
            "description": "生成要求（如'悬疑氛围'、'快节奏'）",
            "required": False
        },
        {
            "name": "context",
            "type": "string",
            "description": "额外上下文信息",
            "required": False
        }
    ]
)
async def generate_content_tool(
    work_id: str,
    content_type: str,
    chapter_id: str,
    target_word_count: int = 2000,
    requirements: Optional[str] = None,
    context: Optional[str] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """统一的内容生成工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user.id
        ).first()
        
        if not work:
            return ToolResult(
                success=False,
                error="作品不存在或无权访问"
            )
        
        # 查找章节
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        ).first()
        
        if not chapter:
            # 提供更详细的错误信息
            all_chapters = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user.id
            ).all()
            
            if all_chapters:
                chapter_list = [f"'{ch.id}': {ch.title}" for ch in all_chapters[:5]]
                error_msg = f"未找到章节 ID: {chapter_id}\n\n"
                error_msg += f"当前作品的可用章节 ID：\n" + "\n".join(chapter_list)
                if len(all_chapters) > 5:
                    error_msg += f"\n... 还有 {len(all_chapters) - 5} 个章节"
            else:
                error_msg = f"未找到章节 ID: {chapter_id}。当前作品还没有任何章节。"
            
            return ToolResult(
                success=False,
                error=error_msg + "\n\n请先调用 get_chapter_tree 获取正确的章节ID"
            )
        
        # 根据内容类型生成
        if content_type == "chapter":
            return await _generate_chapter_content(
                db, work, chapter, target_word_count, requirements, context
            )
        elif content_type == "dialogue":
            return await _generate_dialogue(
                db, work, chapter, target_word_count, requirements, context
            )
        elif content_type == "description":
            return await _generate_description(
                db, work, chapter, target_word_count, requirements, context
            )
        else:
            return ToolResult(
                success=False,
                error=f"不支持的内容类型: {content_type}。支持的类型：chapter, dialogue, description"
            )
        
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        logger.error(f"内容生成失败: {e}\n{error_detail}")
        return ToolResult(
            success=False,
            error=f"内容生成失败: {str(e) if str(e) else type(e).__name__}"
        )


async def _generate_chapter_content(
    db: Session,
    work: Work,
    chapter: Chapter,
    target_word_count: int,
    requirements: Optional[str],
    context: Optional[str]
) -> ToolResult:
    """生成完整章节内容"""
    # 构建提示词
    prompt = f"""请为小说《{work.work_name}》的章节《{chapter.title}》生成内容。

目标字数：{target_word_count}字

**重要要求**：
1. 不要包含章节标题（标题已经是"{chapter.title}"）
2. 直接从正文内容开始
3. 不要包含任何解释、元信息或额外说明
4. 只输出纯正文内容
"""
    
    if requirements:
        prompt += f"\n特殊要求：{requirements}"
    
    if context:
        prompt += f"\n上下文：{context}"
    
    # 调用 LLM 生成
    # 根据目标字数计算 max_tokens（中文约 1.5 tokens/字，加上标点和格式）
    estimated_tokens = int(target_word_count * 2.5)  # 留出足够空间
    max_tokens = max(estimated_tokens, 4000)  # 至少 4000 tokens
    
    llm = get_llm_provider()
    response = await llm.chat(
        [Message(role="user", content=prompt)],
        max_tokens=max_tokens
    )
    
    generated_content = response.content.strip()
    
    # 移除可能的标题（如果 LLM 还是生成了）
    lines = generated_content.split('\n')
    if lines and lines[0].strip() == chapter.title:
        # 如果第一行是标题，移除它
        generated_content = '\n'.join(lines[1:]).strip()
    
    # 计算实际中文字数（不包括标点、空格、换行）
    chinese_chars = re.findall(r'[\u4e00-\u9fff]', generated_content)
    actual_word_count = len(chinese_chars)
    
    # 保存到数据库
    chapter.content = generated_content
    chapter.word_count = actual_word_count
    db.commit()
    
    logger.info(f"✅ 生成章节内容成功: '{chapter.title}' ({actual_word_count}字)")
    
    return ToolResult(
        success=True,
        message=f"成功为章节《{chapter.title}》生成内容（{actual_word_count}字）",
        data={
            "chapter_id": chapter.id,
            "title": chapter.title,
            "word_count": actual_word_count,
            "content_preview": generated_content[:200] + "..."
        }
    )


async def _generate_dialogue(
    db: Session,
    work: Work,
    chapter: Chapter,
    target_word_count: int,
    requirements: Optional[str],
    context: Optional[str]
) -> ToolResult:
    """生成对话片段"""
    prompt = f"""请为小说《{work.work_name}》的章节《{chapter.title}》生成对话片段。

目标字数：约{target_word_count}字
"""
    
    if requirements:
        prompt += f"对话要求：{requirements}\n"
    
    if context:
        prompt += f"场景上下文：{context}\n"
    
    prompt += "\n请生成自然流畅的对话，包含必要的对话标签和动作描写。"
    
    # 根据目标字数计算 max_tokens
    estimated_tokens = int(target_word_count * 2.5)
    max_tokens = max(estimated_tokens, 2000)
    
    llm = get_llm_provider()
    response = await llm.chat(
        [Message(role="user", content=prompt)],
        max_tokens=max_tokens
    )
    
    generated_content = response.content
    
    return ToolResult(
        success=True,
        message=f"成功生成对话片段（{len(generated_content)}字）",
        data={
            "content": generated_content,
            "word_count": len(generated_content)
        }
    )


async def _generate_description(
    db: Session,
    work: Work,
    chapter: Chapter,
    target_word_count: int,
    requirements: Optional[str],
    context: Optional[str]
) -> ToolResult:
    """生成场景描述"""
    prompt = f"""请为小说《{work.work_name}》的章节《{chapter.title}》生成场景描述。

目标字数：约{target_word_count}字
"""
    
    if requirements:
        prompt += f"描述要求：{requirements}\n"
    
    if context:
        prompt += f"场景信息：{context}\n"
    
    prompt += "\n请生成生动细腻的场景描述，注重感官细节。"
    
    # 根据目标字数计算 max_tokens
    estimated_tokens = int(target_word_count * 2.5)
    max_tokens = max(estimated_tokens, 2000)
    
    llm = get_llm_provider()
    response = await llm.chat(
        [Message(role="user", content=prompt)],
        max_tokens=max_tokens
    )
    
    generated_content = response.content
    
    return ToolResult(
        success=True,
        message=f"成功生成场景描述（{len(generated_content)}字）",
        data={
            "content": generated_content,
            "word_count": len(generated_content)
        }
    )

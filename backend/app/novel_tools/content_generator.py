"""
章节内容生成工具
支持流式生成章节内容，并实时推送到前端聊天界面
"""

from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
import asyncio

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, Volume, Chapter, User
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger
from app.utils.paragraph_formatter import format_paragraphs

logger = get_logger(__name__)

# 全局事件队列，用于传递流式内容
_content_stream_queue = None

def set_content_stream_queue(queue):
    """设置内容流队列"""
    global _content_stream_queue
    _content_stream_queue = queue

def get_content_stream_queue():
    """获取内容流队列"""
    return _content_stream_queue


@tool(
    name="generate_chapter_content",
    description="流式生成章节内容。根据章节标题、大纲、前文等信息，使用AI生成章节正文内容。支持流式输出，实时展示生成进度。\n\n**使用前提**：必须先调用 get_chapter_tree 工具获取章节ID，不能直接使用章节标题。\n\n**使用步骤**：\n1. 调用 get_chapter_tree 获取章节树\n2. 从结果中找到目标章节的 chapter_id\n3. 使用该 chapter_id 调用本工具生成内容",
    category="content",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID（必须从 get_chapter_tree 结果中获取，不能使用章节标题或序号）",
            "required": True
        },
        {
            "name": "target_word_count",
            "type": "integer",
            "description": "目标字数（可选，默认2000字）",
            "required": False
        },
        {
            "name": "writing_style",
            "type": "string",
            "description": "写作风格（可选，如：轻松幽默、严肃正经、悬疑紧张等）",
            "required": False
        },
        {
            "name": "outline",
            "type": "string",
            "description": "章节大纲或要点（可选）",
            "required": False
        }
    ]
)
async def generate_chapter_content_tool(
    work_id: str,
    chapter_id: str,
    target_word_count: int = 2000,
    writing_style: Optional[str] = None,
    outline: Optional[str] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """生成章节内容工具（支持流式输出）"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 确保 work_id 是字符串类型
        work_id = str(work_id)
        
        logger.info(f"Generating chapter content: work_id={work_id}, chapter_id={chapter_id}, target_words={target_word_count}")
        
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
        
        # 获取章节信息
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        ).first()
        
        if not chapter:
            return ToolResult(
                success=False,
                error="章节不存在或无权访问"
            )
        
        # 获取卷信息
        volume = None
        if chapter.volume_id:
            volume = db.query(Volume).filter(Volume.id == chapter.volume_id).first()
        
        # 获取前面的章节作为上下文（最多3章）
        previous_chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.volume_id == chapter.volume_id,
            Chapter.user_id == user.id,
            Chapter.order < chapter.order
        ).order_by(Chapter.order.desc()).limit(3).all()
        
        previous_chapters.reverse()  # 按正序排列
        
        # 构建上下文信息
        context_parts = []
        
        context_parts.append(f"**作品信息**")
        context_parts.append(f"- 作品名称：{work.work_name}")
        context_parts.append(f"- 小说类型：{work.novel_genre}")
        context_parts.append(f"- 写作风格：{work.writing_style}")
        if work.core_selling_point:
            context_parts.append(f"- 核心卖点：{work.core_selling_point}")
        if work.core_theme:
            context_parts.append(f"- 核心主题：{work.core_theme}")
        
        if volume:
            context_parts.append(f"\n**卷信息**")
            context_parts.append(f"- 卷名称：{volume.title}")
        
        context_parts.append(f"\n**当前章节**")
        context_parts.append(f"- 章节标题：{chapter.title}")
        context_parts.append(f"- 章节序号：第 {chapter.order} 章")
        
        if outline:
            context_parts.append(f"- 章节大纲：{outline}")
        
        if previous_chapters:
            context_parts.append(f"\n**前文摘要**（最近 {len(previous_chapters)} 章）")
            for prev_ch in previous_chapters:
                content_preview = (prev_ch.content or "")[:200]
                if len(prev_ch.content or "") > 200:
                    content_preview += "..."
                context_parts.append(f"- 第 {prev_ch.order} 章《{prev_ch.title}》：{content_preview}")
        
        context = "\n".join(context_parts)
        
        # 构建生成提示
        style_instruction = f"写作风格：{writing_style}。" if writing_style else ""
        
        system_prompt = f"""你是一位专业的小说作家。请根据提供的信息，为当前章节生成精彩的正文内容。

**格式要求**：
1. 使用 Markdown 格式输出
2. 段落之间用空行分隔（\\n\\n）
3. 直接输出章节正文，不要添加任何标题、说明或元信息

**分段原则**（重要）：
1. **对话分段**：每个人说话都要换行独立成段
   示例：
   "你觉得这一切会结束吗？"他轻声问道。
   
   "我不知道。"她的声音低得几乎听不见。

2. **场景转换分段**：时间/地点变化时必须换行
   示例：
   他推开门，灰尘簌簌落下。
   
   第二天清晨，阳光洒进房间。

3. **强调分段**：重要信息或短句独立成段，增强冲击力
   示例：
   他翻遍了所有抽屉，找遍了每个角落。
   
   它就这样消失了。
   
   连同她一起。

4. **段落长度**：每段 150-300 字为宜，避免过长或过短

**内容要求**：
1. 字数：约 {target_word_count} 字
2. {style_instruction}
3. 保持与前文的连贯性
4. 情节推进自然，人物刻画生动
5. 语言流畅，富有感染力

**上下文信息**：
{context}

请开始创作："""

        user_prompt = f"请为《{chapter.title}》生成约 {target_word_count} 字的章节内容。"
        
        # 使用 LLM 流式生成
        llm = get_llm_provider()
        
        generated_content = ""
        
        # 获取全局队列
        queue = get_content_stream_queue()
        
        # 发送开始事件
        if queue:
            await queue.put({
                "type": "content_stream_start",
                "chapter_id": chapter_id,
                "chapter_title": chapter.title,
                "target_word_count": target_word_count
            })
        
        logger.info(f"开始流式生成章节内容: {chapter.title}")
        
        # 流式生成
        async for chunk in llm.stream_chat(
            messages=[
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ],
            temperature=0.8,
            max_tokens=target_word_count * 2  # 预留空间
        ):
            if chunk:
                generated_content += chunk
                
                # 实时发送每个chunk
                if queue:
                    await queue.put({
                        "type": "content_stream_chunk",
                        "chapter_id": chapter_id,
                        "content": chunk,
                        "total_length": len(generated_content)
                    })
        
        # 轻量级分段优化（温和模式，保留 AI 创作意图）
        logger.info("开始轻量级分段优化...")
        formatted_content = format_paragraphs(generated_content)
        logger.info(f"分段优化完成，段落数: {formatted_content.count(chr(10)) // 2 + 1}")
        
        # 发送完成事件
        if queue:
            await queue.put({
                "type": "content_stream_end",
                "chapter_id": chapter_id,
                "total_length": len(formatted_content),
                "word_count": len(formatted_content)
            })
        
        # 保存到数据库（使用格式化后的内容）
        chapter.content = formatted_content
        chapter.word_count = len(formatted_content)
        db.commit()
        db.refresh(chapter)
        
        logger.info(f"章节内容生成并保存完成: {len(formatted_content)} 字")
        
        # 返回结果
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter_id,
                "chapter_title": chapter.title,
                "generated_length": len(formatted_content),
                "word_count": len(formatted_content),
                "target_word_count": target_word_count,
                "saved": True,
                "formatted": True
            },
            message=f"成功生成并保存章节《{chapter.title}》内容，共 {len(formatted_content)} 字（已智能分段）"
        )
        
    except Exception as e:
        logger.error(f"Generate chapter content failed: {e}", exc_info=True)
        
        # 发送错误事件
        queue = get_content_stream_queue()
        if queue:
            await queue.put({
                "type": "content_stream_error",
                "chapter_id": chapter_id,
                "error": str(e)
            })
        
        return ToolResult(
            success=False,
            error=f"生成章节内容失败: {str(e)}"
        )

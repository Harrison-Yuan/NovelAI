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
    ],
    require_extractable=True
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
    from app.novel_tools.tool_standards import ErrorStandard, ToolResultStandard
    
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error=ErrorStandard.invalid_parameter("db/user", "缺少数据库会话或用户信息")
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
                error=ErrorStandard.not_found("作品", work_id)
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
                error=ErrorStandard.not_found("章节", chapter_id)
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
        
        system_prompt = f"""你是一位专业的网文作家。请直接创作章节正文内容，严格遵循网文分段最佳实践。

**核心要求**：
1. 直接输出小说正文，不要任何前缀、标题或说明
2. 字数：约 {target_word_count} 字
3. {style_instruction}
4. 使用 Markdown 格式，段落之间用空行（\\n\\n）分隔

**网文分段黄金法则（必须严格遵守）**：

【段落长度】
- 每段控制在 100-150 字，最多不超过 200 字
- 手机阅读体验优先，段落越短越好
- 避免大段文字堆砌，影响阅读节奏

【对话分段】
✅ 正确示例：
"站住！"一个喊哧的声音突然从身后传来。

林远猛地转身，看到一个穿着破烂斗篷的人影从废墟的阴影中走出。

"你是谁？为什么会在这里？"那人用警惕的目光打量着林远，语气中充满敌意。

❌ 错误示例：
"站住！"

一个喊哧的声音突然从身后传来。（❌ 动作描写应该和对话在同一段）

"你是谁？

为什么会在这里？"（❌ 引号不能分开）

【规则细则】
1. **纯对话独立成段**：只有对话内容，没有动作描写
   "站住！"
   
2. **对话+动作同段**：对话后紧跟的动作描写必须在同一段
   "站住！"一个喊哧的声音突然从身后传来。
   
3. **不同人物对话换行**：每个人物的对话必须独立成段
   "你好。"他说。
   
   "你好。"她回应道。
   
4. **时间/场景转换独立成段**
   第二天清晨。
   
   与此同时，在城市的另一边。
   
5. **强调句独立成段**：用于制造悬念或强调关键信息
   就这样结束了。
   
   完了！

【节奏控制】
- 紧张场景：短段落（50-100字），快节奏
- 平缓场景：中等段落（100-150字），正常节奏
- 描写场景：可适当长段落（150-200字），但不超过200字

【禁止事项】
❌ 禁止超过 200 字的段落
❌ 禁止引号和内容分离
❌ 禁止动作描写和对话分离
❌ 禁止多个人物对话挤在同一段

【符号完整性与格式规范】
1. **成对符号必须完整**：
   - 引号：" " 必须成对出现在同一段落
   - 括号：（ ）必须成对出现在同一段落
   - 书名号：《 》必须成对出现在同一段落
   
2. **符号位置规范**：
   ✅ 正确：
   "你好吗？"他微笑着问道。
   
   ❌ 错误：
   "你好吗？
   "他微笑着问道。（❌ 后引号不能换行）
   
3. **对话格式规范**：
   - 对话内容和引号必须在同一行
   - 说话人的动作描写紧跟在引号后，不换行
   - 示例："我明白了。"她点了点头，眼中闪过一丝释然。
   
4. **标点符号规范**：
   - 使用中文标点：。，！？；：""（）《》
   - 对话结束用句号、问号或感叹号，不用逗号
   - 省略号用……（6个点），不用...（3个点）
   
5. **段落完整性**：
   - 每个段落必须是完整的语义单元
   - 不能在句子中间断开
   - 不能在对话中间断开
   
6. **格式检查清单**：
   ✓ 所有引号都成对且在同一段
   ✓ 所有括号都成对且在同一段
   ✓ 对话和动作描写在同一段
   ✓ 段落长度不超过 200 字
   ✓ 使用中文标点符号
   ✓ 段落之间用空行分隔

**上下文信息**：
{context}

现在请直接开始创作正文内容，严格遵守以上所有规则："""

        user_prompt = f"章节标题：《{chapter.title}》\n目标字数：{target_word_count} 字\n\n请直接开始创作："
        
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
        
        # 使用统一的消息格式
        message = ToolResultStandard.format_success_message(
            emoji="✅",
            action="成功生成并保存",
            resource_type="章节",
            resource_name=chapter.title,
            details={"字数": f"{len(formatted_content)} 字", "状态": "已智能分段"}
        )
        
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
                "formatted": True,
                "work_id": work_id,
                "work_title": work.work_name,
                "order": chapter.order
            },
            message=message,
            extractable_values={
                "CHAPTER_ID": chapter_id,
                "CHAPTER_TITLE": chapter.title,
                "CHAPTER_ORDER": chapter.order,
                "WORD_COUNT": len(formatted_content),
                "GENERATED_LENGTH": len(formatted_content),
                "WORK_ID": work_id,
                "WORK_TITLE": work.work_name
            }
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
            error=ErrorStandard.operation_failed("生成章节内容", str(e))
        )

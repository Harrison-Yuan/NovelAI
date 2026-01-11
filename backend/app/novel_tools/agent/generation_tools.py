"""
章节内容生成工具 - 本地化版本

使用 project_context 和 World Bible 进行续写，支持流式生成
"""

from typing import Optional
from pathlib import Path
import asyncio

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.services.project.project_context import project_context
from app.services.world_bible import WorldBibleStore
from app.novel_tools.query.chapter_query import ChapterQueryService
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
    name="generate_chapter_content_local",
    description="流式生成章节内容（本地化版本）。根据章节标题、大纲、前文等信息，结合 World Bible 上下文，使用 AI 生成章节正文内容。\n\n**使用前提**：必须先调用 get_chapter_tree 工具获取章节信息。\n\n**特点**：\n- 自动集成 World Bible 上下文（文风、人物、伏笔）\n- 使用本地文件系统，无需 SQLite 依赖\n- 支持流式输出",
    category="content",
    parameters=[
        {
            "name": "chapter_order",
            "type": "integer",
            "description": "章节序号（1-based）",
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
        },
        {
            "name": "user_requirements",
            "type": "string",
            "description": "用户的具体续写要求（可选）",
            "required": False
        }
    ],
    require_extractable=True
)
async def generate_chapter_content_local_tool(
    chapter_order: int,
    target_word_count: int = 2000,
    writing_style: Optional[str] = None,
    outline: Optional[str] = None,
    user_requirements: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """生成章节内容工具（本地化版本，集成 World Bible）"""
    
    try:
        # 1. 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="请先打开一个作品项目"
            )
        
        project_path = project_context.get_project_path()
        work_name = project_context.get_work_name() or project_path.name
        config = project_context.get_config() or {}
        
        logger.info(f"📝 开始生成章节内容: 第{chapter_order}章, 目标{target_word_count}字")
        
        # 2. 获取章节信息
        chapter_service = ChapterQueryService(str(project_path))
        chapter_info = await chapter_service.get_chapter_by_order(chapter_order)
        
        if not chapter_info:
            return ToolResult(
                success=False,
                error=f"找不到第{chapter_order}章"
            )
        
        chapter_id = chapter_info.get("chapter_id")
        chapter_title = chapter_info.get("title", f"第{chapter_order}章")
        
        # 3. 获取 World Bible 上下文
        wb_context = await _get_world_bible_context(project_path)
        
        # 4. 获取前文内容
        previous_context = await _get_previous_context(chapter_service, chapter_order)
        
        # 5. 构建完整上下文
        context = _build_generation_context(
            work_name=work_name,
            config=config,
            chapter_order=chapter_order,
            chapter_title=chapter_title,
            outline=outline,
            user_requirements=user_requirements,
            wb_context=wb_context,
            previous_context=previous_context
        )
        
        # 6. 构建生成提示
        style_instruction = f"写作风格：{writing_style}。" if writing_style else ""
        system_prompt = _build_system_prompt(target_word_count, style_instruction, context)
        user_prompt = f"章节标题：《{chapter_title}》\n目标字数：{target_word_count} 字\n\n请直接开始创作："
        
        # 7. 使用 LLM 流式生成
        llm = get_llm_provider()
        generated_content = ""
        
        # 获取全局队列
        queue = get_content_stream_queue()
        
        # 发送开始事件
        if queue:
            await queue.put({
                "type": "content_stream_start",
                "chapter_id": chapter_id,
                "chapter_title": chapter_title,
                "target_word_count": target_word_count
            })
        
        logger.info(f"🤖 开始流式生成: {chapter_title}")
        
        # 流式生成
        async for chunk in llm.stream_chat(
            messages=[
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ],
            temperature=0.8,
            max_tokens=target_word_count * 2
        ):
            if chunk:
                generated_content += chunk
                
                if queue:
                    await queue.put({
                        "type": "content_stream_chunk",
                        "chapter_id": chapter_id,
                        "content": chunk,
                        "total_length": len(generated_content)
                    })
        
        # 8. 分段优化
        logger.info("📐 开始分段优化...")
        formatted_content = format_paragraphs(generated_content)
        
        # 9. 一致性检查 + 自愈 🔥
        logger.info("🔍 开始一致性检查与自愈...")
        final_content = formatted_content
        consistency_issues = []
        try:
            from app.langgraph_agent.subagents import ConsistencySubagent
            consistency_subagent = ConsistencySubagent(str(project_path))
            
            # 使用一站式 check_and_fix（自动修复 warning 级别问题）
            fixed_content, consistency_report = await consistency_subagent.check_and_fix(
                content=formatted_content,
                chapter_order=chapter_order
            )
            
            # 使用修复后的内容
            if fixed_content != formatted_content:
                final_content = fixed_content
                logger.info(f"🔧 已自动修复部分问题")
            
            if consistency_report.issues:
                consistency_issues = [i.to_dict() for i in consistency_report.issues]
                logger.warning(f"⚠️ 剩余 {len(consistency_issues)} 个问题需人工处理")
                
                # 发送一致性检查结果
                if queue:
                    await queue.put({
                        "type": "consistency_report",
                        "chapter_id": chapter_id,
                        "issues": consistency_issues,
                        "error_count": consistency_report.error_count,
                        "warning_count": consistency_report.warning_count,
                        "has_errors": consistency_report.has_errors,
                        "auto_fixed": fixed_content != formatted_content
                    })
            else:
                logger.info("✅ 一致性检查通过（无问题或已全部修复）")
        except Exception as e:
            logger.warning(f"一致性检查失败（不影响保存）: {e}")
            final_content = formatted_content
        
        # 10. 发送完成事件
        if queue:
            await queue.put({
                "type": "content_stream_end",
                "chapter_id": chapter_id,
                "total_length": len(final_content),
                "word_count": len(final_content)
            })
        
        # 11. 保存到本地文件（使用修复后的内容）
        await _save_chapter_content(project_path, chapter_info, final_content)
        
        logger.info(f"✅ 章节生成完成: {len(formatted_content)} 字")
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter_id,
                "chapter_title": chapter_title,
                "chapter_order": chapter_order,
                "generated_length": len(formatted_content),
                "word_count": len(formatted_content),
                "target_word_count": target_word_count,
                "saved": True,
                "formatted": True,
                "work_name": work_name
            },
            message=f"✅ 成功生成并保存《{chapter_title}》，共 {len(formatted_content)} 字",
            extractable_values={
                "CHAPTER_ID": chapter_id,
                "CHAPTER_TITLE": chapter_title,
                "CHAPTER_ORDER": chapter_order,
                "WORD_COUNT": len(formatted_content),
                "GENERATED_LENGTH": len(formatted_content)
            }
        )
        
    except Exception as e:
        logger.error(f"❌ 生成章节内容失败: {e}", exc_info=True)
        
        queue = get_content_stream_queue()
        if queue:
            await queue.put({
                "type": "content_stream_error",
                "chapter_id": chapter_order,
                "error": str(e)
            })
        
        return ToolResult(
            success=False,
            error=f"生成章节内容失败: {str(e)}"
        )


async def _get_world_bible_context(project_path: Path) -> str:
    """获取 World Bible 上下文"""
    try:
        store = WorldBibleStore(str(project_path))
        wb = store.load()
        
        parts = []
        
        # 文风特征
        if wb.style:
            style = wb.style
            style_parts = []
            if style.pov:
                style_parts.append(f"视角:{style.pov}")
            if style.tone:
                style_parts.append(f"语气:{style.tone}")
            if style.pace:
                style_parts.append(f"节奏:{style.pace}")
            if style_parts:
                parts.append("【文风】" + "，".join(style_parts))
        
        # 主要人物
        if wb.entities:
            persons = [e for e in wb.entities if e.type == "Person"]
            sorted_persons = sorted(persons, key=lambda x: x.appearance_count, reverse=True)[:5]
            if sorted_persons:
                names = [f"{p.name}({p.role or '角色'})" for p in sorted_persons]
                parts.append("【主要人物】" + "、".join(names))
        
        # 活跃伏笔
        if wb.hooks and wb.hooks.open_loops:
            active_hooks = [h for h in wb.hooks.open_loops if h.status == "active"][:3]
            if active_hooks:
                hooks_text = "；".join([h.description[:30] for h in active_hooks])
                parts.append("【活跃伏笔】" + hooks_text)
        
        return "\n".join(parts) if parts else ""
    
    except Exception as e:
        logger.warning(f"获取 World Bible 上下文失败: {e}")
        return ""


async def _get_previous_context(chapter_service: ChapterQueryService, chapter_order: int) -> str:
    """获取前文上下文"""
    try:
        parts = []
        
        # 获取前2章的摘要
        for prev_order in range(max(1, chapter_order - 2), chapter_order):
            prev_chapter = await chapter_service.get_chapter_by_order(prev_order)
            if prev_chapter:
                content = prev_chapter.get("content", "")
                if content:
                    # 取最后500字
                    preview = content[-500:] if len(content) > 500 else content
                    parts.append(f"第{prev_order}章《{prev_chapter.get('title', '')}》：...{preview}")
        
        return "\n\n".join(parts) if parts else ""
    
    except Exception as e:
        logger.warning(f"获取前文上下文失败: {e}")
        return ""


def _build_generation_context(
    work_name: str,
    config: dict,
    chapter_order: int,
    chapter_title: str,
    outline: Optional[str],
    user_requirements: Optional[str],
    wb_context: str,
    previous_context: str
) -> str:
    """构建生成上下文"""
    parts = []
    
    # 作品信息
    parts.append(f"**作品信息**")
    parts.append(f"- 作品名称：{work_name}")
    if config.get("genre"):
        parts.append(f"- 小说类型：{config.get('genre')}")
    
    # World Bible 上下文
    if wb_context:
        parts.append(f"\n**创作上下文**")
        parts.append(wb_context)
    
    # 当前章节
    parts.append(f"\n**当前章节**")
    parts.append(f"- 章节标题：{chapter_title}")
    parts.append(f"- 章节序号：第 {chapter_order} 章")
    
    if outline:
        parts.append(f"- 章节大纲：{outline}")
    
    if user_requirements:
        parts.append(f"- 用户要求：{user_requirements}")
    
    # 前文内容
    if previous_context:
        parts.append(f"\n**前文摘要**")
        parts.append(previous_context)
    
    return "\n".join(parts)


def _build_system_prompt(target_word_count: int, style_instruction: str, context: str) -> str:
    """构建系统提示"""
    return f"""你是一位专业的网文作家。请直接创作章节正文内容，严格遵循网文分段最佳实践。

**核心要求**：
1. 直接输出小说正文，不要任何前缀、标题或说明
2. 字数：约 {target_word_count} 字
3. {style_instruction}
4. 使用 Markdown 格式，段落之间用空行分隔

**网文分段规则**：
- 每段控制在 100-150 字，最多不超过 200 字
- 对话和动作描写在同一段
- 不同人物对话换行
- 使用中文标点：。，！？；：""（）《》

**上下文信息**：
{context}

现在请直接开始创作正文内容："""


async def _save_chapter_content(project_path: Path, chapter_info: dict, content: str):
    """保存章节内容到本地文件"""
    try:
        file_path = chapter_info.get("file_path")
        if file_path:
            file_path = Path(file_path)
            if file_path.exists():
                file_path.write_text(content, encoding="utf-8")
                logger.info(f"💾 章节内容已保存到: {file_path}")
            else:
                logger.warning(f"章节文件不存在: {file_path}")
        else:
            logger.warning("章节信息中没有 file_path")
    except Exception as e:
        logger.error(f"保存章节内容失败: {e}")
        raise

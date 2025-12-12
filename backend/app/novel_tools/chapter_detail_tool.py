"""
章节详细信息查询工具
一站式获取章节所有信息，包括基本信息、内容摘要、人物、事件、矛盾
"""

import asyncio
from typing import Optional
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, Volume, Chapter, User
from app.core.logging_config import get_logger

# 导入其他工具（内部使用，不暴露给 Agent）
from app.novel_tools.chapter_tools import get_chapter_tree_tool
from app.novel_tools.chapter_query_tool import query_chapter_content
from app.novel_tools.graph_query_tool import query_entities, query_events, query_graph_conflicts

logger = get_logger(__name__)


@tool(
    name="get_chapter_detail",
    description="""一站式获取章节详细信息（推荐用于"第X章讲了什么"类查询）

**核心优势**：
- 一次调用获取所有信息（vs 传统需要5个工具调用）
- 支持按章节顺序查询（"第2章"）
- 自动整合多个数据源

**包含信息**：
- 📖 章节基本信息（标题、字数、状态等）
- 📝 内容摘要（FAISS语义搜索）
- 👥 出现人物（KuzuDB图数据库）
- ⚡ 主要事件（KuzuDB图数据库）
- ⚔️ 矛盾冲突（KuzuDB图数据库）

**使用场景**：
- "第二章讲了什么"
- "查看第三章的详细信息"
- "第一章有哪些人物和事件"

**查询方式**（二选一）：
1. chapter_order: 第几章（如 2 表示第二章）
2. chapter_id: 章节ID（精确查询）

**示例**：
- get_chapter_detail(work_id="abc", chapter_order=2)
- get_chapter_detail(work_id="abc", chapter_id="ch123")
""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "chapter_order",
            "type": "integer",
            "description": "第几章（如 2 表示第二章，与 chapter_id 二选一）",
            "required": False
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID（与 chapter_order 二选一）",
            "required": False
        },
        {
            "name": "include_content",
            "type": "boolean",
            "description": "是否包含内容摘要（默认 true）",
            "required": False
        },
        {
            "name": "include_entities",
            "type": "boolean",
            "description": "是否包含人物信息（默认 true）",
            "required": False
        },
        {
            "name": "include_events",
            "type": "boolean",
            "description": "是否包含事件序列（默认 true）",
            "required": False
        },
        {
            "name": "include_conflicts",
            "type": "boolean",
            "description": "是否包含矛盾信息（默认 true）",
            "required": False
        }
    ]
)
async def get_chapter_detail(
    work_id: str,
    chapter_order: Optional[int] = None,
    chapter_id: Optional[str] = None,
    include_content: bool = True,
    include_entities: bool = True,
    include_events: bool = True,
    include_conflicts: bool = True,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """
    一站式获取章节详细信息
    
    Args:
        work_id: 作品ID
        chapter_order: 第几章（可选）
        chapter_id: 章节ID（可选）
        include_content: 是否包含内容摘要
        include_entities: 是否包含人物信息
        include_events: 是否包含事件序列
        include_conflicts: 是否包含矛盾信息
        db: 数据库会话
        user: 用户信息
    
    Returns:
        ToolResult 包含格式化的章节详细信息
    """
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 确保 work_id 是字符串类型
        work_id = str(work_id)
        
        logger.info(f"获取章节详细信息: work_id={work_id}, chapter_order={chapter_order}, chapter_id={chapter_id}")
        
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
        
        # Step 1: 定位章节
        chapter = None
        
        if chapter_id:
            # 直接通过 ID 查询
            chapter = db.query(Chapter).filter(
                Chapter.id == chapter_id,
                Chapter.work_id == work_id,
                Chapter.user_id == user.id
            ).first()
            
            if not chapter:
                return ToolResult(
                    success=False,
                    error=f"未找到 ID 为 {chapter_id} 的章节"
                )
        
        elif chapter_order is not None:
            # 通过顺序查询：需要从章节树中找
            tree_result = await get_chapter_tree_tool(
                work_id=work_id,
                db=db,
                user=user
            )
            
            if not tree_result.success:
                return tree_result
            
            # 从树中找到第 N 章
            tree_data = tree_result.data
            found = False
            current_order = 0
            
            for volume in tree_data.get("volumes", []):
                for ch in volume.get("chapters", []):
                    current_order += 1
                    if current_order == chapter_order:
                        chapter_id = ch["chapter_id"]
                        found = True
                        break
                if found:
                    break
            
            if not found:
                return ToolResult(
                    success=False,
                    error=f"未找到第 {chapter_order} 章（作品共 {tree_data.get('total_chapters', 0)} 章）"
                )
            
            # 查询章节
            chapter = db.query(Chapter).filter(
                Chapter.id == chapter_id,
                Chapter.work_id == work_id,
                Chapter.user_id == user.id
            ).first()
        
        else:
            return ToolResult(
                success=False,
                error="必须提供 chapter_order 或 chapter_id 之一"
            )
        
        if not chapter:
            return ToolResult(
                success=False,
                error="章节不存在"
            )
        
        # Step 2: 获取基本信息
        volume = None
        if chapter.volume_id:
            volume = db.query(Volume).filter(Volume.id == chapter.volume_id).first()
        
        # Step 3: 并行获取详细信息
        # 注意：这些工具函数不在注册表中，只供内部使用
        tasks = []
        task_names = []
        
        if include_content:
            tasks.append(query_chapter_content(
                query=f"{chapter.title}的主要内容、核心情节、关键人物和矛盾",
                work_id=work_id,
                chapter_id=chapter.id,
                top_k=1
            ))
            task_names.append("content")
        
        if include_entities:
            tasks.append(query_entities(
                work_id=work_id,
                chapter_id=chapter.id
            ))
            task_names.append("entities")
        
        if include_events:
            tasks.append(query_events(
                work_id=work_id,
                chapter_id=chapter.id
            ))
            task_names.append("events")
        
        if include_conflicts:
            tasks.append(query_graph_conflicts(
                work_id=work_id,
                chapter_id=chapter.id
            ))
            task_names.append("conflicts")
        
        # 并行执行
        results = {}
        if tasks:
            task_results = await asyncio.gather(*tasks, return_exceptions=True)
            for name, result in zip(task_names, task_results):
                if isinstance(result, Exception):
                    logger.warning(f"获取 {name} 失败: {result}")
                    results[name] = None
                else:
                    results[name] = result
        
        # Step 4: 格式化输出
        output_lines = []
        
        # 标题
        output_lines.append(f"# {chapter.title}")
        output_lines.append("")
        
        # 基本信息
        output_lines.append("## 📖 基本信息")
        output_lines.append("")
        output_lines.append(f"- **字数**: {chapter.word_count:,} 字")
        if volume:
            output_lines.append(f"- **所属卷**: {volume.title}")
        output_lines.append(f"- **章节顺序**: 第 {chapter.order} 章")
        if chapter.created_at:
            output_lines.append(f"- **创建时间**: {chapter.created_at.strftime('%Y-%m-%d %H:%M')}")
        output_lines.append("")
        
        # 内容摘要
        if include_content and results.get("content"):
            output_lines.append("## 📝 内容摘要")
            output_lines.append("")
            output_lines.append(results["content"])
            output_lines.append("")
        
        # 出现人物
        if include_entities and results.get("entities"):
            output_lines.append("## 👥 出现人物")
            output_lines.append("")
            output_lines.append(results["entities"])
            output_lines.append("")
        
        # 主要事件
        if include_events and results.get("events"):
            output_lines.append("## ⚡ 主要事件")
            output_lines.append("")
            output_lines.append(results["events"])
            output_lines.append("")
        
        # 矛盾冲突
        if include_conflicts and results.get("conflicts"):
            output_lines.append("## ⚔️ 矛盾冲突")
            output_lines.append("")
            output_lines.append(results["conflicts"])
            output_lines.append("")
        
        formatted_output = "\n".join(output_lines)
        
        logger.info(f"✅ 章节详细信息获取成功: {chapter.title}")
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter.id,
                "title": chapter.title,
                "word_count": chapter.word_count,
                "volume_id": chapter.volume_id,
                "volume_title": volume.title if volume else None,
                "order": chapter.order,
                "content_summary": results.get("content"),
                "entities": results.get("entities"),
                "events": results.get("events"),
                "conflicts": results.get("conflicts")
            },
            message=formatted_output
        )
        
    except Exception as e:
        logger.error(f"获取章节详细信息失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"获取章节详细信息失败: {str(e)}"
        )

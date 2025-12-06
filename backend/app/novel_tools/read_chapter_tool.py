"""
read_chapter工具 - Cursor风格的read_file
快速、直接地读取章节内容
"""

from typing import Optional, Union
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, User, Chapter
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="read_chapter",
    description="""读取章节内容 - Cursor风格的read_file

**核心功能**:
- 快速直接读取章节内容
- 支持分段读取大章节
- 一步到位,无需多次查询

**使用场景**:
✅ 读取当前章节内容
✅ 读取指定章节内容  
✅ 大章节分段读取
✅ 快速访问章节文本
❌ 不知道章节号 → 用semantic_search
❌ 需要搜索内容 → 用exact_search
❌ 需要章节列表 → 用query_resource

**Cursor理念**:
- 类似Cursor的read_file工具
- 直接访问,不需要先查询ID
- 支持分段读取,避免一次性加载大文件
- 专注于快速内容访问

**参数说明**:
- chapter_number: 章节序号(可选,与chapter_id二选一)
  - 数字: 具体章节号,如1表示第一章
  - "current": 当前章节(从context获取)
- chapter_id: 章节ID(可选,与chapter_number二选一)
- offset: 开始位置(字符偏移,可选)
- limit: 读取长度(字符数,可选)

**返回数据**:
- 章节信息(ID、标题、序号)
- 章节内容(完整或分段)
- 分段信息(总长度、显示长度、是否有更多)

**示例**:
```
# 示例1: 读取当前章节
{
  "chapter_number": "current"
}

# 示例2: 读取第一章
{
  "chapter_number": 1
}

# 示例3: 读取大章节的前1000字
{
  "chapter_number": 5,
  "offset": 0,
  "limit": 1000
}

# 示例4: 继续读取接下来的1000字
{
  "chapter_number": 5,
  "offset": 1000,
  "limit": 1000
}

# 示例5: 通过ID读取
{
  "chapter_id": "ch_001"
}
```

**与其他工具的关系**:
- semantic_search: 找到相关章节 → read_chapter: 读取内容
- exact_search: 定位具体文本 → read_chapter: 查看上下文
- query_resource: 获取章节列表 → read_chapter: 读取某章
""",
    category="resource",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "chapter_number",
            "type": "string",
            "description": "章节序号(数字或'current'表示当前章节)",
            "required": False
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID",
            "required": False
        },
        {
            "name": "offset",
            "type": "integer",
            "description": "开始位置(字符偏移,默认0)",
            "required": False
        },
        {
            "name": "limit",
            "type": "integer",
            "description": "读取长度(字符数,默认全部)",
            "required": False
        }
    ]
)
async def read_chapter_tool(
    work_id: str,
    chapter_number: Optional[Union[int, str]] = None,
    chapter_id: Optional[str] = None,
    offset: int = 0,
    limit: Optional[int] = None,
    db: Session = None,
    user: User = None,
    context: dict = None,
    **kwargs
) -> ToolResult:
    """读取章节内容工具 - Cursor风格"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        work_id = str(work_id)
        logger.info(f"📖 读取章节: work_id={work_id}, chapter_number={chapter_number}, chapter_id={chapter_id}")
        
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
        
        # 1. 定位章节
        chapter = None
        
        if chapter_number is not None:
            # 处理"current"特殊值
            if str(chapter_number).lower() == "current":
                # 从context中获取当前章节
                if context and context.get("current_chapter"):
                    current_chapter_id = context.get("current_chapter")
                    chapter = db.query(Chapter).filter(
                        Chapter.id == current_chapter_id,
                        Chapter.work_id == work_id,
                        Chapter.user_id == user.id
                    ).first()
                    logger.info(f"从context获取当前章节: {current_chapter_id}")
                else:
                    return ToolResult(
                        success=False,
                        error="上下文中没有当前章节信息"
                    )
            else:
                # 按序号查找
                try:
                    chapter_num = int(chapter_number)
                    chapter = db.query(Chapter).filter(
                        Chapter.work_id == work_id,
                        Chapter.user_id == user.id,
                        Chapter.order == chapter_num
                    ).first()
                    logger.info(f"按序号查找章节: {chapter_num}")
                except ValueError:
                    return ToolResult(
                        success=False,
                        error=f"无效的章节序号: {chapter_number}"
                    )
        
        elif chapter_id:
            # 按ID查找
            chapter = db.query(Chapter).filter(
                Chapter.id == chapter_id,
                Chapter.work_id == work_id,
                Chapter.user_id == user.id
            ).first()
            logger.info(f"按ID查找章节: {chapter_id}")
        
        else:
            return ToolResult(
                success=False,
                error="必须提供chapter_number或chapter_id"
            )
        
        if not chapter:
            return ToolResult(
                success=False,
                error="章节不存在"
            )
        
        # 2. 获取内容
        content = chapter.content or ""
        total_length = len(content)
        
        # 3. 应用offset和limit
        if offset < 0:
            offset = 0
        
        if offset >= total_length:
            return ToolResult(
                success=False,
                error=f"偏移量({offset})超出章节长度({total_length})"
            )
        
        # 应用分段
        if limit is not None and limit > 0:
            displayed_content = content[offset:offset + limit]
            displayed_length = len(displayed_content)
            has_more = (offset + displayed_length) < total_length
        else:
            displayed_content = content[offset:]
            displayed_length = len(displayed_content)
            has_more = False
        
        # 4. 构建返回消息
        message_lines = [
            f"📖 《{chapter.title}》",
            f"章节序号: 第{chapter.order}章",
            f"字数: {chapter.word_count or len(content)}字",
        ]
        
        if offset > 0 or limit:
            message_lines.append(f"显示范围: {offset} - {offset + displayed_length} / {total_length}字")
            if has_more:
                message_lines.append("⚠️ 内容较长,已截断。使用offset和limit参数继续读取")
        
        message_lines.append("\n" + "="*50)
        message_lines.append(displayed_content[:300] + "..." if len(displayed_content) > 300 else displayed_content)
        
        message = "\n".join(message_lines)
        
        logger.info(f"✅ 读取章节成功: {chapter.title}, 显示{displayed_length}字")
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter.id,
                "chapter_title": chapter.title,
                "chapter_number": chapter.order,
                "content": displayed_content,
                "total_length": total_length,
                "displayed_length": displayed_length,
                "offset": offset,
                "has_more": has_more,
                "word_count": chapter.word_count or len(content),
                "volume_id": chapter.volume_id
            },
            message=message
        )
        
    except Exception as e:
        logger.error(f"❌ 读取章节失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"读取章节失败: {str(e)}"
        )

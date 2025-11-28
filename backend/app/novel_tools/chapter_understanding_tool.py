"""
章节理解工具

优先使用抽象索引理解章节内容，如果没有索引则建立索引
"""

from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, User, Chapter
from app.models.abstracts import ChapterAbstract
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="understand_chapter",
    description="""理解指定章节的内容，返回章节的核心抽象信息。

**使用场景**：
- 理解章节内容："第5章讲了什么？"
- 分析情节发展："这一章的核心情节是什么？"
- 查看角色动作："这章中主要角色做了什么？"
- 了解矛盾推进："这章中矛盾如何发展？"

**工作原理**：
1. 优先查询章节抽象索引（快速、高质量）
2. 如果没有索引，自动建立索引
3. 返回结构化的章节理解信息

**返回数据**：
- 核心情节：章节的主要情节发展
- 角色动作：主要角色的行为
- 矛盾推进：矛盾如何发展
- 情感基调：章节的情感氛围
- 承上启下：与前后章节的关系

**优势**：
- 不需要读取完整章节内容（节省token）
- 基于LLM提取的高质量抽象
- 快速响应（直接查询索引）""",
    category="content",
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
            "description": "章节序号（第几章）",
            "required": True
        }
    ]
)
async def understand_chapter_tool(
    work_id: str,
    chapter_number: int,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """理解章节内容工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        work_id = str(work_id)
        
        logger.info(f"Understanding chapter: work_id={work_id}, chapter_number={chapter_number}, user_id={user.id}")
        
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
            Chapter.work_id == work_id,
            Chapter.user_id == user.id,
            Chapter.order == chapter_number
        ).first()
        
        if not chapter:
            return ToolResult(
                success=False,
                error=f"第{chapter_number}章不存在"
            )
        
        # 1. 优先查询抽象索引
        chapter_abstract = db.query(ChapterAbstract).filter(
            ChapterAbstract.chapter_id == chapter.id,
            ChapterAbstract.user_id == user.id
        ).first()
        
        if chapter_abstract:
            # 有抽象索引，直接返回
            logger.info(f"✅ 使用抽象索引理解章节: {chapter.title}")
            
            abstract_data = chapter_abstract.abstract
            
            # 格式化输出
            lines = [
                f"📖 第{chapter_number}章：《{chapter.title}》",
                f"📊 字数：{chapter.word_count}",
                "",
                "**核心情节**：",
                abstract_data.get('core_plot', '暂无'),
                ""
            ]
            
            # 角色动作
            character_actions = abstract_data.get('character_actions', {})
            if character_actions:
                lines.append("**角色动作**：")
                for char_name, action in character_actions.items():
                    lines.append(f"  - {char_name}：{action}")
                lines.append("")
            
            # 矛盾推进
            conflict_progress = abstract_data.get('conflict_progress', {})
            if conflict_progress:
                lines.append("**矛盾推进**：")
                for conflict_name, progress in conflict_progress.items():
                    lines.append(f"  - {conflict_name}：{progress}")
                lines.append("")
            
            # 情感基调
            emotional_tone = abstract_data.get('emotional_tone', '')
            if emotional_tone:
                lines.append(f"**情感基调**：{emotional_tone}")
                lines.append("")
            
            # 承上启下
            connection = abstract_data.get('connection', {})
            if connection:
                if connection.get('from_previous'):
                    lines.append(f"**承接前文**：{connection['from_previous']}")
                if connection.get('to_next'):
                    lines.append(f"**引出后文**：{connection['to_next']}")
            
            message = "\n".join(lines)
            
            return ToolResult(
                success=True,
                data={
                    "work_id": work_id,
                    "chapter_number": chapter_number,
                    "chapter_id": chapter.id,
                    "chapter_title": chapter.title,
                    "has_abstract": True,
                    "abstract": abstract_data
                },
                message=message
            )
        
        # 2. 没有抽象索引，建立索引
        logger.info(f"⚠️ 章节没有抽象索引，开始建立索引: {chapter.title}")
        
        # 检查章节是否有内容
        if not chapter.content or len(chapter.content) < 100:
            return ToolResult(
                success=False,
                error=f"第{chapter_number}章内容不足，无法建立索引（至少需要100字）"
            )
        
        # 触发抽象索引
        try:
            from app.services.search.unified_index_coordinator import get_unified_index_coordinator
            
            coordinator = await get_unified_index_coordinator()
            
            # 触发章节抽象索引
            await coordinator.on_chapter_saved(
                db=db,
                work_id=work_id,
                chapter_id=chapter.id,
                user_id=user.id
            )
            
            logger.info(f"✅ 已触发章节抽象索引: {chapter.title}")
            
            return ToolResult(
                success=True,
                data={
                    "work_id": work_id,
                    "chapter_number": chapter_number,
                    "chapter_id": chapter.id,
                    "chapter_title": chapter.title,
                    "has_abstract": False,
                    "indexing_triggered": True
                },
                message=f"第{chapter_number}章《{chapter.title}》没有抽象索引，已触发索引建立。\n\n"
                        f"索引建立需要1-3秒，请稍后再次调用本工具查看章节理解。\n\n"
                        f"或者你可以先继续其他操作，系统会在后台完成索引。"
            )
        
        except Exception as e:
            logger.error(f"触发抽象索引失败: {e}")
            
            # 降级方案：返回章节基本信息
            return ToolResult(
                success=True,
                data={
                    "work_id": work_id,
                    "chapter_number": chapter_number,
                    "chapter_id": chapter.id,
                    "chapter_title": chapter.title,
                    "has_abstract": False,
                    "indexing_triggered": False,
                    "fallback": True
                },
                message=f"第{chapter_number}章《{chapter.title}》\n\n"
                        f"字数：{chapter.word_count}\n\n"
                        f"抽象索引暂时不可用，建议稍后重试。"
            )
        
    except Exception as e:
        logger.error(f"Understand chapter failed: {e}")
        return ToolResult(
            success=False,
            error=f"理解章节失败: {str(e)}"
        )


@tool(
    name="search_by_abstract",
    description="""基于抽象索引搜索相关章节，返回章节的核心信息。

**使用场景**：
- 情节查询："哪些章节写了主角的成长？"
- 角色查询："哪些章节中李明有重要行动？"
- 矛盾查询："哪些章节推进了师徒矛盾？"
- 主题查询："哪些章节的情感基调是紧张的？"

**工作原理**：
1. 使用语义搜索查询抽象索引
2. 返回最相关的章节抽象
3. 不读取完整章节内容（节省token）

**返回数据**：
- 相关章节列表（按相关度排序）
- 每个章节的核心抽象信息
- 相似度评分

**优势**：
- 基于高质量抽象的语义搜索
- 快速响应（不读取原文）
- 精准匹配核心内容""",
    category="search",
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
            "description": "搜索查询（描述你想找的内容）",
            "required": True
        },
        {
            "name": "max_results",
            "type": "integer",
            "description": "最大返回结果数（默认5）",
            "required": False
        }
    ]
)
async def search_by_abstract_tool(
    work_id: str,
    query: str,
    max_results: int = 5,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """基于抽象索引搜索工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        work_id = str(work_id)
        
        logger.info(f"Searching by abstract: work_id={work_id}, query={query}, user_id={user.id}")
        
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
        
        # 使用Faiss搜索抽象索引
        try:
            from app.services.search.faiss_local_search import get_faiss_search
            
            faiss_search = await get_faiss_search()
            
            # 搜索章节抽象
            results = await faiss_search.search(
                query=query,
                content_type="chapter_abstract",  # 只搜索抽象
                top_k=max_results,
                user_id=user.id,
                filters={"work_id": work_id}
            )
            
            if not results:
                return ToolResult(
                    success=True,
                    data={
                        "query": query,
                        "results": [],
                        "total_results": 0
                    },
                    message=f"未找到与'{query}'相关的章节。\n\n可能原因：\n1. 相关章节还未建立抽象索引\n2. 搜索关键词需要调整"
                )
            
            # 格式化结果
            lines = [f"🔍 搜索：{query}"]
            lines.append(f"📊 找到 {len(results)} 个相关章节：")
            lines.append("")
            
            formatted_results = []
            
            for i, result in enumerate(results, 1):
                # 获取章节抽象
                chapter_abstract = db.query(ChapterAbstract).filter(
                    ChapterAbstract.chapter_id == result.content_id,
                    ChapterAbstract.user_id == user.id
                ).first()
                
                if not chapter_abstract:
                    continue
                
                abstract_data = chapter_abstract.abstract
                
                lines.append(f"**{i}. 第{chapter_abstract.chapter_number}章：《{chapter_abstract.chapter_title}》**")
                lines.append(f"   相似度：{result.score:.2%}")
                lines.append(f"   核心情节：{abstract_data.get('core_plot', '暂无')}")
                
                # 角色动作
                character_actions = abstract_data.get('character_actions', {})
                if character_actions:
                    actions = [f"{k}:{v}" for k, v in list(character_actions.items())[:2]]
                    lines.append(f"   角色动作：{', '.join(actions)}")
                
                lines.append("")
                
                formatted_results.append({
                    "chapter_number": chapter_abstract.chapter_number,
                    "chapter_title": chapter_abstract.chapter_title,
                    "similarity": result.score,
                    "abstract": abstract_data
                })
            
            message = "\n".join(lines)
            
            return ToolResult(
                success=True,
                data={
                    "query": query,
                    "work_id": work_id,
                    "work_title": work.work_name,
                    "results": formatted_results,
                    "total_results": len(formatted_results)
                },
                message=message
            )
        
        except Exception as e:
            logger.error(f"Abstract search failed: {e}")
            return ToolResult(
                success=False,
                error=f"抽象搜索失败: {str(e)}"
            )
        
    except Exception as e:
        logger.error(f"Search by abstract failed: {e}")
        return ToolResult(
            success=False,
            error=f"搜索失败: {str(e)}"
        )

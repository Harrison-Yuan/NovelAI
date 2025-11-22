"""
重新索引工具
用于修复搜索索引问题
"""

from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, Chapter, User
from app.core.logging_config import get_logger
from app.services.search.chapter_indexer import get_chapter_indexer

logger = get_logger(__name__)


@tool(
    name="reindex_all_chapters",
    description="""重新索引所有章节到搜索引擎。

**使用场景**：
- 搜索功能不工作时
- 章节内容无法被搜索到时
- 修复搜索索引问题

**功能**：
- 获取指定作品的所有章节
- 重新建立 Elasticsearch 和 Qdrant 索引
- 生成章节摘要和向量

**注意**：
- 这是一个维护工具，通常在搜索出现问题时使用
- 会重新索引所有章节，可能需要一些时间""",
    category="maintenance",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "force",
            "type": "boolean",
            "description": "是否强制重新索引（默认False）",
            "required": False
        }
    ]
)
async def reindex_all_chapters_tool(
    work_id: str,
    force: bool = False,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """重新索引所有章节工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 确保 work_id 是字符串类型
        work_id = str(work_id)
        
        logger.info(f"Starting reindex: work_id={work_id}, force={force}, user_id={user.id}")
        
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
        
        # 获取所有章节
        chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        ).order_by(Chapter.order).all()
        
        if not chapters:
            return ToolResult(
                success=True,
                data={
                    "work_id": work_id,
                    "work_title": work.work_name,
                    "total_chapters": 0,
                    "indexed_chapters": 0,
                    "results": []
                },
                message=f"作品《{work.work_name}》中没有章节需要索引"
            )
        
        # 获取章节索引器
        indexer = await get_chapter_indexer()
        
        # 重新索引所有章节
        results = []
        success_count = 0
        
        for chapter in chapters:
            if not chapter.content:
                # 跳过空章节
                results.append({
                    "chapter_id": chapter.id,
                    "title": chapter.title,
                    "status": "skipped",
                    "reason": "empty_content",
                    "word_count": 0
                })
                continue
            
            try:
                logger.info(f"Reindexing chapter: {chapter.id} - {chapter.title}")
                
                result = await indexer.index_chapter(
                    chapter_id=chapter.id,
                    work_id=chapter.work_id,
                    user_id=chapter.user_id,
                    title=chapter.title,
                    content=chapter.content,
                    word_count=chapter.word_count or 0,
                    force=force
                )
                
                if result["status"] == "indexed":
                    success_count += 1
                
                results.append({
                    "chapter_id": chapter.id,
                    "title": chapter.title,
                    "status": result["status"],
                    "word_count": chapter.word_count or 0,
                    "es_success": result.get("es_success", False),
                    "qdrant_success": result.get("qdrant_success", False)
                })
                
            except Exception as e:
                logger.error(f"Failed to reindex chapter {chapter.id}: {e}")
                results.append({
                    "chapter_id": chapter.id,
                    "title": chapter.title,
                    "status": "error",
                    "error": str(e),
                    "word_count": chapter.word_count or 0
                })
        
        # 构建摘要
        summary_lines = [f"📚 作品：《{work.work_name}》"]
        summary_lines.append(f"📊 重新索引完成：{success_count}/{len(chapters)} 个章节")
        summary_lines.append("")
        
        for result in results:
            status_icon = {
                "indexed": "✅",
                "skipped": "⏭️",
                "error": "❌"
            }.get(result["status"], "❓")
            
            summary_lines.append(f"{status_icon} 《{result['title']}》({result['word_count']}字) - {result['status']}")
            
            if result["status"] == "indexed":
                es_status = "✅" if result.get("es_success") else "❌"
                qdrant_status = "✅" if result.get("qdrant_success") else "❌"
                summary_lines.append(f"   ES: {es_status} | Qdrant: {qdrant_status}")
            elif result["status"] == "error":
                summary_lines.append(f"   错误: {result.get('error', '未知错误')}")
        
        summary = "\n".join(summary_lines)
        
        logger.info(f"Reindex completed: {success_count}/{len(chapters)} chapters indexed")
        
        return ToolResult(
            success=True,
            data={
                "work_id": work_id,
                "work_title": work.work_name,
                "total_chapters": len(chapters),
                "indexed_chapters": success_count,
                "results": results
            },
            message=summary
        )
        
    except Exception as e:
        logger.error(f"Reindex failed: {e}")
        return ToolResult(
            success=False,
            error=f"重新索引失败: {str(e)}"
        )

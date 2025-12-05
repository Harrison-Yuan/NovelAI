"""
搜索工具集
提供作品内容搜索功能
"""

from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, User
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="search_content",
    description="""⚠️ **已废弃 (DEPRECATED)** - 请使用 semantic_search 代替

此工具已被 semantic_search 替代,semantic_search 提供:
- ✅ 相同的搜索能力 (Faiss混合搜索)
- ✅ 范围限定 (scope参数)
- ✅ 搜索建议 (Cursor策略)
- ✅ 章节分析信息
- ✅ 更灵活的参数

**迁移指南**:
```
# 旧方式
search_content(work_id="xxx", query="主角成长")

# 新方式
semantic_search(work_id="xxx", query="哪些章节描述了主角的成长?")
```

---

在作品中搜索指定内容，返回相关章节和具体内容片段。

**使用场景**：
- 查找特定内容："真相一角的内容是什么？"、"找到提到'李明'的章节"
- 情节查询："哪里写了关于决战的内容？"、"找到描述主角觉醒的段落"
- 角色查询："王老师在哪些章节出现过？"、"找到所有关于反派的描述"
- 关键词搜索："搜索'修炼'相关的内容"、"找到所有战斗场面"

**搜索方式**：
- 使用语义搜索和关键词搜索相结合
- 自动匹配最相关的章节内容
- 支持模糊匹配和智能理解

**返回数据**：
- 相关章节列表（按相关度排序）
- 具体内容片段和高亮
- 章节标题、所属卷等元数据

**注意**：
- 搜索结果按相关度排序
- 默认返回最相关的5个章节
- 如果没有找到相关内容，会提示用户""",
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
            "description": "搜索查询内容",
            "required": True
        },
        {
            "name": "max_results",
            "type": "integer",
            "description": "最大返回结果数（默认5）",
            "required": False
        },
        {
            "name": "include_content",
            "type": "boolean",
            "description": "是否包含详细内容（默认True）",
            "required": False
        }
    ]
)
async def search_content_tool(
    work_id: str,
    query: str,
    max_results: int = 5,
    include_content: bool = True,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """搜索内容工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 确保 work_id 是字符串类型（防止 Agent 传入整数）
        work_id = str(work_id)
        
        logger.info(f"Searching content: work_id={work_id}, query={query}, user_id={user.id}")
        
        # 记录用户查询 - 用于学习查询模式
        try:
            from app.services.search.cursor_like_indexer import get_cursor_like_indexer
            cursor_indexer = await get_cursor_like_indexer()
            await cursor_indexer.on_user_query(user.id, query)
        except Exception as e:
            logger.warning(f"记录用户查询失败: {e}")
        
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
        
        # 使用 Faiss 本地搜索 - Cursor 方案
        try:
            from app.services.search.cursor_like_indexer import get_cursor_like_indexer
            cursor_indexer = await get_cursor_like_indexer()
            local_results = await cursor_indexer.search_local(
                query=query,
                work_id=work_id,
                user_id=user.id,
                limit=max_results
            )
            
            if local_results:
                # 格式化 Faiss 搜索结果
                context_lines = [f"根据搜索结果，我找到了《{local_results[0]['title']}》章节的相关信息：\n"]
                
                for i, result in enumerate(local_results, 1):
                    context_lines.append(f"**章节标题**：《{result['title']}》")
                    
                    # 获取章节分析信息
                    metadata = result.get('metadata', {})
                    analysis = metadata.get('analysis', {})
                    
                    # 显示章节摘要
                    if analysis.get('summary'):
                        context_lines.append(f"**章节摘要**：{analysis['summary']}")
                    
                    # 显示关键信息
                    if analysis.get('characters'):
                        context_lines.append(f"**主要人物**：{', '.join(analysis['characters'])}")
                    
                    if analysis.get('locations'):
                        context_lines.append(f"**主要地点**：{', '.join(analysis['locations'])}")
                    
                    if analysis.get('events'):
                        context_lines.append(f"**关键事件**：")
                        for event in analysis['events']:
                            context_lines.append(f"  - {event}")
                    
                    # 显示基本信息
                    context_lines.append(f"**字数**：{result['word_count']}")
                    
                    # 内容类型
                    content_type_map = {
                        'dialogue': '对话为主',
                        'action': '动作场景',
                        'description': '描写为主'
                    }
                    if analysis.get('content_type'):
                        content_type_desc = content_type_map.get(analysis['content_type'], '未知')
                        context_lines.append(f"**内容类型**：{content_type_desc}")
                    
                    # 如果需要显示原文片段
                    if include_content and result['content'] and i == 1:  # 只显示第一个结果的内容片段
                        content = result['content']
                        if len(content) > 300:
                            # 智能截取：优先显示开头
                            content_preview = content[:300] + "..."
                        else:
                            content_preview = content
                        
                        context_lines.append(f"\n**内容片段**：{content_preview}")
                    
                    if i < len(local_results):
                        context_lines.append("")  # 空行分隔
                
                context = "\n".join(context_lines)
            else:
                context = "未找到相关内容"
                
        except Exception as e:
            logger.error(f"Faiss 搜索失败: {e}")
            context = "搜索服务暂时不可用"
        
        # 如果没有找到相关内容
        if not context or context == "未找到相关章节。":
            return ToolResult(
                success=True,
                data={
                    "query": query,
                    "results": [],
                    "total_results": 0,
                    "context": "未找到相关内容"
                },
                message=f"在作品《{work.work_name}》中未找到与'{query}'相关的内容。\n\n可能的原因：\n1. 该内容不存在于当前作品中\n2. 搜索关键词可能需要调整\n3. 相关章节可能还未建立索引\n\n建议：\n- 尝试使用不同的关键词\n- 检查章节是否已保存\n- 使用 get_chapter_tree 查看所有章节"
            )
        
        logger.info(f"Search completed: found relevant content for query '{query}'")
        
        return ToolResult(
            success=True,
            data={
                "query": query,
                "work_id": work_id,
                "work_title": work.work_name,
                "context": context,
                "max_results": max_results,
                "include_content": include_content
            },
            message=f"在作品《{work.work_name}》中找到与'{query}'相关的内容：\n\n{context}"
        )
        
    except Exception as e:
        logger.error(f"Search content failed: {e}")
        return ToolResult(
            success=False,
            error=f"搜索失败: {str(e)}"
        )


@tool(
    name="search_chapters_by_keyword",
    description="""通过关键词搜索章节标题，快速定位特定章节。

**使用场景**：
- 章节定位："找到序章"、"哪一章是决战？"
- 标题搜索："找到包含'觉醒'的章节"、"搜索所有'修炼'相关章节"
- 快速导航："第几章写了主角的成长？"

**搜索方式**：
- 主要搜索章节标题
- 支持模糊匹配和中文数字转换
- 按章节顺序返回结果

**返回数据**：
- 匹配的章节列表
- 章节标题、ID、顺序、字数
- 所属卷信息

**注意**：
- 主要搜索章节标题，不搜索内容
- 如需搜索内容，请使用 search_content 工具""",
    category="search",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "keyword",
            "type": "string",
            "description": "搜索关键词",
            "required": True
        }
    ]
)
async def search_chapters_by_keyword_tool(
    work_id: str,
    keyword: str,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """通过关键词搜索章节工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 确保 work_id 是字符串类型
        work_id = str(work_id)
        
        logger.info(f"Searching chapters by keyword: work_id={work_id}, keyword={keyword}, user_id={user.id}")
        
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
        from app.models import Chapter, Volume
        chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        ).order_by(Chapter.order).all()
        
        if not chapters:
            return ToolResult(
                success=True,
                data={
                    "keyword": keyword,
                    "results": [],
                    "total_results": 0
                },
                message=f"作品《{work.work_name}》中还没有章节"
            )
        
        # 搜索匹配的章节
        matched_chapters = []
        
        # 中文数字转换
        chinese_nums = {
            '一': '1', '二': '2', '三': '3', '四': '4', '五': '5',
            '六': '6', '七': '7', '八': '8', '九': '9', '十': '10',
            '十一': '11', '十二': '12', '十三': '13', '十四': '14', '十五': '15',
            '十六': '16', '十七': '17', '十八': '18', '十九': '19', '二十': '20'
        }
        
        def normalize_text(text: str) -> str:
            """标准化文本：中文数字转阿拉伯数字，转小写"""
            for cn, num in chinese_nums.items():
                text = text.replace(cn, num)
            return text.lower().strip()
        
        normalized_keyword = normalize_text(keyword)
        
        for chapter in chapters:
            normalized_title = normalize_text(chapter.title)
            
            # 检查是否匹配
            if (normalized_keyword in normalized_title or 
                normalized_title in normalized_keyword or
                keyword.lower() in chapter.title.lower() or
                chapter.title.lower() in keyword.lower()):
                
                # 获取卷信息
                volume = None
                if chapter.volume_id:
                    volume = db.query(Volume).filter(Volume.id == chapter.volume_id).first()
                
                matched_chapters.append({
                    "chapter_id": chapter.id,
                    "title": chapter.title,
                    "order": chapter.order,
                    "word_count": chapter.word_count,
                    "volume_id": chapter.volume_id,
                    "volume_title": volume.title if volume else None,
                    "has_content": bool(chapter.content and len(chapter.content) > 0)
                })
        
        if not matched_chapters:
            # 提供相似章节建议
            all_titles = [ch.title for ch in chapters[:10]]  # 只显示前10个
            return ToolResult(
                success=True,
                data={
                    "keyword": keyword,
                    "results": [],
                    "total_results": 0,
                    "suggestions": all_titles
                },
                message=f"未找到包含'{keyword}'的章节。\n\n现有章节：{', '.join(all_titles)}"
            )
        
        # 构建可读的摘要
        summary_lines = [f"🔍 搜索关键词：{keyword}"]
        summary_lines.append(f"📖 找到 {len(matched_chapters)} 个匹配的章节：")
        summary_lines.append("")
        
        for ch in matched_chapters:
            status = "✓" if ch["has_content"] else "○"
            volume_info = f"《{ch['volume_title']}》" if ch["volume_title"] else "无卷"
            summary_lines.append(f"{status} 第{ch['order']}章：《{ch['title']}》({ch['word_count']}字) - {volume_info}")
        
        summary = "\n".join(summary_lines)
        
        logger.info(f"Found {len(matched_chapters)} chapters matching keyword '{keyword}'")
        
        return ToolResult(
            success=True,
            data={
                "keyword": keyword,
                "work_id": work_id,
                "work_title": work.work_name,
                "results": matched_chapters,
                "total_results": len(matched_chapters)
            },
            message=summary
        )
        
    except Exception as e:
        logger.error(f"Search chapters by keyword failed: {e}")
        return ToolResult(
            success=False,
            error=f"搜索章节失败: {str(e)}"
        )

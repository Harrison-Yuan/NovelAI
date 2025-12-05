"""
增强搜索工具集 - Cursor风格
基于现有Faiss基础设施,提供语义搜索和精确搜索
"""

from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
import re

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, User, Chapter, Volume
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="semantic_search",
    description="""语义搜索小说内容 - Cursor风格的codebase_search

**核心理念** (参考Cursor):
- 通过含义而非精确文本查找
- 支持探索性查询
- 从广泛到聚焦的搜索策略

**使用场景**:
✅ 探索性查询: "哪些章节描述了主角的成长?"
✅ 理解内容: "主角如何克服困难?"
✅ 发现关联: "相关的战斗情节"
❌ 精确文本匹配 (用exact_search)
❌ 已知位置 (用query_resource)

**搜索策略** (Cursor方式):
1. 从广泛开始: scope为空时搜索整部作品
2. 查看结果: 如果某个卷/章节突出,重新聚焦
3. 拆分问题: 将大问题分解为小问题
4. 多次搜索: 使用不同措辞重新搜索

**参数说明**:
- query: 完整的问题,如"哪些章节描述了主角李明的成长?"
- scope: 搜索范围 (可选)
  - volume_ids: 限定到特定卷
  - chapter_ids: 限定到特定章节
- limit: 返回结果数量,默认10

**返回数据**:
- 相关章节列表 (按相关度排序)
- 搜索建议 (如何细化查询)
- 搜索策略提示

**示例**:
```
# 示例1: 广泛搜索
{
  "query": "主角的成长历程",
  "scope": {},
  "limit": 10
}

# 示例2: 聚焦搜索 (基于示例1的结果)
{
  "query": "主角在第一卷的性格转变",
  "scope": {"volume_ids": ["vol_001"]},
  "limit": 5
}

# 示例3: 多次搜索 (不同措辞)
{
  "query": "主角能力的提升",
  "scope": {},
  "limit": 10
}
```
""",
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
            "description": "搜索查询,应该是完整的问题",
            "required": True
        },
        {
            "name": "scope",
            "type": "object",
            "description": "搜索范围 (可选): {volume_ids: [...], chapter_ids: [...]}",
            "required": False
        },
        {
            "name": "limit",
            "type": "integer",
            "description": "返回结果数量,默认10",
            "required": False
        }
    ]
)
async def semantic_search_tool(
    work_id: str,
    query: str,
    scope: Optional[Dict[str, Any]] = None,
    limit: int = 10,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """语义搜索工具 - Cursor风格"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        work_id = str(work_id)
        logger.info(f"🔍 Cursor风格语义搜索: query='{query}', work_id={work_id}, scope={scope}")
        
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
        
        # 使用现有的Faiss混合搜索
        from app.services.search.cursor_like_indexer import get_cursor_like_indexer
        cursor_indexer = await get_cursor_like_indexer()
        
        # 🔥 新增: 记录用户查询 (学习查询模式)
        try:
            await cursor_indexer.on_user_query(user.id, query)
        except Exception as e:
            logger.warning(f"记录用户查询失败: {e}")
        
        # 执行混合搜索 (BM25 + 向量)
        raw_results = await cursor_indexer.search_local(
            query=query,
            work_id=work_id,
            user_id=user.id,
            limit=limit * 2  # 多获取一些,用于scope过滤
        )
        
        # 应用scope过滤
        if scope:
            raw_results = _filter_by_scope(raw_results, scope, db)
        
        # 限制结果数量
        results = raw_results[:limit]
        
        # 生成搜索建议 (Cursor策略)
        suggestions = _generate_search_suggestions(query, results, scope)
        
        # 格式化结果 (包含章节分析信息)
        formatted_results = []
        for result in results:
            # 🔥 新增: 提取章节分析信息
            metadata = result.get("metadata", {})
            analysis = metadata.get("analysis", {})
            
            formatted_result = {
                "chapter_id": result.get("chapter_id"),
                "chapter_title": result.get("title"),
                "content_preview": result.get("content", "")[:200] + "..." if len(result.get("content", "")) > 200 else result.get("content", ""),
                "relevance_score": result.get("similarity", 0.0),
                "word_count": result.get("word_count", 0),
                "metadata": metadata,
                "search_source": result.get("source", "hybrid"),
                "bm25_score": result.get("bm25_score", 0.0),
                "vector_score": result.get("vector_score", 0.0),
                # 🔥 新增: 章节分析信息
                "summary": analysis.get("summary", ""),
                "characters": analysis.get("characters", []),
                "locations": analysis.get("locations", []),
                "events": analysis.get("events", []),
                "content_type": analysis.get("content_type", "")
            }
            formatted_results.append(formatted_result)
        
        # 构建返回消息 (包含章节分析)
        message_lines = [f"🔍 在作品《{work.work_name}》中找到 {len(formatted_results)} 个相关章节:\n"]
        
        for i, result in enumerate(formatted_results[:5], 1):  # 只显示前5个
            message_lines.append(
                f"{i}. 《{result['chapter_title']}》"
                f" (相关度: {result['relevance_score']:.2f})"
            )
            
            # 🔥 新增: 显示章节摘要
            if result.get('summary'):
                message_lines.append(f"   摘要: {result['summary']}")
            
            # 🔥 新增: 显示主要人物
            if result.get('characters'):
                message_lines.append(f"   主要人物: {', '.join(result['characters'])}")
            
            # 🔥 新增: 显示关键事件
            if result.get('events') and len(result['events']) > 0:
                message_lines.append(f"   关键事件: {result['events'][0]}")
            
            if result['content_preview']:
                message_lines.append(f"   内容片段: {result['content_preview']}\n")
        
        if suggestions:
            message_lines.append("\n💡 搜索建议:")
            for suggestion in suggestions:
                message_lines.append(f"   - {suggestion}")
        
        message = "\n".join(message_lines)
        
        logger.info(f"✅ 语义搜索完成: 找到 {len(formatted_results)} 个结果")
        
        return ToolResult(
            success=True,
            data={
                "query": query,
                "work_id": work_id,
                "work_title": work.work_name,
                "total_results": len(formatted_results),
                "results": formatted_results,
                "suggestions": suggestions,
                "search_strategy": "hybrid (BM25 40% + Vector 60%)",
                "scope": scope
            },
            message=message
        )
        
    except Exception as e:
        logger.error(f"❌ 语义搜索失败: {e}")
        return ToolResult(
            success=False,
            error=f"语义搜索失败: {str(e)}"
        )


@tool(
    name="exact_search",
    description="""精确搜索小说文本 - Cursor风格的grep

**核心理念** (参考Cursor):
- 精确文本/正则匹配
- 快速定位
- 支持上下文展示

**使用场景**:
✅ 精确文本匹配: "李明"
✅ 正则表达式: "李.*说"
✅ 已知要查找的内容
❌ 探索性查询 (用semantic_search)

**参数说明**:
- pattern: 搜索模式,支持正则表达式
- scope: 搜索范围 (可选)
- case_sensitive: 是否区分大小写,默认False
- context_lines: 上下文行数,默认2
- limit: 返回结果数量,默认50

**返回数据**:
- 匹配位置列表
- 匹配行和上下文
- 匹配统计

**示例**:
```
# 示例1: 精确匹配角色名
{
  "pattern": "李明",
  "scope": {},
  "case_sensitive": false,
  "context_lines": 2
}

# 示例2: 正则表达式
{
  "pattern": "李明.*说",
  "scope": {"chapter_ids": ["ch_001"]},
  "case_sensitive": false
}

# 示例3: 查找对话
{
  "pattern": "\\".*\\"",
  "scope": {},
  "context_lines": 1
}
```
""",
    category="search",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "pattern",
            "type": "string",
            "description": "搜索模式,支持正则表达式",
            "required": True
        },
        {
            "name": "scope",
            "type": "object",
            "description": "搜索范围 (可选): {volume_ids: [...], chapter_ids: [...]}",
            "required": False
        },
        {
            "name": "case_sensitive",
            "type": "boolean",
            "description": "是否区分大小写,默认False",
            "required": False
        },
        {
            "name": "context_lines",
            "type": "integer",
            "description": "上下文行数,默认2",
            "required": False
        },
        {
            "name": "limit",
            "type": "integer",
            "description": "返回结果数量,默认50",
            "required": False
        }
    ]
)
async def exact_search_tool(
    work_id: str,
    pattern: str,
    scope: Optional[Dict[str, Any]] = None,
    case_sensitive: bool = False,
    context_lines: int = 2,
    limit: int = 50,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """精确搜索工具 - Cursor风格"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        work_id = str(work_id)
        logger.info(f"🔍 Cursor风格精确搜索: pattern='{pattern}', work_id={work_id}, scope={scope}")
        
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
        
        # 构建数据库查询
        query = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        )
        
        # 应用scope过滤
        if scope:
            if scope.get("volume_ids"):
                query = query.filter(Chapter.volume_id.in_(scope["volume_ids"]))
            if scope.get("chapter_ids"):
                query = query.filter(Chapter.id.in_(scope["chapter_ids"]))
        
        chapters = query.order_by(Chapter.order).all()
        
        # 编译正则表达式
        regex_flags = 0 if case_sensitive else re.IGNORECASE
        try:
            pattern_re = re.compile(pattern, regex_flags)
        except re.error as e:
            return ToolResult(
                success=False,
                error=f"正则表达式无效: {str(e)}"
            )
        
        # 执行搜索
        results = []
        total_matches = 0
        
        for chapter in chapters:
            if not chapter.content:
                continue
            
            lines = chapter.content.split("\n")
            
            for i, line in enumerate(lines):
                matches = pattern_re.findall(line)
                if matches:
                    # 提取上下文
                    start = max(0, i - context_lines)
                    end = min(len(lines), i + context_lines + 1)
                    context_lines_list = lines[start:end]
                    
                    # 标记匹配行
                    context_with_marker = []
                    for j, ctx_line in enumerate(context_lines_list):
                        line_idx = start + j
                        if line_idx == i:
                            context_with_marker.append(f"→ {ctx_line}")
                        else:
                            context_with_marker.append(f"  {ctx_line}")
                    
                    context = "\n".join(context_with_marker)
                    
                    # 获取卷信息
                    volume_title = ""
                    if chapter.volume_id:
                        volume = db.query(Volume).filter(Volume.id == chapter.volume_id).first()
                        if volume:
                            volume_title = volume.title
                    
                    results.append({
                        "chapter_id": chapter.id,
                        "chapter_title": chapter.title,
                        "volume_title": volume_title,
                        "line_number": i + 1,
                        "matched_line": line,
                        "context": context,
                        "match_count": len(matches)
                    })
                    
                    total_matches += len(matches)
                    
                    if len(results) >= limit:
                        break
            
            if len(results) >= limit:
                break
        
        # 构建返回消息
        message_lines = [f"🔍 在作品《{work.work_name}》中找到 {len(results)} 个匹配位置 (共 {total_matches} 个匹配):\n"]
        
        for i, result in enumerate(results[:10], 1):  # 只显示前10个
            message_lines.append(
                f"{i}. 《{result['chapter_title']}》第{result['line_number']}行"
            )
            if result['volume_title']:
                message_lines.append(f"   所属卷: 《{result['volume_title']}》")
            message_lines.append(f"   匹配: {result['matched_line']}\n")
        
        if len(results) >= limit:
            message_lines.append(f"\n⚠️ 结果已达到限制({limit}),可能还有更多匹配")
        
        message = "\n".join(message_lines)
        
        logger.info(f"✅ 精确搜索完成: 找到 {len(results)} 个匹配位置")
        
        return ToolResult(
            success=True,
            data={
                "pattern": pattern,
                "work_id": work_id,
                "work_title": work.work_name,
                "total_results": len(results),
                "total_matches": total_matches,
                "results": results,
                "case_sensitive": case_sensitive,
                "context_lines": context_lines,
                "truncated": len(results) >= limit,
                "scope": scope
            },
            message=message
        )
        
    except Exception as e:
        logger.error(f"❌ 精确搜索失败: {e}")
        return ToolResult(
            success=False,
            error=f"精确搜索失败: {str(e)}"
        )


def _filter_by_scope(
    results: List[Dict[str, Any]],
    scope: Dict[str, Any],
    db: Session
) -> List[Dict[str, Any]]:
    """根据scope过滤搜索结果"""
    if not scope:
        return results
    
    filtered = []
    
    for result in results:
        chapter_id = result.get("chapter_id")
        if not chapter_id:
            continue
        
        # 检查是否在scope范围内
        if scope.get("chapter_ids"):
            if chapter_id in scope["chapter_ids"]:
                filtered.append(result)
            continue
        
        if scope.get("volume_ids"):
            # 查询章节所属卷
            chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
            if chapter and chapter.volume_id in scope["volume_ids"]:
                filtered.append(result)
            continue
        
        filtered.append(result)
    
    return filtered


def _generate_search_suggestions(
    query: str,
    results: List[Dict[str, Any]],
    scope: Optional[Dict[str, Any]]
) -> List[str]:
    """生成搜索建议 - Cursor策略"""
    suggestions = []
    
    # 结果太少
    if len(results) < 3:
        if scope:
            suggestions.append("尝试扩大搜索范围(移除scope限制)")
        suggestions.append("尝试使用不同措辞重新搜索")
    
    # 结果太多
    elif len(results) > 20:
        suggestions.append("结果较多,建议细化查询或限定搜索范围")
        if not scope or not scope.get("volume_ids"):
            suggestions.append("尝试限定到特定的卷")
    
    # 根据查询内容提供建议
    if "成长" in query:
        suggestions.append("也可以尝试搜索: '性格转变' 或 '能力提升'")
    elif "战斗" in query:
        suggestions.append("也可以尝试搜索: '冲突场景' 或 '对抗情节'")
    elif "情感" in query:
        suggestions.append("也可以尝试搜索: '心理活动' 或 '内心独白'")
    
    return suggestions[:3]  # 最多返回3条建议

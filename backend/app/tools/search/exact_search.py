"""
精确搜索工具

基于数据库查询和正则表达式实现的精确搜索功能
"""

import re
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from app.models.chapter import Chapter
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def exact_search_novel(
    pattern: str,
    work_id: str,
    db: Session,
    scope: Optional[Dict[str, Any]] = None,
    case_sensitive: bool = False,
    context_lines: int = 2,
    limit: int = 50,
    **kwargs
) -> Dict[str, Any]:
    """
    精确搜索小说文本
    
    参考Cursor的grep设计理念:
    - 精确文本/正则匹配
    - 快速定位
    - 支持上下文展示
    
    Args:
        pattern: 搜索模式,支持正则表达式
        work_id: 作品ID
        db: 数据库会话
        scope: 搜索范围,可选
            - volume_ids: 卷ID列表
            - chapter_ids: 章节ID列表
        case_sensitive: 是否区分大小写,默认False
        context_lines: 上下文行数,默认2
        limit: 返回结果数量,默认50
        **kwargs: 其他参数
        
    Returns:
        {
            "success": bool,
            "data": {
                "total": int,
                "results": [
                    {
                        "chapter_id": str,
                        "chapter_title": str,
                        "line_number": int,
                        "matched_line": str,
                        "context": str,
                        "match_count": int
                    }
                ],
                "pattern": str,
                "case_sensitive": bool
            },
            "error": str (如果失败)
        }
    """
    try:
        logger.info(f"🔍 精确搜索: pattern='{pattern}', work_id={work_id}, scope={scope}")
        
        # 1. 构建数据库查询
        query = db.query(Chapter).filter(Chapter.work_id == work_id)
        
        if scope:
            if scope.get("volume_ids"):
                volume_ids = scope["volume_ids"]
                query = query.filter(Chapter.volume_id.in_(volume_ids))
                logger.debug(f"限定搜索范围到卷: {volume_ids}")
            
            if scope.get("chapter_ids"):
                chapter_ids = scope["chapter_ids"]
                query = query.filter(Chapter.id.in_(chapter_ids))
                logger.debug(f"限定搜索范围到章节: {chapter_ids}")
        
        chapters = query.all()
        logger.debug(f"查询到 {len(chapters)} 个章节")
        
        # 2. 编译正则表达式
        regex_flags = 0 if case_sensitive else re.IGNORECASE
        try:
            pattern_re = re.compile(pattern, regex_flags)
        except re.error as e:
            logger.error(f"正则表达式编译失败: {e}")
            return {
                "success": False,
                "error": f"正则表达式无效: {str(e)}"
            }
        
        # 3. 在内容中搜索
        results = []
        total_matches = 0
        
        for chapter in chapters:
            content = chapter.content or ""
            if not content:
                continue
            
            lines = content.split("\n")
            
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
                            context_with_marker.append(f"→ {ctx_line}")  # 标记匹配行
                        else:
                            context_with_marker.append(f"  {ctx_line}")
                    
                    context = "\n".join(context_with_marker)
                    
                    results.append({
                        "chapter_id": chapter.id,
                        "chapter_title": chapter.title,
                        "volume_title": chapter.volume.title if chapter.volume else "",
                        "line_number": i + 1,
                        "matched_line": line,
                        "context": context,
                        "match_count": len(matches)
                    })
                    
                    total_matches += len(matches)
                    
                    # 达到限制
                    if len(results) >= limit:
                        logger.info(f"达到结果限制 {limit},停止搜索")
                        break
            
            if len(results) >= limit:
                break
        
        logger.info(f"✅ 精确搜索完成: 找到 {len(results)} 个匹配位置,共 {total_matches} 个匹配")
        
        return {
            "success": True,
            "data": {
                "total": len(results),
                "total_matches": total_matches,
                "results": results,
                "pattern": pattern,
                "case_sensitive": case_sensitive,
                "truncated": len(results) >= limit
            }
        }
        
    except Exception as e:
        logger.error(f"❌ 精确搜索失败: {e}")
        return {
            "success": False,
            "error": f"精确搜索失败: {str(e)}"
        }


def validate_pattern(pattern: str) -> tuple[bool, Optional[str]]:
    """
    验证搜索模式
    
    Returns:
        (is_valid, error_message)
    """
    try:
        re.compile(pattern)
        return True, None
    except re.error as e:
        return False, f"正则表达式无效: {str(e)}"

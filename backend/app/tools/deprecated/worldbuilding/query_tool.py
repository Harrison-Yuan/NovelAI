"""
世界观规则设定查询工具

供Agent查询worldbuilding.md获取世界观信息
使用 @tool 装饰器，与现有工具架构兼容
"""

from typing import Optional

from app.tools.base import ToolResult
from app.tools.decorators import tool
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="query_worldbuilding_local",
    description="查询世界观规则设定（本地），包括等级体系、势力、世界观规则等。可按分类或关键词筛选。"
)
async def query_worldbuilding_local(
    category: Optional[str] = None,
    keyword: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """
    查询世界观规则设定
    
    Args:
        category: 分类筛选（等级体系/势力/世界观/规则）
        keyword: 关键词搜索
        
    Returns:
        ToolResult
    """
    try:
        from app.services.worldbuilding.md_generator import get_worldbuilding_markdown
        from app.services.worldbuilding.db import WorldbuildingDB
        
        # 优先使用MD视图（供Agent理解）
        markdown = get_worldbuilding_markdown()
        
        if not markdown:
            return ToolResult(
                success=True,
                data={"content": "暂无世界观设定数据，请先执行rebuild"},
                metadata={"message": "暂无数据"}
            )
        
        # 如果有分类筛选，从数据库查询并重组MD
        if category:
            try:
                db = WorldbuildingDB()
                concepts = db.get_by_category(category)
                
                if not concepts:
                    return ToolResult(
                        success=True,
                        data={"content": f"分类「{category}」下暂无设定"},
                        metadata={"message": f"分类「{category}」为空"}
                    )
                
                # 构建筛选后的内容
                lines = [f"# {category} 相关设定\n"]
                for c in sorted(concepts, key=lambda x: -x.get('importance', 5)):
                    lines.append(f"### {c['name']}")
                    lines.append(f"- **描述**: {c.get('description', '')}")
                    lines.append(f"- **重要性**: {c.get('importance', 5)}/10")
                    lines.append("")
                
                markdown = '\n'.join(lines)
            except Exception as e:
                logger.warning(f"按分类查询失败，返回完整MD: {e}")
        
        # 如果有关键词，筛选相关段落
        if keyword:
            relevant_sections = []
            current_section = []
            
            for line in markdown.split('\n'):
                if line.startswith('###'):
                    if current_section and keyword.lower() in '\n'.join(current_section).lower():
                        relevant_sections.extend(current_section)
                        relevant_sections.append('')
                    current_section = [line]
                else:
                    current_section.append(line)
            
            # 检查最后一个section
            if current_section and keyword.lower() in '\n'.join(current_section).lower():
                relevant_sections.extend(current_section)
            
            if relevant_sections:
                markdown = f"# 关于「{keyword}」的设定\n\n" + '\n'.join(relevant_sections)
            else:
                return ToolResult(
                    success=True,
                    data={"content": f"未找到关于「{keyword}」的设定"},
                    metadata={"message": f"关键词「{keyword}」无匹配"}
                )
        
        return ToolResult(
            success=True,
            data={"content": markdown},
            metadata={"message": "查询成功"}
        )
        
    except Exception as e:
        logger.error(f"查询世界观设定失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"查询失败: {str(e)}"
        )

"""
世界观规则设定查询工具

供Agent查询worldbuilding.md获取世界观信息
"""

from typing import Optional

from app.tools.base import Tool, ToolResult, ToolParameter, ParameterType
from app.tools.registry import get_tool_registry
from app.services.worldbuilding.md_generator import get_worldbuilding_markdown
from app.services.worldbuilding.db import WorldbuildingDB
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def query_worldbuilding(
    category: Optional[str] = None,
    keyword: Optional[str] = None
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


# 创建工具实例
query_worldbuilding_tool = Tool(
    name="query_worldbuilding",
    description="查询世界观规则设定，包括等级体系、势力、世界观规则等。可按分类或关键词筛选。",
    category="query",
    parameters=[
        ToolParameter(
            name="category",
            type=ParameterType.STRING,
            description="分类筛选：等级体系/势力/世界观/规则/其他",
            required=False
        ),
        ToolParameter(
            name="keyword",
            type=ParameterType.STRING,
            description="关键词搜索",
            required=False
        )
    ],
    function=query_worldbuilding
)


def register_worldbuilding_tools():
    """注册世界观工具"""
    registry = get_tool_registry()
    registry.register(query_worldbuilding_tool)
    logger.info("✅ 已注册 query_worldbuilding 工具")

"""
一致性检查工具

提供给 Agent 调用的一致性检查工具
"""

from typing import Optional, List
from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.novel_tools.core.registry import ToolResult
from app.tools.decorators import tool

logger = get_logger(__name__)


@tool(
    name="check_consistency",
    description="检查内容与设定的一致性（角色/物品/能力/时间线）",
    params={
        "content": "要检查的内容",
        "chapter_order": "章节序号（可选，用于时间线检查）",
        "categories": "要检查的类别列表（可选）",
        "auto_fix": "是否自动修复 warning 级别问题"
    }
)
async def check_consistency_tool(
    content: str,
    chapter_order: Optional[int] = None,
    categories: Optional[List[str]] = None,
    auto_fix: bool = False,
    **kwargs
) -> ToolResult:
    """
    检查内容与设定的一致性
    
    Args:
        content: 要检查的内容
        chapter_order: 章节序号（可选，用于时间线检查）
        categories: 要检查的类别列表（可选，默认全部）
            - character: 角色设定
            - item: 物品使用
            - ability: 能力技能
            - timeline: 时间线
        auto_fix: 是否自动修复 warning 级别问题
        
    Returns:
        ToolResult
    """
    try:
        from app.langgraph_agent.subagents import ConsistencySubagent
        
        project_path = str(project_context.get_project_path())
        subagent = ConsistencySubagent(project_path)
        
        # 执行检查
        report = await subagent.check_content(
            content=content,
            chapter_order=chapter_order,
            check_categories=categories
        )
        
        # 自动修复
        fixed_content = None
        if auto_fix and report.issues:
            fixed_content, remaining_issues = await subagent.auto_fix(content, report.issues)
            if len(remaining_issues) < len(report.issues):
                logger.info(f"✅ 自动修复了 {len(report.issues) - len(remaining_issues)} 个问题")
        
        # 构建结果
        if not report.issues:
            return ToolResult(
                success=True,
                message="✅ 未发现设定冲突",
                data={
                    "issues": [],
                    "has_errors": False,
                    "fixed_content": None
                }
            )
        
        return ToolResult(
            success=not report.has_errors,  # 有 error 级别问题时返回 False
            message=report.to_markdown(),
            data={
                "issues": [i.to_dict() for i in report.issues],
                "has_errors": report.has_errors,
                "error_count": report.error_count,
                "warning_count": report.warning_count,
                "fixed_content": fixed_content if auto_fix else None
            }
        )
        
    except Exception as e:
        logger.error(f"一致性检查失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=str(e),
            message=f"❌ 一致性检查失败: {str(e)}"
        )


# 工具元数据
TOOL_METADATA = {
    "name": "check_consistency",
    "display_name": "检查一致性",
    "description": "检查内容与已有设定的一致性，包括角色、物品、能力、时间线等",
    "category": "Validation 层",
    "examples": [
        "检查第20章是否有设定冲突",
        "验证这段内容的一致性",
        "检查角色描写是否正确"
    ]
}

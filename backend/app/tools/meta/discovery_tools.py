"""
工具描述动态发现

基于 Cursor Dynamic Context Discovery：
- 只返回工具名列表（不含完整描述）
- Agent 按需获取工具详细说明
- 预计减少 30-50% token 消耗
"""

from typing import Optional, List
from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.novel_services.tools_center import TOOL_METADATA_REGISTRY
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def get_tool_index() -> str:
    """
    获取工具名称索引（不含完整描述）
    
    用于替代始终在 prompt 中包含的完整工具描述
    """
    lines = ["可用工具列表："]
    
    # 按类别分组
    by_category = {}
    for name, meta in TOOL_METADATA_REGISTRY.items():
        cat = meta.category
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(meta.name)
    
    for cat, tools in by_category.items():
        lines.append(f"- {cat}: {', '.join(tools)}")
    
    lines.append("")
    lines.append("使用 get_tool_description 获取工具详细说明。")
    
    return "\n".join(lines)


@tool(
    name="get_tool_description",
    description="获取工具的详细描述和使用示例。当你需要了解某个工具的具体用法时使用。",
    category="context",
    parameters=[
        {
            "name": "tool_name",
            "type": "string",
            "description": "工具名称",
            "required": True
        }
    ]
)
async def get_tool_description_tool(
    tool_name: str,
    **kwargs
) -> ToolResult:
    """获取工具的详细描述"""
    
    logger.info(f"📖 获取工具描述: {tool_name}")
    
    # 查找工具元数据
    meta = None
    for key, m in TOOL_METADATA_REGISTRY.items():
        if m.name == tool_name or key == tool_name:
            meta = m
            break
    
    if not meta:
        # 列出可用工具
        available = [m.name for m in TOOL_METADATA_REGISTRY.values()]
        return ToolResult(
            success=False,
            error=f"工具 '{tool_name}' 不存在。可用工具: {', '.join(available)}"
        )
    
    # 构建详细描述
    lines = [
        f"## {meta.display_name} ({meta.name})",
        "",
        f"**类别**: {meta.category}",
        "",
        f"**描述**: {meta.description}",
    ]
    
    if meta.examples:
        lines.append("")
        lines.append("**使用示例**:")
        for ex in meta.examples:
            lines.append(f"- {ex}")
    
    if meta.warnings:
        lines.append("")
        lines.append("**注意事项**:")
        for w in meta.warnings:
            lines.append(f"- {w}")
    
    description = "\n".join(lines)
    
    return ToolResult(
        success=True,
        data={
            "name": meta.name,
            "display_name": meta.display_name,
            "category": meta.category,
            "description": meta.description,
            "examples": meta.examples,
            "warnings": meta.warnings
        },
        message=description
    )


@tool(
    name="list_tools_by_category",
    description="列出指定类别的所有工具。用于快速发现特定类型的工具。",
    category="context",
    parameters=[
        {
            "name": "category",
            "type": "string",
            "description": "工具类别（如：本地化章节层、图查询层、World Bible 层）",
            "required": False
        }
    ]
)
async def list_tools_by_category_tool(
    category: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """列出指定类别的工具"""
    
    logger.info(f"📋 列出工具: category={category}")
    
    # 按类别分组
    by_category = {}
    for name, meta in TOOL_METADATA_REGISTRY.items():
        cat = meta.category
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append({
            "name": meta.name,
            "display_name": meta.display_name,
            "description": meta.description[:50] + "..." if len(meta.description) > 50 else meta.description
        })
    
    if category:
        # 模糊匹配类别
        matched_cat = None
        for cat in by_category.keys():
            if category.lower() in cat.lower():
                matched_cat = cat
                break
        
        if not matched_cat:
            available_cats = ", ".join(by_category.keys())
            return ToolResult(
                success=False,
                error=f"类别 '{category}' 不存在。可用类别: {available_cats}"
            )
        
        tools = by_category[matched_cat]
        lines = [f"## {matched_cat} ({len(tools)} 个工具)", ""]
        for t in tools:
            lines.append(f"- **{t['name']}** ({t['display_name']}): {t['description']}")
        
        return ToolResult(
            success=True,
            data={"category": matched_cat, "tools": tools},
            message="\n".join(lines)
        )
    else:
        # 返回所有类别概览
        lines = ["## 工具类别概览", ""]
        for cat, tools in by_category.items():
            tool_names = [t["name"] for t in tools]
            lines.append(f"### {cat} ({len(tools)} 个)")
            lines.append(f"工具: {', '.join(tool_names)}")
            lines.append("")
        
        return ToolResult(
            success=True,
            data={"categories": list(by_category.keys()), "total": len(TOOL_METADATA_REGISTRY)},
            message="\n".join(lines)
        )


# ==================== 统一工具发现入口 ====================

@tool(
    name="discover_tools",
    description="统一工具发现工具：获取工具描述或列出工具类别。通过 action 参数选择操作",
    category="context"
)
async def discover_tools_tool(
    action: str = "list",
    tool_name: Optional[str] = None,
    category: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """统一工具发现工具
    
    Args:
        action: 操作类型
            - "describe" - 获取工具详细描述（需要 tool_name）
            - "list" - 列出工具（可选 category 过滤）
        tool_name: 工具名称（action=describe 时需要）
        category: 工具类别（action=list 时可选）
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    action = action.lower().strip()
    
    if action == "describe":
        if not tool_name:
            return ToolResult(success=False, error="获取描述需要 tool_name 参数")
        return await get_tool_description_tool(tool_name=tool_name, **kwargs)
    
    elif action == "list":
        return await list_tools_by_category_tool(category=category, **kwargs)
    
    else:
        return ToolResult(
            success=False,
            error=f"未知操作: {action}。支持的操作: describe, list"
        )

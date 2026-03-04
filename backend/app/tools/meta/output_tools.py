"""
工具输出读取工具

用于读取 file_large_response 写入的工具输出文件
"""

from typing import Optional
from pathlib import Path
import json

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="read_tool_output",
    description="读取工具输出文件。当工具告知结果已保存到文件时，使用此工具读取完整内容。",
    category="context",
    parameters=[
        {
            "name": "file_name",
            "type": "string",
            "description": "文件名（如 query_entities_20260110_114500_abc123.json）",
            "required": True
        },
        {
            "name": "start_index",
            "type": "integer",
            "description": "起始索引（用于分页读取列表数据，默认0）",
            "required": False
        },
        {
            "name": "count",
            "type": "integer",
            "description": "读取数量（默认20）",
            "required": False
        }
    ]
)
async def read_tool_output_tool(
    file_name: str,
    start_index: int = 0,
    count: int = 20,
    **kwargs
) -> ToolResult:
    """读取工具输出文件"""
    
    try:
        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(
                success=False,
                error="项目未打开"
            )
        
        # 🔥 使用 StorageConfig 获取路径
        from app.services.summary.storage_config import StorageConfig
        output_dir = StorageConfig.get_tool_outputs_dir(project_path)
        file_path = output_dir / file_name
        
        if not file_path.exists():
            # 尝试模糊匹配
            matches = list(output_dir.glob(f"*{file_name}*"))
            if matches:
                file_path = matches[0]
            else:
                return ToolResult(
                    success=False,
                    error=f"文件 '{file_name}' 不存在"
                )
        
        content = file_path.read_text(encoding="utf-8")
        
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            # 非 JSON 文件，直接返回文本
            return ToolResult(
                success=True,
                data={"content": content[start_index:start_index + count * 100]},
                message=f"```\n{content[start_index:start_index + count * 100]}\n```"
            )
        
        # 处理列表数据
        if isinstance(data, list):
            total = len(data)
            items = data[start_index:start_index + count]
            
            return ToolResult(
                success=True,
                data={
                    "items": items,
                    "start_index": start_index,
                    "count": len(items),
                    "total": total,
                    "has_more": start_index + count < total
                },
                message=f"**{file_name}** (项 {start_index+1}-{start_index+len(items)}/{total})\n\n```json\n{json.dumps(items, ensure_ascii=False, indent=2)[:3000]}\n```"
            )
        
        # 处理字典数据
        elif isinstance(data, dict):
            # 查找列表类型的值
            for key, value in data.items():
                if isinstance(value, list) and len(value) > count:
                    total = len(value)
                    items = value[start_index:start_index + count]
                    
                    return ToolResult(
                        success=True,
                        data={
                            "key": key,
                            "items": items,
                            "start_index": start_index,
                            "count": len(items),
                            "total": total,
                            "has_more": start_index + count < total
                        },
                        message=f"**{file_name}** > `{key}` (项 {start_index+1}-{start_index+len(items)}/{total})\n\n```json\n{json.dumps(items, ensure_ascii=False, indent=2)[:3000]}\n```"
                    )
            
            # 普通字典
            return ToolResult(
                success=True,
                data=data,
                message=f"**{file_name}**\n\n```json\n{json.dumps(data, ensure_ascii=False, indent=2)[:3000]}\n```"
            )
        
        return ToolResult(
            success=True,
            data={"content": str(data)},
            message=f"**{file_name}**\n\n```\n{str(data)[:3000]}\n```"
        )
        
    except Exception as e:
        logger.error(f"❌ 读取工具输出失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"读取失败: {str(e)}"
        )


@tool(
    name="list_tool_outputs",
    description="列出最近的工具输出文件。用于查看有哪些工具输出可以读取。",
    category="context",
    parameters=[
        {
            "name": "tool_name",
            "type": "string",
            "description": "按工具名称过滤（可选）",
            "required": False
        },
        {
            "name": "limit",
            "type": "integer",
            "description": "返回数量限制（默认10）",
            "required": False
        }
    ]
)
async def list_tool_outputs_tool(
    tool_name: Optional[str] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """列出工具输出文件"""
    
    try:
        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(
                success=False,
                error="项目未打开"
            )
        
        # 🔥 使用 StorageConfig 获取路径
        from app.services.summary.storage_config import StorageConfig
        output_dir = StorageConfig.get_tool_outputs_dir(project_path)
        
        if not output_dir.exists():
            return ToolResult(
                success=True,
                data={"files": []},
                message="暂无工具输出文件"
            )
        
        # 获取文件列表
        pattern = f"{tool_name}*.json" if tool_name else "*.json"
        files = sorted(output_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        
        file_infos = []
        for f in files[:limit]:
            stat = f.stat()
            file_infos.append({
                "name": f.name,
                "size_kb": round(stat.st_size / 1024, 1),
                "modified": stat.st_mtime
            })
        
        lines = [f"### 工具输出文件 ({len(file_infos)} 个)", ""]
        for info in file_infos:
            lines.append(f"- `{info['name']}` ({info['size_kb']} KB)")
        
        return ToolResult(
            success=True,
            data={"files": file_infos},
            message="\n".join(lines)
        )
        
    except Exception as e:
        logger.error(f"❌ 列出工具输出失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"列出失败: {str(e)}"
        )

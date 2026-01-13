"""
Memory-bank 动态发现工具

基于 Cursor Dynamic Context Discovery：
- 只返回 memory-bank 文件索引（不注入完整内容）
- Agent 按需搜索和读取相关规则
- 减少静态注入的 token 消耗
"""

from typing import Optional, List
from pathlib import Path
import re

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# Memory-bank 根目录
MEMORY_BANK_ROOT = Path(__file__).parent.parent.parent.parent / "memory-bank"


def get_memory_bank_index() -> str:
    """
    获取 memory-bank 文件索引（不含完整内容）
    
    用于替代始终在 prompt 中注入的完整规则内容
    """
    if not MEMORY_BANK_ROOT.exists():
        return "Memory-bank 目录不存在"
    
    lines = ["Memory-bank 规则库索引：", ""]
    
    # 扫描目录
    for subdir in ["core", "workflows", "domains"]:
        dir_path = MEMORY_BANK_ROOT / subdir
        if dir_path.exists():
            files = list(dir_path.glob("*.md"))
            if files:
                file_summaries = []
                for f in files:
                    # 读取第一行作为摘要
                    first_line = _get_first_content_line(f)
                    file_summaries.append(f"  - {f.name}: {first_line}")
                
                lines.append(f"### {subdir}/ ({len(files)} 个文件)")
                lines.extend(file_summaries)
                lines.append("")
    
    lines.append("使用 search_memory_bank 或 read_memory_bank 获取详细内容。")
    
    return "\n".join(lines)


def _get_first_content_line(file_path: Path) -> str:
    """获取文件第一行有效内容"""
    try:
        content = file_path.read_text(encoding="utf-8")
        for line in content.split("\n"):
            line = line.strip()
            # 跳过 markdown 标题和空行
            if line and not line.startswith("#"):
                return line[:60] + "..." if len(line) > 60 else line
        # 如果只有标题，返回第一个标题
        for line in content.split("\n"):
            if line.startswith("# "):
                return line[2:].strip()
        return "(无描述)"
    except:
        return "(读取失败)"


@tool(
    name="search_memory_bank",
    description="搜索 memory-bank 规则库。当你需要了解项目规则、工作流程、架构约束等信息时使用。",
    category="context",
    parameters=[
        {
            "name": "query",
            "type": "string",
            "description": "搜索关键词",
            "required": True
        },
        {
            "name": "directory",
            "type": "string",
            "description": "限定搜索目录（core/workflows/domains，可选）",
            "required": False
        },
        {
            "name": "context_lines",
            "type": "integer",
            "description": "每个匹配结果的上下文行数（默认3）",
            "required": False
        }
    ]
)
async def search_memory_bank_tool(
    query: str,
    directory: Optional[str] = None,
    context_lines: int = 3,
    **kwargs
) -> ToolResult:
    """搜索 memory-bank 规则库"""
    
    logger.info(f"🔍 搜索 memory-bank: query={query}, dir={directory}")
    
    if not MEMORY_BANK_ROOT.exists():
        return ToolResult(
            success=False,
            error="Memory-bank 目录不存在"
        )
    
    # 确定搜索目录
    if directory:
        search_dir = MEMORY_BANK_ROOT / directory
        if not search_dir.exists():
            return ToolResult(
                success=False,
                error=f"目录 '{directory}' 不存在。可用: core, workflows, domains"
            )
        search_dirs = [search_dir]
    else:
        search_dirs = [MEMORY_BANK_ROOT / d for d in ["core", "workflows", "domains"]]
    
    # 执行搜索
    results = []
    total_matches = 0
    pattern = re.compile(query, re.IGNORECASE)
    
    for dir_path in search_dirs:
        if not dir_path.exists():
            continue
        
        for file_path in dir_path.glob("*.md"):
            try:
                content = file_path.read_text(encoding="utf-8")
                lines = content.split("\n")
                
                for i, line in enumerate(lines):
                    if pattern.search(line):
                        total_matches += 1
                        
                        # 获取上下文
                        start = max(0, i - context_lines)
                        end = min(len(lines), i + context_lines + 1)
                        context_block = "\n".join(lines[start:end])
                        
                        results.append({
                            "file": f"{dir_path.name}/{file_path.name}",
                            "line": i + 1,
                            "match": line.strip(),
                            "context": context_block
                        })
                        
                        if total_matches >= 15:
                            break
                
                if total_matches >= 15:
                    break
                    
            except Exception as e:
                logger.warning(f"读取文件 {file_path} 失败: {e}")
        
        if total_matches >= 15:
            break
    
    if not results:
        return ToolResult(
            success=True,
            data={"matches": 0, "results": []},
            message=f"未找到匹配 '{query}' 的内容"
        )
    
    # 格式化输出
    output_lines = [f"### Memory-bank 搜索结果: '{query}' ({total_matches} 个匹配)"]
    
    for i, r in enumerate(results[:10], 1):
        output_lines.append(f"\n**[{i}] {r['file']}:{r['line']}**")
        output_lines.append("```markdown")
        output_lines.append(r["context"])
        output_lines.append("```")
    
    message = "\n".join(output_lines)
    
    logger.info(f"✅ 搜索完成: {total_matches} 个匹配")
    
    return ToolResult(
        success=True,
        data={
            "matches": total_matches,
            "results": results[:10]
        },
        message=message
    )


@tool(
    name="read_memory_bank",
    description="读取 memory-bank 规则文件。用于获取完整的规则或工作流内容。",
    category="context",
    parameters=[
        {
            "name": "file_path",
            "type": "string",
            "description": "文件路径（如 core/@agent-rules.md 或 workflows/@generation.md）",
            "required": True
        },
        {
            "name": "section",
            "type": "string",
            "description": "要读取的章节标题（可选，用于只读取特定部分）",
            "required": False
        }
    ]
)
async def read_memory_bank_tool(
    file_path: str,
    section: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """读取 memory-bank 规则文件"""
    
    logger.info(f"📄 读取 memory-bank: {file_path}, section={section}")
    
    full_path = MEMORY_BANK_ROOT / file_path
    
    if not full_path.exists():
        # 尝试补全路径
        for prefix in ["core/", "workflows/", "domains/"]:
            alt_path = MEMORY_BANK_ROOT / prefix / file_path
            if alt_path.exists():
                full_path = alt_path
                break
    
    if not full_path.exists():
        return ToolResult(
            success=False,
            error=f"文件 '{file_path}' 不存在"
        )
    
    try:
        content = full_path.read_text(encoding="utf-8")
        
        # 如果指定了 section，只返回该部分
        if section:
            content = _extract_section(content, section)
            if not content:
                return ToolResult(
                    success=False,
                    error=f"未找到章节 '{section}'"
                )
        
        # 限制长度
        if len(content) > 5000:
            content = content[:5000] + "\n\n... (内容过长，已截断)"
        
        return ToolResult(
            success=True,
            data={
                "file": file_path,
                "section": section,
                "content": content
            },
            message=f"**{file_path}**{f' > {section}' if section else ''}\n\n```markdown\n{content}\n```"
        )
        
    except Exception as e:
        logger.error(f"❌ 读取文件失败: {e}")
        return ToolResult(
            success=False,
            error=f"读取失败: {str(e)}"
        )


def _extract_section(content: str, section_title: str) -> str:
    """从 markdown 中提取指定章节"""
    lines = content.split("\n")
    result = []
    in_section = False
    section_level = 0
    
    for line in lines:
        # 检查是否是标题行
        if line.startswith("#"):
            level = len(line.split()[0])  # 计算 # 的数量
            title = line.lstrip("#").strip()
            
            if section_title.lower() in title.lower():
                in_section = True
                section_level = level
                result.append(line)
            elif in_section and level <= section_level:
                # 遇到同级或更高级标题，结束
                break
            elif in_section:
                result.append(line)
        elif in_section:
            result.append(line)
    
    return "\n".join(result).strip()


@tool(
    name="list_memory_bank_files",
    description="列出 memory-bank 中的所有文件。用于快速了解可用的规则和工作流。",
    category="context",
    parameters=[
        {
            "name": "directory",
            "type": "string",
            "description": "限定目录（core/workflows/domains，可选）",
            "required": False
        }
    ]
)
async def list_memory_bank_files_tool(
    directory: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """列出 memory-bank 文件"""
    
    logger.info(f"📋 列出 memory-bank 文件: dir={directory}")
    
    if not MEMORY_BANK_ROOT.exists():
        return ToolResult(
            success=False,
            error="Memory-bank 目录不存在"
        )
    
    results = {}
    dirs_to_scan = [directory] if directory else ["core", "workflows", "domains"]
    
    for subdir in dirs_to_scan:
        dir_path = MEMORY_BANK_ROOT / subdir
        if dir_path.exists():
            files = []
            for f in dir_path.glob("*.md"):
                first_line = _get_first_content_line(f)
                files.append({
                    "name": f.name,
                    "path": f"{subdir}/{f.name}",
                    "summary": first_line
                })
            if files:
                results[subdir] = files
    
    if not results:
        return ToolResult(
            success=False,
            error="未找到任何文件"
        )
    
    # 格式化输出
    lines = ["## Memory-bank 文件列表", ""]
    for subdir, files in results.items():
        lines.append(f"### {subdir}/ ({len(files)} 个文件)")
        for f in files:
            lines.append(f"- **{f['name']}**: {f['summary']}")
        lines.append("")
    
    return ToolResult(
        success=True,
        data=results,
        message="\n".join(lines)
    )


# ==================== 统一上下文搜索入口 ====================

@tool(
    name="search_context",
    description="统一上下文搜索工具：搜索或读取项目规则、对话历史、工具输出。通过 source 参数选择数据源",
    category="context"
)
async def search_context_tool(
    source: str,
    action: str = "search",
    query: Optional[str] = None,
    file_path: Optional[str] = None,
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """统一上下文搜索工具
    
    通过 source 参数选择数据源，委托给对应的专用工具。
    
    Args:
        source: 数据源类型
            - "memory_bank" - 项目规则库
            - "history" - 对话历史
            - "tool_output" - 工具输出文件
        action: 操作类型
            - "search" - 搜索（需要 query）
            - "read" - 读取（需要 file_path）
            - "list" - 列出所有文件
        query: 搜索关键词（action=search 时需要）
        file_path: 文件路径（action=read 时需要）
        limit: 返回数量限制
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    source = source.lower().strip()
    action = action.lower().strip()
    
    # Memory-bank 操作
    if source in ["memory_bank", "memorybank", "memory", "rules"]:
        if action == "search":
            if not query:
                return ToolResult(success=False, error="搜索需要 query 参数")
            return await search_memory_bank_tool(query=query, **kwargs)
        elif action == "read":
            if not file_path:
                return ToolResult(success=False, error="读取需要 file_path 参数")
            return await read_memory_bank_tool(file_path=file_path, **kwargs)
        elif action == "list":
            return await list_memory_bank_files_tool(**kwargs)
        else:
            return ToolResult(success=False, error=f"未知操作: {action}")
    
    # 对话历史操作
    elif source in ["history", "chat", "conversation"]:
        from app.novel_tools.agent.history_tools import search_chat_history_tool, read_chat_history_tool
        if action == "search":
            if not query:
                return ToolResult(success=False, error="搜索需要 query 参数")
            return await search_chat_history_tool(query=query, limit=limit, **kwargs)
        elif action == "read":
            return await read_chat_history_tool(file_path=file_path, **kwargs)
        else:
            return ToolResult(success=False, error=f"历史记录支持的操作: search, read")
    
    # 工具输出操作
    elif source in ["tool_output", "output", "tool"]:
        from app.novel_tools.agent.output_tools import read_tool_output_tool, list_tool_outputs_tool
        if action == "read":
            if not file_path:
                return ToolResult(success=False, error="读取需要 file_path 参数")
            return await read_tool_output_tool(file_name=file_path, **kwargs)
        elif action == "list":
            return await list_tool_outputs_tool(limit=limit, **kwargs)
        else:
            return ToolResult(success=False, error=f"工具输出支持的操作: read, list")
    
    else:
        return ToolResult(
            success=False,
            error=f"未知数据源: {source}。支持的源: memory_bank, history, tool_output"
        )

"""
对话历史搜索工具

基于 Cursor Dynamic Context Discovery：
- Agent 可按需搜索完整对话历史文件
- 避免压缩时信息丢失
"""

from typing import Optional
from pathlib import Path
import re

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="search_chat_history",
    description="搜索对话历史文件。当你需要回忆之前对话中的具体细节（例如用户提到的具体要求、之前讨论的方案等）时使用此工具。",
    category="context",
    parameters=[
        {
            "name": "query",
            "type": "string",
            "description": "搜索关键词或正则表达式",
            "required": True
        },
        {
            "name": "session_id",
            "type": "string",
            "description": "会话ID（可选，默认使用当前会话）",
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
async def search_chat_history_tool(
    query: str,
    session_id: Optional[str] = None,
    context_lines: int = 3,
    **kwargs
) -> ToolResult:
    """搜索对话历史文件"""
    
    try:
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="请先打开一个作品项目"
            )
        
        project_path = project_context.get_project_path()
        # 🔥 使用 StorageConfig 获取路径
        from app.services.summary.storage_config import StorageConfig
        history_dir = StorageConfig.get_chat_history_dir(project_path)
        
        if not history_dir.exists():
            return ToolResult(
                success=False,
                error="对话历史目录不存在，可能还没有保存过对话"
            )
        
        # 确定搜索文件
        if session_id:
            # 🔥 修复：对话历史保存为 .json 格式
            history_file = history_dir / f"{session_id}.json"
            if not history_file.exists():
                return ToolResult(
                    success=False,
                    error=f"会话 {session_id} 的历史文件不存在"
                )
            files_to_search = [history_file]
        else:
            # 🔥 修复：搜索 .json 文件而不是 _full.md
            files_to_search = list(history_dir.glob("*.json"))
            if not files_to_search:
                return ToolResult(
                    success=False,
                    error="没有找到任何对话历史文件"
                )
        
        logger.info(f"🔍 搜索对话历史: query={query}, files={len(files_to_search)}")
        
        # 执行搜索
        results = []
        total_matches = 0
        
        for file_path in files_to_search:
            try:
                # 🔥 修复：解析 JSON 格式的对话历史
                import json
                with open(file_path, 'r', encoding='utf-8') as f:
                    session_data = json.load(f)
                
                messages = session_data.get("messages", [])
                
                # 正则搜索
                pattern = re.compile(query, re.IGNORECASE)
                
                for i, msg in enumerate(messages):
                    content = msg.get("content", "")
                    role = msg.get("role", "unknown")
                    
                    if pattern.search(content):
                        total_matches += 1
                        
                        # 获取上下文（前后几条消息）
                        start = max(0, i - context_lines)
                        end = min(len(messages), i + context_lines + 1)
                        context_msgs = messages[start:end]
                        context_block = "\n".join([
                            f"[{m.get('role', '?')}]: {m.get('content', '')[:200]}" 
                            for m in context_msgs
                        ])
                        
                        results.append({
                            "file": file_path.name,
                            "msg_index": i + 1,
                            "role": role,
                            "match": content[:100] + ("..." if len(content) > 100 else ""),
                            "context": context_block
                        })
                        
                        # 限制结果数量
                        if total_matches >= 10:
                            break
                
                if total_matches >= 10:
                    break
                    
            except Exception as e:
                logger.warning(f"读取文件 {file_path} 失败: {e}")
        
        if not results:
            return ToolResult(
                success=True,
                data={"matches": 0, "results": []},
                message=f"未找到匹配 '{query}' 的内容"
            )
        
        # 格式化输出
        output_lines = [f"### 搜索结果: '{query}' ({total_matches} 个匹配)"]
        
        for i, r in enumerate(results[:10], 1):
            # 🔥 修复：使用 msg_index 和 role 字段
            output_lines.append(f"\n**[{i}] {r['file']} - 消息 {r['msg_index']} ({r.get('role', '?')})**")
            output_lines.append("```")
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
            message=message,
            extractable_values={
                "MATCH_COUNT": total_matches,
                "QUERY": query
            }
        )
    
    except Exception as e:
        logger.error(f"❌ 搜索对话历史失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"搜索失败: {str(e)}"
        )


@tool(
    name="read_chat_history",
    description="读取对话历史文件的指定部分。用于查看完整的对话上下文。",
    category="context",
    parameters=[
        {
            "name": "session_id",
            "type": "string",
            "description": "会话ID",
            "required": True
        },
        {
            "name": "start_line",
            "type": "integer",
            "description": "起始行号（默认1）",
            "required": False
        },
        {
            "name": "num_lines",
            "type": "integer",
            "description": "读取行数（默认50）",
            "required": False
        }
    ]
)
async def read_chat_history_tool(
    session_id: str,
    start_line: int = 1,
    num_lines: int = 50,
    **kwargs
) -> ToolResult:
    """读取对话历史文件"""
    
    try:
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="请先打开一个作品项目"
            )
        
        project_path = project_context.get_project_path()
        # 🔥 使用 StorageConfig 获取路径
        from app.services.summary.storage_config import StorageConfig
        history_dir = StorageConfig.get_chat_history_dir(project_path)
        history_file = history_dir / f"{session_id}.json"
        
        if not history_file.exists():
            return ToolResult(
                success=False,
                error=f"会话 {session_id} 的历史文件不存在"
            )
        
        # 🔥 修复：解析 JSON 格式
        import json
        with open(history_file, 'r', encoding='utf-8') as f:
            session_data = json.load(f)
        
        messages = session_data.get("messages", [])
        total_messages = len(messages)
        
        # 调整范围（基于消息索引）
        start_idx = max(0, start_line - 1)
        end_idx = min(total_messages, start_idx + num_lines)
        
        selected_messages = messages[start_idx:end_idx]
        
        # 格式化消息内容
        result_lines = []
        for i, msg in enumerate(selected_messages, start=start_idx + 1):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")[:500]  # 限制单条消息长度
            result_lines.append(f"[{i}] {role}: {content}")
        
        result_content = "\n\n".join(result_lines)
        
        logger.info(f"📄 读取对话历史: {session_id}, 消息 {start_idx+1}-{end_idx}")
        
        return ToolResult(
            success=True,
            data={
                "session_id": session_id,
                "start_msg": start_idx + 1,
                "end_msg": end_idx,
                "total_messages": total_messages,
                "content": result_content
            },
            message=f"**{session_id} (消息 {start_idx+1}-{end_idx}/{total_messages})**\n\n{result_content}"
        )
    
    except Exception as e:
        logger.error(f"❌ 读取对话历史失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"读取失败: {str(e)}"
        )

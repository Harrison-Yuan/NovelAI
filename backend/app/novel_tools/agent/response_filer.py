"""
工具响应文件化

基于 Cursor Dynamic Context Discovery：
- 长工具响应自动写入文件
- Agent 按需读取内容
- 避免上下文溢出
"""

import json
from typing import Any, Dict, Optional
from pathlib import Path
from datetime import datetime
from uuid import uuid4

from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 响应大小阈值（字符数）
RESPONSE_SIZE_THRESHOLD = 3000


def should_file_response(data: Any) -> bool:
    """判断响应是否应该写入文件"""
    try:
        if isinstance(data, (dict, list)):
            json_str = json.dumps(data, ensure_ascii=False)
            return len(json_str) > RESPONSE_SIZE_THRESHOLD
        elif isinstance(data, str):
            return len(data) > RESPONSE_SIZE_THRESHOLD
        return False
    except:
        return False


def file_large_response(
    data: Any,
    tool_name: str,
    preview_items: int = 5
) -> Dict[str, Any]:
    """
    将大响应写入文件，返回文件引用和预览
    
    Args:
        data: 要写入的数据
        tool_name: 工具名称
        preview_items: 预览项目数量
        
    Returns:
        {
            "filed": True,
            "file_path": "...",
            "preview": [...],
            "total_items": N,
            "message": "..."
        }
    """
    try:
        project_path = project_context.get_project_path()
        if not project_path:
            return {"filed": False, "reason": "项目未打开"}
        
        # 🔥 使用 StorageConfig 获取路径
        from app.services.summary.storage_config import StorageConfig
        output_dir = StorageConfig.get_tool_outputs_dir(project_path)
        
        # 生成文件名
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_name = f"{tool_name}_{timestamp}_{uuid4().hex[:6]}.json"
        file_path = output_dir / file_name
        
        # 写入文件
        if isinstance(data, (dict, list)):
            content = json.dumps(data, ensure_ascii=False, indent=2)
        else:
            content = str(data)
        
        file_path.write_text(content, encoding="utf-8")
        
        # 生成预览
        preview = None
        total_items = 0
        
        if isinstance(data, list):
            total_items = len(data)
            preview = data[:preview_items]
        elif isinstance(data, dict):
            # 尝试找到列表类型的值
            for key, value in data.items():
                if isinstance(value, list) and value:
                    total_items = len(value)
                    preview = {key: value[:preview_items]}
                    break
            if preview is None:
                preview = {k: v for i, (k, v) in enumerate(data.items()) if i < preview_items}
        
        logger.info(f"📄 大响应已写入文件: {file_path} ({len(content)} 字符)")
        
        return {
            "filed": True,
            "file_path": str(file_path),
            "file_name": file_name,
            "preview": preview,
            "total_items": total_items,
            "size_bytes": len(content),
            "message": f"完整结果已保存到 {file_name}（{total_items} 项）。使用 read_tool_output 工具读取更多内容。"
        }
        
    except Exception as e:
        logger.error(f"❌ 写入响应文件失败: {e}")
        return {"filed": False, "reason": str(e)}


def format_filed_response_message(
    tool_name: str,
    filed_info: Dict[str, Any],
    preview_message: str = ""
) -> str:
    """格式化文件化响应的消息"""
    lines = [
        f"### {tool_name} 结果",
        "",
        f"📄 **完整结果已保存**: `{filed_info.get('file_name', 'unknown')}`",
        f"📊 **总计**: {filed_info.get('total_items', 'N/A')} 项",
        "",
        "**预览**:",
        preview_message,
        "",
        f"> 💡 使用 `read_tool_output` 工具读取完整内容"
    ]
    return "\n".join(lines)

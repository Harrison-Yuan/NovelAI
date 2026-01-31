"""
工具结果压缩器 - JSON 无损压缩为 Markdown

将 Subagent 执行结果从 JSON 格式压缩为精简的 Markdown，
保留关键信息的同时大幅减少 token 消耗。
"""

from typing import Dict, Any, List
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def compress_tool_result_to_md(result: Dict[str, Any]) -> str:
    """将单个工具结果压缩为 Markdown
    
    Args:
        result: 工具执行结果字典，包含:
            - step_index: int
            - type: str (query/generation/editing/consistency)
            - success: bool
            - result: Any (查询结果数据)
            - reasoning: Optional[str]
            - error: Optional[str]
    
    Returns:
        压缩后的 Markdown 字符串
    """
    step_index = result.get("step_index", 0)
    step_type = result.get("type", "unknown")
    success = result.get("success", False)
    raw_result = result.get("result")
    reasoning = result.get("reasoning", "")
    error = result.get("error", "")
    
    # 状态标记
    status_icon = "✅" if success else "❌"
    
    # 类型中文映射
    type_map = {
        "query": "查询",
        "generation": "生成",
        "editing": "编辑",
        "consistency": "一致性检查"
    }
    type_label = type_map.get(step_type, step_type)
    
    parts = [f"### {status_icon} 步骤{step_index + 1}: {type_label}"]
    
    if error:
        parts.append(f"**错误**: {error}")
        return "\n".join(parts)
    
    # 压缩结果数据
    compressed_result = _compress_result_data(raw_result, step_type)
    if compressed_result:
        parts.append(compressed_result)
    
    # 添加推理摘要（截取）
    if reasoning:
        reasoning_preview = reasoning[:150] + "..." if len(reasoning) > 150 else reasoning
        parts.append(f"\n> {reasoning_preview}")
    
    return "\n".join(parts)


def _compress_result_data(data: Any, step_type: str) -> str:
    """压缩结果数据为精简格式
    
    根据不同类型的结果进行针对性压缩
    """
    if data is None:
        return ""
    
    # 字符串结果：截取
    if isinstance(data, str):
        if len(data) > 500:
            return f"```\n{data[:500]}...\n```\n*(共{len(data)}字符)*"
        return f"```\n{data}\n```"
    
    # 列表结果：压缩展示
    if isinstance(data, list):
        return _compress_list_result(data, step_type)
    
    # 字典结果：关键字段提取
    if isinstance(data, dict):
        return _compress_dict_result(data, step_type)
    
    # 其他：直接转字符串
    return str(data)[:300]


def _compress_list_result(data: List, step_type: str) -> str:
    """压缩列表结果"""
    if not data:
        return "*无结果*"
    
    parts = []
    
    # 显示前 5 项
    for i, item in enumerate(data[:5]):
        if isinstance(item, dict):
            # 提取关键字段
            name = item.get("name") or item.get("title") or item.get("id", f"项目{i+1}")
            desc = item.get("description") or item.get("summary") or item.get("content", "")
            if desc and len(desc) > 80:
                desc = desc[:80] + "..."
            parts.append(f"- **{name}**: {desc}" if desc else f"- {name}")
        else:
            item_str = str(item)
            if len(item_str) > 100:
                item_str = item_str[:100] + "..."
            parts.append(f"- {item_str}")
    
    # 显示省略信息
    if len(data) > 5:
        parts.append(f"\n*...共{len(data)}项，省略{len(data) - 5}项*")
    
    return "\n".join(parts)


def _compress_dict_result(data: Dict, step_type: str) -> str:
    """压缩字典结果"""
    # 按步骤类型提取关键字段
    key_fields = {
        "query": ["name", "title", "summary", "content", "description", "result"],
        "generation": ["content", "text", "output", "generated"],
        "editing": ["changes", "modified", "outline"],
        "consistency": ["issues", "conflicts", "suggestions"]
    }
    
    fields_to_extract = key_fields.get(step_type, list(data.keys())[:5])
    
    parts = []
    for field in fields_to_extract:
        if field in data:
            value = data[field]
            if isinstance(value, str):
                if len(value) > 200:
                    value = value[:200] + "..."
                parts.append(f"**{field}**: {value}")
            elif isinstance(value, list):
                parts.append(f"**{field}**: {len(value)}项")
            elif isinstance(value, dict):
                parts.append(f"**{field}**: {list(value.keys())[:3]}")
            else:
                parts.append(f"**{field}**: {value}")
    
    return "\n".join(parts) if parts else "*结果已记录*"


def compress_all_results_to_md(results: List[Dict[str, Any]]) -> str:
    """压缩所有工具结果为 Markdown
    
    用于注入到后续步骤的上下文中
    
    Args:
        results: subagent_results 列表
    
    Returns:
        压缩后的 Markdown 上下文
    """
    if not results:
        return ""
    
    parts = ["## 已执行步骤结果\n"]
    
    for result in results:
        compressed = compress_tool_result_to_md(result)
        parts.append(compressed)
    
    # 统计信息
    success_count = sum(1 for r in results if r.get("success"))
    total_count = len(results)
    parts.append(f"\n---\n*统计: {success_count}/{total_count} 成功*")
    
    full_md = "\n\n".join(parts)
    
    logger.debug(f"📦 工具结果压缩: {total_count}个结果 → {len(full_md)} 字符")
    
    return full_md

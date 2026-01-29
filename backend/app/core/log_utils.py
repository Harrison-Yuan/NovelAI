"""
日志工具函数 - 提供数据摘要和格式化功能

用于减少日志冗长，提升可读性和问题定位效率
"""

import json
from typing import Any, Dict, List
from pathlib import Path


def truncate_string(s: str, max_length: int = 200) -> str:
    """
    截断字符串
    
    Args:
        s: 原始字符串
        max_length: 最大长度
        
    Returns:
        截断后的字符串
    """
    if len(s) <= max_length:
        return s
    return s[:max_length] + f"... (共{len(s)}字符)"


def summarize_dict(data: Dict[str, Any], max_keys: int = 5, max_value_length: int = 50) -> str:
    """
    字典摘要
    
    Args:
        data: 字典数据
        max_keys: 最多显示的键数量
        max_value_length: 值的最大长度
        
    Returns:
        摘要字符串
    """
    if not data:
        return "{}"
    
    keys = list(data.keys())
    summary_parts = []
    
    for key in keys[:max_keys]:
        value = data[key]
        value_str = summarize_value(value, max_value_length)
        summary_parts.append(f"{key}: {value_str}")
    
    if len(keys) > max_keys:
        summary_parts.append(f"... (+{len(keys) - max_keys} 个字段)")
    
    return "{" + ", ".join(summary_parts) + "}"


def summarize_list(data: List[Any], max_items: int = 3, max_item_length: int = 50) -> str:
    """
    列表摘要
    
    Args:
        data: 列表数据
        max_items: 最多显示的项数量
        max_item_length: 每项的最大长度
        
    Returns:
        摘要字符串
    """
    if not data:
        return "[]"
    
    summary_parts = []
    
    for item in data[:max_items]:
        item_str = summarize_value(item, max_item_length)
        summary_parts.append(item_str)
    
    if len(data) > max_items:
        summary_parts.append(f"... (+{len(data) - max_items} 项)")
    
    return "[" + ", ".join(summary_parts) + "]"


def summarize_value(value: Any, max_length: int = 50) -> str:
    """
    值摘要
    
    Args:
        value: 任意值
        max_length: 最大长度
        
    Returns:
        摘要字符串
    """
    if value is None:
        return "None"
    elif isinstance(value, bool):
        return str(value)
    elif isinstance(value, (int, float)):
        return str(value)
    elif isinstance(value, str):
        return truncate_string(value, max_length)
    elif isinstance(value, (Path, type(Path()))):
        return f"Path({Path(value).name})"
    elif isinstance(value, dict):
        return f"dict({len(value)} keys)"
    elif isinstance(value, list):
        return f"list({len(value)} items)"
    else:
        type_name = type(value).__name__
        return f"<{type_name}>"


def summarize_tool_result(result: Dict[str, Any]) -> str:
    """
    工具结果摘要
    
    Args:
        result: 工具执行结果
        
    Returns:
        摘要字符串
    """
    tool_name = result.get("tool_name", "unknown")
    success = result.get("success", False)
    status = "✅" if success else "❌"
    
    # 提取关键信息
    data = result.get("data", {})
    observation = result.get("observation", "")
    
    # 数据摘要
    if isinstance(data, dict):
        if "total_chapters" in data:
            data_summary = f"共{data.get('total_chapters', 0)}章"
        elif "total_volumes" in data:
            data_summary = f"共{data.get('total_volumes', 0)}卷"
        elif "entities" in data:
            data_summary = f"找到{len(data.get('entities', []))}个实体"
        elif "relationships" in data:
            data_summary = f"找到{len(data.get('relationships', []))}个关系"
        elif "events" in data:
            data_summary = f"找到{len(data.get('events', []))}个事件"
        elif "content" in data:
            content_len = len(str(data.get("content", "")))
            data_summary = f"内容长度: {content_len}字符"
        elif "chapter_id" in data:
            data_summary = f"章节: {data.get('chapter_id', 'unknown')}"
        else:
            data_summary = f"{len(data)}个字段"
    else:
        data_summary = summarize_value(data, 100)
    
    # 观察摘要
    obs_summary = truncate_string(observation, 100) if observation else "无"
    
    return f"{status} {tool_name}: {data_summary} | {obs_summary}"


def summarize_subagent_result(result: Dict[str, Any]) -> str:
    """
    Subagent 结果摘要
    
    Args:
        result: Subagent 执行结果
        
    Returns:
        摘要字符串
    """
    step_type = result.get("type", "unknown")
    success = result.get("success", False)
    status = "✅" if success else "❌"
    
    # 提取关键信息
    reasoning = result.get("reasoning", "")
    error = result.get("error")
    
    # 结果数据摘要
    result_data = result.get("result", {})
    if isinstance(result_data, dict):
        if "query_results" in result_data:
            query_count = len(result_data.get("query_results", []))
            success_count = sum(1 for q in result_data.get("query_results", []) if q.get("success"))
            data_summary = f"{success_count}/{query_count}个查询成功"
        elif "draft_text" in result_data:
            draft_len = len(str(result_data.get("draft_text", "")))
            data_summary = f"生成{draft_len}字"
        elif "polished_text" in result_data:
            polished_len = len(str(result_data.get("polished_text", "")))
            data_summary = f"润色{polished_len}字"
        elif "chapter_outlines" in result_data:
            outline_count = len(result_data.get("chapter_outlines", []))
            data_summary = f"{outline_count}个大纲"
        else:
            data_summary = f"{len(result_data)}个字段"
    else:
        data_summary = summarize_value(result_data, 100)
    
    # 推理摘要
    reasoning_summary = truncate_string(reasoning, 100) if reasoning else "无"
    
    if error:
        return f"{status} {step_type}: 失败 - {truncate_string(str(error), 100)}"
    else:
        return f"{status} {step_type}: {data_summary} | {reasoning_summary}"


def summarize_state(state: Dict[str, Any]) -> str:
    """
    状态摘要
    
    Args:
        state: Agent 状态
        
    Returns:
        摘要字符串
    """
    core = state.get("core", {})
    runtime = state.get("runtime", {})
    
    # 核心信息
    session_id = core.get("session_id", "unknown")
    status = core.get("status", "unknown")
    iteration = core.get("iteration", 0)
    task_count = len(core.get("tasks", []))
    step_index = core.get("current_step_index", 0)
    plan_count = len(core.get("high_level_plan", []))
    
    # 运行时信息
    intent = runtime.get("intent", "unknown")
    current_tool = runtime.get("current_tool", "none")
    
    return (
        f"Session: {session_id[:8]}... | "
        f"Status: {status} | "
        f"Iteration: {iteration} | "
        f"Intent: {intent} | "
        f"Plan: {step_index}/{plan_count} | "
        f"Tasks: {task_count} | "
        f"Tool: {current_tool}"
    )


def format_log_data(data: Any, max_length: int = 200) -> str:
    """
    格式化日志数据（通用函数）
    
    Args:
        data: 任意数据
        max_length: 最大长度
        
    Returns:
        格式化后的字符串
    """
    if isinstance(data, dict):
        return summarize_dict(data, max_keys=5, max_value_length=50)
    elif isinstance(data, list):
        return summarize_list(data, max_items=3, max_item_length=50)
    elif isinstance(data, str):
        return truncate_string(data, max_length)
    else:
        return summarize_value(data, max_length)


def create_result_summary(result: Any, success: bool = True) -> str:
    """
    创建结果摘要（用于 Subagent 节点）
    
    Args:
        result: 结果数据
        success: 是否成功
        
    Returns:
        摘要字符串
    """
    if not success:
        return "执行失败"
    
    if result is None:
        return "无结果"
    
    # 字典类型：提取关键信息
    if isinstance(result, dict):
        # 章节相关
        if "chapters" in result:
            count = len(result.get("chapters", []))
            return f"查询到 {count} 章"
        elif "chapter" in result:
            chapter = result.get("chapter", {})
            if isinstance(chapter, dict):
                title = chapter.get("title", "")
                content_len = len(str(chapter.get("content", "")))
                return f"章节: {title} ({content_len}字)"
            return "章节数据"
        
        # 内容相关
        elif "content" in result:
            content_len = len(str(result.get("content", "")))
            return f"内容: {content_len}字"
        elif "text" in result:
            text_len = len(str(result.get("text", "")))
            return f"文本: {text_len}字"
        
        # 实体/关系相关
        elif "entities" in result:
            count = len(result.get("entities", []))
            return f"找到 {count} 个实体"
        elif "relationships" in result:
            count = len(result.get("relationships", []))
            return f"找到 {count} 个关系"
        
        # 通用字典
        else:
            return f"dict[{len(result)}键]"
    
    # 列表类型
    elif isinstance(result, list):
        return f"list[{len(result)}项]"
    
    # 字符串类型
    elif isinstance(result, str):
        return f"str[{len(result)}字]"
    
    # 其他类型
    else:
        return f"{type(result).__name__}"


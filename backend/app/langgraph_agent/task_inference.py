"""任务类型推断

根据用户输入推断任务类型，用于智能加载上下文。
"""

from typing import Optional


def _infer_task_type(user_input: str) -> Optional[str]:
    """推断任务类型
    
    Args:
        user_input: 用户输入
        
    Returns:
        任务类型，如 'chapter_writing', 'character_query' 等
    """
    user_input_lower = user_input.lower()
    
    # 章节写作相关
    if any(keyword in user_input_lower for keyword in ['写', '生成', '创作', '续写', '章节']):
        return 'chapter_writing'
    
    # 角色查询相关
    if any(keyword in user_input_lower for keyword in ['角色', '人物', '关系', '谁是']):
        return 'character_query'
    
    # 语义搜索相关
    if any(keyword in user_input_lower for keyword in ['搜索', '查找', '找', '哪些章节']):
        return 'semantic_search'
    
    # 图查询相关
    if any(keyword in user_input_lower for keyword in ['事件', '冲突', '因果']):
        return 'graph_query'
    
    # 默认返回 None
    return None

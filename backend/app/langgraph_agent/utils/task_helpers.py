"""
task_planner辅助函数 - 智能判断是否需要manage_tasks
"""

from typing import List
from app.langgraph_agent.state import Task


def is_complex_task(user_input: str, tasks: List[Task]) -> bool:
    """
    判断是否是复杂任务,需要使用manage_tasks展示进度
    
    Args:
        user_input: 用户输入
        tasks: 规划的任务列表
        
    Returns:
        bool: 是否是复杂任务
    """
    # 规则1: 任务数量 >= 3
    if len(tasks) >= 3:
        return True
    
    # 规则2: 包含复杂任务关键词
    complex_keywords = [
        "完整", "所有", "批量", "重构", "创建大纲",
        "分析所有", "生成完整", "全面", "系统",
        "多个", "一系列", "整体"
    ]
    if any(kw in user_input for kw in complex_keywords):
        return True
    
    # 规则3: 包含生成类任务
    generate_tools = ["generate_resource", "modify_resource"]
    if sum(1 for t in tasks if t.tool_name in generate_tools) >= 2:
        return True
    
    # 规则4: 包含批量操作
    if "批量" in user_input or "所有章节" in user_input:
        return True
    
    return False


def create_task_list_from_tasks(tasks: List[Task]) -> List[str]:
    """
    从Task列表创建用户可见的任务列表
    
    Args:
        tasks: Task对象列表
        
    Returns:
        List[str]: 格式化的任务列表
    """
    task_list = []
    
    for task in tasks:
        # 跳过manage_tasks本身
        if task.tool_name == "manage_tasks":
            continue
        
        # 根据工具类型生成任务描述
        tool_name = task.tool_name
        params = task.tool_args or {}
        
        # 生成任务描述
        if tool_name == "query_resource":
            resource_type = params.get("resource_type", "资源")
            desc = f"查询{resource_type}"
        elif tool_name == "modify_resource":
            action = params.get("action", "修改")
            resource_type = params.get("resource_type", "资源")
            desc = f"{action}{resource_type}"
        elif tool_name == "generate_resource":
            resource_type = params.get("resource_type", "内容")
            desc = f"生成{resource_type}"
        elif tool_name == "analyze_consistency":
            desc = "分析一致性"
        elif tool_name == "analyze_pacing":
            desc = "分析节奏"
        elif tool_name == "analyze_content":
            desc = "分析内容"
        else:
            desc = f"执行{tool_name}"
        
        task_list.append(f"[ ] {desc}")
    
    return task_list


def update_task_list_progress(task_list: List[str], completed_index: int) -> List[str]:
    """
    更新任务列表进度
    
    Args:
        task_list: 原始任务列表
        completed_index: 已完成的任务索引
        
    Returns:
        List[str]: 更新后的任务列表
    """
    updated_list = []
    
    for i, task in enumerate(task_list):
        if i < completed_index:
            # 已完成
            updated_list.append(task.replace("[ ]", "[x]").replace("[/]", "[x]"))
        elif i == completed_index:
            # 进行中
            updated_list.append(task.replace("[ ]", "[/]").replace("[x]", "[/]"))
        else:
            # 待办
            updated_list.append(task.replace("[x]", "[ ]").replace("[/]", "[ ]"))
    
    return updated_list


def insert_manage_tasks_calls(tasks: List[Task], user_input: str, work_id: str = None) -> List[Task]:
    """
    在任务列表中智能插入manage_tasks调用
    
    Args:
        tasks: 原始任务列表
        user_input: 用户输入
        work_id: 作品ID
        
    Returns:
        List[Task]: 插入manage_tasks后的任务列表
    """
    # 判断是否需要manage_tasks
    if not is_complex_task(user_input, tasks):
        return tasks
    
    # 创建任务列表
    task_list = create_task_list_from_tasks(tasks)
    
    if not task_list:
        return tasks
    
    # 新的任务列表
    new_tasks = []
    
    # 只在开头插入初始任务列表,不插入进度更新
    # 进度更新通过WebSocket实时推送,不作为独立任务
    new_tasks.append(Task(
        task_id=f"manage_tasks_init",
        description="展示任务规划",
        tool_name="manage_tasks",
        tool_args={
            "tasks": task_list,
            "merge": False
        },
        status="pending"
    ))
    
    # 添加所有原始任务(跳过manage_tasks)
    for task in tasks:
        if task.tool_name != "manage_tasks":
            new_tasks.append(task)
    
    return new_tasks

"""
工具权限管理 - 基于角色的访问控制（RBAC）

设计原则：
1. 最小权限原则：Worker 只能访问其职责范围内的工具
2. 显式授权：必须明确配置才能访问
3. 集中管理：所有权限配置在此文件中
"""

from typing import Dict, List, Set
from enum import Enum


class WorkerRole(str, Enum):
    """Worker 角色枚举"""
    LORE_KEEPER = "LoreKeeper"      # 知识查询专家
    GHOSTWRITER = "Ghostwriter"      # 写作专家
    ARCHITECT = "Architect"          # 结构设计专家
    POLISHER = "Polisher"            # 润色专家
    IDE_EDITOR = "IDEEditor"         # 文件操作专家
    SUPERVISOR = "Supervisor"        # 主管（有限权限）


# ==================== 工具权限配置表 ====================
# 格式：{"tool_name": {允许使用的 Worker 角色集合}}

TOOL_PERMISSIONS: Dict[str, Set[WorkerRole]] = {
    # ==================== 小说工具（novel_tools）====================
    
    # === 图查询层 ===
    "query_entities": {WorkerRole.LORE_KEEPER},
    "query_relationships": {WorkerRole.LORE_KEEPER},
    "query_events": {WorkerRole.LORE_KEEPER},
    "query_conflicts": {WorkerRole.LORE_KEEPER},
    "query_graph": {WorkerRole.LORE_KEEPER},
    "query_chapter_l1_data": {WorkerRole.LORE_KEEPER},
    
    # === 章节工具 ===
    "get_chapter": {WorkerRole.LORE_KEEPER, WorkerRole.IDE_EDITOR},
    "get_chapter_tree": {WorkerRole.LORE_KEEPER, WorkerRole.IDE_EDITOR},
    "get_chapter_content": {WorkerRole.LORE_KEEPER, WorkerRole.IDE_EDITOR},
    "get_chapter_summary": {WorkerRole.LORE_KEEPER},
    "edit_chapter": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    "create_chapter": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    "update_chapter_content": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    "delete_chapter": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    "move_chapter": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    
    # === 章节版本工具 ===
    "write_chapter": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    "rollback_chapter": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    
    # === 搜索工具 ===
    "search_chapters_semantic": {WorkerRole.LORE_KEEPER},
    "search_context_tool": {WorkerRole.LORE_KEEPER},
    
    # === 生成工具 ===
    "generate_chapter_content_local_tool": {WorkerRole.GHOSTWRITER},
    
    # === 上下文工具 ===
    "get_writing_context_tool": {WorkerRole.GHOSTWRITER, WorkerRole.ARCHITECT},
    "get_continuation_context_tool": {WorkerRole.GHOSTWRITER},
    "get_world_bible_context_tool": {WorkerRole.GHOSTWRITER, WorkerRole.ARCHITECT},
    "get_chapter_tail_tool": {WorkerRole.GHOSTWRITER, WorkerRole.LORE_KEEPER},
    
    # === 一致性检查 ===
    "check_consistency_tool": {WorkerRole.POLISHER, WorkerRole.GHOSTWRITER},
    
    # === 辅助工具 ===
    "web_search_tool": {WorkerRole.LORE_KEEPER, WorkerRole.GHOSTWRITER, WorkerRole.ARCHITECT},
    "code_interpreter_tool": {WorkerRole.LORE_KEEPER},
    
    # === 工具发现 ===
    "discover_tools_tool": {
        WorkerRole.LORE_KEEPER, 
        WorkerRole.GHOSTWRITER, 
        WorkerRole.ARCHITECT, 
        WorkerRole.POLISHER
    },
    "get_tool_description_tool": {
        WorkerRole.LORE_KEEPER, 
        WorkerRole.GHOSTWRITER, 
        WorkerRole.ARCHITECT, 
        WorkerRole.POLISHER
    },
    "list_tools_by_category_tool": {
        WorkerRole.LORE_KEEPER, 
        WorkerRole.GHOSTWRITER, 
        WorkerRole.ARCHITECT, 
        WorkerRole.POLISHER
    },
    
    # === 历史和记忆 ===
    "search_chat_history_tool": {WorkerRole.LORE_KEEPER},
    "read_chat_history_tool": {WorkerRole.LORE_KEEPER},
    "search_memory_bank_tool": {WorkerRole.LORE_KEEPER},
    "read_memory_bank_tool": {WorkerRole.LORE_KEEPER},
    "list_memory_bank_files_tool": {WorkerRole.LORE_KEEPER},
    
    # === 工具输出 ===
    "read_tool_output_tool": {WorkerRole.LORE_KEEPER},
    "list_tool_outputs_tool": {WorkerRole.LORE_KEEPER},
    
    # === 编辑器 API ===
    "editor_api_tool": {WorkerRole.IDE_EDITOR, WorkerRole.SUPERVISOR},
    
    # ==================== 通用工具（app/tools）====================
    
    # === Worldbuilding 工具 ===
    "query_worldbuilding": {WorkerRole.ARCHITECT, WorkerRole.LORE_KEEPER},
    "query_worldbuilding_local": {WorkerRole.ARCHITECT, WorkerRole.LORE_KEEPER},
    
    # === Search 工具 ===
    "semantic_search": {WorkerRole.LORE_KEEPER},
    "exact_search": {WorkerRole.LORE_KEEPER},
    
    # === File 工具 ===
    "create_file": {WorkerRole.IDE_EDITOR},
    "update_file": {WorkerRole.IDE_EDITOR},
    "delete_file": {WorkerRole.IDE_EDITOR},
    "read_file": {WorkerRole.IDE_EDITOR, WorkerRole.LORE_KEEPER},
}


# ==================== 权限检查函数 ====================

def check_permission(tool_name: str, worker: WorkerRole) -> bool:
    """检查 Worker 是否有权限使用工具
    
    Args:
        tool_name: 工具名称
        worker: Worker 角色
    
    Returns:
        True 如果有权限，False 否则
    """
    allowed_workers = TOOL_PERMISSIONS.get(tool_name, set())
    return worker in allowed_workers


def get_allowed_tools(worker: WorkerRole) -> List[str]:
    """获取 Worker 可用的工具列表
    
    Args:
        worker: Worker 角色
    
    Returns:
        工具名称列表
    """
    return [
        tool_name 
        for tool_name, allowed_workers in TOOL_PERMISSIONS.items()
        if worker in allowed_workers
    ]


def get_tools_by_category(worker: WorkerRole, category: str) -> List[str]:
    """获取 Worker 在指定分类下可用的工具
    
    Args:
        worker: Worker 角色
        category: 工具分类
    
    Returns:
        工具名称列表
    """
    from app.tools.registry import get_tool_registry
    
    registry = get_tool_registry()
    all_tools = registry.list_tools(category=category)
    
    return [
        tool.name 
        for tool in all_tools 
        if check_permission(tool.name, worker)
    ]


def add_permission(tool_name: str, worker: WorkerRole):
    """动态添加权限（用于运行时扩展）
    
    Args:
        tool_name: 工具名称
        worker: Worker 角色
    """
    if tool_name not in TOOL_PERMISSIONS:
        TOOL_PERMISSIONS[tool_name] = set()
    TOOL_PERMISSIONS[tool_name].add(worker)


def remove_permission(tool_name: str, worker: WorkerRole):
    """动态移除权限
    
    Args:
        tool_name: 工具名称
        worker: Worker 角色
    """
    if tool_name in TOOL_PERMISSIONS:
        TOOL_PERMISSIONS[tool_name].discard(worker)


def get_permission_summary() -> Dict[str, List[str]]:
    """获取权限配置摘要（用于调试和文档）
    
    Returns:
        {worker_name: [tool_names]}
    """
    summary = {role.value: [] for role in WorkerRole}
    
    for tool_name, allowed_workers in TOOL_PERMISSIONS.items():
        for worker in allowed_workers:
            summary[worker.value].append(tool_name)
    
    return summary


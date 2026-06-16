"""工具权限管理 - v3 单核 Agent（简化版）

v3 架构中单 Agent 拥有所有工具权限，RBAC 退化为工具清单。
保留函数签名兼容旧调用方（registry.get_tools_for_worker）。
"""

from typing import Dict, List, Set
from enum import Enum


class WorkerRole(str, Enum):
    """Worker 角色枚举（v3 仅保留 AGENT）"""
    AGENT = "Agent"
    LORE_KEEPER = "LoreKeeper"      # 兼容旧引用
    GHOSTWRITER = "Ghostwriter"      # 兼容旧引用
    ARCHITECT = "Architect"          # 兼容旧引用
    POLISHER = "Polisher"            # 兼容旧引用
    IDE_EDITOR = "IDEEditor"         # 兼容旧引用
    SUPERVISOR = "Supervisor"        # 兼容旧引用


# 所有工具清单（v3 原子工具 + 底层基础设施）
TOOL_PERMISSIONS: Dict[str, Set[WorkerRole]] = {
    # === 原子工具（v3 核心，Agent 使用）===
    "glob": {WorkerRole.AGENT},
    "grep": {WorkerRole.AGENT},
    "read_file": {WorkerRole.AGENT},
    "write_file": {WorkerRole.AGENT},
    "search": {WorkerRole.AGENT},
    "ask_user": {WorkerRole.AGENT},

    # === 知识仓库工具（search 依赖）===
    "query_graph": {WorkerRole.AGENT},
    "query_entities": {WorkerRole.AGENT},
    "query_relationships": {WorkerRole.AGENT},
    "query_events": {WorkerRole.AGENT},
    "query_conflicts": {WorkerRole.AGENT},
    "query_chapter_l1_data": {WorkerRole.AGENT},
    "llm_answer": {WorkerRole.AGENT},
    "search_chapters_semantic": {WorkerRole.AGENT},
    "semantic_search": {WorkerRole.AGENT},
    "exact_search": {WorkerRole.AGENT},

    # === 外部工具 ===
    "web_search": {WorkerRole.AGENT},
    "code_interpreter": {WorkerRole.AGENT},

    # === 元工具 ===
    "discover_tools": {WorkerRole.AGENT},
    "get_tool_description": {WorkerRole.AGENT},
    "list_tools_by_category": {WorkerRole.AGENT},
    "read_tool_output": {WorkerRole.AGENT},
    "list_tool_outputs": {WorkerRole.AGENT},
    "search_chat_history": {WorkerRole.AGENT},
    "read_chat_history": {WorkerRole.AGENT},
}


def check_permission(tool_name: str, worker: WorkerRole) -> bool:
    return worker in TOOL_PERMISSIONS.get(tool_name, set())


def get_allowed_tools(worker: WorkerRole) -> List[str]:
    return [
        tool_name
        for tool_name, allowed_workers in TOOL_PERMISSIONS.items()
        if worker in allowed_workers
    ]


def get_tools_by_category(worker: WorkerRole, category: str) -> List[str]:
    from app.tools.registry import get_tool_registry
    registry = get_tool_registry()
    all_tools = registry.list_tools(category=category)
    return [tool.name for tool in all_tools if check_permission(tool.name, worker)]


def add_permission(tool_name: str, worker: WorkerRole):
    if tool_name not in TOOL_PERMISSIONS:
        TOOL_PERMISSIONS[tool_name] = set()
    TOOL_PERMISSIONS[tool_name].add(worker)


def remove_permission(tool_name: str, worker: WorkerRole):
    if tool_name in TOOL_PERMISSIONS:
        TOOL_PERMISSIONS[tool_name].discard(worker)


def get_permission_summary() -> Dict[str, List[str]]:
    summary = {role.value: [] for role in WorkerRole}
    for tool_name, allowed_workers in TOOL_PERMISSIONS.items():
        for worker in allowed_workers:
            summary[worker.value].append(tool_name)
    return summary

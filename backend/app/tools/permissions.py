"""工具权限管理 - v3 单核 Agent

v3 单 Agent 拥有全部工具权限。
此文件作为工具清单，精确匹配已注册工具。
"""

from typing import Dict, List, Set
from enum import Enum


class WorkerRole(str, Enum):
    AGENT = "Agent"



TOOL_PERMISSIONS: Dict[str, Set[WorkerRole]] = {
    "glob": {WorkerRole.AGENT},
    "grep": {WorkerRole.AGENT},
    "read_file": {WorkerRole.AGENT},
    "write_file": {WorkerRole.AGENT},
    "search": {WorkerRole.AGENT},

    "search_chapters_semantic": {WorkerRole.AGENT},
    "search_entities_events": {WorkerRole.AGENT},
    "web_search": {WorkerRole.AGENT},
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

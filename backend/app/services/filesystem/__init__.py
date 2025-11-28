"""
文件系统服务

负责管理基于文件系统的小说项目存储
"""

from .project_manager import ProjectManager, get_project_manager

__all__ = [
    'ProjectManager',
    'get_project_manager'
]

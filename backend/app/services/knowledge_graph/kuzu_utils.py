"""Kuzu 数据库工具函数"""

from pathlib import Path
from typing import Optional
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


async def kuzu_db_exists() -> bool:
    """检查 Kuzu 数据库是否存在且有数据
    
    Returns:
        bool: 数据库是否存在且有数据
    """
    try:
        project_path = project_context.get_project_path()
        if not project_path:
            return False
        
        kuzu_path = StorageConfig.get_kuzu_graph_dir(project_path)
        
        # 检查目录是否存在
        if not kuzu_path.exists():
            logger.debug(f"Kuzu 数据库目录不存在: {kuzu_path}")
            return False
        
        # 检查是否有数据文件（简单检查文件大小）
        total_size = 0
        file_count = 0
        
        for file in kuzu_path.rglob("*"):
            if file.is_file():
                total_size += file.stat().st_size
                file_count += 1
        
        has_data = total_size > 1024  # 至少 1KB
        
        logger.debug(f"Kuzu 数据库检查: 文件数={file_count}, 总大小={total_size} bytes, 有数据={has_data}")
        
        return has_data
    
    except Exception as e:
        logger.error(f"检查 Kuzu 数据库失败: {e}")
        return False


async def get_kuzu_db_info() -> Optional[dict]:
    """获取 Kuzu 数据库信息
    
    Returns:
        dict: 数据库信息，如果不存在返回 None
    """
    try:
        project_path = project_context.get_project_path()
        if not project_path:
            return None
        
        kuzu_path = StorageConfig.get_kuzu_graph_dir(project_path)
        
        if not kuzu_path.exists():
            return None
        
        # 统计信息
        total_size = 0
        file_count = 0
        
        for file in kuzu_path.rglob("*"):
            if file.is_file():
                total_size += file.stat().st_size
                file_count += 1
        
        return {
            "path": str(kuzu_path),
            "exists": True,
            "file_count": file_count,
            "total_size": total_size,
            "size_mb": round(total_size / 1024 / 1024, 2)
        }
    
    except Exception as e:
        logger.error(f"获取 Kuzu 数据库信息失败: {e}")
        return None

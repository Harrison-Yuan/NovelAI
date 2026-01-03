"""
索引数据存储配置

统一管理所有索引数据的存储路径
"""
from pathlib import Path
import os


class StorageConfig:
    """索引数据存储配置"""
    
    # ========== 存储策略 ==========
    # 索引数据存储在本地项目目录的 .novelai/ 下
    # 例如：~/Documents/NovelAI/《吞噬星空》/.novelai/
    # 这样和 project.json、settings.json 等文件在同一个项目目录中
    
    @staticmethod
    def get_project_storage_dir(project_path: Path) -> Path:
        """
        获取项目的存储目录
        
        Args:
            project_path: 本地项目路径（包含 chapters/ 目录的路径）
            
        Returns:
            项目存储目录路径：{project_path}/.novelai/
        """
        if isinstance(project_path, str):
            project_path = Path(project_path)
        
        storage_dir = project_path / ".novelai"
        storage_dir.mkdir(parents=True, exist_ok=True)
        return storage_dir
    
    @staticmethod
    def get_l1_index_dir(project_path: Path) -> Path:
        """获取 L1 索引目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        l1_dir = storage_dir / "indexes" / "l1_index"
        l1_dir.mkdir(parents=True, exist_ok=True)
        return l1_dir
    
    @staticmethod
    def get_l2_arcs_dir(project_path: Path) -> Path:
        """获取 L2 剧情弧目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        l2_dir = storage_dir / "indexes" / "l2_arcs"
        l2_dir.mkdir(parents=True, exist_ok=True)
        return l2_dir
    
    @staticmethod
    def get_l3_global_dir(project_path: Path) -> Path:
        """获取 L3 全局大纲目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        l3_dir = storage_dir / "indexes" / "l3_global"
        l3_dir.mkdir(parents=True, exist_ok=True)
        return l3_dir
    
    @staticmethod
    def get_l2_errors_dir(project_path: Path) -> Path:
        """获取 L2 错误目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        errors_dir = storage_dir / "indexes" / "l2_errors"
        errors_dir.mkdir(parents=True, exist_ok=True)
        return errors_dir
    
    @staticmethod
    def get_l2_raw_data_dir(project_path: Path) -> Path:
        """获取 L2 原始合并数据目录（Python 合并的 JSON）"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        raw_dir = storage_dir / "indexes" / "l2_raw_data"
        raw_dir.mkdir(parents=True, exist_ok=True)
        return raw_dir
    
    @staticmethod
    def get_l2_markdown_dir(project_path: Path) -> Path:
        """获取 L2 Markdown 数据目录（用于 LLM 输入）"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        md_dir = storage_dir / "indexes" / "l2_markdown"
        md_dir.mkdir(parents=True, exist_ok=True)
        return md_dir


# ========== 使用示例 ==========
# 
# from pathlib import Path
# project_path = Path("~/Documents/NovelAI/《吞噬星空》")
# 
# # 获取 L1 索引目录
# l1_dir = StorageConfig.get_l1_index_dir(project_path)
# # => ~/Documents/NovelAI/《吞噬星空》/.novelai/indexes/l1_index/
# 
# # 目录结构：
# # ~/Documents/NovelAI/《吞噬星空》/
# # ├── project.json
# # ├── settings.json
# # ├── chapters/
# # └── .novelai/
# #     └── indexes/
# #         ├── l1_index/
# #         ├── l2_arcs/
# #         └── l3_global/

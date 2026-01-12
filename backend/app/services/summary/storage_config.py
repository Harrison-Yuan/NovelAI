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
    
    @staticmethod
    def get_ln_intermediate_dir(project_path: Path) -> Path:
        """获取 Ln 聚合中间过程 MD 数据目录（L1→L2, L2→L3, ...）"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        intermediate_dir = storage_dir / "indexes" / "ln_intermediate"
        intermediate_dir.mkdir(parents=True, exist_ok=True)
        return intermediate_dir
    
    @staticmethod
    def get_ln_index_dir(project_path: Path) -> Path:
        """获取 Ln 聚合结果存储目录（L2, L3, ... 最终结果）"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        ln_dir = storage_dir / "indexes" / "ln_index"
        ln_dir.mkdir(parents=True, exist_ok=True)
        return ln_dir
    
    @staticmethod
    def get_chat_history_dir(project_path: Path) -> Path:
        """获取聊天历史目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        chat_dir = storage_dir / "chat_history"
        chat_dir.mkdir(parents=True, exist_ok=True)
        return chat_dir
    
    @staticmethod
    def get_tasks_dir(project_path: Path) -> Path:
        """获取任务目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        tasks_dir = storage_dir / "tasks"
        tasks_dir.mkdir(parents=True, exist_ok=True)
        return tasks_dir
    
    @staticmethod
    def get_kuzu_graph_dir(project_path: Path) -> Path:
        """获取 Kuzu 图数据库目录（位于 world_bible 目录下）"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        # 🔥 迁移到 world_bible 目录，统一管理图数据
        kuzu_dir = storage_dir / "world_bible" / "kuzu_graph"
        return kuzu_dir  # 不自动创建，由Kuzu决定
    
    @staticmethod
    def get_world_bible_vector_dir(project_path: Path) -> Path:
        """获取 World Bible 向量索引目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        vector_dir = storage_dir / "world_bible" / "faiss_vectors"
        vector_dir.mkdir(parents=True, exist_ok=True)
        return vector_dir
    
    @staticmethod
    def get_project_config_path(project_path: Path) -> Path:
        """获取项目配置文件路径"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        return storage_dir / "project.json"
    
    @staticmethod
    def get_settings_path(project_path: Path) -> Path:
        """获取项目设置文件路径"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        return storage_dir / "settings.json"
    
    @staticmethod
    def get_index_progress_path(project_path: Path) -> Path:
        """获取索引进度文件路径"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        return storage_dir / "index_progress.json"
    
    @staticmethod
    def get_cache_dir(project_path: Path) -> Path:
        """获取缓存目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        cache_dir = storage_dir / "cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir
    
    @staticmethod
    def get_backups_dir(project_path: Path) -> Path:
        """获取备份目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        backups_dir = storage_dir / "backups"
        backups_dir.mkdir(parents=True, exist_ok=True)
        return backups_dir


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

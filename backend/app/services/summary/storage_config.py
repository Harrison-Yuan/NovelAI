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
        """[已废弃] 请使用 get_ln_index_dir() 读取 ln_index/ 目录。
        
        L3 不是全局层，Ln 是纯递归架构（L1→L2→L3→L4...→顶层），
        所有 Ln 层结果均保存在 ln_index/{LN}/ 子目录中。
        此方法保留仅为向后兼容，勿在新代码中使用。
        """
        return StorageConfig.get_ln_index_dir(project_path)
    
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
        """
        获取聊天历史目录
        
        统一使用 .novelai/agent/sessions/ 目录
        每个会话保存为单个 JSON 文件：{session_id}.json
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        sessions_dir = storage_dir / "agent" / "sessions"
        sessions_dir.mkdir(parents=True, exist_ok=True)
        return sessions_dir
    
    @staticmethod
    def get_tasks_dir(project_path: Path) -> Path:
        """获取任务目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        tasks_dir = storage_dir / "agent" / "tasks"  # 新路径
        tasks_dir.mkdir(parents=True, exist_ok=True)
        return tasks_dir
    
    @staticmethod
    def get_kuzu_graph_dir(project_path: Path) -> Path:
        """获取 Kuzu 图数据库目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        kuzu_dir = storage_dir / "indexes" / "kuzu"  # 新路径：统一到 indexes
        return kuzu_dir  # 不自动创建，由Kuzu决定
    
    @staticmethod
    def get_world_bible_dir(project_path: Path) -> Path:
        """获取 World Bible 目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        wb_dir = storage_dir / "world_bible"
        wb_dir.mkdir(parents=True, exist_ok=True)
        return wb_dir
    
    @staticmethod
    def get_world_bible_vector_dir(project_path: Path) -> Path:
        """[已废弃] World Bible 向量索引目录，改用 get_ln_vector_dir()"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        vector_dir = storage_dir / "world_bible" / "faiss_vectors"
        vector_dir.mkdir(parents=True, exist_ok=True)
        return vector_dir

    @staticmethod
    def get_ln_vector_dir(project_path: Path) -> Path:
        """L1/Ln 统一向量索引目录（替代旧 World Bible 向量索引）
        
        路径：{project_path}/.novelai/indexes/ln_vector/
        包含 L1 章节摘要、L1 事件、L1 概念、Ln 弧摘要等向量
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        d = storage_dir / "indexes" / "ln_vector"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @staticmethod
    def get_creation_dir(project_path: Path) -> Path:
        """创作规划容器目录（用户手动维护，非提取派生）
        
        路径：{project_path}/.novelai/creation/
        包含 outline.json（创作大纲）和未来的 characters.json（角色卡）
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        d = storage_dir / "creation"
        d.mkdir(parents=True, exist_ok=True)
        return d
    
    @staticmethod
    def get_vector_index_dir(project_path: Path) -> Path:
        """获取向量索引目录（用于章节向量化）"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        vector_dir = storage_dir / "indexes" / "vector_index"
        vector_dir.mkdir(parents=True, exist_ok=True)
        return vector_dir
    
    @staticmethod
    def get_config_dir(project_path: Path) -> Path:
        """获取配置目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        config_dir = storage_dir / "config"
        config_dir.mkdir(parents=True, exist_ok=True)
        return config_dir
    
    @staticmethod
    def get_project_config_path(project_path: Path) -> Path:
        """获取项目配置文件路径"""
        config_dir = StorageConfig.get_config_dir(project_path)
        return config_dir / "project.json"
    
    @staticmethod
    def get_settings_path(project_path: Path) -> Path:
        """获取项目设置文件路径"""
        config_dir = StorageConfig.get_config_dir(project_path)
        return config_dir / "settings.json"
    
    @staticmethod
    def get_index_progress_path(project_path: Path) -> Path:
        """获取索引进度文件路径"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        indexes_dir = storage_dir / "indexes"
        indexes_dir.mkdir(parents=True, exist_ok=True)
        return indexes_dir / "progress.json"
    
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
    
    @staticmethod
    def get_agent_sessions_dir(project_path: Path) -> Path:
        """
        获取 Agent Session 存储目录
        
        统一使用 .novelai/agent/sessions/ 目录
        每个会话保存为单个 JSON 文件：{session_id}.json
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        sessions_dir = storage_dir / "agent" / "sessions"
        sessions_dir.mkdir(parents=True, exist_ok=True)
        return sessions_dir
    
    @staticmethod
    def get_agent_plans_dir(project_path: Path) -> Path:
        """获取 Agent 计划存储目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        plans_dir = storage_dir / "agent" / "plans"
        plans_dir.mkdir(parents=True, exist_ok=True)
        return plans_dir
    
    @staticmethod
    def get_agent_memory_path(project_path: Path) -> Path:
        """获取 Agent 长期记忆文件路径"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        agent_dir = storage_dir / "agent"
        agent_dir.mkdir(parents=True, exist_ok=True)
        return agent_dir / "memory.md"
    
    @staticmethod
    def get_worldbuilding_dir(project_path: Path) -> Path:
        """获取 Worldbuilding 目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        wb_dir = storage_dir / "worldbuilding"
        wb_dir.mkdir(parents=True, exist_ok=True)
        return wb_dir
    
    @staticmethod
    def get_worldbuilding_hierarchies_dir(project_path: Path) -> Path:
        """获取 Worldbuilding 层次结构目录"""
        wb_dir = StorageConfig.get_worldbuilding_dir(project_path)
        hierarchies_dir = wb_dir / "hierarchies"
        hierarchies_dir.mkdir(parents=True, exist_ok=True)
        return hierarchies_dir
    
    @staticmethod
    def get_worldbuilding_md_path(project_path: Path) -> Path:
        """获取 Worldbuilding Markdown 文件路径"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        return storage_dir / "worldbuilding.md"
    
    @staticmethod
    def get_outline_dir(project_path: Path) -> Path:
        """获取大纲目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        outline_dir = storage_dir / "outline"
        outline_dir.mkdir(parents=True, exist_ok=True)
        return outline_dir
    
    @staticmethod
    def get_characters_dir(project_path: Path) -> Path:
        """获取人物设定目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        characters_dir = storage_dir / "characters"
        characters_dir.mkdir(parents=True, exist_ok=True)
        return characters_dir
    
    @staticmethod
    def get_assets_dir(project_path: Path) -> Path:
        """获取资源文件目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        assets_dir = storage_dir / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        return assets_dir
    
    @staticmethod
    def get_exports_dir(project_path: Path) -> Path:
        """获取导出文件目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        exports_dir = storage_dir / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)
        return exports_dir
    
    @staticmethod
    def get_tool_outputs_dir(project_path: Path) -> Path:
        """获取工具输出目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        tool_outputs_dir = storage_dir / "tool_outputs"
        tool_outputs_dir.mkdir(parents=True, exist_ok=True)
        return tool_outputs_dir
    
    @staticmethod
    def get_l1_data_dir(project_path: Path) -> Path:
        """获取 L1 数据目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        l1_data_dir = storage_dir / "l1_data"
        l1_data_dir.mkdir(parents=True, exist_ok=True)
        return l1_data_dir

    @staticmethod
    def get_l1_extracted_dir(project_path: Path) -> Path:
        """获取 L1 提取数据目录（Agent 维护，与世界圣经完全隔离）

        路径：{project_path}/.novelai/l1_extracted/

        此目录只由 Agent/L1 提取流程写入，用户数据（world_bible/）
        永远不会写入此目录。合并层读取两个目录后再决定展示内容。
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        extracted_dir = storage_dir / "l1_extracted"
        extracted_dir.mkdir(parents=True, exist_ok=True)
        return extracted_dir
    
    @staticmethod
    def get_checkpoints_dir(project_path: Path) -> Path:
        """
        获取 LangGraph checkpoints 目录
        
        用于存储 Agent 状态快照（SqliteSaver）
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        checkpoints_dir = storage_dir / "agent" / "checkpoints"
        checkpoints_dir.mkdir(parents=True, exist_ok=True)
        return checkpoints_dir
    
    @staticmethod
    def get_checkpoint_db_path(project_path: Path) -> Path:
        """
        获取 LangGraph checkpoint 数据库文件路径
        
        Returns:
            SQLite 数据库文件路径：{project_path}/.novelai/agent/checkpoints/agent.db
        """
        checkpoints_dir = StorageConfig.get_checkpoints_dir(project_path)
        return checkpoints_dir / "agent.db"
    
    @staticmethod
    def get_chapter_versions_dir(project_path: Path) -> Path:
        """获取章节版本历史存储目录
        
        路径：{project_path}/.novelai/chapter_versions/
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        versions_dir = storage_dir / "chapter_versions"
        versions_dir.mkdir(parents=True, exist_ok=True)
        return versions_dir

    @staticmethod
    def get_agent_results_dir(project_path: Path) -> Path:
        """获取 Agent 中间结果存储目录
        
        路径：{project_path}/.novelai/agent/results/
        
        存储 Agent 产出的查询结果、草稿等中间产物，
        以文件形式保存，在聊天中以链接卡片展示。
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        results_dir = storage_dir / "agent" / "results"
        results_dir.mkdir(parents=True, exist_ok=True)
        return results_dir



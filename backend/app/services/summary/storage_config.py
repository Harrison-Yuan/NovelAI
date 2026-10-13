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
    def get_project_storage_dir(project_path: Path, create: bool = True) -> Path:
        """
        获取项目的存储目录
        
        Args:
            project_path: 本地项目路径（包含 chapters/ 目录的路径）
            create: 顺带把目录建出来。只想问路径在哪儿的调用方传 False，
                    否则"读"操作会留下写的副作用。
            
        Returns:
            项目存储目录路径：{project_path}/.novelai/
        """
        if isinstance(project_path, str):
            project_path = Path(project_path)
        
        storage_dir = project_path / ".novelai"
        if create:
            storage_dir.mkdir(parents=True, exist_ok=True)
        return storage_dir
    
    @staticmethod
    def get_indexes_dir(project_path: Path, create: bool = False) -> Path:
        """派生索引总目录：{project}/.novelai/indexes

        这一层是"所有可重建产物"的边界：判据只写这一处，
        谁要拦"直接改派生物"就比这个目录，别各自拼字符串。
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path, create=create)
        indexes_dir = storage_dir / "indexes"
        if create:
            indexes_dir.mkdir(parents=True, exist_ok=True)
        return indexes_dir

    @staticmethod
    def get_l1_index_dir(project_path: Path, create: bool = True) -> Path:
        """获取 L1 索引目录（create=False 只答路径，不落目录）"""
        l1_dir = StorageConfig.get_indexes_dir(project_path) / "l1_index"
        if create:
            l1_dir.mkdir(parents=True, exist_ok=True)
        return l1_dir

    @staticmethod
    def get_l2_errors_dir(project_path: Path) -> Path:
        """获取 L2 错误目录"""
        errors_dir = StorageConfig.get_indexes_dir(project_path) / "l2_errors"
        errors_dir.mkdir(parents=True, exist_ok=True)
        return errors_dir
    
    @staticmethod
    def get_ln_intermediate_dir(project_path: Path) -> Path:
        """获取 Ln 聚合中间过程 MD 数据目录（L1→L2, L2→L3, ...）"""
        intermediate_dir = StorageConfig.get_indexes_dir(project_path) / "ln_intermediate"
        intermediate_dir.mkdir(parents=True, exist_ok=True)
        return intermediate_dir
    
    @staticmethod
    def get_ln_index_dir(project_path: Path) -> Path:
        """获取 Ln 聚合结果存储目录（L2, L3, ... 最终结果）"""
        ln_dir = StorageConfig.get_indexes_dir(project_path) / "ln_index"
        ln_dir.mkdir(parents=True, exist_ok=True)
        return ln_dir
    
    @staticmethod
    def get_tasks_dir(project_path: Path) -> Path:
        """获取任务目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        tasks_dir = storage_dir / "agent" / "tasks"  # 新路径
        tasks_dir.mkdir(parents=True, exist_ok=True)
        return tasks_dir
    
    @staticmethod
    def get_world_bible_dir(project_path: Path, create: bool = True) -> Path:
        """获取 World Bible 目录。create=False 只问路径不建目录（纯读方用它）"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path, create=create)
        wb_dir = storage_dir / "world_bible"
        if create:
            wb_dir.mkdir(parents=True, exist_ok=True)
        return wb_dir

    @staticmethod
    def get_creation_dir(project_path: Path, create: bool = True) -> Path:
        """创作规划容器目录（用户手动维护，非提取派生）
        
        路径：{project_path}/.novelai/creation/
        包含 outline.json（创作大纲）和未来的 characters.json（角色卡）
        create=False 只答路径：只想拿目录名做分类的读方不该把目录建出来。
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path, create=create)
        d = storage_dir / "creation"
        if create:
            d.mkdir(parents=True, exist_ok=True)
        return d
    
    @staticmethod
    def get_config_dir(project_path: Path, create: bool = True) -> Path:
        """获取配置目录。create=False 只问路径不建目录（判断"是不是作品"时用）"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path, create=create)
        config_dir = storage_dir / "config"
        if create:
            config_dir.mkdir(parents=True, exist_ok=True)
        return config_dir
    
    @staticmethod
    def get_project_config_path(project_path: Path, create: bool = True) -> Path:
        """获取项目配置文件路径

        create=False 是给"只想知道它在不在"的调用方用的：判定函数顺手 mkdir，
        等于让用户在目录选择框里点一下就在别人的文件夹里留下几个空壳。
        """
        config_dir = StorageConfig.get_config_dir(project_path, create=create)
        return config_dir / "project.json"
    
    @staticmethod
    def get_settings_path(project_path: Path) -> Path:
        """获取项目设置文件路径"""
        config_dir = StorageConfig.get_config_dir(project_path)
        return config_dir / "settings.json"
    
    @staticmethod
    def get_index_progress_path(project_path: Path) -> Path:
        """获取索引进度文件路径"""
        return StorageConfig.get_indexes_dir(project_path, create=True) / "progress.json"
    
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
    def get_agent_plans_dir(project_path: Path) -> Path:
        """获取 Agent 计划存储目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        plans_dir = storage_dir / "agent" / "plans"
        plans_dir.mkdir(parents=True, exist_ok=True)
        return plans_dir
    
    @staticmethod
    def get_outline_dir(project_path: Path) -> Path:
        """获取大纲目录"""
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        outline_dir = storage_dir / "outline"
        outline_dir.mkdir(parents=True, exist_ok=True)
        return outline_dir
    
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
        """放不下的工具输出溢到这里的全文文件。

        路径：{project_path}/.novelai/tool_outputs/

        这个目录名系统里早就有了，也一直写在 docs/data-sources.md §九里，但**从来没有
        一个消费者** —— 一个只在文档里存在的落盘位置，比没有这个位置更糟：它会让人以为
        超长工具结果已经被处理过了。真正的写入方是
        `app/langgraph_agent/message_compactor.py::bound_tool_result`。

        这里只放**模型上下文要读回**的溢出全文。它曾与另一类落盘混为一谈：
        `agent/results/`（给人看的成果卡片 + index.json）—— 那条链的写入方
        `ResultMaterializer.materialize()` 全仓零调用，两个只读端点因此永远返回空，
        整条已删除（见 app/api/router.py 的说明）。真要做"成果卡片"，
        那是新的写入方 + 新的一侧展示，不是把这里当它的存放处。

        它在 `.novelai/` 里，所以 glob / grep 天然搜不到（判据见 `file_tools._is_visible`）
        —— 溢出文件不是作品内容，不该被当成内容检索到。能读回它的只有 read_file，
        靠的就是它接受作品内任意相对路径。
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        tool_outputs_dir = storage_dir / "tool_outputs"
        tool_outputs_dir.mkdir(parents=True, exist_ok=True)
        return tool_outputs_dir
    
    @staticmethod
    def get_l1_index_file(project_path: Path, chapter_id: str) -> Path:
        """某个章节的 L1 索引文件路径 —— 全系统唯一定位处。

        chapter_id 必须是 chapter_identity.format_id() 的产物（形如 chapter_00055）。
        此前有三处各自拼这个路径（l1_index_store、chapter_utils 的"fresh 元数据"、
        registry builder），拼法稍有差别就会出现"L1 明明在盘上却被判成从未提取"。
        路径不存在的章节也返回正常路径：这里只负责定位，不负责判断存在与否。
        """
        from app.services.chapter.chapter_identity import parse_id

        chapter_no = parse_id(chapter_id)
        if chapter_no is None:
            raise ValueError(f"L1 定位要求规范章节标识，收到的是: {chapter_id!r}")
        return StorageConfig.get_l1_index_dir(project_path) / f"{chapter_id}.json"

    @staticmethod
    def get_chapter_versions_dir(project_path: Path, create: bool = True) -> Path:
        """获取章节版本历史存储目录
        
        路径：{project_path}/.novelai/chapter_versions/
        create=False 只答路径：还没存过一版作品的目录，不该因为"有人来查历史"而被建出来。
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path, create=create)
        versions_dir = storage_dir / "chapter_versions"
        if create:
            versions_dir.mkdir(parents=True, exist_ok=True)
        return versions_dir

    @staticmethod
    def get_chapters_manifest_path(project_path: Path) -> Path:
        """章节清单文件路径（顺序与标题缓存的唯一事实源）

        路径：{project_path}/.novelai/chapters.json
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        return storage_dir / "chapters.json"

    @staticmethod
    def get_proposals_dir(project_path: Path) -> Path:
        """章节改动提案目录（审阅模式下 AI 改动的暂存处）——只定位，不建目录

        路径：{project_path}/.novelai/proposals/{chapter_id}/
              prop_xxxx.json（待审） / rej_xxxx_yyyy.json（作者已经说过不要）

        与 chapter_versions 同一个理由按 chapter_id 分目录：改标题、挪顺序都不会
        让待审改动成为孤儿。两类记录**同住一个目录、靠文件名前缀分家**，
        这样"某一章的全部提案记录"仍然是一件事（删章清理、按章统计都不必两处跑）。
        这里存的是**尚未生效**的改动，章节正文从头到尾没有被它碰过；
        但它**不等于**"用户可以随手删掉" —— 待审那份是 AI 写好却还没落盘的正文，
        被拒那份是"作者刚刚表过态"唯一的承载物（见 `chapter_proposal` 模块开头）。

        以前这里顺手 mkdir：于是纯读路径（变更流视图、覆盖度、撤回计划）也在
        作者从没提过提案的书里留下空壳目录——"判定/读取函数顺手建目录"是
        get_project_config_path 注释里批过的同一件事。写侧（create/拒绝落台账）
        各自 `path.parent.mkdir`，目录该出现的时候自然会出现。
        """
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        return storage_dir / "proposals"


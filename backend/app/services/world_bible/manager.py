"""
世界圣经管理器

负责项目切换时的世界圣经加载和管理
"""

from pathlib import Path
from typing import Optional, Dict
from datetime import datetime

from app.core.logging_config import get_logger
from .storage import WorldBibleStorage
from .models import (
    WorldBibleMeta,
    Outline,
    Characters,
    Conflicts,
    ForeshadowingCollection,
    Worldbuilding
)

logger = get_logger(__name__)


class WorldBible:
    """
    世界圣经管理器
    
    每个项目有独立的世界圣经实例，确保数据隔离
    """
    
    def __init__(self, project_path: Path):
        """
        初始化世界圣经
        
        Args:
            project_path: 项目路径（唯一标识）
        """
        self.project_path = Path(project_path) if isinstance(project_path, str) else project_path
        self.storage = WorldBibleStorage(project_path)
        
        # 数据缓存
        self._meta: Optional[WorldBibleMeta] = None
        self._outline: Optional[Outline] = None
        self._characters: Optional[Characters] = None
        self._conflicts: Optional[Conflicts] = None
        self._foreshadowing: Optional[ForeshadowingCollection] = None
        self._worldbuilding: Optional[Worldbuilding] = None
        
        # 加载标记
        self._loaded = False
        
        logger.info(f"初始化世界圣经: {project_path}")
    
    # ==================== 懒加载 ====================
    
    @property
    def meta(self) -> WorldBibleMeta:
        """元数据（懒加载）"""
        if self._meta is None:
            self._meta = self.storage.load_meta()
        return self._meta
    
    @property
    def outline(self) -> Outline:
        """大纲（懒加载）"""
        if self._outline is None:
            self._outline = self.storage.load_outline()
        return self._outline
    
    @property
    def characters(self) -> Characters:
        """角色（懒加载）"""
        if self._characters is None:
            self._characters = self.storage.load_characters()
        return self._characters
    
    @property
    def conflicts(self) -> Conflicts:
        """矛盾（懒加载）"""
        if self._conflicts is None:
            self._conflicts = self.storage.load_conflicts()
        return self._conflicts
    
    @property
    def foreshadowing(self) -> ForeshadowingCollection:
        """伏笔（懒加载）"""
        if self._foreshadowing is None:
            self._foreshadowing = self.storage.load_foreshadowing()
        return self._foreshadowing
    
    @property
    def worldbuilding(self) -> Worldbuilding:
        """设定（懒加载）"""
        if self._worldbuilding is None:
            self._worldbuilding = self.storage.load_worldbuilding()
        return self._worldbuilding
    
    # ==================== 保存 ====================
    
    def save_all(self):
        """保存所有模块"""
        if self._meta:
            self.storage.save_meta(self._meta)
        if self._outline:
            self.storage.save_outline(self._outline)
        if self._characters:
            self.storage.save_characters(self._characters)
        if self._conflicts:
            self.storage.save_conflicts(self._conflicts)
        if self._foreshadowing:
            self.storage.save_foreshadowing(self._foreshadowing)
        if self._worldbuilding:
            self.storage.save_worldbuilding(self._worldbuilding)
        
        logger.info(f"保存世界圣经: {self.project_path}")
    
    def save_module(self, module: str):
        """保存指定模块"""
        if module == "meta" and self._meta:
            self.storage.save_meta(self._meta)
        elif module == "outline" and self._outline:
            self.storage.save_outline(self._outline)
        elif module == "characters" and self._characters:
            self.storage.save_characters(self._characters)
        elif module == "conflicts" and self._conflicts:
            self.storage.save_conflicts(self._conflicts)
        elif module == "foreshadowing" and self._foreshadowing:
            self.storage.save_foreshadowing(self._foreshadowing)
        elif module == "worldbuilding" and self._worldbuilding:
            self.storage.save_worldbuilding(self._worldbuilding)
        else:
            logger.warning(f"未知模块或未加载: {module}")
            return
        # 🔥 写入后刷新 mtime 追踪，供 context_prefiller 变更检测
        WorldBibleManager._refresh_module_mtime(self.project_path, module)
    
    # ==================== 重载 ====================
    
    def reload(self):
        """重新加载所有数据"""
        self._meta = None
        self._outline = None
        self._characters = None
        self._conflicts = None
        self._foreshadowing = None
        self._worldbuilding = None
        self._loaded = False
        
        logger.info(f"重新加载世界圣经: {self.project_path}")
    
    # ==================== 工具方法 ====================
    
    def exists(self) -> bool:
        """检查世界圣经是否存在"""
        return self.storage.exists()
    
    def to_context(self, max_chars: int = 8000) -> str:
        """
        转换为 Agent 上下文
        
        Args:
            max_chars: 最大字符数
        
        Returns:
            Markdown 格式的上下文
        """
        from app.services.project.project_manager import ProjectManager

        sections = []
        
        # 标题（作品名现取 project.json：改名之后这里必须跟着变）
        work_name = ProjectManager.get_work_name(self.project_path) or self.project_path.name
        sections.append(f"# 世界圣经 - {work_name}\n")
        
        # 大纲
        if self.outline.acts:
            sections.append("## 大纲\n")
            for act in self.outline.acts[:3]:  # 最多3个幕
                sections.append(f"### {act.title}\n")
                sections.append(f"章节: {act.chapters[0]}-{act.chapters[-1]}\n")
                sections.append(f"{act.summary}\n")
        
        # 角色
        if self.characters.characters:
            sections.append("\n## 主要角色\n")
            for char in self.characters.characters[:10]:  # 最多10个角色
                sections.append(f"### {char.name}\n")
                if char.basic_info.occupation:
                    sections.append(f"职业: {char.basic_info.occupation}\n")
                if char.personality.description:
                    sections.append(f"性格: {char.personality.description}\n")
        
        # 矛盾
        active_conflicts = [c for c in self.conflicts.conflicts if c.status.value == "ongoing"]
        if active_conflicts:
            sections.append("\n## 活跃矛盾\n")
            for conflict in active_conflicts[:5]:  # 最多5个矛盾
                sections.append(f"### {conflict.name}\n")
                sections.append(f"{conflict.description}\n")
        
        # 伏笔
        active_hooks = [f for f in self.foreshadowing.foreshadowing if f.status.value == "active"]
        if active_hooks:
            sections.append("\n## 活跃伏笔\n")
            for hook in active_hooks[:5]:  # 最多5个伏笔
                sections.append(f"### {hook.title}\n")
                sections.append(f"{hook.description}\n")
        
        # 设定
        if self.worldbuilding.power_systems:
            sections.append("\n## 力量体系\n")
            for system in self.worldbuilding.power_systems[:2]:  # 最多2个体系
                sections.append(f"### {system.name}\n")
                levels = ", ".join([l.name for l in system.levels[:5]])
                sections.append(f"等级: {levels}\n")
        
        # 合并
        full_text = "\n".join(sections)
        
        # 截断
        if len(full_text) > max_chars:
            full_text = full_text[:max_chars] + "\n\n...[已截断]"
        
        return full_text


# ==================== 全局管理器 ====================

class WorldBibleManager:
    """
    世界圣经全局管理器
    
    负责管理多个项目的世界圣经实例，确保项目切换时数据隔离
    """
    
    _instances: Dict[str, WorldBible] = {}
    _current_project: Optional[str] = None
    # 🔥 文件 mtime 追踪：{project_key: {module_name: last_known_mtime}}
    # 用于轻量变更检测——context_prefiller 每次查询前检查，变更了才重新加载
    _file_mtimes: Dict[str, Dict[str, float]] = {}
    
    _MODULE_FILES = {
        "meta": "meta.json",
        "outline": "outline.json",
        "characters": "characters.json",
        "conflicts": "conflicts.json",
        "foreshadowing": "foreshadowing.json",
        "worldbuilding": "worldbuilding.json",
    }
    
    @classmethod
    def _get_module_mtime(cls, project_path: Path, module: str) -> float:
        """读取指定模块 JSON 文件的当前 mtime"""
        from app.services.summary.storage_config import StorageConfig
        storage_dir = StorageConfig.get_project_storage_dir(project_path)
        wb_dir = storage_dir / "world_bible"
        file_name = cls._MODULE_FILES.get(module)
        if not file_name:
            return 0.0
        file_path = wb_dir / file_name
        return file_path.stat().st_mtime if file_path.exists() else 0.0
    
    @classmethod
    def _refresh_module_mtime(cls, project_path: Path, module: str):
        """写入后刷新记录的 mtime"""
        project_key = str(project_path)
        if project_key not in cls._file_mtimes:
            cls._file_mtimes[project_key] = {}
        cls._file_mtimes[project_key][module] = cls._get_module_mtime(project_path, module)
    
    @classmethod
    def _init_mtimes(cls, project_path: Path):
        """首次加载时记录所有模块的 mtime"""
        project_key = str(project_path)
        if project_key in cls._file_mtimes:
            return  # 已初始化
        cls._file_mtimes[project_key] = {}
        for module in cls._MODULE_FILES:
            mtime = cls._get_module_mtime(project_path, module)
            if mtime > 0:
                cls._file_mtimes[project_key][module] = mtime
    
    @classmethod
    def is_any_module_stale_since(cls, project_path: Path, since_timestamp: float) -> bool:
        """
        检查是否有任何 WorldBible 模块在 since_timestamp 之后被修改。
        
        用于 context_prefiller 判断是否需要刷新缓存：
        - 快捷检查，不读文件内容，仅比较 mtime
        - 返回 True 表示"缓存可能过期"，调用方应重新加载
        """
        project_key = str(project_path)
        cls._init_mtimes(project_path)
        for module in cls._MODULE_FILES:
            current_mtime = cls._get_module_mtime(project_path, module)
            if current_mtime > since_timestamp:
                return True
        return False
    
    @classmethod
    def get_latest_module_mtime(cls, project_path: Path) -> float:
        """获取所有模块中最新的 mtime（用于缓存键 timestamp）"""
        cls._init_mtimes(project_path)
        max_mtime = 0.0
        for module in cls._MODULE_FILES:
            mtime = cls._get_module_mtime(project_path, module)
            if mtime > max_mtime:
                max_mtime = mtime
        return max_mtime
    
    @classmethod
    def get_instance(cls, project_path: Path) -> WorldBible:
        """
        获取世界圣经实例（单例模式）
        
        Args:
            project_path: 项目路径
        
        Returns:
            世界圣经实例
        """
        project_key = str(project_path)
        
        if project_key not in cls._instances:
            cls._instances[project_key] = WorldBible(project_path)
            logger.info(f"创建新的世界圣经实例: {project_key}")
        
        return cls._instances[project_key]
    
    @classmethod
    def switch_project(cls, project_path: Path) -> WorldBible:
        """
        切换项目
        
        Args:
            project_path: 新项目路径
        
        Returns:
            新项目的世界圣经实例
        """
        project_key = str(project_path)
        
        # 保存当前项目
        if cls._current_project and cls._current_project in cls._instances:
            old_wb = cls._instances[cls._current_project]
            old_wb.save_all()
            logger.info(f"保存旧项目: {cls._current_project}")
        
        # 切换到新项目
        cls._current_project = project_key
        new_wb = cls.get_instance(project_path)
        
        logger.info(f"切换到新项目: {project_key}")
        
        return new_wb
    
    @classmethod
    def get_current(cls) -> Optional[WorldBible]:
        """获取当前项目的世界圣经"""
        if cls._current_project and cls._current_project in cls._instances:
            return cls._instances[cls._current_project]
        return None
    
    @classmethod
    def clear_cache(cls, project_path: Optional[Path] = None):
        """
        清除缓存
        
        Args:
            project_path: 指定项目路径，None 则清除所有
        """
        if project_path:
            project_key = str(project_path)
            if project_key in cls._instances:
                del cls._instances[project_key]
                logger.info(f"清除缓存: {project_key}")
        else:
            cls._instances.clear()
            cls._current_project = None
            logger.info("清除所有缓存")
    
    @classmethod
    def list_projects(cls) -> list:
        """列出所有已加载的项目"""
        return list(cls._instances.keys())

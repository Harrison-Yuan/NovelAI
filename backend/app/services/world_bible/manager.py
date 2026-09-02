"""
世界圣经管理器

按项目路径持有世界圣经实例，保证多作品之间数据隔离。
"""

from pathlib import Path
from typing import Dict, Optional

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
    世界圣经（一部作品的用户资产）

    每个项目有独立实例，确保数据隔离。六个分区各自懒加载，
    改完哪个就只 save 哪个 —— 整体覆盖是丢数据的经典姿势。
    """

    def __init__(self, project_path: Path):
        """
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

    def save_module(self, module: str):
        """保存指定模块（只认已加载的那份，没加载就是没改过，不写盘）"""
        savers = {
            "meta": (self._meta, self.storage.save_meta),
            "outline": (self._outline, self.storage.save_outline),
            "characters": (self._characters, self.storage.save_characters),
            "conflicts": (self._conflicts, self.storage.save_conflicts),
            "foreshadowing": (self._foreshadowing, self.storage.save_foreshadowing),
            "worldbuilding": (self._worldbuilding, self.storage.save_worldbuilding),
        }
        if module not in savers:
            logger.warning(f"未知模块: {module}")
            return
        data, save = savers[module]
        if data is None:
            logger.warning(f"模块未加载，跳过保存: {module}")
            return
        save(data)


# ==================== 全局管理器 ====================

class WorldBibleManager:
    """
    按项目路径持有世界圣经实例。

    以前这里还有一整套"项目切换 + mtime 变更检测"的机制
    （switch_project / get_current / list_projects / save_all /
    is_any_module_stale_since / get_latest_module_mtime），
    加上把整部圣经渲染成 prompt 片段的 to_context()——全部零调用方：
    Agent 的上下文里至今只从 outline.json 取过 L0 大纲。
    删掉是为了不再有人以为"圣经已经进上下文了"；重新接的时候连测试一起接。
    """

    _instances: Dict[str, WorldBible] = {}

    @classmethod
    def get_instance(cls, project_path: Path) -> WorldBible:
        """
        获取世界圣经实例（按项目路径缓存）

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
    def clear_cache(cls, project_path: Optional[Path] = None):
        """
        清除缓存（项目目录被整体替换、或测试隔离时用）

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
            logger.info("清除所有缓存")

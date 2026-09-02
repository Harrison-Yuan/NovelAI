"""
世界圣经存储服务

JSON 文件的读写，外加每次覆盖写之前的一份 .history 备份。
"""

from pathlib import Path
import json
import shutil
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig
from .models import (
    WorldBibleMeta,
    Outline,
    Characters,
    Conflicts,
    ForeshadowingCollection,
    Worldbuilding
)

logger = get_logger(__name__)


class WorldBibleStorage:
    """世界圣经存储服务"""
    
    def __init__(self, project_path: Path):
        self.project_path = Path(project_path) if isinstance(project_path, str) else project_path
        self.wb_dir = self._get_wb_dir()
        self.history_dir = self.wb_dir / ".history"
        
        # 确保目录存在
        self.wb_dir.mkdir(parents=True, exist_ok=True)
        self.history_dir.mkdir(parents=True, exist_ok=True)
    
    def _get_wb_dir(self) -> Path:
        """获取世界圣经目录"""
        storage_dir = StorageConfig.get_project_storage_dir(self.project_path)
        return storage_dir / "world_bible"
    
    # ==================== 元数据 ====================
    
    def load_meta(self) -> WorldBibleMeta:
        """加载元数据"""
        meta_file = self.wb_dir / "meta.json"
        
        if not meta_file.exists():
            # 创建默认元数据
            meta = WorldBibleMeta()
            self.save_meta(meta)
            return meta
        
        try:
            with open(meta_file, "r", encoding='utf-8') as f:
                data = json.load(f)
                return WorldBibleMeta(**data)
        except Exception as e:
            logger.error(f"加载元数据失败: {e}")
            # 返回默认元数据
            return WorldBibleMeta()
    
    def save_meta(self, meta: WorldBibleMeta):
        """保存元数据"""
        meta_file = self.wb_dir / "meta.json"
        
        try:
            meta.updated_at = datetime.now()
            
            with open(meta_file, "w", encoding="utf-8") as f:
                json.dump(meta.dict(), f, ensure_ascii=False, indent=2, default=str)
            
            logger.info(f"保存元数据成功: {meta_file}")
        except Exception as e:
            logger.error(f"保存元数据失败: {e}")
            raise
    
    # ==================== 大纲 ====================
    
    def load_outline(self) -> Outline:
        """加载大纲"""
        outline_file = self.wb_dir / "outline.json"
        
        if not outline_file.exists():
            return Outline()
        
        try:
            with open(outline_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return Outline(**data)
        except Exception as e:
            logger.error(f"加载大纲失败: {e}")
            return Outline()
    
    def save_outline(self, outline: Outline, create_version: bool = True):
        """保存大纲"""
        outline_file = self.wb_dir / "outline.json"
        
        try:
            # 创建版本备份
            if create_version and outline_file.exists():
                self._create_version("outline")
            
            outline.updated_at = datetime.now()
            
            with open(outline_file, "w", encoding="utf-8") as f:
                json.dump(outline.dict(), f, ensure_ascii=False, indent=2, default=str)
            
            logger.info(f"保存大纲成功: {outline_file}")
        except Exception as e:
            logger.error(f"保存大纲失败: {e}")
            raise
    
    # ==================== 角色 ====================
    
    def load_characters(self) -> Characters:
        """加载角色"""
        characters_file = self.wb_dir / "characters.json"
        
        if not characters_file.exists():
            return Characters()
        
        try:
            with open(characters_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return Characters(**data)
        except Exception as e:
            logger.error(f"加载角色失败: {e}")
            return Characters()
    
    def save_characters(self, characters: Characters, create_version: bool = True):
        """保存角色
        """
        characters_file = self.wb_dir / "characters.json"
        
        try:
            # 创建版本备份
            if create_version and characters_file.exists():
                self._create_version("characters")
            
            characters.updated_at = datetime.now()
            
            with open(characters_file, "w", encoding="utf-8") as f:
                json.dump(characters.dict(), f, ensure_ascii=False, indent=2, default=str)

            logger.info(f"保存角色成功: {characters_file}")
        except Exception as e:
            logger.error(f"保存角色失败: {e}")
            raise
    
    # ==================== 矛盾 ====================
    
    def load_conflicts(self) -> Conflicts:
        """加载矛盾"""
        conflicts_file = self.wb_dir / "conflicts.json"
        
        if not conflicts_file.exists():
            return Conflicts()
        
        try:
            with open(conflicts_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return Conflicts(**data)
        except Exception as e:
            logger.error(f"加载矛盾失败: {e}")
            return Conflicts()
    
    def save_conflicts(self, conflicts: Conflicts, create_version: bool = True):
        """保存矛盾
        """
        conflicts_file = self.wb_dir / "conflicts.json"
        
        try:
            # 创建版本备份
            if create_version and conflicts_file.exists():
                self._create_version("conflicts")
            
            conflicts.updated_at = datetime.now()
            
            with open(conflicts_file, "w", encoding="utf-8") as f:
                json.dump(conflicts.dict(), f, ensure_ascii=False, indent=2, default=str)

            logger.info(f"保存矛盾成功: {conflicts_file}")
        except Exception as e:
            logger.error(f"保存矛盾失败: {e}")
            raise
    
    # ==================== 伏笔 ====================
    
    def load_foreshadowing(self) -> ForeshadowingCollection:
        """加载伏笔"""
        foreshadowing_file = self.wb_dir / "foreshadowing.json"
        
        if not foreshadowing_file.exists():
            return ForeshadowingCollection()
        
        try:
            with open(foreshadowing_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return ForeshadowingCollection(**data)
        except Exception as e:
            logger.error(f"加载伏笔失败: {e}")
            return ForeshadowingCollection()
    
    def save_foreshadowing(self, foreshadowing: ForeshadowingCollection, create_version: bool = True):
        """保存伏笔
        """
        foreshadowing_file = self.wb_dir / "foreshadowing.json"
        
        try:
            # 创建版本备份
            if create_version and foreshadowing_file.exists():
                self._create_version("foreshadowing")
            
            foreshadowing.updated_at = datetime.now()
            
            with open(foreshadowing_file, "w", encoding="utf-8") as f:
                json.dump(foreshadowing.dict(), f, ensure_ascii=False, indent=2, default=str)

            logger.info(f"保存伏笔成功: {foreshadowing_file}")
        except Exception as e:
            logger.error(f"保存伏笔失败: {e}")
            raise
    
    # ==================== 设定 ====================
    
    def load_worldbuilding(self) -> Worldbuilding:
        """加载设定"""
        worldbuilding_file = self.wb_dir / "worldbuilding.json"
        
        if not worldbuilding_file.exists():
            return Worldbuilding()
        
        try:
            with open(worldbuilding_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return Worldbuilding(**data)
        except Exception as e:
            logger.error(f"加载设定失败: {e}")
            return Worldbuilding()
    
    def save_worldbuilding(self, worldbuilding: Worldbuilding, create_version: bool = True):
        """保存设定
        """
        worldbuilding_file = self.wb_dir / "worldbuilding.json"
        
        try:
            # 创建版本备份
            if create_version and worldbuilding_file.exists():
                self._create_version("worldbuilding")
            
            worldbuilding.updated_at = datetime.now()
            
            with open(worldbuilding_file, "w", encoding="utf-8") as f:
                json.dump(worldbuilding.dict(), f, ensure_ascii=False, indent=2, default=str)

            logger.info(f"保存设定成功: {worldbuilding_file}")
        except Exception as e:
            logger.error(f"保存设定失败: {e}")
            raise
    
    # ==================== 版本控制 ====================
    #
    # .history 只写不读：它是误操作时的手工救命稻草（每模块留最近 10 份，
    # 文件就是普通 JSON，需要时直接拷回去）。以前这里还有 list_versions /
    # rollback / backup / restore 四个方法，全仓零调用方，等于"声称能回滚
    # 但没有任何入口能用到它"，一并删掉；要做版本历史 UI 时连测试一起接。

    def _create_version(self, module: str):
        """创建版本备份"""
        try:
            source_file = self.wb_dir / f"{module}.json"
            
            if not source_file.exists():
                return
            
            # 生成版本文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            version_file = self.history_dir / f"{module}_{timestamp}.json"
            
            # 复制文件
            shutil.copy2(source_file, version_file)
            
            # 清理旧版本（保留最近10个）
            self._cleanup_old_versions(module, keep=10)
            
            logger.debug(f"创建版本备份: {version_file}")
        except Exception as e:
            logger.warning(f"创建版本备份失败: {e}")
    
    def _cleanup_old_versions(self, module: str, keep: int = 10):
        """清理旧版本"""
        try:
            # 获取所有版本文件
            pattern = f"{module}_*.json"
            version_files = sorted(
                self.history_dir.glob(pattern),
                key=lambda f: f.stat().st_mtime,
                reverse=True
            )
            
            # 删除多余的版本
            for old_file in version_files[keep:]:
                old_file.unlink()
                logger.debug(f"删除旧版本: {old_file}")
        except Exception as e:
            logger.warning(f"清理旧版本失败: {e}")


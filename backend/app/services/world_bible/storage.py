"""
世界圣经存储服务

负责世界圣经数据的读写、版本控制和备份
"""

from pathlib import Path
import json
import shutil
from typing import Optional, Dict, Any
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
            meta = WorldBibleMeta(
                project_id=str(self.project_path),
                project_name=self.project_path.name
            )
            self.save_meta(meta)
            return meta
        
        try:
            with open(meta_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return WorldBibleMeta(**data)
        except Exception as e:
            logger.error(f"加载元数据失败: {e}")
            # 返回默认元数据
            return WorldBibleMeta(
                project_id=str(self.project_path),
                project_name=self.project_path.name
            )
    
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
    
    def save_characters(self, characters: Characters, create_version: bool = True, sync_vector: bool = False):
        """保存角色
        
        Args:
            sync_vector: 是否同步向量索引。默认 False。
                字段编辑时设为 False（避免调用 Embedding API）；
                全量重建时设为 True。
        """
        characters_file = self.wb_dir / "characters.json"
        
        try:
            # 创建版本备份
            if create_version and characters_file.exists():
                self._create_version("characters")
            
            characters.updated_at = datetime.now()
            
            with open(characters_file, "w", encoding="utf-8") as f:
                json.dump(characters.dict(), f, ensure_ascii=False, indent=2, default=str)

            if sync_vector:
                from app.services.async_task_service import get_async_task_service
                get_async_task_service().enqueue_wb_vector_sync(
                    str(self.project_path), "characters", characters
                )
            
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
    
    def save_conflicts(self, conflicts: Conflicts, create_version: bool = True, sync_vector: bool = False):
        """保存矛盾
        
        Args:
            sync_vector: 是否同步向量索引，默认 False（避免鲁棒 Embedding API）。
        """
        conflicts_file = self.wb_dir / "conflicts.json"
        
        try:
            # 创建版本备份
            if create_version and conflicts_file.exists():
                self._create_version("conflicts")
            
            conflicts.updated_at = datetime.now()
            
            with open(conflicts_file, "w", encoding="utf-8") as f:
                json.dump(conflicts.dict(), f, ensure_ascii=False, indent=2, default=str)

            if sync_vector:
                from app.services.async_task_service import get_async_task_service
                get_async_task_service().enqueue_wb_vector_sync(
                    str(self.project_path), "conflicts", conflicts
                )
            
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
    
    def save_foreshadowing(self, foreshadowing: ForeshadowingCollection, create_version: bool = True, sync_vector: bool = False):
        """保存伏笔
        
        Args:
            sync_vector: 是否同步向量索引，默认 False（避免鲁棒 Embedding API）。
        """
        foreshadowing_file = self.wb_dir / "foreshadowing.json"
        
        try:
            # 创建版本备份
            if create_version and foreshadowing_file.exists():
                self._create_version("foreshadowing")
            
            foreshadowing.updated_at = datetime.now()
            
            with open(foreshadowing_file, "w", encoding="utf-8") as f:
                json.dump(foreshadowing.dict(), f, ensure_ascii=False, indent=2, default=str)

            if sync_vector:
                from app.services.async_task_service import get_async_task_service
                get_async_task_service().enqueue_wb_vector_sync(
                    str(self.project_path), "foreshadowing", foreshadowing
                )
            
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
    
    def save_worldbuilding(self, worldbuilding: Worldbuilding, create_version: bool = True, sync_vector: bool = False):
        """保存设定
        
        Args:
            sync_vector: 是否同步向量索引，默认 False（避免鲁棒 Embedding API）。
        """
        worldbuilding_file = self.wb_dir / "worldbuilding.json"
        
        try:
            # 创建版本备份
            if create_version and worldbuilding_file.exists():
                self._create_version("worldbuilding")
            
            worldbuilding.updated_at = datetime.now()
            
            with open(worldbuilding_file, "w", encoding="utf-8") as f:
                json.dump(worldbuilding.dict(), f, ensure_ascii=False, indent=2, default=str)

            if sync_vector:
                from app.services.async_task_service import get_async_task_service
                get_async_task_service().enqueue_wb_vector_sync(
                    str(self.project_path), "worldbuilding", worldbuilding
                )
            
            logger.info(f"保存设定成功: {worldbuilding_file}")
        except Exception as e:
            logger.error(f"保存设定失败: {e}")
            raise
    
    # ==================== 版本控制 ====================
    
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
    
    def list_versions(self, module: str) -> list:
        """列出版本历史"""
        try:
            pattern = f"{module}_*.json"
            version_files = sorted(
                self.history_dir.glob(pattern),
                key=lambda f: f.stat().st_mtime,
                reverse=True
            )
            
            return [
                {
                    "file": f.name,
                    "timestamp": datetime.fromtimestamp(f.stat().st_mtime),
                    "size": f.stat().st_size
                }
                for f in version_files
            ]
        except Exception as e:
            logger.error(f"列出版本历史失败: {e}")
            return []
    
    def rollback(self, module: str, version_file: str):
        """回滚到指定版本"""
        try:
            source_file = self.history_dir / version_file
            target_file = self.wb_dir / f"{module}.json"
            
            if not source_file.exists():
                raise FileNotFoundError(f"版本文件不存在: {version_file}")
            
            # 备份当前版本
            self._create_version(module)
            
            # 恢复指定版本
            shutil.copy2(source_file, target_file)
            
            logger.info(f"回滚成功: {module} → {version_file}")
        except Exception as e:
            logger.error(f"回滚失败: {e}")
            raise
    
    # ==================== 工具方法 ====================
    
    def exists(self) -> bool:
        """检查世界圣经是否存在"""
        return self.wb_dir.exists() and (self.wb_dir / "meta.json").exists()
    
    def initialize(self, project_name: str):
        """初始化世界圣经"""
        try:
            # 创建元数据
            meta = WorldBibleMeta(
                project_id=str(self.project_path),
                project_name=project_name
            )
            self.save_meta(meta)
            
            # 创建空的模块文件
            self.save_outline(Outline(), create_version=False)
            self.save_characters(Characters(), create_version=False)
            self.save_conflicts(Conflicts(), create_version=False)
            self.save_foreshadowing(ForeshadowingCollection(), create_version=False)
            self.save_worldbuilding(Worldbuilding(), create_version=False)
            
            logger.info(f"初始化世界圣经成功: {self.wb_dir}")
        except Exception as e:
            logger.error(f"初始化世界圣经失败: {e}")
            raise
    
    def backup(self, backup_dir: Path):
        """备份世界圣经"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = backup_dir / f"world_bible_{timestamp}"
            
            shutil.copytree(self.wb_dir, backup_path)
            
            logger.info(f"备份世界圣经成功: {backup_path}")
            return backup_path
        except Exception as e:
            logger.error(f"备份世界圣经失败: {e}")
            raise
    
    def restore(self, backup_path: Path):
        """恢复世界圣经"""
        try:
            if not backup_path.exists():
                raise FileNotFoundError(f"备份不存在: {backup_path}")
            
            # 备份当前数据
            current_backup = self.backup(self.wb_dir.parent / "backups")
            
            # 删除当前数据
            shutil.rmtree(self.wb_dir)
            
            # 恢复备份
            shutil.copytree(backup_path, self.wb_dir)
            
            logger.info(f"恢复世界圣经成功: {backup_path}")
        except Exception as e:
            logger.error(f"恢复世界圣经失败: {e}")
            raise

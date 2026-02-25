"""
World Bible 存储服务（精简版）

WB 层职责：
  - 仅读取 outline.json（创作大纲）
  - 仅读取 / 写入 style.json（文风）

其他派生数据（entities / relations / timeline / foreshadowing / conflicts 等）
均已废弃，由 NovelContextService 直读 L1/Ln 获取。
"""

import json
from pathlib import Path
from typing import Optional

from app.core.logging_config import get_logger
from app.services.world_bible.models import (
    Outline,
    Style,
)
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class WorldBibleStore:
    """
    World Bible 存储服务（精简版）

    仅负责：
      - load_outline() → 读取 outline.json
      - load_style()   → 读取 style.json
      - save_style()   → 写入 style.json
    """

    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.world_bible_dir = self._get_world_bible_dir()

    def _get_world_bible_dir(self) -> Path:
        """获取 World Bible 目录"""
        storage_dir = StorageConfig.get_project_storage_dir(self.project_path)
        wb_dir = storage_dir / "world_bible"
        wb_dir.mkdir(parents=True, exist_ok=True)
        return wb_dir

    # ==================== 读取方法（仅 outline / style）====================

    def load_outline(self) -> Optional[Outline]:
        """加载大纲（outline.json）"""
        return self._load_json("outline.json", Outline)

    def load_style(self) -> Optional[Style]:
        """加载文风配置（style.json）"""
        return self._load_json("style.json", Style)

    def _load_json(self, filename: str, model_class):
        """加载单个 JSON 文件"""
        file_path = self.world_bible_dir / filename
        if not file_path.exists():
            return None

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return model_class(**data)
        except Exception as e:
            logger.warning(f"加载 {filename} 失败: {e}")
            return None

    # ==================== 写入方法（仅 style）====================

    def save_style(self, style: Style) -> bool:
        """保存文风配置（style.json）"""
        return self._save_json("style.json", style)

    def _save_json(self, filename: str, model) -> bool:
        """保存单个 JSON 文件"""
        file_path = self.world_bible_dir / filename

        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(
                    model.model_dump(mode="json"),
                    f,
                    ensure_ascii=False,
                    indent=2,
                    default=str,
                )
            return True
        except Exception as e:
            logger.warning(f"保存 {filename} 失败: {e}")
            return False

    # ==================== 工具方法 ====================

    def exists(self) -> bool:
        """检查 style.json 是否存在（用于判断 WB 是否已初始化）"""
        return (self.world_bible_dir / "style.json").exists()

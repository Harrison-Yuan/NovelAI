"""L1 索引读取器 —— 按规范章节标识定位索引文件"""

from pathlib import Path
from typing import Optional, Dict
import json
from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class L1IndexReader:
    """L1 索引读取器

    职责单一：按 chapter_id 取那一章的 L1。
    跨章扫描/聚合（实体、关系、事件）不在这里 —— 那是 global_index 与
    structure_analysis 的活，它们有自己的遍历入口；这里再开一套只会多出
    一份"用文件名 stem 当章节身份"的私有实现。
    """

    def __init__(self, project_path: Path):
        """初始化

        Args:
            project_path: 项目路径
        """
        self.project_path = project_path  # 🔥 保存项目路径

    def _read_l1_file(self, file_path: Path) -> Optional[Dict]:
        """读取 L1 索引文件内容"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            logger.debug(f"读取L1索引: {file_path.name}")
            return data
        except Exception as e:
            logger.error(f"读取L1索引失败: {e}")
            return None

    def read_l1(self, chapter_id: str) -> Optional[Dict]:
        """按规范章节标识读取 L1 索引数据。

        chapter_id 必须是 format_id() 的产物（chapter_00055）：L1 文件按身份命名，
        定位规则只有 StorageConfig.get_l1_index_file 一处，不再各处拼路径后"降级重试"。
        """
        index_file = StorageConfig.get_l1_index_file(self.project_path, chapter_id)
        if not index_file.exists():
            logger.debug(f"L1索引文件不存在: {chapter_id}")
            return None
        return self._read_l1_file(index_file)

    def exists(self, chapter_id: str) -> bool:
        """L1 索引是否已存在（只判存在；新不新鲜归 l1_coverage 管）"""
        return StorageConfig.get_l1_index_file(self.project_path, chapter_id).exists()

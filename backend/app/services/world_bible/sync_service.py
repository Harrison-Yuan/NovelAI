"""
世界圣经同步服务

从 L1 提取数据写入 l1_extracted/ 目录（与 world_bible/ 完全隔离）。
不再直接修改用户的世界圣经数据。
"""

from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.core.logging_config import get_logger
from .l1_extracted_storage import (
    L1ExtractedStorage,
    L1Character,
    L1Conflict,
    L1Foreshadowing,
    L1WorldbuildingItem,
)

logger = get_logger(__name__)


class WorldBibleSyncService:
    """
    世界圣经同步服务

    职责：将 L1 提取结果写入 .novelai/l1_extracted/ 目录。
    绝不写入 .novelai/world_bible/（用户数据目录）。
    """

    def __init__(self, project_path: Path):
        self.project_path = Path(project_path) if isinstance(project_path, str) else project_path
        # 只持有 L1 存储，不持有 WorldBible 实例
        self.l1_storage = L1ExtractedStorage(project_path)
    
    # ==================== 主同步方法 ====================

    async def sync_from_l1(self, chapter_id: str, l1_data: Dict[str, Any]):
        """
        从 L1 数据同步到 l1_extracted/ 目录（不写入 world_bible/）
        """
        try:
            logger.info(f"开始同步 L1 数据到 l1_extracted/: {chapter_id}")
            chapter_num = self._extract_chapter_num(chapter_id)

            await self._sync_characters(l1_data, chapter_num, chapter_id)
            await self._sync_conflicts(l1_data, chapter_num, chapter_id)
            await self._sync_foreshadowing(l1_data, chapter_num, chapter_id)
            await self._sync_worldbuilding(l1_data, chapter_num, chapter_id)

            logger.info(f"L1 同步完成 → l1_extracted/: {chapter_id}")
        except Exception as e:
            logger.error(f"L1 同步失败: {e}")
            raise

    async def sync_batch(self, chapter_data_list: List[Dict[str, Any]]):
        """批量同步多个章节"""
        for item in chapter_data_list:
            await self.sync_from_l1(item["chapter_id"], item["l1_data"])

    def sync_style_only(self, l1_data: Dict[str, Any], chapter_order: int):
        """仅同步文风特征（轻量调用，不触发完整 L1 同步）"""
        style_features = l1_data.get("style_features", {})
        if not style_features:
            return
        self.l1_storage.save_style_features(style_features, chapter_order)
        logger.info(f"   ✅ WB style 同步: 第{chapter_order}章")
    
    # ==================== 角色同步 ====================

    async def _sync_characters(self, l1_data: Dict, chapter_num: int, chapter_id: str):
        """同步角色 → l1_extracted/characters.json"""
        for entity in l1_data.get("entities", []):
            if entity.get("type") != "Person":
                continue
            name = entity.get("name", "").strip()
            if not name:
                continue
            self.l1_storage.upsert_character(L1Character(
                name=name,
                description=entity.get("description", ""),
                appeared_chapters=[chapter_num],
                first_appearance=chapter_num,
                last_appearance=chapter_num,
                source_chapters=[chapter_id],
            ))
            logger.debug(f"L1 角色 upsert: {name} @ 第{chapter_num}章")

    # ==================== 矛盾同步 ====================

    async def _sync_conflicts(self, l1_data: Dict, chapter_num: int, chapter_id: str):
        """同步矛盾 → l1_extracted/conflicts.json"""
        for c in l1_data.get("conflicts", []):
            desc = c.get("description", "").strip()
            if not desc:
                continue
            self.l1_storage.upsert_conflict(L1Conflict(
                name=desc[:50],
                description=desc,
                conflict_type=c.get("type", "external"),
                appeared_chapters=[chapter_num],
                source_chapters=[chapter_id],
            ))

    # ==================== 伏笔同步 ====================

    async def _sync_foreshadowing(self, l1_data: Dict, chapter_num: int, chapter_id: str):
        """同步伏笔 → l1_extracted/foreshadowing.json"""
        for loop in l1_data.get("open_loops", []):
            desc = loop.get("desc", "").strip()
            if not desc:
                continue
            status = loop.get("status", "Active")
            self.l1_storage.upsert_foreshadowing(L1Foreshadowing(
                title=desc[:30],
                description=desc,
                planted_chapter=chapter_num,
                hint_chapters=[chapter_num],
                status="resolved" if status == "Resolved" else "active",
                source_chapters=[chapter_id],
            ))

    # ==================== 世界设定同步 ====================

    async def _sync_worldbuilding(self, l1_data: Dict, chapter_num: int, chapter_id: str):
        """同步世界设定 → l1_extracted/worldbuilding.json"""
        for concept in l1_data.get("concepts", []):
            name = concept.get("name", "").strip()
            if not name:
                continue
            self.l1_storage.upsert_worldbuilding(L1WorldbuildingItem(
                name=name,
                category=concept.get("category", "Concept"),
                description=concept.get("description", ""),
                appeared_chapters=[chapter_num],
                source_chapters=[chapter_id],
            ))

        # 同步实体中的地点和组织
        for entity in l1_data.get("entities", []):
            etype = entity.get("type", "")
            if etype not in ("Location", "Organization"):
                continue
            name = entity.get("name", "").strip()
            if not name:
                continue
            self.l1_storage.upsert_worldbuilding(L1WorldbuildingItem(
                name=name,
                category=etype,
                description=entity.get("description", ""),
                appeared_chapters=[chapter_num],
                source_chapters=[chapter_id],
            ))

    # ==================== 工具方法 ====================

    def _extract_chapter_num(self, chapter_id: str) -> int:
        """从章节ID提取章节号"""
        import re
        match = re.match(r'chapter_0*(\d+)', chapter_id)
        if match:
            return int(match.group(1))
        try:
            return int(chapter_id)
        except Exception:
            return 0

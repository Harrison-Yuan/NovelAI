"""
世界圣经同步服务

负责从 L1 提取数据同步到世界圣经
"""

from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
import uuid

from app.core.logging_config import get_logger
from .manager import WorldBible, WorldBibleManager
from .models import (
    Character,
    Conflict,
    Foreshadowing,
    Concept,
    Location,
    Organization,
    DataSource,
    ConflictType,
    ConflictStatus,
    ForeshadowingStatus,
    BasicInfo,
    Personality,
    Background,
    CurrentState,
    ConflictParticipant,
    ConflictTimeline,
    ForeshadowingHint,
)

logger = get_logger(__name__)


class WorldBibleSyncService:
    """世界圣经同步服务"""
    
    def __init__(self, project_path: Path):
        self.project_path = Path(project_path) if isinstance(project_path, str) else project_path
        self.wb = WorldBibleManager.get_instance(project_path)
    
    # ==================== 主同步方法 ====================
    
    async def sync_from_l1(self, chapter_id: str, l1_data: Dict[str, Any]):
        """
        从 L1 数据同步到世界圣经
        
        Args:
            chapter_id: 章节ID
            l1_data: L1 提取的数据
        """
        try:
            logger.info(f"开始同步 L1 数据: {chapter_id}")
            
            # 提取章节号
            chapter_num = self._extract_chapter_num(chapter_id)
            
            # 同步各模块
            await self._sync_characters(l1_data, chapter_num)
            await self._sync_conflicts(l1_data, chapter_num)
            await self._sync_foreshadowing(l1_data, chapter_num)
            await self._sync_worldbuilding(l1_data, chapter_num)
            
            # 更新元数据
            self.wb.meta.last_sync_at = datetime.now()
            self.wb.meta.sync_status["characters"] = datetime.now()
            self.wb.meta.sync_status["conflicts"] = datetime.now()
            self.wb.meta.sync_status["foreshadowing"] = datetime.now()
            self.wb.meta.sync_status["worldbuilding"] = datetime.now()
            
            # 保存
            self.wb.save_all()
            
            logger.info(f"同步完成: {chapter_id}")
            
        except Exception as e:
            logger.error(f"同步失败: {e}")
            raise
    
    async def sync_batch(self, chapter_data_list: List[Dict[str, Any]]):
        """
        批量同步多个章节
        
        Args:
            chapter_data_list: 章节数据列表 [{"chapter_id": "...", "l1_data": {...}}, ...]
        """
        for item in chapter_data_list:
            await self.sync_from_l1(item["chapter_id"], item["l1_data"])
    
    # ==================== 角色同步 ====================
    
    async def _sync_characters(self, l1_data: Dict, chapter_num: int):
        """同步角色"""
        entities = l1_data.get("entities", [])
        
        for entity in entities:
            # 只处理人物
            if entity.get("type") != "Person":
                continue
            
            name = entity.get("name", "")
            if not name:
                continue
            
            # 查找已存在的角色
            existing = self._find_character(name)
            
            if existing:
                # 已存在：合并数据
                self._merge_character(existing, entity, chapter_num)
            else:
                # 不存在：创建新角色
                new_char = self._create_character_from_l1(entity, chapter_num)
                self.wb.characters.characters.append(new_char)
                logger.info(f"新增角色: {name}")
    
    def _find_character(self, name: str) -> Optional[Character]:
        """查找角色"""
        for char in self.wb.characters.characters:
            if char.name == name or name in char.aliases:
                return char
        return None
    
    def _create_character_from_l1(self, entity: Dict, chapter_num: int) -> Character:
        """从 L1 实体创建角色"""
        return Character(
            id=f"char_{uuid.uuid4().hex[:8]}",
            name=entity.get("name", ""),
            aliases=[],
            
            basic_info=BasicInfo(),
            personality=Personality(
                description=entity.get("description", "")
            ),
            background=Background(),
            current_state=CurrentState(
                last_appearance=chapter_num
            ),
            
            source=DataSource.L1_EXTRACTED,
            synced_from_l1=True,
            l1_sync_at=datetime.now()
        )
    
    def _merge_character(self, existing: Character, entity: Dict, chapter_num: int):
        """合并角色数据"""
        # 如果是用户创建的，只补充缺失字段
        if existing.source == DataSource.USER:
            # 补充描述（如果为空）
            if not existing.personality.description and entity.get("description"):
                existing.personality.description = entity.get("description", "")
        else:
            # L1 创建的，可以更新
            if entity.get("description"):
                existing.personality.description = entity.get("description", "")
        
        # 更新最后出场
        existing.current_state.last_appearance = chapter_num
        
        # 更新同步时间
        existing.synced_from_l1 = True
        existing.l1_sync_at = datetime.now()
        existing.updated_at = datetime.now()
    
    # ==================== 矛盾同步 ====================
    
    async def _sync_conflicts(self, l1_data: Dict, chapter_num: int):
        """同步矛盾"""
        conflicts = l1_data.get("conflicts", [])
        
        for conflict_data in conflicts:
            description = conflict_data.get("description", "")
            if not description:
                continue
            
            # 查找已存在的矛盾
            existing = self._find_conflict(description)
            
            if existing:
                # 已存在：更新时间线
                self._update_conflict_timeline(existing, conflict_data, chapter_num)
            else:
                # 不存在：创建新矛盾
                new_conflict = self._create_conflict_from_l1(conflict_data, chapter_num)
                self.wb.conflicts.conflicts.append(new_conflict)
                logger.info(f"新增矛盾: {description[:30]}...")
    
    def _find_conflict(self, description: str) -> Optional[Conflict]:
        """查找矛盾（基于描述相似度）"""
        for conflict in self.wb.conflicts.conflicts:
            # 简单的相似度判断
            if description in conflict.description or conflict.description in description:
                return conflict
        return None
    
    def _create_conflict_from_l1(self, conflict_data: Dict, chapter_num: int) -> Conflict:
        """从 L1 数据创建矛盾"""
        conflict_type = conflict_data.get("type", "外部冲突")
        
        # 映射类型
        type_map = {
            "内心冲突": ConflictType.INTERNAL,
            "外部冲突": ConflictType.EXTERNAL,
            "社会冲突": ConflictType.SOCIAL,
            "理念冲突": ConflictType.IDEOLOGICAL,
        }
        
        return Conflict(
            id=f"conflict_{uuid.uuid4().hex[:8]}",
            name=conflict_data.get("description", "")[:50],  # 取前50字作为名称
            type=type_map.get(conflict_type, ConflictType.EXTERNAL),
            description=conflict_data.get("description", ""),
            participants=[],
            status=ConflictStatus.ONGOING,
            intensity=5,
            timeline=[
                ConflictTimeline(
                    chapter=chapter_num,
                    event="首次出现",
                    action="escalate"
                )
            ],
            source=DataSource.L1_EXTRACTED,
            synced_from_l1=True,
            l1_sync_at=datetime.now()
        )
    
    def _update_conflict_timeline(self, existing: Conflict, conflict_data: Dict, chapter_num: int):
        """更新矛盾时间线"""
        # 添加新的时间线事件
        existing.timeline.append(
            ConflictTimeline(
                chapter=chapter_num,
                event="持续发展",
                action="maintain"
            )
        )
        
        # 更新同步时间
        existing.synced_from_l1 = True
        existing.l1_sync_at = datetime.now()
        existing.updated_at = datetime.now()
    
    # ==================== 伏笔同步 ====================
    
    async def _sync_foreshadowing(self, l1_data: Dict, chapter_num: int):
        """同步伏笔"""
        open_loops = l1_data.get("open_loops", [])
        
        for loop_data in open_loops:
            description = loop_data.get("desc", "")
            if not description:
                continue
            
            # 查找已存在的伏笔
            existing = self._find_foreshadowing(description)
            
            if existing:
                # 已存在：添加提示
                self._add_foreshadowing_hint(existing, loop_data, chapter_num)
            else:
                # 不存在：创建新伏笔
                new_hook = self._create_foreshadowing_from_l1(loop_data, chapter_num)
                self.wb.foreshadowing.foreshadowing.append(new_hook)
                logger.info(f"新增伏笔: {description[:30]}...")
    
    def _find_foreshadowing(self, description: str) -> Optional[Foreshadowing]:
        """查找伏笔"""
        for hook in self.wb.foreshadowing.foreshadowing:
            if description in hook.description or hook.description in description:
                return hook
        return None
    
    def _create_foreshadowing_from_l1(self, loop_data: Dict, chapter_num: int) -> Foreshadowing:
        """从 L1 数据创建伏笔"""
        description = loop_data.get("desc", "")
        
        # 映射状态
        status_map = {
            "Active": ForeshadowingStatus.ACTIVE,
            "Resolved": ForeshadowingStatus.RESOLVED,
        }
        
        status = loop_data.get("status", "Active")
        
        return Foreshadowing(
            id=f"hook_{uuid.uuid4().hex[:8]}",
            title=description[:30],  # 取前30字作为标题
            description=description,
            planted_at=chapter_num,
            planted_context=f"第{chapter_num}章",
            status=status_map.get(status, ForeshadowingStatus.ACTIVE),
            importance=5,
            hints=[
                ForeshadowingHint(
                    chapter=chapter_num,
                    content=description
                )
            ],
            source=DataSource.L1_EXTRACTED,
            synced_from_l1=True,
            l1_sync_at=datetime.now()
        )
    
    def _add_foreshadowing_hint(self, existing: Foreshadowing, loop_data: Dict, chapter_num: int):
        """添加伏笔提示"""
        # 检查是否已有该章节的提示
        has_hint = any(h.chapter == chapter_num for h in existing.hints)
        
        if not has_hint:
            existing.hints.append(
                ForeshadowingHint(
                    chapter=chapter_num,
                    content=loop_data.get("desc", "")
                )
            )
        
        # 更新同步时间
        existing.synced_from_l1 = True
        existing.l1_sync_at = datetime.now()
        existing.updated_at = datetime.now()
    
    # ==================== 设定同步 ====================
    
    async def _sync_worldbuilding(self, l1_data: Dict, chapter_num: int):
        """同步世界设定"""
        concepts = l1_data.get("concepts", [])
        
        for concept_data in concepts:
            name = concept_data.get("name", "")
            category = concept_data.get("category", "")
            
            if not name:
                continue
            
            # 根据类别分类处理
            if category in ["地点", "Location"]:
                await self._sync_location(concept_data, chapter_num)
            elif category in ["组织", "Organization"]:
                await self._sync_organization(concept_data, chapter_num)
            else:
                await self._sync_concept(concept_data, chapter_num)
    
    async def _sync_location(self, concept_data: Dict, chapter_num: int):
        """同步地点"""
        name = concept_data.get("name", "")
        
        # 查找已存在的地点
        existing = next(
            (loc for loc in self.wb.worldbuilding.locations if loc.name == name),
            None
        )
        
        if not existing:
            from .models import Location, Geography
            
            new_location = Location(
                id=f"loc_{uuid.uuid4().hex[:8]}",
                name=name,
                type=concept_data.get("category", "地点"),
                description=concept_data.get("description", ""),
                geography=Geography(),
                source=DataSource.L1_EXTRACTED,
                synced_from_l1=True
            )
            
            self.wb.worldbuilding.locations.append(new_location)
            logger.info(f"新增地点: {name}")
    
    async def _sync_organization(self, concept_data: Dict, chapter_num: int):
        """同步组织"""
        name = concept_data.get("name", "")
        
        # 查找已存在的组织
        existing = next(
            (org for org in self.wb.worldbuilding.organizations if org.name == name),
            None
        )
        
        if not existing:
            from .models import Organization
            
            new_org = Organization(
                id=f"org_{uuid.uuid4().hex[:8]}",
                name=name,
                type=concept_data.get("category", "组织"),
                description=concept_data.get("description", ""),
                source=DataSource.L1_EXTRACTED
            )
            
            self.wb.worldbuilding.organizations.append(new_org)
            logger.info(f"新增组织: {name}")
    
    async def _sync_concept(self, concept_data: Dict, chapter_num: int):
        """同步概念"""
        name = concept_data.get("name", "")
        
        # 查找已存在的概念
        existing = next(
            (c for c in self.wb.worldbuilding.concepts if c.name == name),
            None
        )
        
        if not existing:
            new_concept = Concept(
                id=f"concept_{uuid.uuid4().hex[:8]}",
                name=name,
                category=concept_data.get("category", ""),
                description=concept_data.get("description", ""),
                properties={},
                source=DataSource.L1_EXTRACTED,
                synced_from_l1=True
            )
            
            self.wb.worldbuilding.concepts.append(new_concept)
            logger.info(f"新增概念: {name}")
    
    # ==================== 工具方法 ====================
    
    def _extract_chapter_num(self, chapter_id: str) -> int:
        """从章节ID提取章节号"""
        import re
        
        # 尝试匹配 chapter_0001 格式
        match = re.match(r'chapter_0*(\d+)', chapter_id)
        if match:
            return int(match.group(1))
        
        # 尝试直接转换
        try:
            return int(chapter_id)
        except:
            return 0

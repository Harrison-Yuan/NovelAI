"""
创作上下文收集引擎

参考Cursor的上下文管理机制，为小说创作收集完整的上下文信息。

核心功能：
1. 故事线上下文（前3章完整 + 摘要）
2. 大纲上下文（当前 + 前后2章）
3. 角色上下文（完整档案 + 发展轨迹）
4. 矛盾上下文（活跃矛盾 + 发展阶段）
5. 伏笔上下文（前文伏笔 + 回收/埋下）
6. 世界观上下文（已出现设定）
"""

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import asyncio
from sqlalchemy.orm import Session

from app.models import Chapter, Character, Outline, Work

logger = logging.getLogger(__name__)


@dataclass
class StoryContext:
    """故事线上下文"""
    recent_chapters: List[Dict]  # 前3章完整内容
    mid_chapters: List[Dict]     # 前4-10章详细摘要
    early_chapters: List[Dict]   # 前11+章简要摘要
    relevant_chapters: List[Dict] = None  # 语义相关的章节


@dataclass
class OutlineContext:
    """大纲上下文"""
    current_chapter: Optional[Dict]  # 当前章节大纲
    previous_chapters: List[Dict]    # 前2章大纲
    next_chapters: List[Dict]        # 后2章大纲
    current_volume: Optional[Dict]   # 当前卷的整体规划


@dataclass
class CharacterContext:
    """角色上下文"""
    main_characters: List[Dict]   # 本章涉及的主要角色
    other_characters: List[Dict]  # 其他角色


@dataclass
class ConflictContext:
    """矛盾上下文"""
    active_conflicts: List[Dict]  # 当前活跃的矛盾


@dataclass
class ForeshadowingContext:
    """伏笔上下文"""
    previous_foreshadowing: List[str]  # 前文埋下的伏笔
    to_resolve: List[str]              # 本章需要回收的伏笔
    to_plant: List[str]                # 本章需要埋下的新伏笔


@dataclass
class WorldContext:
    """世界观上下文"""
    settings: Dict[str, Any]           # 基本设定
    locations: List[str]               # 已出现的地点
    ability_system: Dict[str, Any]     # 能力体系
    appeared_settings: Dict[str, List] # 已出现的设定


@dataclass
class CreationContext:
    """完整的创作上下文"""
    work_id: str
    chapter_number: int
    story: StoryContext
    outline: OutlineContext
    characters: CharacterContext
    conflicts: ConflictContext
    foreshadowing: ForeshadowingContext
    world: WorldContext


class CreationContextCollector:
    """
    创作上下文收集引擎
    
    参考Cursor的上下文管理，为小说创作收集完整上下文
    """
    
    def __init__(self, llm_service=None):
        self.llm_service = llm_service
    
    async def collect_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> CreationContext:
        """
        收集创作上下文
        
        Args:
            work_id: 作品ID
            chapter_number: 章节编号
            user_id: 用户ID
            db: 数据库会话
            
        Returns:
            完整的创作上下文
        """
        logger.info(f"📚 收集第 {chapter_number} 章的创作上下文")
        
        # 并行收集所有上下文
        story_context, outline_context, character_context, \
        conflict_context, foreshadowing_context, world_context = \
            await asyncio.gather(
                self._collect_story_context(work_id, chapter_number, user_id, db),
                self._collect_outline_context(work_id, chapter_number, user_id, db),
                self._collect_character_context(work_id, chapter_number, user_id, db),
                self._collect_conflict_context(work_id, chapter_number, user_id, db),
                self._collect_foreshadowing_context(work_id, chapter_number, user_id, db),
                self._collect_world_context(work_id, chapter_number, user_id, db)
            )
        
        logger.info(f"✅ 上下文收集完成")
        
        return CreationContext(
            work_id=work_id,
            chapter_number=chapter_number,
            story=story_context,
            outline=outline_context,
            characters=character_context,
            conflicts=conflict_context,
            foreshadowing=foreshadowing_context,
            world=world_context
        )
    
    async def _collect_story_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> StoryContext:
        """
        收集故事线上下文
        
        策略：
        - 前3章：完整内容（最重要）
        - 前4-10章：详细摘要
        - 前11+章：简要摘要
        """
        # 获取前面的章节
        previous_chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.order < chapter_number,
            Chapter.user_id == user_id
        ).order_by(Chapter.order.desc()).all()
        
        # 分层处理
        recent_chapters = []  # 前3章完整内容
        mid_chapters = []     # 前4-10章详细摘要
        early_chapters = []   # 前11+章简要摘要
        
        for i, chapter in enumerate(previous_chapters):
            if i < 3:
                # 前3章：完整内容
                summary = self._generate_simple_summary(chapter.content, max_length=500)
                recent_chapters.append({
                    "chapter_number": chapter.order,
                    "title": chapter.title,
                    "content": chapter.content,
                    "summary": summary
                })
            elif i < 10:
                # 前4-10章：详细摘要
                summary = self._generate_simple_summary(chapter.content, max_length=300)
                mid_chapters.append({
                    "chapter_number": chapter.order,
                    "title": chapter.title,
                    "summary": summary
                })
            else:
                # 前11+章：简要摘要
                summary = self._generate_simple_summary(chapter.content, max_length=150)
                early_chapters.append({
                    "chapter_number": chapter.order,
                    "title": chapter.title,
                    "summary": summary
                })
        
        # TODO: 使用向量搜索找到最相关的章节
        relevant_chapters = []
        
        return StoryContext(
            recent_chapters=recent_chapters,
            mid_chapters=mid_chapters,
            early_chapters=early_chapters,
            relevant_chapters=relevant_chapters
        )
    
    async def _collect_outline_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> OutlineContext:
        """
        收集大纲上下文
        
        策略：
        - 当前章节：完整大纲
        - 前后各2章：完整大纲（承上启下）
        - 当前卷：整体规划
        """
        # 获取作品的大纲
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        if not work or not work.outline_template_id:
            return OutlineContext(
                current_chapter=None,
                previous_chapters=[],
                next_chapters=[],
                current_volume=None
            )
        
        # 获取大纲
        outline = db.query(Outline).filter(
            Outline.id == work.outline_template_id
        ).first()
        
        if not outline or not outline.structure:
            return OutlineContext(
                current_chapter=None,
                previous_chapters=[],
                next_chapters=[],
                current_volume=None
            )
        
        structure = outline.structure
        
        # 当前章节大纲
        current = self._find_chapter_in_outline(structure, chapter_number)
        
        # 前2章大纲
        previous = []
        for i in range(1, 3):
            if chapter_number - i > 0:
                prev_chapter = self._find_chapter_in_outline(structure, chapter_number - i)
                if prev_chapter:
                    previous.append(prev_chapter)
        
        # 后2章大纲
        next_chapters = []
        for i in range(1, 3):
            next_chapter = self._find_chapter_in_outline(structure, chapter_number + i)
            if next_chapter:
                next_chapters.append(next_chapter)
        
        # 当前卷的整体规划
        current_volume = self._find_volume_for_chapter(structure, chapter_number)
        
        return OutlineContext(
            current_chapter=current,
            previous_chapters=previous,
            next_chapters=next_chapters,
            current_volume=current_volume
        )
    
    async def _collect_character_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> CharacterContext:
        """
        收集角色上下文
        
        策略：
        - 本章涉及角色：完整档案 + 发展轨迹
        - 其他重要角色：基本信息
        """
        # 获取所有角色
        characters = db.query(Character).filter(
            Character.work_id == work_id,
            Character.user_id == user_id
        ).all()
        
        # 从大纲获取本章涉及的角色
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        involved_character_names = []
        if work and work.outline_template_id:
            outline = db.query(Outline).filter(
                Outline.id == work.outline_template_id
            ).first()
            
            if outline and outline.structure:
                current_chapter = self._find_chapter_in_outline(
                    outline.structure, chapter_number
                )
                if current_chapter and 'characters_involved' in current_chapter:
                    involved_character_names = current_chapter['characters_involved']
        
        main_characters = []
        other_characters = []
        
        for character in characters:
            char_info = {
                "name": character.name,
                "personality": character.personality or "",
                "background": character.background or "",
                "appearance": character.appearance or ""
            }
            
            if character.name in involved_character_names:
                # 本章涉及的角色：添加发展轨迹
                char_info["development"] = await self._get_character_development(
                    character, chapter_number, db
                )
                main_characters.append(char_info)
            else:
                # 其他角色：只保留基本信息
                other_characters.append(char_info)
        
        return CharacterContext(
            main_characters=main_characters,
            other_characters=other_characters
        )
    
    async def _collect_conflict_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> ConflictContext:
        """
        收集矛盾上下文
        
        策略：
        - 当前活跃的矛盾
        - 本章需要推进的矛盾
        - 矛盾的发展阶段
        """
        # TODO: 实现矛盾系统后再完善
        active_conflicts = []
        
        return ConflictContext(
            active_conflicts=active_conflicts
        )
    
    async def _collect_foreshadowing_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> ForeshadowingContext:
        """
        收集伏笔上下文
        
        策略：
        - 前文埋下的伏笔
        - 本章需要回收的伏笔
        - 本章需要埋下的新伏笔
        """
        # 从大纲获取伏笔信息
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        previous_foreshadowing = []
        to_resolve = []
        to_plant = []
        
        if work and work.outline_template_id:
            outline = db.query(Outline).filter(
                Outline.id == work.outline_template_id
            ).first()
            
            if outline and outline.structure:
                structure = outline.structure
                
                # 收集前文的伏笔
                if 'chapters' in structure:
                    for chapter in structure['chapters']:
                        ch_num = chapter.get('chapter_number', 0)
                        if ch_num < chapter_number:
                            if 'foreshadowing' in chapter:
                                previous_foreshadowing.extend(chapter['foreshadowing'])
                
                # 本章的伏笔要求
                current_chapter = self._find_chapter_in_outline(structure, chapter_number)
                if current_chapter:
                    to_resolve = current_chapter.get('foreshadowing_to_resolve', [])
                    to_plant = current_chapter.get('foreshadowing_to_plant', [])
        
        return ForeshadowingContext(
            previous_foreshadowing=previous_foreshadowing,
            to_resolve=to_resolve,
            to_plant=to_plant
        )
    
    async def _collect_world_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> WorldContext:
        """
        收集世界观上下文
        
        策略：
        - 已出现的地点、设定
        - 能力体系的使用情况
        - 世界观的展开进度
        """
        # TODO: 实现世界观系统后再完善
        
        return WorldContext(
            settings={},
            locations=[],
            ability_system={},
            appeared_settings={}
        )
    
    # ==================== 辅助方法 ====================
    
    def _generate_simple_summary(self, content: str, max_length: int = 300) -> str:
        """
        生成简单摘要（截断法）
        
        TODO: 使用LLM生成更好的摘要
        """
        if len(content) <= max_length:
            return content
        
        # 简单截断
        return content[:max_length] + "..."
    
    def _find_chapter_in_outline(
        self,
        structure: Dict,
        chapter_number: int
    ) -> Optional[Dict]:
        """在大纲中查找指定章节"""
        if 'chapters' not in structure:
            return None
        
        for chapter in structure['chapters']:
            if chapter.get('chapter_number') == chapter_number:
                return chapter
        
        return None
    
    def _find_volume_for_chapter(
        self,
        structure: Dict,
        chapter_number: int
    ) -> Optional[Dict]:
        """查找章节所属的卷"""
        if 'volumes' not in structure:
            return None
        
        for volume in structure['volumes']:
            start = volume.get('start_chapter', 0)
            end = volume.get('end_chapter', 0)
            
            if start <= chapter_number <= end:
                return volume
        
        return None
    
    async def _get_character_development(
        self,
        character: Character,
        current_chapter: int,
        db: Session
    ) -> str:
        """
        获取角色的发展轨迹
        
        分析角色在前面章节中的表现和变化
        """
        # 获取前面章节中提到该角色的内容
        previous_chapters = db.query(Chapter).filter(
            Chapter.work_id == character.work_id,
            Chapter.order < current_chapter,
            Chapter.user_id == character.user_id
        ).order_by(Chapter.order.desc()).limit(5).all()
        
        mentions = []
        for chapter in previous_chapters:
            if character.name in chapter.content:
                # 简单提取提到角色的段落
                mentions.append(f"第{chapter.order}章：角色出现")
        
        if not mentions:
            return "角色首次出场"
        
        return "；".join(mentions)


# ==================== 全局实例 ====================

_context_collector: Optional[CreationContextCollector] = None


def get_context_collector(llm_service=None) -> CreationContextCollector:
    """获取上下文收集器实例"""
    global _context_collector
    
    if _context_collector is None:
        _context_collector = CreationContextCollector(llm_service)
    
    return _context_collector

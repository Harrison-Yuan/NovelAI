"""
全局故事分析引擎

参考Cursor的项目级理解，分析整部小说的全局状态。

核心功能：
1. 作品级理解（整体概要、叙事结构、故事阶段）
2. 卷级理解（卷主题、进度）
3. 章节级理解（核心事件、作用）
4. 元素级理解（角色弧光、矛盾轨迹）
"""

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
import asyncio
from sqlalchemy.orm import Session

from app.models import Chapter, Character, Outline, Work, Volume

logger = logging.getLogger(__name__)


@dataclass
class WorkLevelAnalysis:
    """作品级分析"""
    overall_summary: str  # 整体故事概要
    narrative_structure: str  # 叙事结构
    main_storylines: List[Dict] = field(default_factory=list)  # 主要故事线
    themes: List[str] = field(default_factory=list)  # 主题
    tone: str = ""  # 基调
    total_word_count: int = 0  # 总字数
    outline: Optional[Dict] = None  # 大纲


@dataclass
class VolumeLevelAnalysis:
    """卷级分析"""
    volume_number: int
    volume_title: str
    chapter_range: tuple  # (起始章节, 结束章节)
    theme: str = ""  # 卷主题
    progress: float = 0.0  # 完成进度
    status: str = "进行中"  # 状态


@dataclass
class ChapterLevelAnalysis:
    """章节级分析"""
    chapter_number: int
    chapter_title: str
    summary: str
    key_events: List[str] = field(default_factory=list)
    role_in_story: str = ""  # 在整体故事中的作用
    word_count: int = 0


@dataclass
class CharacterArc:
    """角色发展弧光"""
    character_name: str
    appearances: List[int] = field(default_factory=list)  # 出现的章节
    development_stage: str = ""  # 发展阶段
    key_moments: List[Dict] = field(default_factory=list)  # 关键时刻


@dataclass
class ElementLevelAnalysis:
    """元素级分析"""
    character_arcs: List[CharacterArc] = field(default_factory=list)
    conflict_trajectories: List[Dict] = field(default_factory=list)
    foreshadowing_status: List[Dict] = field(default_factory=list)
    worldbuilding_progress: Dict = field(default_factory=dict)


@dataclass
class GlobalStoryState:
    """全局故事状态"""
    work_id: str
    total_chapters: int
    current_stage: str  # 开端期/发展期/高潮期/结局期
    work_level: Optional[WorkLevelAnalysis] = None
    volume_level: List[VolumeLevelAnalysis] = field(default_factory=list)
    chapter_level: List[ChapterLevelAnalysis] = field(default_factory=list)
    element_level: Optional[ElementLevelAnalysis] = None
    
    @property
    def summary(self) -> str:
        """生成全局摘要"""
        if not self.work_level:
            return f"已创作{self.total_chapters}章"
        
        return f"""
【全局故事状态】
- 总章节数：{self.total_chapters}章
- 当前阶段：{self.current_stage}
- 总字数：{self.work_level.total_word_count}字
- 整体概要：{self.work_level.overall_summary}
- 叙事结构：{self.work_level.narrative_structure}
"""


class GlobalStoryAnalyzer:
    """
    全局故事分析引擎
    
    参考Cursor的项目级理解，分析整部小说的全局状态
    """
    
    def __init__(self, llm_service=None):
        self.llm_service = llm_service
    
    async def analyze_full_story(
        self,
        work_id: str,
        user_id: int,
        db: Session
    ) -> GlobalStoryState:
        """
        分析整部小说
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            db: 数据库会话
            
        Returns:
            全局故事状态
        """
        logger.info(f"🌍 开始全局故事分析: {work_id}")
        
        # 获取所有章节
        all_chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == user_id
        ).order_by(Chapter.order).all()
        
        if not all_chapters:
            logger.info(f"⚠️ 作品尚未开始创作")
            return GlobalStoryState(
                work_id=work_id,
                total_chapters=0,
                current_stage="未开始"
            )
        
        logger.info(f"📊 共有 {len(all_chapters)} 章")
        
        # 并行分析
        work_level, volume_level, chapter_level, element_level = \
            await asyncio.gather(
                self._analyze_work_level(all_chapters, work_id, user_id, db),
                self._analyze_volume_level(all_chapters, work_id, user_id, db),
                self._analyze_chapter_level(all_chapters),
                self._analyze_element_level(all_chapters, work_id, user_id, db)
            )
        
        # 确定当前故事阶段
        current_stage = self._determine_story_stage(
            len(all_chapters),
            work_level,
            element_level
        )
        
        logger.info(f"✅ 全局分析完成: 当前阶段 {current_stage}")
        
        return GlobalStoryState(
            work_id=work_id,
            total_chapters=len(all_chapters),
            current_stage=current_stage,
            work_level=work_level,
            volume_level=volume_level,
            chapter_level=chapter_level,
            element_level=element_level
        )
    
    async def _analyze_work_level(
        self,
        all_chapters: List[Chapter],
        work_id: str,
        user_id: int,
        db: Session
    ) -> WorkLevelAnalysis:
        """
        作品级分析
        
        分析整体故事概要、叙事结构、主要故事线
        """
        logger.info(f"📖 作品级分析...")
        
        # 获取作品信息
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        # 获取大纲
        outline = None
        if work and work.outline_template_id:
            outline = db.query(Outline).filter(
                Outline.id == work.outline_template_id
            ).first()
        
        # 如果没有LLM服务，使用简单统计
        if not self.llm_service:
            return WorkLevelAnalysis(
                overall_summary=f"已创作{len(all_chapters)}章，共{sum(ch.word_count for ch in all_chapters)}字",
                narrative_structure="未知",
                main_storylines=[],
                themes=[],
                tone="",
                total_word_count=sum(ch.word_count for ch in all_chapters),
                outline=outline.structure if outline else None
            )
        
        # 生成章节摘要列表（避免内容过长）
        chapter_summaries = []
        for ch in all_chapters[:50]:  # 最多分析前50章
            summary = self._simple_summary(ch.content, max_length=200)
            chapter_summaries.append(
                f"第{ch.order}章《{ch.title}》：{summary}"
            )
        
        summaries_text = "\n".join(chapter_summaries)
        
        prompt = f"""
请分析以下小说的整体情况：

{summaries_text}

请以JSON格式返回：
{{
    "overall_summary": "整体故事概要（300字以内）",
    "narrative_structure": "叙事结构（三幕式/起承转合/英雄之旅等）",
    "main_storylines": [
        {{
            "name": "故事线名称",
            "description": "故事线描述",
            "progress": 60
        }}
    ],
    "themes": ["主题1", "主题2"],
    "tone": "整体基调（轻松/严肃/悲伤/热血等）"
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            return WorkLevelAnalysis(
                overall_summary=result.get('overall_summary', ''),
                narrative_structure=result.get('narrative_structure', ''),
                main_storylines=result.get('main_storylines', []),
                themes=result.get('themes', []),
                tone=result.get('tone', ''),
                total_word_count=sum(ch.word_count for ch in all_chapters),
                outline=outline.structure if outline else None
            )
        
        except Exception as e:
            logger.error(f"作品级分析失败: {str(e)}")
            
            # 降级方案
            return WorkLevelAnalysis(
                overall_summary=f"已创作{len(all_chapters)}章",
                narrative_structure="未知",
                main_storylines=[],
                themes=[],
                tone="",
                total_word_count=sum(ch.word_count for ch in all_chapters),
                outline=outline.structure if outline else None
            )
    
    async def _analyze_volume_level(
        self,
        all_chapters: List[Chapter],
        work_id: str,
        user_id: int,
        db: Session
    ) -> List[VolumeLevelAnalysis]:
        """
        卷级分析
        
        分析每卷的主题、目标、完成状态
        """
        logger.info(f"📚 卷级分析...")
        
        # 获取卷信息
        volumes = db.query(Volume).filter(
            Volume.work_id == work_id,
            Volume.user_id == user_id
        ).order_by(Volume.order).all()
        
        if not volumes:
            # 如果没有卷，将所有章节视为一卷
            return [VolumeLevelAnalysis(
                volume_number=1,
                volume_title="全书",
                chapter_range=(1, len(all_chapters)),
                theme="",
                progress=100.0,
                status="进行中"
            )]
        
        volume_analyses = []
        
        for volume in volumes:
            # 获取该卷的章节
            volume_chapters = [
                ch for ch in all_chapters
                if ch.volume_id == volume.id
            ]
            
            if not volume_chapters:
                continue
            
            # 分析卷的完成状态
            chapter_range = (
                min(ch.order for ch in volume_chapters),
                max(ch.order for ch in volume_chapters)
            )
            
            volume_analyses.append(VolumeLevelAnalysis(
                volume_number=volume.order,
                volume_title=volume.title,
                chapter_range=chapter_range,
                theme="",
                progress=100.0,
                status="进行中"
            ))
        
        return volume_analyses
    
    async def _analyze_chapter_level(
        self,
        all_chapters: List[Chapter]
    ) -> List[ChapterLevelAnalysis]:
        """
        章节级分析
        
        分析每章的核心事件、因果关系、作用
        """
        logger.info(f"📄 章节级分析...")
        
        chapter_analyses = []
        
        for chapter in all_chapters:
            # 生成简单摘要
            summary = self._simple_summary(chapter.content, max_length=200)
            
            chapter_analyses.append(ChapterLevelAnalysis(
                chapter_number=chapter.order,
                chapter_title=chapter.title,
                summary=summary,
                key_events=[],
                role_in_story="",
                word_count=chapter.word_count
            ))
        
        return chapter_analyses
    
    async def _analyze_element_level(
        self,
        all_chapters: List[Chapter],
        work_id: str,
        user_id: int,
        db: Session
    ) -> ElementLevelAnalysis:
        """
        元素级分析
        
        分析角色发展、矛盾轨迹、伏笔、世界观展开
        """
        logger.info(f"🎭 元素级分析...")
        
        # 获取角色
        characters = db.query(Character).filter(
            Character.work_id == work_id,
            Character.user_id == user_id
        ).all()
        
        # 分析每个角色的发展轨迹
        character_arcs = []
        for character in characters:
            arc = self._analyze_character_arc(character, all_chapters)
            character_arcs.append(arc)
        
        return ElementLevelAnalysis(
            character_arcs=character_arcs,
            conflict_trajectories=[],
            foreshadowing_status=[],
            worldbuilding_progress={}
        )
    
    def _determine_story_stage(
        self,
        chapter_count: int,
        work_level: WorkLevelAnalysis,
        element_level: ElementLevelAnalysis
    ) -> str:
        """
        确定当前故事阶段
        
        基于章节数、故事线进度、矛盾状态等判断
        """
        if not work_level.outline:
            # 没有大纲，基于章节数简单判断
            if chapter_count < 10:
                return "开端期"
            elif chapter_count < 50:
                return "发展期"
            elif chapter_count < 80:
                return "高潮期"
            else:
                return "结局期"
        
        # 有大纲，基于大纲进度判断
        total_chapters = work_level.outline.get('total_chapters', 100)
        progress = chapter_count / total_chapters * 100
        
        if progress < 20:
            return "开端期"
        elif progress < 60:
            return "发展期"
        elif progress < 90:
            return "高潮期"
        else:
            return "结局期"
    
    def _simple_summary(self, content: str, max_length: int = 200) -> str:
        """生成简单摘要（截断法）"""
        if len(content) <= max_length:
            return content
        
        return content[:max_length] + "..."
    
    def _analyze_character_arc(
        self,
        character: Character,
        all_chapters: List[Chapter]
    ) -> CharacterArc:
        """分析角色发展弧光"""
        # 找出角色出现的章节
        appearances = []
        for chapter in all_chapters:
            if character.name in chapter.content:
                appearances.append(chapter.order)
        
        return CharacterArc(
            character_name=character.name,
            appearances=appearances,
            development_stage="",
            key_moments=[]
        )


class GlobalStoryStateCache:
    """
    全局故事状态缓存
    
    避免每次都重新分析全文
    """
    
    def __init__(self):
        self.cache: Dict[str, GlobalStoryState] = {}
        self.last_update: Dict[str, datetime] = {}
    
    async def get_or_analyze(
        self,
        work_id: str,
        user_id: int,
        db: Session,
        analyzer: GlobalStoryAnalyzer,
        force_refresh: bool = False
    ) -> GlobalStoryState:
        """
        获取或分析全局状态
        
        策略：
        - 如果缓存存在且新鲜（< 10分钟），直接返回
        - 否则重新分析
        """
        cache_key = f"{work_id}_{user_id}"
        
        # 检查缓存
        if not force_refresh and cache_key in self.cache:
            last_update = self.last_update.get(cache_key)
            if last_update and (datetime.now() - last_update).seconds < 600:
                logger.info(f"📦 使用缓存的全局状态")
                return self.cache[cache_key]
        
        # 重新分析
        logger.info(f"🔄 重新分析全局状态")
        state = await analyzer.analyze_full_story(work_id, user_id, db)
        
        # 更新缓存
        self.cache[cache_key] = state
        self.last_update[cache_key] = datetime.now()
        
        return state
    
    def invalidate(self, work_id: str, user_id: int):
        """使缓存失效"""
        cache_key = f"{work_id}_{user_id}"
        if cache_key in self.cache:
            del self.cache[cache_key]
        if cache_key in self.last_update:
            del self.last_update[cache_key]


# ==================== 全局实例 ====================

_global_analyzer: Optional[GlobalStoryAnalyzer] = None
_global_cache: Optional[GlobalStoryStateCache] = None


def get_global_analyzer(llm_service=None) -> GlobalStoryAnalyzer:
    """获取全局分析器实例"""
    global _global_analyzer
    
    if _global_analyzer is None:
        _global_analyzer = GlobalStoryAnalyzer(llm_service)
    
    return _global_analyzer


def get_global_cache() -> GlobalStoryStateCache:
    """获取全局缓存实例"""
    global _global_cache
    
    if _global_cache is None:
        _global_cache = GlobalStoryStateCache()
    
    return _global_cache

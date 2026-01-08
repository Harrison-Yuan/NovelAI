"""
大纲提取器

从已有的章节内容中逆向提取大纲结构。

核心功能：
1. 章节级提取：提取每个章节的概要、关键情节
2. 卷级聚合：聚合卷内章节的主线
3. 作品级总结：生成整体大纲结构
4. 符合大纲模板：输出符合 OutlineStructure 的格式
"""

import logging
from typing import Dict, List, Optional, Any
from sqlalchemy.orm import Session
from dataclasses import dataclass

from app.models import Work, Volume, Chapter
from app.schemas.outline import OutlineStructure, ChapterOutline

logger = logging.getLogger(__name__)


@dataclass
class ChapterAnalysis:
    """章节分析结果"""
    chapter_number: int
    title: str
    content: str
    word_count: int
    
    # 提取的大纲信息
    summary: str  # 章节概要（不超过200字）
    key_events: List[str]  # 关键事件
    characters_involved: List[str]  # 涉及角色
    plot_progress: str  # 情节进展
    conflicts: List[str]  # 冲突点
    foreshadowing: List[str]  # 伏笔


@dataclass
class VolumeAnalysis:
    """卷分析结果"""
    volume_title: str
    chapters: List[ChapterAnalysis]
    
    # 卷级总结
    volume_summary: str  # 卷概要
    main_plotline: str  # 主线情节
    sub_plotlines: List[str]  # 支线情节
    character_arcs: List[str]  # 角色弧光


class OutlineExtractor:
    """
    大纲提取器
    
    从已有章节内容中提取大纲结构
    """
    
    def __init__(self):
        self.llm_service = None  # TODO: 注入 LLM 服务
    
    # ==================== 章节级提取 ====================
    
    async def extract_chapter_outline(
        self,
        chapter: Chapter
    ) -> ChapterAnalysis:
        """
        从单个章节提取大纲信息
        
        Args:
            chapter: 章节对象
            
        Returns:
            章节分析结果
        """
        logger.info(f"📄 提取章节大纲: {chapter.title}")
        
        # 1. 基本信息
        analysis = ChapterAnalysis(
            chapter_number=chapter.order,
            title=chapter.title,
            content=chapter.content or '',
            word_count=chapter.word_count or 0,
            summary='',
            key_events=[],
            characters_involved=[],
            plot_progress='',
            conflicts=[],
            foreshadowing=[]
        )
        
        # 2. 使用 LLM 提取大纲信息
        if self.llm_service:
            prompt = self._build_chapter_extraction_prompt(chapter)
            llm_result = await self.llm_service.analyze(prompt)
            
            # 解析 LLM 结果
            analysis.summary = llm_result.get('summary', '')[:200]  # 限制200字
            analysis.key_events = llm_result.get('key_events', [])
            analysis.characters_involved = llm_result.get('characters', [])
            analysis.plot_progress = llm_result.get('plot_progress', '')
            analysis.conflicts = llm_result.get('conflicts', [])
            analysis.foreshadowing = llm_result.get('foreshadowing', [])
        else:
            # 降级方案：简单提取
            analysis.summary = self._extract_summary_simple(chapter.content or '')
        
        return analysis
    
    def _build_chapter_extraction_prompt(self, chapter: Chapter) -> str:
        """
        构建章节提取的 LLM 提示词
        """
        return f"""
请分析以下章节内容，提取大纲信息：

章节标题：{chapter.title}
章节内容：
{chapter.content}

请提取以下信息（以JSON格式返回）：

1. summary: 章节概要（不超过200字，概括本章的核心内容）
2. key_events: 关键事件列表（3-5个主要事件）
3. characters: 涉及的主要角色列表
4. plot_progress: 情节进展（本章推进了哪些情节线）
5. conflicts: 冲突点列表（本章出现的矛盾冲突）
6. foreshadowing: 伏笔列表（本章埋下的伏笔）

示例输出：
{{
    "summary": "李墨在悬崖边遇到神秘人物，得知师门即将面临危机，决定提前返回...",
    "key_events": [
        "李墨在悬崖边修炼",
        "神秘人物出现并警告",
        "决定提前返回师门"
    ],
    "characters": ["李墨", "神秘人物"],
    "plot_progress": "主线：师门危机开始显现；支线：李墨的实力提升",
    "conflicts": ["李墨内心的挣扎", "师门与外部势力的矛盾"],
    "foreshadowing": ["神秘人物的真实身份", "师门危机的根源"]
}}
"""
    
    def _extract_summary_simple(self, content: str) -> str:
        """
        简单提取概要（降级方案）
        
        取前200字作为概要
        """
        if not content:
            return "暂无内容"
        
        # 去除空白字符
        clean_content = ''.join(content.split())
        
        # 取前200字
        return clean_content[:200] + ('...' if len(clean_content) > 200 else '')
    
    # ==================== 卷级聚合 ====================
    
    async def extract_volume_outline(
        self,
        db: Session,
        volume: Volume
    ) -> VolumeAnalysis:
        """
        从卷的所有章节聚合大纲
        
        Args:
            db: 数据库会话
            volume: 卷对象
            
        Returns:
            卷分析结果
        """
        logger.info(f"📚 提取卷大纲: {volume.title}")
        
        # 1. 获取卷内所有章节
        chapters = db.query(Chapter).filter(
            Chapter.volume_id == volume.id
        ).order_by(Chapter.order).all()
        
        # 2. 提取每个章节的大纲
        chapter_analyses = []
        for chapter in chapters:
            analysis = await self.extract_chapter_outline(chapter)
            chapter_analyses.append(analysis)
        
        # 3. 聚合卷级信息
        volume_analysis = VolumeAnalysis(
            volume_title=volume.title,
            chapters=chapter_analyses,
            volume_summary='',
            main_plotline='',
            sub_plotlines=[],
            character_arcs=[]
        )
        
        # 4. 使用 LLM 聚合卷级大纲
        if self.llm_service and chapter_analyses:
            prompt = self._build_volume_aggregation_prompt(volume, chapter_analyses)
            llm_result = await self.llm_service.analyze(prompt)
            
            volume_analysis.volume_summary = llm_result.get('volume_summary', '')
            volume_analysis.main_plotline = llm_result.get('main_plotline', '')
            volume_analysis.sub_plotlines = llm_result.get('sub_plotlines', [])
            volume_analysis.character_arcs = llm_result.get('character_arcs', [])
        
        return volume_analysis
    
    def _build_volume_aggregation_prompt(
        self,
        volume: Volume,
        chapter_analyses: List[ChapterAnalysis]
    ) -> str:
        """
        构建卷级聚合的 LLM 提示词
        """
        # 汇总所有章节的概要
        chapters_summary = '\n'.join([
            f"第{ch.chapter_number}章 {ch.title}: {ch.summary}"
            for ch in chapter_analyses
        ])
        
        return f"""
请分析以下卷的所有章节，聚合出卷级大纲：

卷标题：{volume.title}

章节概要：
{chapters_summary}

请提取以下信息（以JSON格式返回）：

1. volume_summary: 卷概要（200-300字，概括本卷的核心内容）
2. main_plotline: 主线情节（本卷的主要情节发展）
3. sub_plotlines: 支线情节列表（本卷的次要情节线）
4. character_arcs: 角色弧光列表（本卷中角色的成长变化）

示例输出：
{{
    "volume_summary": "本卷讲述李墨返回师门，发现师门正面临外部势力的威胁...",
    "main_plotline": "李墨返回师门 → 发现危机 → 调查真相 → 初步对抗",
    "sub_plotlines": [
        "李墨与师妹的感情线",
        "神秘势力的阴谋"
    ],
    "character_arcs": [
        "李墨：从独行侠到承担责任",
        "师妹：从天真到成熟"
    ]
}}
"""
    
    # ==================== 作品级总结 ====================
    
    async def extract_work_outline(
        self,
        db: Session,
        work_id: str,
        user_id: int
    ) -> OutlineStructure:
        """
        从作品的所有章节提取完整大纲
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            user_id: 用户ID
            
        Returns:
            大纲结构（符合 OutlineStructure schema）
        """
        logger.info(f"📖 提取作品大纲: {work_id}")
        
        # 1. 获取作品
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        if not work:
            raise ValueError(f"作品不存在: {work_id}")
        
        # 2. 获取所有卷
        volumes = db.query(Volume).filter(
            Volume.work_id == work_id
        ).order_by(Volume.order).all()
        
        # 3. 提取每个卷的大纲
        volume_analyses = []
        for volume in volumes:
            analysis = await self.extract_volume_outline(db, volume)
            volume_analyses.append(analysis)
        
        # 4. 聚合所有章节的大纲信息
        all_chapters = []
        total_word_count = 0
        
        for volume_analysis in volume_analyses:
            for chapter_analysis in volume_analysis.chapters:
                chapter_outline = ChapterOutline(
                    chapter_number=chapter_analysis.chapter_number,
                    title=chapter_analysis.title,
                    summary=chapter_analysis.summary,
                    word_count_target=chapter_analysis.word_count,
                    notes=self._build_chapter_notes(chapter_analysis)
                )
                all_chapters.append(chapter_outline)
                total_word_count += chapter_analysis.word_count
        
        # 5. 使用 LLM 分析叙事结构
        narrative_structure = await self._analyze_narrative_structure(
            work, volume_analyses
        )
        
        # 6. 构建大纲结构
        outline_structure = OutlineStructure(
            total_chapters=len(all_chapters),
            target_word_count=total_word_count,
            narrative_structure=narrative_structure,
            chapters=all_chapters
        )
        
        logger.info(
            f"✅ 大纲提取完成: {len(all_chapters)} 章, "
            f"{total_word_count} 字, {narrative_structure}"
        )
        
        return outline_structure
    
    def _build_chapter_notes(self, chapter_analysis: ChapterAnalysis) -> str:
        """
        构建章节备注（包含关键信息）
        """
        notes_parts = []
        
        if chapter_analysis.key_events:
            notes_parts.append(f"关键事件: {', '.join(chapter_analysis.key_events[:3])}")
        
        if chapter_analysis.characters_involved:
            notes_parts.append(f"涉及角色: {', '.join(chapter_analysis.characters_involved[:5])}")
        
        if chapter_analysis.conflicts:
            notes_parts.append(f"冲突: {', '.join(chapter_analysis.conflicts[:2])}")
        
        return ' | '.join(notes_parts) if notes_parts else None
    
    async def _analyze_narrative_structure(
        self,
        work: Work,
        volume_analyses: List[VolumeAnalysis]
    ) -> str:
        """
        分析叙事结构
        
        常见叙事结构：
        - 三幕式：开端、发展、高潮
        - 五幕式：开端、上升、高潮、下降、结局
        - 英雄之旅：启程、启蒙、归来
        - 多线叙事：多条情节线并行
        """
        if not self.llm_service:
            return "三幕式"  # 默认
        
        # 构建提示词
        volumes_summary = '\n'.join([
            f"{i+1}. {vol.volume_title}: {vol.volume_summary}"
            for i, vol in enumerate(volume_analyses)
        ])
        
        prompt = f"""
请分析以下作品的叙事结构：

作品名称：{work.work_name}
作品类型：{work.novel_genre}

卷概要：
{volumes_summary}

请判断这部作品采用的叙事结构，从以下选项中选择最合适的：
1. 三幕式：开端、发展、高潮
2. 五幕式：开端、上升、高潮、下降、结局
3. 英雄之旅：启程、启蒙、归来
4. 多线叙事：多条情节线并行
5. 其他（请说明）

只返回结构名称，如"三幕式"或"英雄之旅"。
"""
        
        result = await self.llm_service.analyze(prompt)
        return result.get('structure', '三幕式')
    
    # ==================== 批量提取 ====================
    
    async def extract_outline_batch(
        self,
        db: Session,
        work_id: str,
        user_id: int,
        chapter_ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        批量提取大纲（支持部分章节）
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            user_id: 用户ID
            chapter_ids: 指定章节ID列表（None表示全部）
            
        Returns:
            提取结果
        """
        logger.info(f"📦 批量提取大纲: work={work_id}, chapters={chapter_ids}")
        
        # 1. 获取章节
        query = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == user_id
        )
        
        if chapter_ids:
            query = query.filter(Chapter.id.in_(chapter_ids))
        
        chapters = query.order_by(Chapter.order).all()
        
        # 2. 提取每个章节的大纲
        chapter_outlines = []
        for chapter in chapters:
            analysis = await self.extract_chapter_outline(chapter)
            chapter_outline = ChapterOutline(
                chapter_number=analysis.chapter_number,
                title=analysis.title,
                summary=analysis.summary,
                word_count_target=analysis.word_count,
                notes=self._build_chapter_notes(analysis)
            )
            chapter_outlines.append(chapter_outline)
        
        return {
            "total_chapters": len(chapter_outlines),
            "chapters": chapter_outlines,
            "extracted_at": "now"  # TODO: 使用实际时间
        }
    
    # ==================== 增量更新 ====================
    
    async def update_outline_incremental(
        self,
        db: Session,
        work_id: str,
        user_id: int,
        changed_chapter_ids: List[str]
    ) -> Dict[str, Any]:
        """
        增量更新大纲（只更新变更的章节）
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            user_id: 用户ID
            changed_chapter_ids: 变更的章节ID列表
            
        Returns:
            更新结果
        """
        logger.info(f"🔄 增量更新大纲: {len(changed_chapter_ids)} 个章节")
        
        # 1. 提取变更章节的大纲
        result = await self.extract_outline_batch(
            db, work_id, user_id, changed_chapter_ids
        )
        
        # 2. TODO: 更新到数据库中的大纲记录
        # 这需要一个 outline_id 来标识要更新的大纲
        
        return {
            "updated_chapters": len(result['chapters']),
            "chapters": result['chapters']
        }


# ==================== 全局实例 ====================

_outline_extractor: Optional[OutlineExtractor] = None


def get_outline_extractor() -> OutlineExtractor:
    """获取大纲提取器实例"""
    global _outline_extractor
    
    if _outline_extractor is None:
        _outline_extractor = OutlineExtractor()
    
    return _outline_extractor

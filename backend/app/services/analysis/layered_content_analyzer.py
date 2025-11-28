"""
分层内容分析器
用于智能分析导入作品的多层次内容结构

分析层次：
1. 章节级：角色出场、情节发展、冲突点、情感变化
2. 卷级：情节弧线、角色发展、矛盾演变
3. 作品级：整体矛盾体系、角色关系网、世界观、主题
4. 关系网络：角色关系、矛盾关联、情节线索
"""

import asyncio
from typing import Dict, List, Optional, Any
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum

from sqlalchemy.orm import Session
from app.core.logging_config import get_logger
from app.models import Work, Chapter, Character, Volume

logger = get_logger(__name__)


class AnalysisLevel(str, Enum):
    """分析层级"""
    CHAPTER = "chapter"      # 章节级
    VOLUME = "volume"        # 卷级
    WORK = "work"           # 作品级
    NETWORK = "network"     # 关系网络


@dataclass
class ChapterAnalysis:
    """章节级分析结果"""
    chapter_id: str
    chapter_title: str
    order: int
    
    # 角色分析
    characters_appeared: List[str] = field(default_factory=list)  # 出场角色
    character_emotions: Dict[str, str] = field(default_factory=dict)  # 角色情感状态
    character_actions: Dict[str, List[str]] = field(default_factory=dict)  # 角色行为
    
    # 情节分析
    plot_summary: str = ""  # 情节概要
    plot_function: str = ""  # 情节功能（铺垫/发展/高潮/结局）
    key_events: List[str] = field(default_factory=list)  # 关键事件
    
    # 冲突分析
    conflicts: List[Dict[str, Any]] = field(default_factory=list)  # 冲突点
    conflict_intensity: int = 0  # 冲突强度（1-10）
    
    # 世界观元素
    locations: List[str] = field(default_factory=list)  # 地点
    factions: List[str] = field(default_factory=list)  # 势力
    world_elements: List[str] = field(default_factory=list)  # 世界观元素
    
    # 情感基调
    emotional_tone: str = ""  # 情感基调（紧张/轻松/悲伤/欢乐等）
    
    # 前后关联
    references_to_previous: List[str] = field(default_factory=list)  # 引用前文
    foreshadowing: List[str] = field(default_factory=list)  # 伏笔


@dataclass
class VolumeAnalysis:
    """卷级分析结果"""
    volume_id: str
    volume_title: str
    chapters: List[str] = field(default_factory=list)
    
    # 情节弧线
    plot_arc: str = ""  # 情节弧线描述
    arc_stages: List[Dict[str, Any]] = field(default_factory=list)  # 弧线阶段
    
    # 角色发展
    character_arcs: Dict[str, str] = field(default_factory=dict)  # 角色发展轨迹
    character_relationships_changes: List[Dict[str, Any]] = field(default_factory=list)  # 关系变化
    
    # 矛盾演变
    main_conflicts: List[Dict[str, Any]] = field(default_factory=list)  # 主要矛盾
    conflict_progression: str = ""  # 矛盾发展
    
    # 主题
    themes: List[str] = field(default_factory=list)  # 主题


@dataclass
class WorkAnalysis:
    """作品级分析结果"""
    work_id: str
    work_title: str
    
    # 整体矛盾体系
    core_conflicts: List[Dict[str, Any]] = field(default_factory=list)  # 核心矛盾
    conflict_hierarchy: Dict[str, Any] = field(default_factory=dict)  # 矛盾层级
    
    # 角色关系网
    character_network: Dict[str, Any] = field(default_factory=dict)  # 角色关系网
    main_characters: List[str] = field(default_factory=list)  # 主要角色
    supporting_characters: List[str] = field(default_factory=list)  # 配角
    
    # 世界观
    world_setting: Dict[str, Any] = field(default_factory=dict)  # 世界设定
    power_system: Dict[str, Any] = field(default_factory=dict)  # 力量体系
    faction_system: Dict[str, Any] = field(default_factory=dict)  # 势力体系
    
    # 情节线索
    plot_threads: List[Dict[str, Any]] = field(default_factory=list)  # 情节线
    
    # 主题和风格
    main_themes: List[str] = field(default_factory=list)  # 主要主题
    writing_style: str = ""  # 写作风格
    genre: str = ""  # 类型


class LayeredContentAnalyzer:
    """分层内容分析器"""
    
    def __init__(self):
        self.llm_service = None  # TODO: 集成LLM服务
        
    async def analyze_imported_work(
        self,
        db: Session,
        work_id: str,
        user_id: int,
        progress_callback: Optional[callable] = None
    ) -> Dict[str, Any]:
        """
        分层分析导入的作品
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            user_id: 用户ID
            progress_callback: 进度回调函数
            
        Returns:
            完整的分析结果
        """
        try:
            logger.info(f"🔍 开始分层分析作品: {work_id}")
            
            # 获取作品数据
            work = db.query(Work).filter(Work.id == work_id).first()
            if not work:
                raise ValueError(f"作品不存在: {work_id}")
            
            chapters = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user_id
            ).order_by(Chapter.order).all()
            
            volumes = db.query(Volume).filter(
                Volume.work_id == work_id,
                Volume.user_id == user_id
            ).order_by(Volume.order).all()
            
            logger.info(f"   作品: {work.work_name}")
            logger.info(f"   章节数: {len(chapters)}")
            logger.info(f"   卷数: {len(volumes)}")
            
            # 第1层：章节级分析
            if progress_callback:
                await progress_callback(10, "开始章节级分析...")
            
            chapter_analyses = await self._analyze_chapters(
                db, chapters, progress_callback
            )
            
            # 第2层：卷级聚合
            if progress_callback:
                await progress_callback(50, "开始卷级聚合...")
            
            volume_analyses = await self._analyze_volumes(
                db, volumes, chapter_analyses, progress_callback
            )
            
            # 第3层：作品级理解
            if progress_callback:
                await progress_callback(80, "开始作品级理解...")
            
            work_analysis = await self._analyze_work(
                db, work, chapter_analyses, volume_analyses, progress_callback
            )
            
            # 第4层：关系网络构建
            if progress_callback:
                await progress_callback(95, "构建关系网络...")
            
            network_analysis = await self._build_relationship_network(
                db, work_id, chapter_analyses, work_analysis
            )
            
            # 整合所有分析结果
            complete_analysis = {
                "work_id": work_id,
                "work_title": work.work_name,
                "analysis_timestamp": datetime.now().isoformat(),
                "layers": {
                    "chapter": chapter_analyses,
                    "volume": volume_analyses,
                    "work": work_analysis,
                    "network": network_analysis
                },
                "statistics": {
                    "total_chapters": len(chapters),
                    "total_volumes": len(volumes),
                    "detected_conflicts": len(work_analysis.core_conflicts),
                    "detected_characters": len(work_analysis.main_characters) + len(work_analysis.supporting_characters),
                    "plot_threads": len(work_analysis.plot_threads)
                }
            }
            
            if progress_callback:
                await progress_callback(100, "分析完成！")
            
            logger.info(f"✅ 分层分析完成: {work_id}")
            logger.info(f"   章节分析: {len(chapter_analyses)}")
            logger.info(f"   卷分析: {len(volume_analyses)}")
            logger.info(f"   核心矛盾: {len(work_analysis.core_conflicts)}")
            logger.info(f"   角色: {len(work_analysis.main_characters)}")
            
            return complete_analysis
            
        except Exception as e:
            logger.error(f"分层分析失败: {str(e)}", exc_info=True)
            raise
    
    async def _analyze_chapters(
        self,
        db: Session,
        chapters: List[Chapter],
        progress_callback: Optional[callable] = None
    ) -> List[ChapterAnalysis]:
        """
        第1层：章节级分析
        
        分析内容：
        - 角色出场和行为
        - 情节发展
        - 冲突点
        - 世界观元素
        - 情感基调
        """
        logger.info(f"📖 [第1层] 开始章节级分析: {len(chapters)} 个章节")
        
        chapter_analyses = []
        batch_size = 5  # 每批分析5个章节
        
        for i in range(0, len(chapters), batch_size):
            batch = chapters[i:i + batch_size]
            batch_num = i // batch_size + 1
            total_batches = (len(chapters) + batch_size - 1) // batch_size
            
            logger.info(f"   批次 {batch_num}/{total_batches}: 章节 {i+1}-{min(i+batch_size, len(chapters))}")
            
            # 并行分析批次中的章节
            tasks = [
                self._analyze_single_chapter(db, chapter)
                for chapter in batch
            ]
            batch_results = await asyncio.gather(*tasks)
            chapter_analyses.extend(batch_results)
            
            # 更新进度
            if progress_callback:
                progress = 10 + int(40 * (i + len(batch)) / len(chapters))
                await progress_callback(progress, f"章节分析: {i+len(batch)}/{len(chapters)}")
            
            # 避免资源占用过高
            await asyncio.sleep(0.5)
        
        logger.info(f"✅ [第1层] 章节级分析完成: {len(chapter_analyses)} 个章节")
        return chapter_analyses
    
    async def _analyze_single_chapter(
        self,
        db: Session,
        chapter: Chapter
    ) -> ChapterAnalysis:
        """
        分析单个章节（使用深度分析器）
        
        使用ChapterDeepAnalyzer进行7维度深度分析
        """
        from app.services.analysis.chapter_deep_analyzer import get_chapter_deep_analyzer
        
        # 使用深度分析器
        deep_analyzer = get_chapter_deep_analyzer()
        
        deep_analysis = await deep_analyzer.analyze_chapter(
            chapter_id=chapter.id,
            chapter_title=chapter.title,
            chapter_content=chapter.content or "",
            chapter_order=chapter.order,
            context=None  # TODO: 传入前面章节的上下文
        )
        
        # 转换为ChapterAnalysis格式（兼容现有代码）
        analysis = ChapterAnalysis(
            chapter_id=chapter.id,
            chapter_title=chapter.title,
            order=chapter.order
        )
        
        # 映射深度分析结果
        analysis.characters_appeared = [
            ca.character_name for ca in deep_analysis.character_appearances
        ]
        
        analysis.key_events = [
            event.event_description for event in deep_analysis.key_events
        ]
        
        analysis.conflicts = [
            {
                "type": conflict.conflict_type.value,
                "description": conflict.description,
                "intensity": conflict.intensity,
                "stage": conflict.stage,
                "participants": conflict.participants
            }
            for conflict in deep_analysis.conflicts
        ]
        
        if deep_analysis.main_conflict:
            analysis.conflict_intensity = deep_analysis.main_conflict.intensity
        
        analysis.plot_summary = deep_analysis.plot_summary
        analysis.plot_function = deep_analysis.plot_function.value
        
        analysis.emotional_tone = deep_analysis.emotional.overall_tone
        
        analysis.world_elements = [
            we.name for we in deep_analysis.world_elements
        ]
        
        logger.debug(
            f"   深度分析章节: {chapter.title}\n"
            f"      角色: {len(analysis.characters_appeared)}\n"
            f"      事件: {len(analysis.key_events)}\n"
            f"      冲突: {len(analysis.conflicts)}\n"
            f"      置信度: {deep_analysis.analysis_confidence:.2f}"
        )
        
        return analysis
    
    async def _analyze_volumes(
        self,
        db: Session,
        volumes: List[Volume],
        chapter_analyses: List[ChapterAnalysis],
        progress_callback: Optional[callable] = None
    ) -> List[VolumeAnalysis]:
        """
        第2层：卷级聚合
        
        基于章节分析结果，聚合：
        - 情节弧线
        - 角色发展轨迹
        - 矛盾演变
        """
        logger.info(f"📚 [第2层] 开始卷级聚合: {len(volumes)} 卷")
        
        volume_analyses = []
        
        # 按卷组织章节
        chapter_by_volume = {}
        for chapter_analysis in chapter_analyses:
            # TODO: 根据chapter.volume_id分组
            # 目前简单按顺序分组
            pass
        
        for i, volume in enumerate(volumes):
            logger.info(f"   分析卷 {i+1}/{len(volumes)}: {volume.title}")
            
            # 获取该卷的所有章节分析
            volume_chapters = [
                ca for ca in chapter_analyses
                # TODO: 添加volume_id过滤
            ]
            
            analysis = VolumeAnalysis(
                volume_id=volume.id,
                volume_title=volume.title,
                chapters=[ca.chapter_id for ca in volume_chapters]
            )
            
            # TODO: 使用LLM聚合分析
            # 1. 识别情节弧线
            # 2. 追踪角色发展
            # 3. 分析矛盾演变
            
            volume_analyses.append(analysis)
            
            if progress_callback:
                progress = 50 + int(30 * (i + 1) / len(volumes))
                await progress_callback(progress, f"卷级聚合: {i+1}/{len(volumes)}")
        
        logger.info(f"✅ [第2层] 卷级聚合完成: {len(volume_analyses)} 卷")
        return volume_analyses
    
    async def _analyze_work(
        self,
        db: Session,
        work: Work,
        chapter_analyses: List[ChapterAnalysis],
        volume_analyses: List[VolumeAnalysis],
        progress_callback: Optional[callable] = None
    ) -> WorkAnalysis:
        """
        第3层：作品级理解
        
        基于章节和卷的分析，构建：
        - 整体矛盾体系
        - 角色关系网
        - 世界观
        - 情节线索
        """
        logger.info(f"🌍 [第3层] 开始作品级理解")
        
        analysis = WorkAnalysis(
            work_id=work.id,
            work_title=work.work_name
        )
        
        # TODO: 使用LLM进行整体分析
        # 1. 提取核心矛盾（主线矛盾）
        # 2. 构建矛盾层级（主要/次要/背景矛盾）
        # 3. 识别主要角色和配角
        # 4. 提取世界观设定
        # 5. 追踪情节线索
        
        # 示例：从章节分析中聚合角色
        all_characters = set()
        for ca in chapter_analyses:
            all_characters.update(ca.characters_appeared)
        
        # 简单分类（后续用LLM智能分类）
        analysis.main_characters = list(all_characters)[:5]  # 前5个作为主角
        analysis.supporting_characters = list(all_characters)[5:]
        
        logger.info(f"✅ [第3层] 作品级理解完成")
        logger.info(f"   主要角色: {len(analysis.main_characters)}")
        logger.info(f"   配角: {len(analysis.supporting_characters)}")
        
        return analysis
    
    async def _build_relationship_network(
        self,
        db: Session,
        work_id: str,
        chapter_analyses: List[ChapterAnalysis],
        work_analysis: WorkAnalysis
    ) -> Dict[str, Any]:
        """
        第4层：关系网络构建
        
        构建：
        - 角色关系网（谁和谁有关系）
        - 矛盾关联网（矛盾之间的关系）
        - 情节线索网（情节如何交织）
        """
        logger.info(f"🕸️ [第4层] 构建关系网络")
        
        network = {
            "character_relationships": [],
            "conflict_connections": [],
            "plot_threads": []
        }
        
        # TODO: 使用图算法构建关系网络
        # 1. 角色共现分析 -> 角色关系
        # 2. 矛盾关联分析 -> 矛盾网络
        # 3. 情节线索追踪 -> 情节网络
        
        logger.info(f"✅ [第4层] 关系网络构建完成")
        
        return network


# 单例模式
_analyzer_instance: Optional[LayeredContentAnalyzer] = None


def get_layered_analyzer() -> LayeredContentAnalyzer:
    """获取分层分析器实例"""
    global _analyzer_instance
    if _analyzer_instance is None:
        _analyzer_instance = LayeredContentAnalyzer()
    return _analyzer_instance

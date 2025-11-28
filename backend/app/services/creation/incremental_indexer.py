"""
增量索引引擎

基于索引的增量理解系统，适合小说创作的现实场景。

核心功能：
1. 章节保存时增量索引（内容变更检测）
2. 提取核心元素（角色、矛盾、伏笔、设定）
3. 更新Faiss向量索引和SQLite元数据
4. 更新全局状态索引
5. 创作时基于索引查询（不读取全文）
"""

import logging
import hashlib
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
import asyncio
from sqlalchemy.orm import Session
from sqlalchemy import Column, Integer, String, Text, JSON, DateTime

from app.models import Chapter, Character, Outline, Work, Base

logger = logging.getLogger(__name__)


# ==================== 数据模型 ====================

class ChapterIndexModel(Base):
    """章节索引表"""
    __tablename__ = "chapter_indexes"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    chapter_id = Column(String(6), nullable=False, unique=True, index=True)
    chapter_number = Column(Integer, nullable=False)
    work_id = Column(String(6), nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    
    # 内容哈希（用于检测变更）
    content_hash = Column(String(64), nullable=False)
    
    # 核心元素（JSON格式）
    characters_appeared = Column(JSON, default=list)
    conflicts_progressed = Column(JSON, default=list)
    foreshadowing_planted = Column(JSON, default=list)
    foreshadowing_resolved = Column(JSON, default=list)
    settings_introduced = Column(JSON, default=list)
    key_events = Column(JSON, default=list)
    
    # 情节摘要
    plot_summary = Column(Text)
    
    # 大纲进度
    outline_progress = Column(JSON, default=dict)
    
    # 索引时间
    indexed_at = Column(DateTime, default=datetime.utcnow)
    
    # 向量ID
    vector_id = Column(Integer)


class GlobalIndexModel(Base):
    """全局状态索引表"""
    __tablename__ = "global_indexes"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    work_id = Column(String(6), nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    
    # 大纲进度
    total_chapters = Column(Integer, default=0)
    current_chapter = Column(Integer, default=0)
    outline_stage = Column(String(50), default="开端期")
    
    # 活跃元素（JSON格式）
    active_characters = Column(JSON, default=list)
    active_conflicts = Column(JSON, default=list)
    unresolved_foreshadowing = Column(JSON, default=list)
    introduced_settings = Column(JSON, default=list)
    
    # 更新时间
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


@dataclass
class CoreElements:
    """核心元素"""
    characters: List[str] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)
    foreshadowing_planted: List[str] = field(default_factory=list)
    foreshadowing_resolved: List[str] = field(default_factory=list)
    settings: List[str] = field(default_factory=list)
    key_events: List[str] = field(default_factory=list)
    summary: str = ""


@dataclass
class CreationContext:
    """创作上下文（基于索引）"""
    global_state: Dict
    outline_progress: Dict
    recent_chapters: List[ChapterIndexModel]
    active_characters: List[Dict]
    active_conflicts: List[Dict]
    unresolved_foreshadowing: List[Dict]
    introduced_settings: List[str]


# ==================== 增量索引引擎 ====================

class IncrementalIndexer:
    """
    增量索引引擎
    
    章节保存时增量索引，创作时基于索引查询
    """
    
    def __init__(self, llm_service=None, faiss_service=None):
        self.llm_service = llm_service
        self.faiss_service = faiss_service
    
    async def index_chapter_on_save(
        self,
        chapter: Chapter,
        db: Session
    ) -> None:
        """
        章节保存时的增量索引
        
        只在内容变更时重新索引
        """
        try:
            # 1. 计算内容哈希
            current_hash = hashlib.sha256(chapter.content.encode()).hexdigest()
            
            # 2. 检查是否已索引
            existing_index = db.query(ChapterIndexModel).filter(
                ChapterIndexModel.chapter_id == chapter.id
            ).first()
            
            # 3. 如果内容未变更，跳过
            if existing_index and existing_index.content_hash == current_hash:
                logger.info(f"📦 章节 {chapter.order} 内容未变更，跳过索引")
                return
            
            logger.info(f"🔄 章节 {chapter.order} 内容变更，重新索引")
            
            # 4. 提取核心元素
            core_elements = await self._extract_core_elements(chapter)
            
            # 5. 更新Faiss向量索引
            vector_id = await self._update_faiss_index(chapter, core_elements)
            
            # 6. 获取大纲进度
            outline_progress = await self._get_outline_progress(chapter, db)
            
            # 7. 更新SQLite元数据
            if existing_index:
                # 更新现有索引
                existing_index.content_hash = current_hash
                existing_index.characters_appeared = core_elements.characters
                existing_index.conflicts_progressed = core_elements.conflicts
                existing_index.foreshadowing_planted = core_elements.foreshadowing_planted
                existing_index.foreshadowing_resolved = core_elements.foreshadowing_resolved
                existing_index.settings_introduced = core_elements.settings
                existing_index.key_events = core_elements.key_events
                existing_index.plot_summary = core_elements.summary
                existing_index.outline_progress = outline_progress
                existing_index.indexed_at = datetime.utcnow()
                existing_index.vector_id = vector_id
            else:
                # 创建新索引
                new_index = ChapterIndexModel(
                    chapter_id=chapter.id,
                    chapter_number=chapter.order,
                    work_id=chapter.work_id,
                    user_id=chapter.user_id,
                    content_hash=current_hash,
                    characters_appeared=core_elements.characters,
                    conflicts_progressed=core_elements.conflicts,
                    foreshadowing_planted=core_elements.foreshadowing_planted,
                    foreshadowing_resolved=core_elements.foreshadowing_resolved,
                    settings_introduced=core_elements.settings,
                    key_events=core_elements.key_events,
                    plot_summary=core_elements.summary,
                    outline_progress=outline_progress,
                    indexed_at=datetime.utcnow(),
                    vector_id=vector_id
                )
                db.add(new_index)
            
            db.commit()
            
            # 8. 更新全局状态索引
            await self._update_global_index(chapter.work_id, chapter.user_id, db)
            
            logger.info(f"✅ 章节 {chapter.order} 索引完成")
        
        except Exception as e:
            logger.error(f"❌ 章节索引失败: {str(e)}")
            db.rollback()
    
    async def _extract_core_elements(self, chapter: Chapter) -> CoreElements:
        """
        从章节中提取核心元素
        
        使用LLM提取：
        - 出场角色
        - 推进的矛盾
        - 埋下/回收的伏笔
        - 展开的设定
        - 关键事件
        - 情节摘要
        """
        if not self.llm_service:
            # 降级方案：简单提取
            return CoreElements(
                summary=chapter.content[:300] + "..." if len(chapter.content) > 300 else chapter.content
            )
        
        prompt = f"""
请分析以下章节内容，提取核心元素：

章节：第{chapter.order}章 {chapter.title}
内容：
{chapter.content}

请以JSON格式返回：
{{
    "characters": ["出场的角色名"],
    "conflicts": ["推进的矛盾"],
    "foreshadowing_planted": ["埋下的伏笔"],
    "foreshadowing_resolved": ["回收的伏笔"],
    "settings": ["展开的设定"],
    "key_events": ["关键事件"],
    "summary": "情节摘要（300字以内）"
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            return CoreElements(
                characters=result.get('characters', []),
                conflicts=result.get('conflicts', []),
                foreshadowing_planted=result.get('foreshadowing_planted', []),
                foreshadowing_resolved=result.get('foreshadowing_resolved', []),
                settings=result.get('settings', []),
                key_events=result.get('key_events', []),
                summary=result.get('summary', '')
            )
        
        except Exception as e:
            logger.error(f"提取核心元素失败: {str(e)}")
            
            # 降级方案
            return CoreElements(
                summary=chapter.content[:300] + "..." if len(chapter.content) > 300 else chapter.content
            )
    
    async def _update_faiss_index(
        self,
        chapter: Chapter,
        core_elements: CoreElements
    ) -> Optional[int]:
        """
        更新Faiss向量索引
        
        用于语义搜索相关章节
        """
        if not self.faiss_service:
            return None
        
        try:
            # 生成向量
            text = f"{chapter.title}\n{core_elements.summary}"
            
            # 更新Faiss索引
            vector_id = await self.faiss_service.add_or_update_content(
                content_id=chapter.id,
                content_type="chapter",
                title=chapter.title,
                content=text,
                metadata={
                    "chapter_number": chapter.order,
                    "work_id": chapter.work_id,
                    "user_id": chapter.user_id
                },
                user_id=chapter.user_id
            )
            
            return vector_id
        
        except Exception as e:
            logger.error(f"更新Faiss索引失败: {str(e)}")
            return None
    
    async def _get_outline_progress(
        self,
        chapter: Chapter,
        db: Session
    ) -> Dict:
        """
        获取大纲进度
        
        确定章节在大纲中的位置
        """
        # 获取作品的大纲
        work = db.query(Work).filter(
            Work.id == chapter.work_id,
            Work.user_id == chapter.user_id
        ).first()
        
        if not work or not work.outline_template_id:
            return {
                "stage": "未知",
                "description": f"第{chapter.order}章"
            }
        
        # 获取大纲
        outline = db.query(Outline).filter(
            Outline.id == work.outline_template_id
        ).first()
        
        if not outline or not outline.structure:
            return {
                "stage": "未知",
                "description": f"第{chapter.order}章"
            }
        
        structure = outline.structure
        
        # 查找章节在大纲中的位置
        if 'chapters' in structure:
            for ch in structure['chapters']:
                if ch.get('chapter_number') == chapter.order:
                    return {
                        "stage": ch.get('stage', '未知'),
                        "description": ch.get('summary', ''),
                        "volume": ch.get('volume', 1)
                    }
        
        # 简单判断阶段
        total_chapters = structure.get('total_chapters', 100)
        progress = chapter.order / total_chapters * 100
        
        if progress < 20:
            stage = "开端期"
        elif progress < 60:
            stage = "发展期"
        elif progress < 90:
            stage = "高潮期"
        else:
            stage = "结局期"
        
        return {
            "stage": stage,
            "description": f"第{chapter.order}章"
        }
    
    async def _update_global_index(
        self,
        work_id: str,
        user_id: int,
        db: Session
    ) -> None:
        """
        更新全局状态索引
        
        汇总所有章节的索引，更新全局状态
        """
        # 获取所有章节索引
        all_indexes = db.query(ChapterIndexModel).filter(
            ChapterIndexModel.work_id == work_id,
            ChapterIndexModel.user_id == user_id
        ).order_by(ChapterIndexModel.chapter_number).all()
        
        if not all_indexes:
            return
        
        # 汇总活跃角色
        active_characters = {}
        for idx in all_indexes:
            for char in idx.characters_appeared:
                active_characters[char] = idx.chapter_number
        
        active_characters_list = [
            {"name": name, "last_appearance": chapter_num}
            for name, chapter_num in active_characters.items()
        ]
        
        # 汇总活跃矛盾
        active_conflicts = {}
        for idx in all_indexes:
            for conflict in idx.conflicts_progressed:
                active_conflicts[conflict] = idx.chapter_number
        
        active_conflicts_list = [
            {"name": name, "last_progression": chapter_num, "stage": "进行中"}
            for name, chapter_num in active_conflicts.items()
        ]
        
        # 汇总未回收伏笔
        planted_foreshadowing = {}
        resolved_foreshadowing = set()
        
        for idx in all_indexes:
            for foreshadow in idx.foreshadowing_planted:
                planted_foreshadowing[foreshadow] = idx.chapter_number
            
            for foreshadow in idx.foreshadowing_resolved:
                resolved_foreshadowing.add(foreshadow)
        
        unresolved_foreshadowing = [
            {"content": content, "planted_in": chapter_num}
            for content, chapter_num in planted_foreshadowing.items()
            if content not in resolved_foreshadowing
        ]
        
        # 汇总已展开设定
        introduced_settings = set()
        for idx in all_indexes:
            introduced_settings.update(idx.settings_introduced)
        
        # 确定当前阶段
        last_index = all_indexes[-1]
        outline_stage = last_index.outline_progress.get('stage', '开端期')
        
        # 更新或创建全局索引
        global_index = db.query(GlobalIndexModel).filter(
            GlobalIndexModel.work_id == work_id,
            GlobalIndexModel.user_id == user_id
        ).first()
        
        if global_index:
            # 更新现有索引
            global_index.total_chapters = len(all_indexes)
            global_index.current_chapter = last_index.chapter_number
            global_index.outline_stage = outline_stage
            global_index.active_characters = active_characters_list
            global_index.active_conflicts = active_conflicts_list
            global_index.unresolved_foreshadowing = unresolved_foreshadowing
            global_index.introduced_settings = list(introduced_settings)
            global_index.updated_at = datetime.utcnow()
        else:
            # 创建新索引
            new_global_index = GlobalIndexModel(
                work_id=work_id,
                user_id=user_id,
                total_chapters=len(all_indexes),
                current_chapter=last_index.chapter_number,
                outline_stage=outline_stage,
                active_characters=active_characters_list,
                active_conflicts=active_conflicts_list,
                unresolved_foreshadowing=unresolved_foreshadowing,
                introduced_settings=list(introduced_settings),
                updated_at=datetime.utcnow()
            )
            db.add(new_global_index)
        
        db.commit()
    
    async def collect_context_from_index(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> CreationContext:
        """
        基于索引收集创作上下文
        
        不读取全文，只查询索引
        """
        logger.info(f"📚 基于索引收集上下文: 第{chapter_number}章")
        
        # 1. 获取全局状态索引
        global_index = db.query(GlobalIndexModel).filter(
            GlobalIndexModel.work_id == work_id,
            GlobalIndexModel.user_id == user_id
        ).first()
        
        global_state = {
            "total_chapters": global_index.total_chapters if global_index else 0,
            "current_stage": global_index.outline_stage if global_index else "开端期"
        }
        
        # 2. 获取前3章的索引
        recent_chapters = db.query(ChapterIndexModel).filter(
            ChapterIndexModel.work_id == work_id,
            ChapterIndexModel.user_id == user_id,
            ChapterIndexModel.chapter_number < chapter_number
        ).order_by(ChapterIndexModel.chapter_number.desc()).limit(3).all()
        
        # 3. 获取当前大纲进度
        outline_progress = await self._get_current_outline_progress(
            work_id, chapter_number, user_id, db
        )
        
        # 4. 获取活跃元素
        active_characters = global_index.active_characters if global_index else []
        active_conflicts = global_index.active_conflicts if global_index else []
        unresolved_foreshadowing = global_index.unresolved_foreshadowing if global_index else []
        introduced_settings = global_index.introduced_settings if global_index else []
        
        return CreationContext(
            global_state=global_state,
            outline_progress=outline_progress,
            recent_chapters=recent_chapters,
            active_characters=active_characters,
            active_conflicts=active_conflicts,
            unresolved_foreshadowing=unresolved_foreshadowing,
            introduced_settings=introduced_settings
        )
    
    async def _get_current_outline_progress(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> Dict:
        """获取当前章节的大纲进度"""
        # 获取作品的大纲
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        if not work or not work.outline_template_id:
            return {
                "description": f"第{chapter_number}章",
                "current_chapter_outline": ""
            }
        
        # 获取大纲
        outline = db.query(Outline).filter(
            Outline.id == work.outline_template_id
        ).first()
        
        if not outline or not outline.structure:
            return {
                "description": f"第{chapter_number}章",
                "current_chapter_outline": ""
            }
        
        structure = outline.structure
        
        # 查找当前章节的大纲
        if 'chapters' in structure:
            for ch in structure['chapters']:
                if ch.get('chapter_number') == chapter_number:
                    return {
                        "description": f"第{chapter_number}章：{ch.get('title', '')}",
                        "current_chapter_outline": ch.get('summary', '')
                    }
        
        return {
            "description": f"第{chapter_number}章",
            "current_chapter_outline": ""
        }


# ==================== 全局实例 ====================

_incremental_indexer: Optional[IncrementalIndexer] = None


def get_incremental_indexer(llm_service=None, faiss_service=None) -> IncrementalIndexer:
    """获取增量索引器实例"""
    global _incremental_indexer
    
    if _incremental_indexer is None:
        _incremental_indexer = IncrementalIndexer(llm_service, faiss_service)
    
    return _incremental_indexer

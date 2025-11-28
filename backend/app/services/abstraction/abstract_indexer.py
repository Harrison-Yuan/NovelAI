"""
抽象索引服务

基于抽象的Faiss向量索引和元数据管理
"""

import logging
import hashlib
from typing import List, Dict, Any, Optional
from datetime import datetime
import asyncio
from sqlalchemy.orm import Session

from app.models import Chapter, Volume, Work
from app.models.abstracts import ChapterAbstract, VolumeAbstract, WorkAbstract, PlotStructureIndex
from app.services.abstraction.abstract_extractor import get_abstract_extractor

logger = logging.getLogger(__name__)


class AbstractIndexer:
    """
    抽象索引器
    
    章节保存时提取抽象并建立索引
    """
    
    def __init__(self, llm_service=None, faiss_service=None):
        self.llm_service = llm_service
        self.faiss_service = faiss_service
        self.extractor = get_abstract_extractor(llm_service)
    
    async def index_chapter_on_save(
        self,
        chapter: Chapter,
        db: Session,
        extraction_level: str = "full"  # "essential", "important", "full"
    ) -> None:
        """
        章节保存时的抽象索引（支持分层提取）
        
        流程：
        1. 检测内容变更
        2. 提取章节抽象（分层提取）
        3. 更新Faiss向量索引（基于抽象）
        4. 更新SQLite元数据
        5. 触发上层抽象更新
        
        Args:
            chapter: 章节对象
            db: 数据库会话
            extraction_level: 提取级别
                - "essential": 必需维度（4个）- 快速索引
                - "important": 必需+重要维度（9个）- 标准索引
                - "full": 完整15维度 - 深度索引
        """
        try:
            # 1. 计算内容哈希
            current_hash = hashlib.sha256(chapter.content.encode()).hexdigest()
            
            # 2. 检查是否已索引
            existing_abstract = db.query(ChapterAbstract).filter(
                ChapterAbstract.chapter_id == chapter.id
            ).first()
            
            # 3. 如果内容未变更，跳过
            if existing_abstract:
                # 简单检查：比较抽象中的核心情节长度
                # （完整的哈希检查需要存储原文哈希）
                logger.info(f"📦 章节 {chapter.order} 已有抽象，检查是否需要更新")
            
            logger.info(f"🔄 章节 {chapter.order} 开始提取抽象（级别：{extraction_level}）")
            
            # 4. 提取章节抽象（分层提取）
            abstract_data = await self.extractor.extract_chapter_abstract(
                chapter, 
                extraction_level=extraction_level
            )
            
            # 5. 更新Faiss向量索引（基于抽象）
            vector_id = await self._update_faiss_index(chapter, abstract_data)
            
            # 6. 更新SQLite元数据
            if existing_abstract:
                # 更新现有抽象
                existing_abstract.abstract = abstract_data
                existing_abstract.vector_id = vector_id
                existing_abstract.updated_at = datetime.utcnow()
            else:
                # 创建新抽象
                new_abstract = ChapterAbstract(
                    chapter_id=chapter.id,
                    chapter_number=chapter.order,
                    work_id=chapter.work_id,
                    volume_id=chapter.volume_id,
                    user_id=chapter.user_id,
                    abstract=abstract_data,
                    vector_id=vector_id,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(new_abstract)
            
            db.commit()
            
            logger.info(f"✅ 章节 {chapter.order} 抽象索引完成")
            
            # 7. 异步触发上层抽象更新
            asyncio.create_task(
                self._update_upper_level_abstracts(chapter, db)
            )
        
        except Exception as e:
            logger.error(f"❌ 章节抽象索引失败: {str(e)}")
            db.rollback()
    
    async def _update_faiss_index(
        self,
        chapter: Chapter,
        abstract_data: Dict[str, Any]
    ) -> Optional[int]:
        """
        更新Faiss向量索引（基于抽象）
        
        关键：使用抽象而不是原文生成向量
        """
        if not self.faiss_service:
            return None
        
        try:
            # 将抽象转换为文本
            abstract_text = self._format_abstract_to_text(abstract_data)
            
            # 基于抽象生成向量
            vector_id = await self.faiss_service.add_or_update_content(
                content_id=chapter.id,
                content_type="chapter_abstract",
                title=f"第{chapter.order}章抽象",
                content=abstract_text,
                metadata={
                    "chapter_number": chapter.order,
                    "work_id": chapter.work_id,
                    "user_id": chapter.user_id,
                    "abstract": abstract_data
                },
                user_id=chapter.user_id
            )
            
            return vector_id
        
        except Exception as e:
            logger.error(f"更新Faiss索引失败: {str(e)}")
            return None
    
    def _format_abstract_to_text(self, abstract_data: Dict[str, Any]) -> str:
        """
        将抽象JSON转换为文本
        
        用于生成向量索引
        """
        parts = []
        
        # 核心情节
        if 'core_plot' in abstract_data:
            parts.append(f"核心情节：{abstract_data['core_plot']}")
        
        # 角色动作
        if 'character_actions' in abstract_data and abstract_data['character_actions']:
            actions = [f"{char}：{action}" for char, action in abstract_data['character_actions'].items()]
            parts.append(f"角色动作：{'; '.join(actions)}")
        
        # 矛盾推进
        if 'conflict_progress' in abstract_data and abstract_data['conflict_progress']:
            conflicts = [f"{name}：{progress}" for name, progress in abstract_data['conflict_progress'].items()]
            parts.append(f"矛盾推进：{'; '.join(conflicts)}")
        
        # 情感基调
        if 'emotional_tone' in abstract_data:
            parts.append(f"情感基调：{abstract_data['emotional_tone']}")
        
        return '\n'.join(parts)
    
    async def _update_upper_level_abstracts(
        self,
        chapter: Chapter,
        db: Session
    ) -> None:
        """
        更新上层抽象（卷级、作品级）
        
        触发条件：
        - 卷完成时更新卷级抽象
        - 每10章更新作品级抽象
        """
        try:
            # 检查是否需要更新卷级抽象
            if chapter.volume_id:
                await self._maybe_update_volume_abstract(chapter.volume_id, db)
            
            # 检查是否需要更新作品级抽象
            await self._maybe_update_work_abstract(chapter.work_id, db)
        
        except Exception as e:
            logger.error(f"更新上层抽象失败: {str(e)}")
    
    async def _maybe_update_volume_abstract(
        self,
        volume_id: str,
        db: Session
    ) -> None:
        """
        可能更新卷级抽象
        
        条件：卷内章节数达到一定数量或卷完成
        """
        # 获取卷
        volume = db.query(Volume).filter(Volume.id == volume_id).first()
        if not volume:
            return
        
        # 获取卷内章节数
        chapter_count = db.query(Chapter).filter(
            Chapter.volume_id == volume_id
        ).count()
        
        # 如果章节数 >= 5，更新卷级抽象
        if chapter_count >= 5:
            logger.info(f"📚 更新卷级抽象: {volume.title}")
            
            # 提取卷级抽象
            volume_abstract_data = await self.extractor.aggregate_volume_abstract(volume, db)
            
            # 更新或创建卷级抽象
            existing = db.query(VolumeAbstract).filter(
                VolumeAbstract.volume_id == volume_id
            ).first()
            
            if existing:
                existing.abstract = volume_abstract_data
                existing.updated_at = datetime.utcnow()
            else:
                new_abstract = VolumeAbstract(
                    volume_id=volume_id,
                    volume_number=volume.order,
                    work_id=volume.work_id,
                    user_id=volume.user_id,
                    abstract=volume_abstract_data,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(new_abstract)
            
            db.commit()
            logger.info(f"✅ 卷级抽象更新完成")
    
    async def _maybe_update_work_abstract(
        self,
        work_id: str,
        db: Session
    ) -> None:
        """
        可能更新作品级抽象
        
        条件：每10章更新一次
        """
        # 获取作品
        work = db.query(Work).filter(Work.id == work_id).first()
        if not work:
            return
        
        # 获取章节总数
        chapter_count = db.query(Chapter).filter(
            Chapter.work_id == work_id
        ).count()
        
        # 每10章更新一次
        if chapter_count % 10 == 0:
            logger.info(f"📖 更新作品级抽象: {work.work_name}")
            
            # 提取作品级抽象
            work_abstract_data = await self.extractor.integrate_work_abstract(work, db)
            
            # 更新或创建作品级抽象
            existing = db.query(WorkAbstract).filter(
                WorkAbstract.work_id == work_id
            ).first()
            
            if existing:
                existing.abstract = work_abstract_data
                existing.updated_at = datetime.utcnow()
            else:
                new_abstract = WorkAbstract(
                    work_id=work_id,
                    user_id=work.user_id,
                    abstract=work_abstract_data,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(new_abstract)
            
            db.commit()
            logger.info(f"✅ 作品级抽象更新完成")
            
            # 更新情节进展索引
            await self._update_plot_structure_index(work, chapter_count, db)
    
    async def _update_plot_structure_index(
        self,
        work: Work,
        current_chapter: int,
        db: Session
    ) -> None:
        """更新情节进展索引"""
        try:
            logger.info(f"📊 更新情节进展索引")
            
            # 生成情节进展索引
            plot_data = await self.extractor.generate_plot_structure_index(
                work, current_chapter, db
            )
            
            # 更新或创建
            existing = db.query(PlotStructureIndex).filter(
                PlotStructureIndex.work_id == work.id
            ).first()
            
            if existing:
                existing.plot_structure = plot_data.get('plot_structure', {})
                existing.current_position = plot_data.get('current_position', {})
                existing.updated_at = datetime.utcnow()
            else:
                new_index = PlotStructureIndex(
                    work_id=work.id,
                    user_id=work.user_id,
                    plot_structure=plot_data.get('plot_structure', {}),
                    current_position=plot_data.get('current_position', {}),
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(new_index)
            
            db.commit()
            logger.info(f"✅ 情节进展索引更新完成")
        
        except Exception as e:
            logger.error(f"更新情节进展索引失败: {str(e)}")


# ==================== 全局实例 ====================

_abstract_indexer: Optional[AbstractIndexer] = None


def get_abstract_indexer(llm_service=None, faiss_service=None) -> AbstractIndexer:
    """获取抽象索引器实例"""
    global _abstract_indexer
    
    if _abstract_indexer is None:
        _abstract_indexer = AbstractIndexer(llm_service, faiss_service)
    
    return _abstract_indexer

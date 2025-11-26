"""
小说项目全局索引器（Cursor 级别）

设计理念：
- 模仿 Cursor 对代码项目的索引方式
- 索引小说项目的所有结构化信息
- 支持 AI 创作时的快速上下文检索

索引内容：
1. 作品级：大纲、主题、风格、世界观
2. 角色级：角色设定、关系网、性格、经历
3. 情节级：矛盾冲突、情节线、伏笔、转折
4. 章节级：章节内容、概览、细纲、关键事件
5. 关系级：角色关系、情节关联、章节依赖

索引策略：
- 分层索引：作品 → 卷 → 章节 → 段落
- 语义索引：使用向量表示语义信息
- 结构索引：保留层级和关系信息
- 增量更新：内容变更时自动更新
"""
import asyncio
import hashlib
import json
from typing import Dict, List, Optional, Any, Set
from datetime import datetime
from sqlalchemy.orm import Session
from dataclasses import dataclass, asdict

from app.core.logging_config import get_logger
from app.models import Work, Volume, Chapter, Character, Conflict, Plot
from app.services.search.faiss_local_search import FaissLocalSearch
from app.services.search.openai_embedding_service import get_openai_embedding_service

logger = get_logger(__name__)


@dataclass
class IndexEntry:
    """索引条目"""
    entry_id: str           # 条目ID
    entry_type: str         # 类型：work/volume/chapter/character/conflict/plot
    work_id: str           # 所属作品ID
    user_id: int           # 所属用户ID
    title: str             # 标题
    content: str           # 内容（用于生成向量）
    metadata: Dict[str, Any]  # 元数据
    vector: Optional[List[float]] = None  # 向量
    created_at: str = ""   # 创建时间
    updated_at: str = ""   # 更新时间


class NovelProjectIndexer:
    """小说项目全局索引器"""
    
    def __init__(self, faiss_search: FaissLocalSearch):
        self.faiss_search = faiss_search
        self.embedding_service = None
        
        # 索引缓存（按作品组织）
        self.work_indexes: Dict[str, Dict[str, IndexEntry]] = {}
        
        # 更新队列
        self.update_queue: asyncio.Queue = asyncio.Queue()
        self._update_task: Optional[asyncio.Task] = None
    
    async def initialize(self):
        """初始化索引器"""
        try:
            self.embedding_service = await get_openai_embedding_service()
            
            # 启动异步更新任务
            self._update_task = asyncio.create_task(self._process_update_queue())
            
            logger.info("✅ 小说项目索引器已初始化")
            
        except Exception as e:
            logger.error(f"索引器初始化失败: {str(e)}")
            raise
    
    async def index_work_full(
        self,
        db: Session,
        work_id: str,
        force_rebuild: bool = False
    ) -> Dict[str, Any]:
        """
        完整索引作品（Cursor 级别）
        
        索引内容：
        1. 作品元信息（大纲、主题、风格）
        2. 所有角色（设定、关系、性格）
        3. 所有矛盾冲突（类型、状态、相关角色）
        4. 所有情节线（发展、转折、伏笔）
        5. 所有章节（内容、概览、细纲）
        6. 关系网络（角色关系、情节关联）
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            force_rebuild: 是否强制重建
            
        Returns:
            索引统计信息
        """
        try:
            logger.info(f"📚 开始完整索引作品: {work_id}")
            
            stats = {
                'work_id': work_id,
                'indexed_entries': 0,
                'work_info': 0,
                'characters': 0,
                'conflicts': 0,
                'plots': 0,
                'volumes': 0,
                'chapters': 0,
                'relationships': 0
            }
            
            # 初始化作品索引
            if work_id not in self.work_indexes:
                self.work_indexes[work_id] = {}
            
            # 1. 索引作品元信息
            work_entries = await self._index_work_metadata(db, work_id)
            stats['work_info'] = len(work_entries)
            stats['indexed_entries'] += len(work_entries)
            
            # 2. 索引角色
            character_entries = await self._index_characters(db, work_id)
            stats['characters'] = len(character_entries)
            stats['indexed_entries'] += len(character_entries)
            
            # 3. 索引矛盾冲突
            conflict_entries = await self._index_conflicts(db, work_id)
            stats['conflicts'] = len(conflict_entries)
            stats['indexed_entries'] += len(conflict_entries)
            
            # 4. 索引情节线
            plot_entries = await self._index_plots(db, work_id)
            stats['plots'] = len(plot_entries)
            stats['indexed_entries'] += len(plot_entries)
            
            # 5. 索引卷和章节
            volume_entries, chapter_entries = await self._index_volumes_and_chapters(db, work_id)
            stats['volumes'] = len(volume_entries)
            stats['chapters'] = len(chapter_entries)
            stats['indexed_entries'] += len(volume_entries) + len(chapter_entries)
            
            # 6. 索引关系网络
            relationship_entries = await self._index_relationships(db, work_id)
            stats['relationships'] = len(relationship_entries)
            stats['indexed_entries'] += len(relationship_entries)
            
            logger.info(
                f"✅ 作品索引完成: {work_id}\n"
                f"   作品信息: {stats['work_info']} 条\n"
                f"   角色: {stats['characters']} 个\n"
                f"   矛盾冲突: {stats['conflicts']} 个\n"
                f"   情节线: {stats['plots']} 条\n"
                f"   卷: {stats['volumes']} 个\n"
                f"   章节: {stats['chapters']} 个\n"
                f"   关系: {stats['relationships']} 条\n"
                f"   总计: {stats['indexed_entries']} 条索引"
            )
            
            return stats
            
        except Exception as e:
            logger.error(f"完整索引作品失败 {work_id}: {str(e)}", exc_info=True)
            return {}
    
    async def _index_work_metadata(
        self,
        db: Session,
        work_id: str
    ) -> List[IndexEntry]:
        """
        索引作品元信息
        
        包括：
        - 作品基本信息（标题、类型、风格）
        - 核心主题和卖点
        - 世界观设定
        - 大纲结构
        """
        entries = []
        
        try:
            work = db.query(Work).filter(Work.id == work_id).first()
            if not work:
                return entries
            
            # 1. 作品基本信息
            basic_info_content = f"""
作品名称：{work.work_name}
类型：{work.novel_genre}
风格：{work.writing_style}
核心卖点：{work.core_selling_point or '未设置'}
目标读者：{work.target_audience or '未设置'}
主角原型：{work.protagonist_archetype or '未设置'}
核心主题：{work.core_theme or '未设置'}
            """.strip()
            
            entry = IndexEntry(
                entry_id=f"work_basic_{work_id}",
                entry_type="work_basic",
                work_id=work_id,
                user_id=work.user_id,
                title=f"{work.work_name} - 基本信息",
                content=basic_info_content,
                metadata={
                    'genre': work.novel_genre,
                    'style': work.writing_style,
                    'selling_point': work.core_selling_point,
                    'audience': work.target_audience,
                    'protagonist': work.protagonist_archetype,
                    'theme': work.core_theme
                },
                created_at=work.created_at.isoformat() if work.created_at else "",
                updated_at=work.updated_at.isoformat() if work.updated_at else ""
            )
            
            # 生成向量
            entry.vector = await self._get_embedding(entry.content)
            entries.append(entry)
            
            # 保存到缓存
            self.work_indexes[work_id][entry.entry_id] = entry
            
            # 2. 世界观设定
            if hasattr(work, 'worldbuilding') and work.worldbuilding:
                wb = work.worldbuilding
                worldbuilding_content = f"""
世界观设定：
世界类型：{wb.world_type or '未设置'}
时代背景：{wb.era_background or '未设置'}
地理环境：{wb.geography or '未设置'}
社会结构：{wb.social_structure or '未设置'}
权力体系：{wb.power_system or '未设置'}
文化特色：{wb.cultural_features or '未设置'}
                """.strip()
                
                wb_entry = IndexEntry(
                    entry_id=f"work_worldbuilding_{work_id}",
                    entry_type="work_worldbuilding",
                    work_id=work_id,
                    user_id=work.user_id,
                    title=f"{work.work_name} - 世界观",
                    content=worldbuilding_content,
                    metadata={
                        'world_type': wb.world_type,
                        'era': wb.era_background,
                        'geography': wb.geography,
                        'social_structure': wb.social_structure,
                        'power_system': wb.power_system
                    }
                )
                
                wb_entry.vector = await self._get_embedding(wb_entry.content)
                entries.append(wb_entry)
                self.work_indexes[work_id][wb_entry.entry_id] = wb_entry
            
            logger.debug(f"   索引作品元信息: {len(entries)} 条")
            return entries
            
        except Exception as e:
            logger.error(f"索引作品元信息失败: {str(e)}")
            return entries
    
    async def _index_characters(
        self,
        db: Session,
        work_id: str
    ) -> List[IndexEntry]:
        """
        索引角色
        
        包括：
        - 角色基本信息（姓名、性别、年龄）
        - 角色设定（性格、背景、目标）
        - 角色能力和特点
        - 角色关系
        """
        entries = []
        
        try:
            characters = db.query(Character).filter(
                Character.work_id == work_id
            ).all()
            
            for character in characters:
                content = f"""
角色名称：{character.name}
性别：{character.gender or '未设置'}
年龄：{character.age or '未设置'}
身份：{character.identity or '未设置'}
性格特点：{character.personality or '未设置'}
背景故事：{character.background or '未设置'}
目标动机：{character.goals or '未设置'}
能力特长：{character.abilities or '未设置'}
外貌描述：{character.appearance or '未设置'}
                """.strip()
                
                entry = IndexEntry(
                    entry_id=f"character_{character.id}",
                    entry_type="character",
                    work_id=work_id,
                    user_id=character.user_id,
                    title=f"角色 - {character.name}",
                    content=content,
                    metadata={
                        'character_id': character.id,
                        'name': character.name,
                        'gender': character.gender,
                        'age': character.age,
                        'identity': character.identity,
                        'category_id': character.category_id
                    }
                )
                
                entry.vector = await self._get_embedding(entry.content)
                entries.append(entry)
                self.work_indexes[work_id][entry.entry_id] = entry
            
            logger.debug(f"   索引角色: {len(entries)} 个")
            return entries
            
        except Exception as e:
            logger.error(f"索引角色失败: {str(e)}")
            return entries
    
    async def _index_conflicts(
        self,
        db: Session,
        work_id: str
    ) -> List[IndexEntry]:
        """
        索引矛盾冲突
        
        包括：
        - 冲突类型和级别
        - 涉及角色
        - 冲突描述和发展
        - 解决方案
        """
        entries = []
        
        try:
            conflicts = db.query(Conflict).filter(
                Conflict.work_id == work_id
            ).all()
            
            for conflict in conflicts:
                content = f"""
矛盾冲突：{conflict.title}
类型：{conflict.conflict_type or '未设置'}
级别：{conflict.level or '未设置'}
状态：{conflict.status or '未设置'}
描述：{conflict.description or '未设置'}
涉及角色：{conflict.involved_characters or '未设置'}
触发条件：{conflict.trigger_condition or '未设置'}
发展过程：{conflict.development or '未设置'}
解决方案：{conflict.resolution or '未设置'}
                """.strip()
                
                entry = IndexEntry(
                    entry_id=f"conflict_{conflict.id}",
                    entry_type="conflict",
                    work_id=work_id,
                    user_id=conflict.user_id,
                    title=f"冲突 - {conflict.title}",
                    content=content,
                    metadata={
                        'conflict_id': conflict.id,
                        'type': conflict.conflict_type,
                        'level': conflict.level,
                        'status': conflict.status,
                        'involved_characters': conflict.involved_characters
                    }
                )
                
                entry.vector = await self._get_embedding(entry.content)
                entries.append(entry)
                self.work_indexes[work_id][entry.entry_id] = entry
            
            logger.debug(f"   索引矛盾冲突: {len(entries)} 个")
            return entries
            
        except Exception as e:
            logger.error(f"索引矛盾冲突失败: {str(e)}")
            return entries
    
    async def _index_plots(
        self,
        db: Session,
        work_id: str
    ) -> List[IndexEntry]:
        """
        索引情节线
        
        包括：
        - 情节类型和状态
        - 情节描述和发展
        - 关键事件和转折
        - 相关角色和章节
        """
        entries = []
        
        try:
            plots = db.query(Plot).filter(
                Plot.work_id == work_id
            ).all()
            
            for plot in plots:
                content = f"""
情节线：{plot.title}
类型：{plot.plot_type or '未设置'}
状态：{plot.status or '未设置'}
描述：{plot.description or '未设置'}
关键事件：{plot.key_events or '未设置'}
转折点：{plot.turning_points or '未设置'}
相关角色：{plot.related_characters or '未设置'}
相关章节：{plot.related_chapters or '未设置'}
                """.strip()
                
                entry = IndexEntry(
                    entry_id=f"plot_{plot.id}",
                    entry_type="plot",
                    work_id=work_id,
                    user_id=plot.user_id,
                    title=f"情节 - {plot.title}",
                    content=content,
                    metadata={
                        'plot_id': plot.id,
                        'type': plot.plot_type,
                        'status': plot.status,
                        'related_characters': plot.related_characters,
                        'related_chapters': plot.related_chapters
                    }
                )
                
                entry.vector = await self._get_embedding(entry.content)
                entries.append(entry)
                self.work_indexes[work_id][entry.entry_id] = entry
            
            logger.debug(f"   索引情节线: {len(entries)} 条")
            return entries
            
        except Exception as e:
            logger.error(f"索引情节线失败: {str(e)}")
            return entries
    
    async def _index_volumes_and_chapters(
        self,
        db: Session,
        work_id: str
    ) -> tuple[List[IndexEntry], List[IndexEntry]]:
        """
        索引卷和章节
        
        包括：
        - 卷的标题和概述
        - 章节标题和内容
        - 章节概览（AI生成）
        - 章节细纲
        - 关键事件和角色出场
        """
        volume_entries = []
        chapter_entries = []
        
        try:
            volumes = db.query(Volume).filter(
                Volume.work_id == work_id
            ).order_by(Volume.order).all()
            
            for volume in volumes:
                # 索引卷
                volume_content = f"""
卷标题：{volume.title}
卷序号：第{volume.order}卷
                """.strip()
                
                volume_entry = IndexEntry(
                    entry_id=f"volume_{volume.id}",
                    entry_type="volume",
                    work_id=work_id,
                    user_id=volume.user_id,
                    title=f"卷 - {volume.title}",
                    content=volume_content,
                    metadata={
                        'volume_id': volume.id,
                        'order': volume.order
                    }
                )
                
                volume_entry.vector = await self._get_embedding(volume_entry.content)
                volume_entries.append(volume_entry)
                self.work_indexes[work_id][volume_entry.entry_id] = volume_entry
                
                # 索引该卷的所有章节
                chapters = db.query(Chapter).filter(
                    Chapter.volume_id == volume.id
                ).order_by(Chapter.order).all()
                
                for chapter in chapters:
                    # 章节内容（截取前1000字作为概览）
                    content_preview = (chapter.content or "")[:1000]
                    
                    chapter_content = f"""
章节标题：{chapter.title}
所属卷：{volume.title}
章节序号：第{chapter.order}章
字数：{chapter.word_count or 0}字
内容概览：{content_preview}
                    """.strip()
                    
                    chapter_entry = IndexEntry(
                        entry_id=f"chapter_{chapter.id}",
                        entry_type="chapter",
                        work_id=work_id,
                        user_id=chapter.user_id,
                        title=f"章节 - {chapter.title}",
                        content=chapter_content,
                        metadata={
                            'chapter_id': chapter.id,
                            'volume_id': volume.id,
                            'order': chapter.order,
                            'word_count': chapter.word_count,
                            'full_content': chapter.content  # 保存完整内容
                        }
                    )
                    
                    chapter_entry.vector = await self._get_embedding(chapter_entry.content)
                    chapter_entries.append(chapter_entry)
                    self.work_indexes[work_id][chapter_entry.entry_id] = chapter_entry
            
            logger.debug(f"   索引卷: {len(volume_entries)} 个")
            logger.debug(f"   索引章节: {len(chapter_entries)} 个")
            return volume_entries, chapter_entries
            
        except Exception as e:
            logger.error(f"索引卷和章节失败: {str(e)}")
            return volume_entries, chapter_entries
    
    async def _index_relationships(
        self,
        db: Session,
        work_id: str
    ) -> List[IndexEntry]:
        """
        索引关系网络
        
        包括：
        - 角色关系（亲属、朋友、敌对）
        - 情节关联（主线、支线、伏笔）
        - 章节依赖（前后关联、回忆、伏笔）
        """
        entries = []
        
        try:
            # TODO: 实现角色关系索引
            # 从 character_relationships 表获取关系数据
            
            logger.debug(f"   索引关系网络: {len(entries)} 条")
            return entries
            
        except Exception as e:
            logger.error(f"索引关系网络失败: {str(e)}")
            return entries
    
    async def search_context(
        self,
        work_id: str,
        query: str,
        context_types: Optional[List[str]] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        搜索上下文（用于 AI 创作）
        
        Args:
            work_id: 作品ID
            query: 搜索查询
            context_types: 上下文类型过滤（character/conflict/plot/chapter等）
            limit: 返回数量
            
        Returns:
            相关上下文列表
        """
        try:
            if work_id not in self.work_indexes:
                logger.warning(f"作品 {work_id} 未索引")
                return []
            
            # 生成查询向量
            query_vector = await self._get_embedding(query)
            if not query_vector:
                return []
            
            # 计算相似度
            results = []
            for entry_id, entry in self.work_indexes[work_id].items():
                # 类型过滤
                if context_types and entry.entry_type not in context_types:
                    continue
                
                if not entry.vector:
                    continue
                
                # 计算余弦相似度
                similarity = self._cosine_similarity(query_vector, entry.vector)
                
                results.append({
                    'entry_id': entry.entry_id,
                    'entry_type': entry.entry_type,
                    'title': entry.title,
                    'content': entry.content,
                    'metadata': entry.metadata,
                    'similarity': similarity
                })
            
            # 按相似度排序
            results.sort(key=lambda x: x['similarity'], reverse=True)
            
            # 限制返回数量
            results = results[:limit]
            
            logger.info(f"🔍 搜索上下文完成: '{query}', 找到 {len(results)} 条")
            return results
            
        except Exception as e:
            logger.error(f"搜索上下文失败: {str(e)}", exc_info=True)
            return []
    
    async def get_chapter_context(
        self,
        work_id: str,
        chapter_id: str,
        context_window: int = 3
    ) -> Dict[str, Any]:
        """
        获取章节上下文（用于续写）
        
        Args:
            work_id: 作品ID
            chapter_id: 当前章节ID
            context_window: 上下文窗口（前后N章）
            
        Returns:
            章节上下文信息
        """
        try:
            if work_id not in self.work_indexes:
                return {}
            
            # 获取当前章节
            current_entry = self.work_indexes[work_id].get(f"chapter_{chapter_id}")
            if not current_entry:
                return {}
            
            current_order = current_entry.metadata.get('order', 0)
            
            # 获取前后章节
            prev_chapters = []
            next_chapters = []
            
            for entry_id, entry in self.work_indexes[work_id].items():
                if entry.entry_type != 'chapter':
                    continue
                
                order = entry.metadata.get('order', 0)
                
                if order < current_order and order >= current_order - context_window:
                    prev_chapters.append(entry)
                elif order > current_order and order <= current_order + context_window:
                    next_chapters.append(entry)
            
            # 排序
            prev_chapters.sort(key=lambda x: x.metadata.get('order', 0))
            next_chapters.sort(key=lambda x: x.metadata.get('order', 0))
            
            return {
                'current_chapter': asdict(current_entry),
                'prev_chapters': [asdict(e) for e in prev_chapters],
                'next_chapters': [asdict(e) for e in next_chapters]
            }
            
        except Exception as e:
            logger.error(f"获取章节上下文失败: {str(e)}")
            return {}
    
    async def _get_embedding(self, text: str) -> Optional[List[float]]:
        """获取文本嵌入向量"""
        try:
            if not self.embedding_service:
                return None
            
            vector = await self.embedding_service.get_embedding(text)
            return vector
            
        except Exception as e:
            logger.debug(f"获取嵌入向量失败: {str(e)}")
            return None
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """计算余弦相似度"""
        import numpy as np
        
        vec1_np = np.array(vec1)
        vec2_np = np.array(vec2)
        
        dot_product = np.dot(vec1_np, vec2_np)
        norm1 = np.linalg.norm(vec1_np)
        norm2 = np.linalg.norm(vec2_np)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return float(dot_product / (norm1 * norm2))
    
    async def _process_update_queue(self):
        """处理更新队列"""
        while True:
            try:
                await asyncio.sleep(1)
                # TODO: 实现增量更新逻辑
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"处理更新队列失败: {str(e)}")
    
    async def close(self):
        """关闭索引器"""
        try:
            if self._update_task:
                self._update_task.cancel()
                try:
                    await self._update_task
                except asyncio.CancelledError:
                    pass
            
            logger.info("小说项目索引器已关闭")
            
        except Exception as e:
            logger.error(f"关闭索引器失败: {str(e)}")


# 全局实例
_novel_project_indexer: Optional[NovelProjectIndexer] = None


async def get_novel_project_indexer(
    faiss_search: FaissLocalSearch
) -> NovelProjectIndexer:
    """获取小说项目索引器实例"""
    global _novel_project_indexer
    
    if _novel_project_indexer is None:
        _novel_project_indexer = NovelProjectIndexer(faiss_search)
        await _novel_project_indexer.initialize()
    
    return _novel_project_indexer

"""
统一索引协调器

职责：
1. 协调三个索引服务的工作
2. 根据用户操作触发相应的索引任务
3. 确保索引的一致性和完整性

三个索引服务：
- WorkIndexBuilder: 构建作品结构索引（存储在数据库）
- NovelProjectIndexer: 构建向量索引（用于AI检索）
- CursorLikeIndexer: 实时章节索引（内容变更检测）
"""

import asyncio
from typing import Dict, Any, Optional
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.services.search.work_index_builder import get_work_index_builder
from app.services.search.novel_project_indexer import get_novel_project_indexer
from app.services.search.cursor_like_indexer import get_cursor_like_indexer
from app.services.search.faiss_local_search import get_faiss_search

logger = get_logger(__name__)


class UnifiedIndexCoordinator:
    """统一索引协调器"""
    
    def __init__(self):
        # 核心索引服务
        self.work_index_builder = None
        self.novel_project_indexer = None
        self.cursor_like_indexer = None
        self.faiss_search = None
        
        # 专项索引服务
        self.character_index = None
        self.relationship_index = None
        self.worldbuilding_index = None
        
        # 索引任务队列
        self.index_queue: asyncio.Queue = asyncio.Queue()
        self._worker_task: Optional[asyncio.Task] = None
    
    async def initialize(self):
        """初始化所有索引服务"""
        try:
            logger.info("🚀 初始化统一索引协调器...")
            
            # 初始化核心索引服务
            self.work_index_builder = await get_work_index_builder()
            self.faiss_search = await get_faiss_search()
            self.novel_project_indexer = await get_novel_project_indexer(self.faiss_search)
            self.cursor_like_indexer = await get_cursor_like_indexer()
            
            # 初始化专项索引服务
            try:
                from app.services.search.character_index_service import get_character_index_service
                self.character_index = get_character_index_service()
                await self.character_index.initialize()
                logger.info("   ✅ 角色索引服务已加载")
            except Exception as e:
                logger.warning(f"   ⚠️ 角色索引服务加载失败: {str(e)}")
            
            try:
                from app.services.search.character_relationship_index_service import get_relationship_index_service
                self.relationship_index = get_relationship_index_service()
                await self.relationship_index.initialize()
                logger.info("   ✅ 角色关系索引服务已加载")
            except Exception as e:
                logger.warning(f"   ⚠️ 角色关系索引服务加载失败: {str(e)}")
            
            try:
                from app.services.search.worldbuilding_index_service import get_worldbuilding_index_service
                self.worldbuilding_index = get_worldbuilding_index_service()
                await self.worldbuilding_index.initialize()
                logger.info("   ✅ 世界观索引服务已加载")
            except Exception as e:
                logger.warning(f"   ⚠️ 世界观索引服务加载失败: {str(e)}")
            
            # 启动后台索引任务处理器
            self._worker_task = asyncio.create_task(self._process_index_queue())
            
            logger.info("✅ 统一索引协调器初始化完成（包含所有专项索引）")
            
        except Exception as e:
            logger.error(f"索引协调器初始化失败: {str(e)}")
            raise
    
    # ==================== 场景1：从头开始创作 ====================
    
    async def on_work_created(
        self,
        db: Session,
        work_id: str,
        user_id: int
    ) -> Dict[str, Any]:
        """
        场景1：用户创建新作品
        
        触发时机：POST /api/works/create
        
        索引策略：
        1. 立即构建作品结构索引（WorkIndexBuilder）
        2. 立即索引作品元信息向量（NovelProjectIndexer）
        3. 不索引章节（因为还没有章节）
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            user_id: 用户ID
            
        Returns:
            索引结果
        """
        try:
            logger.info(f"📚 [场景1] 用户创建新作品: {work_id}")
            
            # 1. 构建作品结构索引（存储在数据库）
            logger.info("   步骤1: 构建作品结构索引...")
            work_index = await self.work_index_builder.build_work_index(
                db, work_id, user_id
            )
            
            # 2. 索引作品元信息向量（用于AI检索）
            logger.info("   步骤2: 索引作品元信息向量...")
            stats = await self.novel_project_indexer.index_work_full(
                db, work_id, force_rebuild=True
            )
            
            logger.info(
                f"✅ [场景1] 新作品索引完成: {work_id}\n"
                f"   结构索引: {'成功' if work_index else '失败'}\n"
                f"   向量索引: {stats.get('indexed_entries', 0)} 条"
            )
            
            return {
                "work_id": work_id,
                "index_status": "initialized",
                "structure_index": work_index,
                "vector_stats": stats
            }
            
        except Exception as e:
            logger.error(f"创建作品索引失败: {str(e)}", exc_info=True)
            return {}
    
    async def on_character_added(
        self,
        db: Session,
        work_id: str,
        character_id: str
    ):
        """
        场景1：用户添加角色
        
        触发时机：POST /api/characters/create
        
        索引策略：
        1. 更新作品结构索引（角色统计）
        2. 索引角色信息向量
        """
        try:
            logger.info(f"👤 [场景1] 用户添加角色: {character_id}")
            
            # 异步处理，不阻塞响应
            await self.index_queue.put({
                "type": "character_added",
                "work_id": work_id,
                "character_id": character_id,
                "db": db
            })
            
        except Exception as e:
            logger.error(f"添加角色索引任务失败: {str(e)}")
    
    async def on_outline_created(
        self,
        db: Session,
        work_id: str,
        volume_id: Optional[str] = None
    ):
        """
        场景1：用户规划大纲（创建卷）
        
        触发时机：POST /api/volumes/create
        
        索引策略：
        1. 更新作品结构索引（大纲结构）
        2. 索引卷信息向量
        """
        try:
            logger.info(f"📖 [场景1] 用户规划大纲: volume={volume_id}")
            
            await self.index_queue.put({
                "type": "outline_created",
                "work_id": work_id,
                "volume_id": volume_id,
                "db": db
            })
            
        except Exception as e:
            logger.error(f"添加大纲索引任务失败: {str(e)}")
    
    async def on_character_created(
        self,
        db: Session,
        work_id: str,
        character_id: str
    ):
        """
        场景：用户创建角色
        
        触发时机：POST /api/characters/create
        
        索引策略：
        1. 索引角色信息向量
        2. 更新作品角色网络
        3. 更新作品结构索引
        """
        try:
            logger.info(f"👤 [角色] 用户创建角色: {character_id}")
            
            await self.index_queue.put({
                "type": "character_created",
                "work_id": work_id,
                "character_id": character_id,
                "db": db
            })
            
        except Exception as e:
            logger.error(f"添加角色索引任务失败: {str(e)}")
    
    async def on_character_updated(
        self,
        db: Session,
        work_id: str,
        character_id: str
    ):
        """
        场景：用户更新角色
        
        触发时机：PUT /api/characters/{character_id}
        
        索引策略：
        1. 重新索引角色信息
        2. 更新相关章节的角色出场记录
        """
        try:
            logger.info(f"👤 [角色] 用户更新角色: {character_id}")
            
            await self.index_queue.put({
                "type": "character_updated",
                "work_id": work_id,
                "character_id": character_id,
                "db": db
            })
            
        except Exception as e:
            logger.error(f"更新角色索引任务失败: {str(e)}")
    
    async def on_character_deleted(
        self,
        work_id: str,
        character_id: str,
        user_id: int
    ):
        """
        场景：用户删除角色
        
        触发时机：DELETE /api/characters/{character_id}
        
        索引策略：
        1. 删除角色索引
        2. 删除相关的关系索引
        3. 更新作品角色网络
        """
        try:
            logger.info(f"👤 [角色] 用户删除角色: {character_id}")
            
            # 立即删除索引（不放入队列）
            if self.character_index:
                await self.character_index.delete_character(character_id, user_id)
            
            if self.relationship_index:
                # 删除涉及该角色的所有关系
                await self.relationship_index.delete_character_relationships(character_id, user_id)
            
        except Exception as e:
            logger.error(f"删除角色索引失败: {str(e)}")
    
    async def on_relationship_created(
        self,
        db: Session,
        work_id: str,
        relationship_id: str,
        source_char_id: str,
        target_char_id: str
    ):
        """
        场景：用户创建角色关系
        
        触发时机：POST /api/character-relationships
        
        索引策略：
        1. 索引关系信息
        2. 更新相关角色的索引（包含新关系）
        3. 更新作品角色关系网
        """
        try:
            logger.info(f"🔗 [关系] 用户创建关系: {relationship_id}")
            
            await self.index_queue.put({
                "type": "relationship_created",
                "work_id": work_id,
                "relationship_id": relationship_id,
                "source_char_id": source_char_id,
                "target_char_id": target_char_id,
                "db": db
            })
            
        except Exception as e:
            logger.error(f"添加关系索引任务失败: {str(e)}")
    
    async def on_relationship_updated(
        self,
        db: Session,
        work_id: str,
        relationship_id: str,
        source_char_id: str,
        target_char_id: str
    ):
        """
        场景：用户更新角色关系
        
        触发时机：PUT /api/character-relationships/{relationship_id}
        
        索引策略：
        1. 重新索引关系信息
        2. 更新相关角色的索引
        """
        try:
            logger.info(f"🔗 [关系] 用户更新关系: {relationship_id}")
            
            await self.index_queue.put({
                "type": "relationship_updated",
                "work_id": work_id,
                "relationship_id": relationship_id,
                "source_char_id": source_char_id,
                "target_char_id": target_char_id,
                "db": db
            })
            
        except Exception as e:
            logger.error(f"更新关系索引任务失败: {str(e)}")
    
    async def on_relationship_deleted(
        self,
        work_id: str,
        relationship_id: str,
        source_char_id: str,
        target_char_id: str,
        user_id: int
    ):
        """
        场景：用户删除角色关系
        
        触发时机：DELETE /api/character-relationships/{relationship_id}
        
        索引策略：
        1. 删除关系索引
        2. 更新相关角色的索引（移除关系）
        """
        try:
            logger.info(f"🔗 [关系] 用户删除关系: {relationship_id}")
            
            # 立即删除索引
            if self.relationship_index:
                await self.relationship_index.delete_relationship(relationship_id, user_id)
            
            # 异步更新相关角色
            await self.index_queue.put({
                "type": "relationship_deleted",
                "work_id": work_id,
                "source_char_id": source_char_id,
                "target_char_id": target_char_id,
                "user_id": user_id
            })
            
        except Exception as e:
            logger.error(f"删除关系索引失败: {str(e)}")
    
    # ==================== 场景2：导入已有作品 ====================
    
    async def on_work_imported(
        self,
        db: Session,
        work_id: str,
        user_id: int,
        total_chapters: int
    ) -> Dict[str, Any]:
        """
        场景2：用户导入已有作品
        
        触发时机：POST /api/import/novel
        
        索引策略：
        1. 立即构建作品结构索引
        2. 后台批量索引所有章节（异步，不阻塞）
        3. 显示索引进度
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            user_id: 用户ID
            total_chapters: 总章节数
            
        Returns:
            索引结果
        """
        try:
            logger.info(
                f"📥 [场景2] 用户导入作品: {work_id}\n"
                f"   总章节数: {total_chapters}"
            )
            
            # 1. 立即构建作品结构索引
            logger.info("   步骤1: 构建作品结构索引...")
            work_index = await self.work_index_builder.build_work_index(
                db, work_id, user_id
            )
            
            # 2. 后台批量索引所有章节（异步）
            logger.info("   步骤2: 启动后台批量索引任务...")
            asyncio.create_task(
                self._batch_index_imported_work(db, work_id, user_id, total_chapters)
            )
            
            return {
                "work_id": work_id,
                "index_status": "indexing",
                "total_chapters": total_chapters,
                "message": "作品导入成功，正在后台索引章节..."
            }
            
        except Exception as e:
            logger.error(f"导入作品索引失败: {str(e)}", exc_info=True)
            return {}
    
    async def _batch_index_imported_work(
        self,
        db: Session,
        work_id: str,
        user_id: int,
        total_chapters: int
    ):
        """
        后台批量索引导入的作品
        
        策略：
        - 分批索引，每批10个章节
        - 每批之间延迟1秒，避免资源占用过高
        - 记录索引进度
        """
        try:
            logger.info(f"🔄 [场景2] 开始批量索引: {work_id}")
            
            # 使用 NovelProjectIndexer 批量索引
            stats = await self.novel_project_indexer.index_work_full(
                db, work_id, force_rebuild=True
            )
            
            # 更新作品索引状态
            await self.work_index_builder.update_work_index(db, work_id, user_id)
            
            logger.info(
                f"✅ [场景2] 批量索引完成: {work_id}\n"
                f"   索引条目: {stats.get('indexed_entries', 0)}\n"
                f"   章节: {stats.get('chapters', 0)}\n"
                f"   角色: {stats.get('characters', 0)}\n"
                f"   情节: {stats.get('plots', 0)}"
            )
            
        except Exception as e:
            logger.error(f"批量索引失败: {str(e)}", exc_info=True)
    
    # ==================== 场景3：编辑已有章节 ====================
    
    async def on_chapter_opened(
        self,
        db: Session,
        work_id: str,
        chapter_id: str,
        user_id: int
    ) -> Dict[str, Any]:
        """
        场景3：用户打开章节编辑
        
        触发时机：GET /api/chapters/{chapter_id}
        
        索引策略：
        1. 预加载前后章节上下文（Cursor策略）
        2. 预加载相关角色、情节信息
        3. 准备AI创作所需的上下文
        
        Returns:
            上下文信息
        """
        try:
            logger.info(f"📝 [场景3] 用户打开章节: {chapter_id}")
            
            # 1. 获取章节上下文（前后3章）
            context = await self.novel_project_indexer.get_chapter_context(
                work_id, chapter_id, context_window=3
            )
            
            # 2. 触发 Cursor-like 索引器的对话开始事件
            await self.cursor_like_indexer.on_conversation_start(work_id, user_id)
            
            logger.info(f"✅ [场景3] 章节上下文已准备: {chapter_id}")
            
            return context
            
        except Exception as e:
            logger.error(f"打开章节失败: {str(e)}", exc_info=True)
            return {}
    
    async def on_chapter_saved(
        self,
        db: Session,
        work_id: str,
        chapter_id: str,
        user_id: int
    ):
        """
        场景3：用户保存章节
        
        触发时机：PUT /api/chapters/{chapter_id}
        
        索引策略：
        1. 立即更新章节索引（Cursor策略）
        2. 异步更新作品统计信息
        3. 异步更新相关的情节线、角色出场记录
        """
        try:
            logger.info(f"💾 [场景3] 用户保存章节: {chapter_id}")
            
            # 1. 立即触发章节内容变更检测
            # CursorLikeIndexer 会自动检测并更新
            
            # 2. 异步更新作品索引
            await self.index_queue.put({
                "type": "chapter_saved",
                "work_id": work_id,
                "chapter_id": chapter_id,
                "user_id": user_id,
                "db": db
            })
            
        except Exception as e:
            logger.error(f"保存章节索引任务失败: {str(e)}")
    
    # ==================== 场景4：AI 创作辅助 ====================
    
    async def get_creation_context(
        self,
        work_id: str,
        query: str,
        context_types: Optional[list] = None
    ) -> Dict[str, Any]:
        """
        场景4：AI 创作时获取上下文
        
        触发时机：AI Agent 需要理解项目时
        
        返回：
        - 相关的角色信息
        - 相关的情节线
        - 相关的章节内容
        - 世界观设定
        
        Args:
            work_id: 作品ID
            query: 查询内容（如"张三的性格"、"主角和反派的矛盾"）
            context_types: 上下文类型过滤
            
        Returns:
            上下文信息
        """
        try:
            logger.info(f"🤖 [AI创作] 获取上下文: '{query}'")
            
            # 使用 NovelProjectIndexer 搜索相关上下文
            results = await self.novel_project_indexer.search_context(
                work_id,
                query,
                context_types=context_types,
                limit=10
            )
            
            logger.info(f"✅ [AI创作] 找到 {len(results)} 条相关上下文")
            
            return {
                "query": query,
                "results": results,
                "total": len(results)
            }
            
        except Exception as e:
            logger.error(f"获取创作上下文失败: {str(e)}", exc_info=True)
            return {}
    
    # ==================== 后台任务处理 ====================
    
    async def _process_index_queue(self):
        """处理索引任务队列"""
        while True:
            try:
                # 从队列获取任务
                task = await self.index_queue.get()
                
                task_type = task.get("type")
                work_id = task.get("work_id")
                db = task.get("db")
                
                logger.debug(f"处理索引任务: {task_type}, work={work_id}")
                
                # 根据任务类型执行相应的索引操作
                if task_type == "character_created":
                    # 索引角色
                    if self.character_index:
                        from app.models import Character, CharacterRelationship
                        character = db.query(Character).filter(Character.id == task.get("character_id")).first()
                        if character:
                            # 获取角色关系
                            relationships = db.query(CharacterRelationship).filter(
                                (CharacterRelationship.source_character_id == character.id) |
                                (CharacterRelationship.target_character_id == character.id)
                            ).all()
                            
                            await self.character_index.index_character(
                                character_id=character.id,
                                work_id=character.work_id or '',
                                user_id=character.user_id,
                                name=character.name,
                                description=character.description or '',
                                personality=character.personality or '',
                                background=character.background or '',
                                relationships=relationships
                            )
                    
                    # 更新作品索引
                    await self.work_index_builder.update_work_index(
                        db, work_id, task.get("user_id")
                    )
                
                elif task_type == "character_updated":
                    # 重新索引角色
                    if self.character_index:
                        from app.models import Character, CharacterRelationship
                        character = db.query(Character).filter(Character.id == task.get("character_id")).first()
                        if character:
                            relationships = db.query(CharacterRelationship).filter(
                                (CharacterRelationship.source_character_id == character.id) |
                                (CharacterRelationship.target_character_id == character.id)
                            ).all()
                            
                            await self.character_index.index_character(
                                character_id=character.id,
                                work_id=character.work_id or '',
                                user_id=character.user_id,
                                name=character.name,
                                description=character.description or '',
                                personality=character.personality or '',
                                background=character.background or '',
                                relationships=relationships
                            )
                
                elif task_type == "relationship_created":
                    # 索引关系
                    if self.relationship_index:
                        from app.models import CharacterRelationship
                        relationship = db.query(CharacterRelationship).filter(
                            CharacterRelationship.id == task.get("relationship_id")
                        ).first()
                        if relationship:
                            await self.relationship_index.index_relationship(
                                relationship_id=relationship.id,
                                work_id=work_id,
                                user_id=relationship.user_id,
                                source_char_id=relationship.source_character_id,
                                target_char_id=relationship.target_character_id,
                                relation_type=relationship.relation_type,
                                description=relationship.description or ''
                            )
                    
                    # 更新相关角色的索引
                    for char_id in [task.get("source_char_id"), task.get("target_char_id")]:
                        await self.index_queue.put({
                            "type": "character_updated",
                            "work_id": work_id,
                            "character_id": char_id,
                            "db": db
                        })
                
                elif task_type == "relationship_updated":
                    # 重新索引关系
                    if self.relationship_index:
                        from app.models import CharacterRelationship
                        relationship = db.query(CharacterRelationship).filter(
                            CharacterRelationship.id == task.get("relationship_id")
                        ).first()
                        if relationship:
                            await self.relationship_index.index_relationship(
                                relationship_id=relationship.id,
                                work_id=work_id,
                                user_id=relationship.user_id,
                                source_char_id=relationship.source_character_id,
                                target_char_id=relationship.target_character_id,
                                relation_type=relationship.relation_type,
                                description=relationship.description or ''
                            )
                    
                    # 更新相关角色的索引
                    for char_id in [task.get("source_char_id"), task.get("target_char_id")]:
                        await self.index_queue.put({
                            "type": "character_updated",
                            "work_id": work_id,
                            "character_id": char_id,
                            "db": db
                        })
                
                elif task_type == "relationship_deleted":
                    # 更新相关角色的索引（移除已删除的关系）
                    for char_id in [task.get("source_char_id"), task.get("target_char_id")]:
                        await self.index_queue.put({
                            "type": "character_updated",
                            "work_id": work_id,
                            "character_id": char_id,
                            "db": db
                        })
                
                elif task_type == "outline_created":
                    # 更新作品索引
                    await self.work_index_builder.update_work_index(
                        db, work_id, task.get("user_id")
                    )
                
                elif task_type == "chapter_saved":
                    # 更新作品统计
                    await self.work_index_builder.update_work_index(
                        db, work_id, task.get("user_id")
                    )
                
                self.index_queue.task_done()
                
                # 延迟一下，避免过于频繁
                await asyncio.sleep(0.5)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"处理索引任务失败: {str(e)}", exc_info=True)
    
    async def close(self):
        """关闭协调器"""
        try:
            if self._worker_task:
                self._worker_task.cancel()
                try:
                    await self._worker_task
                except asyncio.CancelledError:
                    pass
            
            logger.info("统一索引协调器已关闭")
            
        except Exception as e:
            logger.error(f"关闭协调器失败: {str(e)}")


# 全局实例
_unified_index_coordinator: Optional[UnifiedIndexCoordinator] = None


async def get_unified_index_coordinator() -> UnifiedIndexCoordinator:
    """获取统一索引协调器实例"""
    global _unified_index_coordinator
    
    if _unified_index_coordinator is None:
        _unified_index_coordinator = UnifiedIndexCoordinator()
        await _unified_index_coordinator.initialize()
    
    return _unified_index_coordinator

"""
智能索引管理器
参考 Cursor 的索引策略，实现无感知的实时索引
"""

import asyncio
import time
from typing import Dict, Set, Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum
import hashlib
import json

from app.core.logging_config import get_logger
from app.services.search.chapter_indexer import get_chapter_indexer
from app.core.redis_client import get_redis_client
from app.models import Chapter, Work, User
from sqlalchemy.orm import Session

logger = get_logger(__name__)


class IndexPriority(Enum):
    """索引优先级"""
    IMMEDIATE = "immediate"  # 立即索引（用户正在编辑的内容）
    HIGH = "high"           # 高优先级（最近访问的内容）
    NORMAL = "normal"       # 普通优先级（用户作品内容）
    LOW = "low"            # 低优先级（历史内容）


@dataclass
class IndexTask:
    """索引任务"""
    chapter_id: str
    work_id: str
    user_id: int
    title: str
    content: str
    word_count: int
    priority: IndexPriority
    created_at: datetime
    content_hash: str


class SmartIndexer:
    """智能索引管理器"""
    
    def __init__(self):
        self.redis = None
        self.indexer = None
        self.pending_tasks: Dict[str, IndexTask] = {}
        self.processing_tasks: Set[str] = set()
        self.user_activity: Dict[int, datetime] = {}  # 用户活动时间
        self.content_cache: Dict[str, str] = {}  # 内容哈希缓存
        self.index_queue = asyncio.Queue()
        self.background_task = None
        
    async def initialize(self):
        """初始化智能索引器"""
        try:
            self.redis = await get_redis_client()
            self.indexer = await get_chapter_indexer()
            
            # 启动后台索引任务
            self.background_task = asyncio.create_task(self._background_indexer())
            
            logger.info("✅ 智能索引器初始化完成")
        except Exception as e:
            logger.error(f"❌ 智能索引器初始化失败: {e}")
    
    async def on_user_interaction(self, user_id: int, work_id: str):
        """用户交互时触发 - 类似 Cursor 的实时感知"""
        try:
            # 记录用户活动
            self.user_activity[user_id] = datetime.now()
            
            # 预热用户当前作品的索引
            await self._preheat_work_index(user_id, work_id)
            
        except Exception as e:
            logger.error(f"处理用户交互失败: {e}")
    
    async def on_content_change(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        word_count: int,
        immediate: bool = False
    ):
        """内容变更时触发 - 增量索引"""
        try:
            # 计算内容哈希
            content_hash = hashlib.md5(content.encode()).hexdigest()
            
            # 检查是否需要重新索引
            cache_key = f"content_hash:{chapter_id}"
            cached_hash = await self._get_cached_hash(cache_key)
            
            if cached_hash == content_hash:
                logger.debug(f"内容未变化，跳过索引: {chapter_id}")
                return
            
            # 创建索引任务
            priority = IndexPriority.IMMEDIATE if immediate else IndexPriority.HIGH
            task = IndexTask(
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                title=title,
                content=content,
                word_count=word_count,
                priority=priority,
                created_at=datetime.now(),
                content_hash=content_hash
            )
            
            # 添加到队列
            if immediate:
                # 立即处理
                await self._process_index_task(task)
            else:
                # 加入队列，批量处理
                self.pending_tasks[chapter_id] = task
                await self.index_queue.put(task)
            
            # 更新缓存
            await self._cache_content_hash(cache_key, content_hash)
            
            logger.info(f"📝 内容变更索引任务已创建: {chapter_id} (优先级: {priority.value})")
            
        except Exception as e:
            logger.error(f"处理内容变更失败: {e}")
    
    async def on_conversation_start(self, user_id: int, work_id: str):
        """对话开始时 - 预热索引"""
        try:
            logger.info(f"🔥 对话开始，预热索引: user={user_id}, work={work_id}")
            
            # 检查索引状态
            index_status = await self._check_work_index_status(work_id, user_id)
            
            if index_status["needs_update"]:
                # 异步更新索引，不阻塞对话
                asyncio.create_task(self._update_work_index(work_id, user_id))
                logger.info(f"🔄 后台更新索引: {work_id}")
            else:
                logger.info(f"✅ 索引已是最新: {work_id}")
                
        except Exception as e:
            logger.error(f"对话开始处理失败: {e}")
    
    async def on_conversation_end(self, user_id: int, work_id: str):
        """对话结束时 - 批量处理待索引内容"""
        try:
            logger.info(f"📝 对话结束，批量处理索引: user={user_id}, work={work_id}")
            
            # 处理该用户该作品的所有待索引任务
            user_tasks = [
                task for task in self.pending_tasks.values()
                if task.user_id == user_id and task.work_id == work_id
            ]
            
            if user_tasks:
                # 按优先级排序
                user_tasks.sort(key=lambda x: (x.priority.value, x.created_at))
                
                # 批量处理
                for task in user_tasks:
                    await self._process_index_task(task)
                    if task.chapter_id in self.pending_tasks:
                        del self.pending_tasks[task.chapter_id]
                
                logger.info(f"✅ 批量处理完成: {len(user_tasks)} 个任务")
                
        except Exception as e:
            logger.error(f"对话结束处理失败: {e}")
    
    async def _preheat_work_index(self, user_id: int, work_id: str):
        """预热作品索引"""
        try:
            # 检查 Redis 缓存中是否有该作品的索引状态
            cache_key = f"work_index_status:{work_id}:{user_id}"
            cached_status = await self.redis.get(cache_key)
            
            if not cached_status:
                # 异步检查和更新索引
                asyncio.create_task(self._check_and_update_work_index(work_id, user_id))
                
        except Exception as e:
            logger.error(f"预热索引失败: {e}")
    
    async def _check_work_index_status(self, work_id: str, user_id: int) -> Dict:
        """检查作品索引状态"""
        try:
            cache_key = f"work_index_status:{work_id}:{user_id}"
            
            # 从 Redis 获取缓存状态
            cached_status = await self.redis.get(cache_key)
            if cached_status:
                status = json.loads(cached_status)
                # 检查是否过期（5分钟）
                last_check = datetime.fromisoformat(status["last_check"])
                if datetime.now() - last_check < timedelta(minutes=5):
                    return status
            
            # 重新检查索引状态
            # 这里可以查询数据库，检查章节的 updated_at 与索引时间对比
            return {
                "needs_update": True,  # 简化实现，实际应该检查具体状态
                "last_check": datetime.now().isoformat(),
                "indexed_chapters": 0,
                "total_chapters": 0
            }
            
        except Exception as e:
            logger.error(f"检查索引状态失败: {e}")
            return {"needs_update": True, "last_check": datetime.now().isoformat()}
    
    async def _update_work_index(self, work_id: str, user_id: int):
        """更新作品索引"""
        try:
            # 这里调用现有的重新索引逻辑
            from app.novel_tools.reindex_tools import reindex_all_chapters_tool
            from app.db.session import SessionLocal
            from app.models import User
            
            db = SessionLocal()
            try:
                user = db.query(User).filter(User.id == user_id).first()
                if user:
                    result = await reindex_all_chapters_tool(
                        work_id=work_id,
                        force=False,  # 不强制，只索引变更的
                        db=db,
                        user=user
                    )
                    
                    if result.success:
                        # 更新缓存状态
                        cache_key = f"work_index_status:{work_id}:{user_id}"
                        status = {
                            "needs_update": False,
                            "last_check": datetime.now().isoformat(),
                            "indexed_chapters": result.data.get("indexed_chapters", 0),
                            "total_chapters": result.data.get("total_chapters", 0)
                        }
                        await self.redis.setex(cache_key, 300, json.dumps(status))  # 5分钟缓存
                        
                        logger.info(f"✅ 作品索引更新完成: {work_id}")
                    
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"更新作品索引失败: {e}")
    
    async def _check_and_update_work_index(self, work_id: str, user_id: int):
        """检查并更新作品索引"""
        status = await self._check_work_index_status(work_id, user_id)
        if status["needs_update"]:
            await self._update_work_index(work_id, user_id)
    
    async def _process_index_task(self, task: IndexTask):
        """处理单个索引任务"""
        try:
            if task.chapter_id in self.processing_tasks:
                return  # 避免重复处理
            
            self.processing_tasks.add(task.chapter_id)
            
            # 调用索引器
            result = await self.indexer.index_chapter(
                chapter_id=task.chapter_id,
                work_id=task.work_id,
                user_id=task.user_id,
                title=task.title,
                content=task.content,
                word_count=task.word_count,
                force=False
            )
            
            logger.info(f"✅ 索引任务完成: {task.chapter_id} - {result['status']}")
            
        except Exception as e:
            logger.error(f"处理索引任务失败 {task.chapter_id}: {e}")
        finally:
            self.processing_tasks.discard(task.chapter_id)
    
    async def _background_indexer(self):
        """后台索引处理器"""
        logger.info("🔄 后台索引处理器启动")
        
        while True:
            try:
                # 等待任务，最多等待1秒
                try:
                    task = await asyncio.wait_for(self.index_queue.get(), timeout=1.0)
                    await self._process_index_task(task)
                except asyncio.TimeoutError:
                    # 超时，检查是否有空闲时间优化
                    await self._idle_optimization()
                    
            except Exception as e:
                logger.error(f"后台索引处理器错误: {e}")
                await asyncio.sleep(1)
    
    async def _idle_optimization(self):
        """空闲时间优化"""
        try:
            # 检查是否有用户在活跃使用
            now = datetime.now()
            active_users = [
                user_id for user_id, last_activity in self.user_activity.items()
                if now - last_activity < timedelta(minutes=5)
            ]
            
            if not active_users:
                # 没有活跃用户，可以进行一些优化操作
                # 例如：清理过期缓存、优化索引等
                await self._cleanup_expired_cache()
                
        except Exception as e:
            logger.error(f"空闲优化失败: {e}")
    
    async def _cleanup_expired_cache(self):
        """清理过期缓存"""
        try:
            # 清理内容哈希缓存
            expired_keys = []
            for key in self.content_cache.keys():
                # 这里可以添加过期逻辑
                pass
            
            for key in expired_keys:
                del self.content_cache[key]
                
        except Exception as e:
            logger.error(f"清理缓存失败: {e}")
    
    async def _get_cached_hash(self, cache_key: str) -> Optional[str]:
        """获取缓存的内容哈希"""
        try:
            if self.redis:
                return await self.redis.get(cache_key)
            return self.content_cache.get(cache_key)
        except:
            return None
    
    async def _cache_content_hash(self, cache_key: str, content_hash: str):
        """缓存内容哈希"""
        try:
            if self.redis:
                await self.redis.setex(cache_key, 3600, content_hash)  # 1小时缓存
            else:
                self.content_cache[cache_key] = content_hash
        except Exception as e:
            logger.error(f"缓存哈希失败: {e}")
    
    async def close(self):
        """关闭智能索引器"""
        if self.background_task:
            self.background_task.cancel()
        logger.info("智能索引器已关闭")


# 全局智能索引器实例
_smart_indexer: Optional[SmartIndexer] = None


async def get_smart_indexer() -> SmartIndexer:
    """获取智能索引器单例"""
    global _smart_indexer
    if _smart_indexer is None:
        _smart_indexer = SmartIndexer()
        await _smart_indexer.initialize()
    return _smart_indexer

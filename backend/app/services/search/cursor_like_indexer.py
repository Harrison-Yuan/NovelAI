"""
类似 Cursor 的轻量级索引系统
- 本地优先，不依赖 Redis
- 内存映射文件缓存
- 增量索引算法
- 智能预测和预加载
"""

import asyncio
import sqlite3
import hashlib
import json
import mmap
import os
from typing import Dict, Set, Optional, List, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path
import threading
from collections import defaultdict, deque

from app.core.logging_config import get_logger
from app.services.search.faiss_local_search import get_faiss_search
from app.services.search.hybrid_search import get_hybrid_search_service
from app.models import Chapter, Work, User
from sqlalchemy.orm import Session

logger = get_logger(__name__)


class IndexStatus(Enum):
    """索引状态"""
    PENDING = "pending"
    INDEXING = "indexing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ContentBlock:
    """内容块 - 类似 Cursor 的代码块"""
    block_id: str
    chapter_id: str
    work_id: str
    user_id: int
    content: str
    content_hash: str
    start_pos: int
    end_pos: int
    block_type: str  # paragraph, dialogue, description
    created_at: datetime
    updated_at: datetime


@dataclass
class IndexEntry:
    """索引条目"""
    entry_id: str
    chapter_id: str
    work_id: str
    user_id: int
    title: str
    content_hash: str
    word_count: int
    status: IndexStatus
    indexed_at: Optional[datetime]
    blocks: List[ContentBlock]


class CursorLikeIndexer:
    """类似 Cursor 的轻量级索引器"""
    
    def __init__(self, data_dir: str = "./data/cursor_index"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # SQLite 数据库
        self.db_path = self.data_dir / "index.db"
        
        # 内存映射缓存文件
        self.mmap_path = self.data_dir / "cache.mmap"
        self.mmap_size = 64 * 1024 * 1024  # 64MB
        
        # 内存缓存
        self.memory_cache: Dict[str, Any] = {}
        self.content_hashes: Dict[str, str] = {}  # chapter_id -> content_hash (Merkle Tree 叶节点)
        
        # 用户查询模式学习
        self.user_patterns: Dict[int, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.recent_queries: Dict[int, deque] = defaultdict(lambda: deque(maxlen=10))
        
        # Cursor 策略：定期同步任务（每10分钟）
        self.sync_task = None
        self.sync_interval = 600  # 10分钟，与 Cursor 一致
        
        # Faiss 本地搜索
        self.faiss_search = None
        
        # 混合搜索服务
        self.hybrid_search = None
        
        # 线程锁
        self.db_lock = threading.Lock()
        self.cache_lock = threading.Lock()
        
        # 内存映射文件
        self.mmap_file = None
        self.mmap_data = None
        
    async def initialize(self):
        """初始化索引器"""
        try:
            # 初始化数据库
            await self._init_database()
            
            # 加载现有索引
            await self._load_existing_index()
            
            # 初始化 Faiss 搜索
            self.faiss_search = await get_faiss_search()
            
            # 初始化混合搜索（BM25 + Faiss）
            self.hybrid_search = await get_hybrid_search_service(
                faiss_service=self.faiss_search,
                bm25_weight=0.4,  # BM25 权重
                vector_weight=0.6  # 向量权重
            )
            
            # Cursor 策略：启动定期同步任务（每10分钟）
            self.sync_task = asyncio.create_task(self._periodic_sync_loop())
            
            logger.info("✅ Cursor-like 索引器初始化完成（含混合搜索 + 10分钟定期同步）")
            
        except Exception as e:
            logger.error(f"索引器初始化失败: {e}")
    
    async def shutdown(self):
        """关闭索引器"""
        try:
            # 取消定期同步任务
            if self.sync_task:
                self.sync_task.cancel()
                try:
                    await self.sync_task
                except asyncio.CancelledError:
                    pass
            
            # 取消所有空闲监控任务
            if hasattr(self, 'idle_tasks'):
                for task in self.idle_tasks.values():
                    task.cancel()
            
            # 持久化用户模式
            for user_id in self.user_patterns:
                await self._update_user_patterns(user_id)
            
            logger.info("✅ Cursor-like 索引器已关闭")
            
        except Exception as e:
            logger.error(f"索引器关闭失败: {e}")
    
    async def _init_database(self):
        """初始化 SQLite 数据库"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS index_entries (
                    entry_id TEXT PRIMARY KEY,
                    chapter_id TEXT NOT NULL,
                    work_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    word_count INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'pending',
                    indexed_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS content_blocks (
                    block_id TEXT PRIMARY KEY,
                    entry_id TEXT NOT NULL,
                    chapter_id TEXT NOT NULL,
                    content TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    start_pos INTEGER NOT NULL,
                    end_pos INTEGER NOT NULL,
                    block_type TEXT DEFAULT 'paragraph',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (entry_id) REFERENCES index_entries (entry_id)
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_patterns (
                    user_id INTEGER NOT NULL,
                    query_pattern TEXT NOT NULL,
                    frequency INTEGER DEFAULT 1,
                    last_used TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, query_pattern)
                )
            """)
            
            # 创建索引
            conn.execute("CREATE INDEX IF NOT EXISTS idx_entries_user_work ON index_entries(user_id, work_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_entries_hash ON index_entries(content_hash)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_blocks_chapter ON content_blocks(chapter_id)")
            
            conn.commit()
    
    async def _load_existing_index(self):
        """加载现有索引到内存"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                
                # 加载内容哈希
                cursor = conn.execute("SELECT chapter_id, content_hash FROM index_entries")
                for row in cursor:
                    self.content_hashes[row['chapter_id']] = row['content_hash']
                
                # 加载用户查询模式
                cursor = conn.execute("SELECT user_id, query_pattern, frequency FROM user_patterns")
                for row in cursor:
                    self.user_patterns[row['user_id']][row['query_pattern']] = row['frequency']
                
                logger.info(f"加载现有索引: {len(self.content_hashes)} 个章节")
                
        except Exception as e:
            logger.error(f"加载现有索引失败: {e}")
    
    async def _periodic_sync_loop(self):
        """Cursor 策略：每10分钟定期同步索引"""
        try:
            while True:
                await asyncio.sleep(self.sync_interval)  # 10分钟
                
                logger.info("🔄 Cursor 定期同步：检查索引变更...")
                await self._check_and_sync_changes()
                
        except asyncio.CancelledError:
            logger.debug("定期同步任务已取消")
        except Exception as e:
            logger.error(f"定期同步循环失败: {e}")
    
    async def _check_and_sync_changes(self):
        """Cursor 策略：使用 Merkle Tree 检测变更并同步"""
        try:
            from app.db.session import SessionLocal
            from app.models import Chapter
            
            db = SessionLocal()
            try:
                # 获取所有章节
                chapters = db.query(Chapter).all()
                
                changed_count = 0
                for chapter in chapters:
                    if not chapter.content:
                        continue
                    
                    # 计算当前内容哈希（Merkle Tree 叶节点）
                    current_hash = hashlib.sha256(chapter.content.encode()).hexdigest()
                    cached_hash = self.content_hashes.get(chapter.id)
                    
                    # 检测哈希不匹配（Cursor 的 Merkle Tree 策略）
                    if cached_hash != current_hash:
                        logger.info(f"📝 检测到变更: {chapter.title} (ID: {chapter.id})")
                        
                        # 更新 Faiss 索引
                        if self.faiss_search:
                            await self.faiss_search.add_or_update_content(
                                chapter_id=chapter.id,
                                work_id=chapter.work_id,
                                user_id=chapter.user_id,
                                content=chapter.content,
                                metadata={'title': chapter.title, 'word_count': chapter.word_count}
                            )
                        
                        # 更新哈希缓存
                        self.content_hashes[chapter.id] = current_hash
                        changed_count += 1
                
                if changed_count > 0:
                    logger.info(f"✅ Cursor 定期同步完成: {changed_count} 个文件已更新")
                else:
                    logger.debug("✅ Cursor 定期同步完成: 无变更")
                    
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"检查和同步变更失败: {e}")
    
    async def on_conversation_start(self, user_id: int, work_id: str):
        """对话开始 - Cursor 策略：项目打开时检查索引"""
        try:
            logger.info(f"Cursor 策略 - 项目打开: user={user_id}, work={work_id}")
            
            # 1. 检查索引新鲜度（Cursor 的项目打开策略）
            await self._check_work_index_freshness(user_id, work_id)
            
            # 2. 预测用户查询（基于历史行为）
            predicted_queries = await self._predict_user_queries(user_id, work_id)
            
            # 3. 智能预加载（Cursor 的预热策略）
            await self._preload_content(user_id, work_id, predicted_queries)
            
            # 4. 启动空闲时间监控
            self._start_idle_monitoring(user_id, work_id)
            
        except Exception as e:
            logger.error(f"Cursor 项目打开策略失败: {e}")
    
    async def on_content_change(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        word_count: int,
        immediate: bool = True  # Cursor 默认立即索引
    ):
        """内容变更 - Cursor 策略：文件保存时立即增量索引"""
        try:
            logger.info(f"Cursor 索引策略 - 内容保存: {chapter_id}")
            
            # 1. 内容哈希检测（Cursor 的增量策略）
            content_hash = hashlib.sha256(content.encode()).hexdigest()
            
            # 检查是否需要索引
            if self.content_hashes.get(chapter_id) == content_hash:
                logger.debug(f"内容未变化，跳过索引: {chapter_id}")
                return
            
            # 2. 立即更新 Faiss 索引（Cursor 的实时策略）
            if self.faiss_search:
                try:
                    success = await self.faiss_search.add_or_update_content(
                        chapter_id=chapter_id,
                        work_id=work_id,
                        user_id=user_id,
                        content=content,
                        metadata={'title': title, 'word_count': word_count}
                    )
                    if success:
                        logger.info(f"Cursor 策略索引成功: {chapter_id}")
                    else:
                        logger.warning(f"Cursor 策略索引失败: {chapter_id}")
                except Exception as e:
                    logger.warning(f"Faiss 索引更新失败: {e}")
            
            # 3. 更新内存缓存
            self.content_hashes[chapter_id] = content_hash
            
            # 4. 记录索引活动（用于空闲时间检测）
            self._record_index_activity(user_id, work_id)
            
            # 5. 触发相关内容的预索引（Cursor 的智能预测）
            await self._trigger_related_preindex(user_id, work_id, content)
            
        except Exception as e:
            logger.error(f"Cursor 索引策略失败: {e}")
    
    async def on_conversation_end(self, user_id: int, work_id: str):
        """对话结束 - 批量处理和学习"""
        try:
            logger.info(f"对话结束处理: user={user_id}, work={work_id}")
            
            # 更新用户查询模式
            await self._update_user_patterns(user_id)
            
            # 清理内存缓存
            await self._cleanup_memory_cache()
            
        except Exception as e:
            logger.error(f"对话结束处理失败: {e}")
    
    async def on_user_query(self, user_id: int, query: str):
        """用户查询 - 学习查询模式"""
        try:
            # 记录查询
            self.recent_queries[user_id].append({
                'query': query,
                'timestamp': datetime.now(),
                'normalized': self._normalize_query(query)
            })
            
            # 更新查询模式
            normalized = self._normalize_query(query)
            self.user_patterns[user_id][normalized] += 1
            
        except Exception as e:
            logger.error(f"记录用户查询失败: {e}")
    
    async def search_local(
        self,
        query: str,
        work_id: str,
        user_id: int,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """混合搜索 - Cursor 风格（BM25 + 向量）"""
        try:
            if not self.hybrid_search:
                logger.warning("混合搜索不可用，回退到纯向量搜索")
                if not self.faiss_search:
                    return []
                
                # 回退到纯向量搜索
                results = await self.faiss_search.search_similar(
                    query=query,
                    work_id=work_id,
                    user_id=user_id,
                    limit=limit,
                    score_threshold=0.3
                )
                
                formatted_results = []
                for result in results:
                    formatted_results.append({
                        'chapter_id': result['chapter_id'],
                        'title': result['metadata'].get('title', ''),
                        'content': result['content'],
                        'similarity': result['similarity'],
                        'word_count': result['metadata'].get('word_count', 0),
                        'metadata': result['metadata'],
                        'source': 'faiss_local'
                    })
                
                return formatted_results
            
            # 使用混合搜索（BM25 + Faiss）
            results = await self.hybrid_search.search(
                query=query,
                work_id=work_id,
                user_id=user_id,
                limit=limit,
                bm25_limit=20,  # BM25 搜索返回20个候选
                vector_limit=20,  # 向量搜索返回20个候选
                score_threshold=0.0  # 不过滤，由排序决定
            )
            
            # 转换为统一格式
            formatted_results = []
            for result in results:
                formatted_results.append({
                    'chapter_id': result['chapter_id'],
                    'title': result.get('title', ''),
                    'content': result['content'],
                    'similarity': result['final_score'],  # 使用混合分数
                    'word_count': result.get('metadata', {}).get('word_count', 0),
                    'metadata': result.get('metadata', {}),
                    'source': result.get('source', 'hybrid'),
                    'bm25_score': result.get('bm25_score', 0.0),
                    'vector_score': result.get('vector_score', 0.0)
                })
            
            logger.info(f"混合搜索完成: 查询='{query}', 结果={len(formatted_results)}")
            return formatted_results
            
        except Exception as e:
            logger.error(f"混合搜索失败: {e}")
            return []
    
    def _record_index_activity(self, user_id: int, work_id: str):
        """记录索引活动 - Cursor 的活动跟踪"""
        try:
            current_time = datetime.now()
            key = f"{user_id}_{work_id}"
            
            # 记录最后活动时间
            if not hasattr(self, 'last_activity'):
                self.last_activity = {}
            self.last_activity[key] = current_time
            
            logger.debug(f"记录索引活动: {key} at {current_time}")
            
        except Exception as e:
            logger.error(f"记录索引活动失败: {e}")
    
    async def _trigger_related_preindex(self, user_id: int, work_id: str, content: str):
        """触发相关内容预索引 - Cursor 的智能预测"""
        try:
            # 基于当前内容预测可能需要的相关章节
            # 这里可以实现更复杂的关联分析
            logger.debug(f"触发相关内容预索引: {work_id}")
            
            # 异步预索引相关章节（不阻塞当前操作）
            asyncio.create_task(self._preindex_related_chapters(user_id, work_id, content))
            
        except Exception as e:
            logger.error(f"触发相关预索引失败: {e}")
    
    async def _preindex_related_chapters(self, user_id: int, work_id: str, content: str):
        """预索引相关章节 - Cursor 的后台预处理"""
        try:
            # 这里可以实现基于内容相似性的预索引逻辑
            # 例如：分析当前内容的关键词，预索引包含相似关键词的章节
            pass
            
        except Exception as e:
            logger.error(f"预索引相关章节失败: {e}")
    
    def _start_idle_monitoring(self, user_id: int, work_id: str):
        """启动空闲时间监控 - Cursor 的空闲优化"""
        try:
            key = f"{user_id}_{work_id}"
            
            # 启动空闲监控任务
            if not hasattr(self, 'idle_tasks'):
                self.idle_tasks = {}
            
            # 取消之前的任务
            if key in self.idle_tasks:
                self.idle_tasks[key].cancel()
            
            # 创建新的空闲监控任务
            self.idle_tasks[key] = asyncio.create_task(
                self._idle_optimization_loop(user_id, work_id)
            )
            
            logger.debug(f"启动空闲监控: {key}")
            
        except Exception as e:
            logger.error(f"启动空闲监控失败: {e}")
    
    async def _idle_optimization_loop(self, user_id: int, work_id: str):
        """空闲优化循环 - Cursor 的后台优化"""
        try:
            key = f"{user_id}_{work_id}"
            idle_threshold = 30  # 30秒无活动视为空闲
            
            while True:
                await asyncio.sleep(idle_threshold)
                
                # 检查是否空闲
                if hasattr(self, 'last_activity') and key in self.last_activity:
                    last_activity = self.last_activity[key]
                    idle_time = (datetime.now() - last_activity).total_seconds()
                    
                    if idle_time >= idle_threshold:
                        logger.info(f"Cursor 空闲优化开始: {key}")
                        await self._perform_idle_optimization(user_id, work_id)
                        
                        # 重置活动时间
                        self.last_activity[key] = datetime.now()
                
        except asyncio.CancelledError:
            logger.debug(f"空闲监控任务已取消: {key}")
        except Exception as e:
            logger.error(f"空闲优化循环失败: {e}")
    
    async def _perform_idle_optimization(self, user_id: int, work_id: str):
        """执行空闲优化 - Cursor 的后台处理"""
        try:
            # 1. 清理过期缓存
            await self._cleanup_expired_cache()
            
            # 2. 优化索引结构
            if self.faiss_search:
                stats = await self.faiss_search.get_stats()
                logger.debug(f"索引统计: {stats}")
            
            # 3. 预索引可能需要的内容
            await self._preindex_likely_content(user_id, work_id)
            
            # 4. 更新用户查询模式到数据库
            await self._update_user_patterns(user_id)
            
            logger.info(f"Cursor 空闲优化完成: {user_id}_{work_id}")
            
        except Exception as e:
            logger.error(f"空闲优化失败: {e}")
    
    async def _cleanup_expired_cache(self):
        """清理过期缓存 - Cursor 的内存管理"""
        try:
            # 清理内存缓存中的过期项
            current_time = datetime.now()
            expired_keys = []
            
            for key, cached_time in getattr(self, 'cache_timestamps', {}).items():
                if (current_time - cached_time).total_seconds() > 3600:  # 1小时过期
                    expired_keys.append(key)
            
            for key in expired_keys:
                if key in self.memory_cache:
                    del self.memory_cache[key]
                if hasattr(self, 'cache_timestamps') and key in self.cache_timestamps:
                    del self.cache_timestamps[key]
            
            if expired_keys:
                logger.debug(f"清理过期缓存: {len(expired_keys)} 项")
                
        except Exception as e:
            logger.error(f"清理过期缓存失败: {e}")
    
    async def _preindex_likely_content(self, user_id: int, work_id: str):
        """预索引可能需要的内容 - Cursor 的智能预测"""
        try:
            # 基于用户查询模式预索引内容
            user_patterns = self.user_patterns.get(user_id, {})
            if user_patterns:
                # 获取最常查询的模式
                top_patterns = sorted(user_patterns.items(), key=lambda x: x[1], reverse=True)[:3]
                logger.debug(f"预索引基于模式: {[p[0] for p in top_patterns]}")
                
        except Exception as e:
            logger.error(f"预索引可能内容失败: {e}")
    
    async def _predict_user_queries(self, user_id: int, work_id: str) -> List[str]:
        """预测用户可能的查询"""
        try:
            predictions = []
            
            # 基于历史查询模式
            user_patterns = self.user_patterns.get(user_id, {})
            top_patterns = sorted(user_patterns.items(), key=lambda x: x[1], reverse=True)[:5]
            predictions.extend([pattern for pattern, _ in top_patterns])
            
            # 基于最近查询
            recent = self.recent_queries.get(user_id, deque())
            if recent:
                recent_queries = [q['normalized'] for q in list(recent)[-3:]]
                predictions.extend(recent_queries)
            
            # 基于作品内容（章节标题等）
            work_predictions = await self._predict_work_queries(work_id, user_id)
            predictions.extend(work_predictions)
            
            return list(set(predictions))  # 去重
            
        except Exception as e:
            logger.error(f"预测用户查询失败: {e}")
            return []
    
    async def _predict_work_queries(self, work_id: str, user_id: int) -> List[str]:
        """基于作品内容预测查询"""
        try:
            predictions = []
            
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT title FROM index_entries WHERE work_id = ? AND user_id = ? ORDER BY updated_at DESC LIMIT 10",
                    (work_id, user_id)
                )
                
                for row in cursor:
                    title = row['title']
                    # 提取关键词
                    keywords = self._extract_keywords(title)
                    predictions.extend(keywords)
            
            return predictions[:10]  # 限制数量
            
        except Exception as e:
            logger.error(f"预测作品查询失败: {e}")
            return []
    
    async def _preload_content(self, user_id: int, work_id: str, predicted_queries: List[str]):
        """预加载内容到内存"""
        try:
            for query in predicted_queries[:3]:  # 只预加载前3个
                # 这里可以预先执行搜索，将结果缓存到内存
                cache_key = f"preload:{user_id}:{work_id}:{query}"
                # 简化实现，实际可以调用搜索服务
                self.memory_cache[cache_key] = {
                    'query': query,
                    'preloaded_at': datetime.now(),
                    'results': []  # 实际搜索结果
                }
            
            logger.debug(f"预加载完成: {len(predicted_queries)} 个查询")
            
        except Exception as e:
            logger.error(f"预加载内容失败: {e}")
    
    async def _check_work_index_freshness(self, user_id: int, work_id: str):
        """检查作品索引新鲜度"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    "SELECT COUNT(*) as total, COUNT(CASE WHEN status = 'completed' THEN 1 END) as completed FROM index_entries WHERE work_id = ? AND user_id = ?",
                    (work_id, user_id)
                )
                row = cursor.fetchone()
                
                if row and row[0] > 0:
                    completion_rate = row[1] / row[0]
                    if completion_rate < 0.8:  # 80% 完成率阈值
                        logger.info(f"索引完成率较低 ({completion_rate:.1%})，触发后台更新")
                        asyncio.create_task(self._background_reindex(user_id, work_id))
                
        except Exception as e:
            logger.error(f"检查索引新鲜度失败: {e}")
    
    async def _split_content_blocks(self, chapter_id: str, content: str) -> List[ContentBlock]:
        """将内容分割为块 - 类似 Cursor 的代码块分割"""
        try:
            blocks = []
            
            # 简单的段落分割（实际可以更智能）
            paragraphs = content.split('\n\n')
            current_pos = 0
            
            for i, paragraph in enumerate(paragraphs):
                if paragraph.strip():
                    block = ContentBlock(
                        block_id=f"{chapter_id}_block_{i}",
                        chapter_id=chapter_id,
                        work_id="",  # 会在上层填充
                        user_id=0,   # 会在上层填充
                        content=paragraph.strip(),
                        content_hash=hashlib.md5(paragraph.encode()).hexdigest(),
                        start_pos=current_pos,
                        end_pos=current_pos + len(paragraph),
                        block_type=self._detect_block_type(paragraph),
                        created_at=datetime.now(),
                        updated_at=datetime.now()
                    )
                    blocks.append(block)
                
                current_pos += len(paragraph) + 2  # +2 for \n\n
            
            return blocks
            
        except Exception as e:
            logger.error(f"分割内容块失败: {e}")
            return []
    
    def _detect_block_type(self, content: str) -> str:
        """检测内容块类型"""
        content = content.strip()
        
        # 对话检测
        if content.startswith('"') or content.startswith('"') or '说道' in content or '说：' in content:
            return 'dialogue'
        
        # 描述检测
        if any(word in content for word in ['描述', '看到', '听到', '感觉', '环境', '景色']):
            return 'description'
        
        # 默认为段落
        return 'paragraph'
    
    def _normalize_query(self, query: str) -> str:
        """标准化查询"""
        # 简单的标准化：去除标点、转小写、去除常用词
        import re
        normalized = re.sub(r'[^\w\s]', '', query.lower())
        # 可以添加更多标准化逻辑
        return normalized.strip()
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        # 简单的关键词提取
        import re
        words = re.findall(r'\w+', text)
        # 过滤常用词，提取有意义的词
        keywords = [w for w in words if len(w) > 1 and w not in ['的', '了', '是', '在', '有', '和']]
        return keywords[:5]  # 返回前5个
    
    async def _process_index_entry(self, entry: IndexEntry):
        """处理单个索引条目"""
        try:
            if entry.chapter_id in self.processing_tasks:
                return
            
            self.processing_tasks.add(entry.chapter_id)
            
            # 更新状态为处理中
            entry.status = IndexStatus.INDEXING
            await self._save_index_entry(entry)
            
            # 使用统一抽象索引（使用 NST）
            from app.services.core.unified_abstract_index import get_unified_abstract_index
            from app.db.session import SessionLocal
            
            # 创建数据库会话用于 LLM provider
            db = SessionLocal()
            try:
                unified_index = await get_unified_abstract_index(db=db)
                result = await unified_index.index_chapter(
                    chapter_id=entry.chapter_id,
                    work_id=entry.work_id,
                    user_id=entry.user_id,
                    title=entry.title,
                    content=entry.blocks[0].content if entry.blocks else "",
                    word_count=entry.word_count
                )
            finally:
                db.close()
            
            # 更新状态
            if result.get('success'):
                entry.status = IndexStatus.COMPLETED
                entry.indexed_at = datetime.now()
            else:
                entry.status = IndexStatus.FAILED
            
            await self._save_index_entry(entry)
            
            logger.info(f"✅ 索引处理完成: {entry.chapter_id} - {entry.status.value}")
            
        except Exception as e:
            logger.error(f"处理索引条目失败 {entry.chapter_id}: {e}")
            entry.status = IndexStatus.FAILED
            await self._save_index_entry(entry)
        finally:
            self.processing_tasks.discard(entry.chapter_id)
    
    async def _save_index_entry(self, entry: IndexEntry):
        """保存索引条目到数据库"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                # 保存主条目
                conn.execute("""
                    INSERT OR REPLACE INTO index_entries 
                    (entry_id, chapter_id, work_id, user_id, title, content_hash, word_count, status, indexed_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    entry.entry_id, entry.chapter_id, entry.work_id, entry.user_id,
                    entry.title, entry.content_hash, entry.word_count, entry.status.value,
                    entry.indexed_at, datetime.now()
                ))
                
                # 保存内容块
                for block in entry.blocks:
                    conn.execute("""
                        INSERT OR REPLACE INTO content_blocks
                        (block_id, entry_id, chapter_id, content, content_hash, start_pos, end_pos, block_type)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        block.block_id, entry.entry_id, block.chapter_id, block.content,
                        block.content_hash, block.start_pos, block.end_pos, block.block_type
                    ))
                
                conn.commit()
                
        except Exception as e:
            logger.error(f"保存索引条目失败: {e}")
    
    async def _cleanup_expired_cache(self):
        """清理过期缓存"""
        try:
            now = datetime.now()
            expired_keys = []
            
            for key, value in self.memory_cache.items():
                if isinstance(value, dict) and 'preloaded_at' in value:
                    if now - value['preloaded_at'] > timedelta(hours=1):
                        expired_keys.append(key)
            
            for key in expired_keys:
                del self.memory_cache[key]
            
            if expired_keys:
                logger.debug(f"清理过期缓存: {len(expired_keys)} 个条目")
                
        except Exception as e:
            logger.error(f"清理缓存失败: {e}")
    
    async def _optimize_database(self):
        """优化数据库"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("VACUUM")
                conn.execute("ANALYZE")
                
        except Exception as e:
            logger.error(f"数据库优化失败: {e}")
    
    async def _update_user_patterns(self, user_id: int):
        """更新用户查询模式到数据库"""
        try:
            patterns = self.user_patterns.get(user_id, {})
            if not patterns:
                return
            
            with sqlite3.connect(self.db_path) as conn:
                for pattern, frequency in patterns.items():
                    conn.execute("""
                        INSERT OR REPLACE INTO user_patterns (user_id, query_pattern, frequency, last_used)
                        VALUES (?, ?, ?, ?)
                    """, (user_id, pattern, frequency, datetime.now()))
                
                conn.commit()
                
        except Exception as e:
            logger.error(f"更新用户模式失败: {e}")
    
    async def _cleanup_memory_cache(self):
        """清理内存缓存"""
        try:
            # 保留最近的缓存，清理旧的
            cache_size = len(self.memory_cache)
            if cache_size > 1000:  # 缓存大小限制
                # 简单的 LRU 清理
                keys_to_remove = list(self.memory_cache.keys())[:-500]  # 保留最新的500个
                for key in keys_to_remove:
                    del self.memory_cache[key]
                
                logger.debug(f"清理内存缓存: {len(keys_to_remove)} 个条目")
                
        except Exception as e:
            logger.error(f"清理内存缓存失败: {e}")
    
    async def _background_reindex(self, user_id: int, work_id: str):
        """后台重新索引"""
        try:
            # 这里可以调用重新索引工具
            from app.novel_tools.reindex_tools import reindex_all_chapters_tool
            from app.db.session import SessionLocal
            from app.models import User
            
            db = SessionLocal()
            try:
                user = db.query(User).filter(User.id == user_id).first()
                if user:
                    await reindex_all_chapters_tool(
                        work_id=work_id,
                        force=False,
                        db=db,
                        user=user
                    )
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"后台重新索引失败: {e}")
    
    async def close(self):
        """关闭索引器"""
        try:
            if self.mmap_data:
                self.mmap_data.close()
            
            if self.mmap_file:
                self.mmap_file.close()
            
            logger.info("Cursor-like 索引器已关闭")
            
        except Exception as e:
            logger.error(f"关闭索引器失败: {e}")


# 全局实例
_cursor_like_indexer: Optional[CursorLikeIndexer] = None


async def get_cursor_like_indexer() -> CursorLikeIndexer:
    """获取 Cursor-like 索引器单例"""
    global _cursor_like_indexer
    if _cursor_like_indexer is None:
        _cursor_like_indexer = CursorLikeIndexer()
        await _cursor_like_indexer.initialize()
    return _cursor_like_indexer

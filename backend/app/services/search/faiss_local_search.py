"""
Faiss 本地向量搜索服务
完全模仿 Cursor 的本地向量搜索实现
"""

import os
import asyncio
import sqlite3
import numpy as np
import json
import pickle
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from datetime import datetime
import hashlib
from dataclasses import dataclass

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False

from app.core.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class VectorEntry:
    """向量条目"""
    id: str
    chapter_id: str
    work_id: str
    user_id: int
    content: str
    content_hash: str
    vector: np.ndarray
    metadata: Dict[str, Any]
    created_at: datetime


class VectorIndexEngine:
    """Faiss 本地向量搜索服务"""
    
    def __init__(self, data_dir: str = None):
        if not FAISS_AVAILABLE:
            raise ImportError("Faiss not available. Install with: pip install faiss-cpu")
        
        # 使用用户数据目录（桌面端）
        if data_dir is None:
            from app.core.settings import USER_DATA_DIR
            data_dir = os.path.join(USER_DATA_DIR, "index", "faiss")
        
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # 数据库和索引文件
        self.db_path = self.data_dir / "vectors.db"
        self.index_path = self.data_dir / "faiss.index"
        self.metadata_path = self.data_dir / "metadata.pkl"
        
        # Faiss 索引
        self.dimension = None  # 将从嵌入服务动态获取
        self.index: Optional[faiss.Index] = None
        self.id_to_metadata: Dict[int, Dict[str, Any]] = {}
        self.content_hash_to_id: Dict[str, int] = {}
        self.next_id = 0
        
        # 嵌入服务
        self.embedding_service = None
        
    async def _execute_async(self, func, *args):
        """在线程池中执行同步操作"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, func, *args)
        
    async def initialize(self):
        """初始化 Faiss 搜索服务"""
        try:
            # 1. 初始化嵌入服务（使用统一接口）
            from app.services.search.embedding_service import get_embedding_service
            self.embedding_service = await get_embedding_service()
            
            # 2. 获取嵌入维度
            test_vector = await self.embedding_service.get_embedding("test")
            if test_vector:
                self.dimension = len(test_vector)
                logger.info(f"📏 嵌入维度: {self.dimension}")
            else:
                # 降级：使用默认维度
                self.dimension = 1536  # OpenAI text-embedding-3-small 默认维度
                logger.warning(f"⚠️  无法获取嵌入维度，使用默认值: {self.dimension}")
            
            # 3. 初始化数据库
            await self._init_database()
            
            # 4. 加载或创建 Faiss 索引
            await self._load_or_create_index()
            
            # 5. 加载元数据
            await self._load_metadata()
            
            logger.info(f"✅ Faiss 本地搜索初始化完成，索引大小: {self.index.ntotal}")
            
        except Exception as e:
            logger.error(f"❌ Faiss 搜索初始化失败: {e}")
            raise
    
    def _init_db_sync(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS vector_entries (
                    id INTEGER PRIMARY KEY,
                    chapter_id TEXT NOT NULL,
                    work_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    content_hash TEXT UNIQUE NOT NULL,
                    vector_id INTEGER NOT NULL,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 创建索引
            conn.execute("CREATE INDEX IF NOT EXISTS idx_content_hash ON vector_entries(content_hash)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_work ON vector_entries(user_id, work_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chapter ON vector_entries(chapter_id)")
            
            conn.commit()

    async def _init_database(self):
        """初始化 SQLite 数据库"""
        await self._execute_async(self._init_db_sync)
    
    async def _load_or_create_index(self):
        """加载或创建 Faiss 索引"""
        if self.index_path.exists():
            # 加载现有索引
            self.index = faiss.read_index(str(self.index_path))
            logger.info(f"加载现有 Faiss 索引: {self.index.ntotal} 个向量")
            
            # 检查维度是否匹配
            if self.index.d != self.dimension:
                logger.warning(
                    f"⚠️  索引维度不匹配！\n"
                    f"   索引维度: {self.index.d}\n"
                    f"   嵌入维度: {self.dimension}\n"
                    f"   将重建索引..."
                )
                # 重建索引
                await self._rebuild_index_with_new_dimension()
        else:
            # 创建新索引 - 使用 HNSW 算法，类似 Cursor
            # HNSW 提供了很好的查询性能和内存效率平衡
            self.index = faiss.IndexHNSWFlat(self.dimension, 32)  # 32 是连接数
            self.index.hnsw.efConstruction = 200  # 构建时的搜索深度
            self.index.hnsw.efSearch = 50        # 搜索时的深度
            logger.info(f"创建新的 HNSW Faiss 索引 (维度: {self.dimension})")
    
    async def _rebuild_index_with_new_dimension(self):
        """使用新维度重建索引"""
        logger.info(f"🔄 开始重建索引，新维度: {self.dimension}")
        
        # 创建新索引
        new_index = faiss.IndexHNSWFlat(self.dimension, 32)
        new_index.hnsw.efConstruction = 200
        new_index.hnsw.efSearch = 50
        
        # 清空旧数据
        self.index = new_index
        self.id_to_metadata.clear()
        self.content_hash_to_id.clear()
        self.next_id = 0
        
        # 保存新索引
        await self._save_index_and_metadata()
        
        logger.info("✅ 索引重建完成")
    
    async def _load_metadata(self):
        """加载元数据"""
        try:
            if self.metadata_path.exists():
                with open(self.metadata_path, 'rb') as f:
                    data = pickle.load(f)
                    self.id_to_metadata = data.get('id_to_metadata', {})
                    self.content_hash_to_id = data.get('content_hash_to_id', {})
                    self.next_id = data.get('next_id', 0)
                    logger.info(f"加载元数据: {len(self.id_to_metadata)} 个条目")
            
            # 从数据库同步元数据
            await self._sync_metadata_from_db()
            
            # 检查索引和数据库的一致性
            await self._check_index_consistency()
            
        except Exception as e:
            logger.error(f"加载元数据失败: {e}")
            self.id_to_metadata = {}
            self.content_hash_to_id = {}
            self.next_id = 0
    
    def _sync_metadata_sync(self):
        content_hash_to_id = {}
        id_to_metadata = {}
        next_id = 0
        
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM vector_entries")
            
            for row in cursor:
                vector_id = row['vector_id']
                content_hash = row['content_hash']
                
                content_hash_to_id[content_hash] = vector_id
                id_to_metadata[vector_id] = {
                    'chapter_id': row['chapter_id'],
                    'work_id': row['work_id'],
                    'user_id': row['user_id'],
                    'content': row['content'],
                    'content_hash': content_hash,
                    'metadata': json.loads(row['metadata']) if row['metadata'] else {},
                    'created_at': row['created_at']
                }
                
                if vector_id >= next_id:
                    next_id = vector_id + 1
                    
        return content_hash_to_id, id_to_metadata, next_id

    async def _sync_metadata_from_db(self):
        """从数据库同步元数据"""
        try:
            content_hash_to_id, id_to_metadata, next_id = await self._execute_async(self._sync_metadata_sync)
            
            # Update internal state (merging if needed, but here usually overwrite or update)
            self.content_hash_to_id.update(content_hash_to_id)
            self.id_to_metadata.update(id_to_metadata)
            if next_id > self.next_id:
                self.next_id = next_id
                        
        except Exception as e:
            logger.error(f"同步元数据失败: {e}")
    
    async def _check_index_consistency(self):
        """检查索引和数据库的一致性"""
        try:
            db_count = len(self.id_to_metadata)
            index_count = self.index.ntotal if self.index else 0
            
            logger.info(f"一致性检查: 数据库={db_count}, 索引={index_count}")
            
            if db_count != index_count:
                logger.warning(f"索引不一致，需要重建: 数据库有 {db_count} 条记录，索引有 {index_count} 个向量")
                await self._rebuild_index_from_db()
            else:
                logger.info("索引一致性检查通过")
                
        except Exception as e:
            logger.error(f"一致性检查失败: {e}")
    
    async def _rebuild_index_from_db(self):
        """从数据库重建索引"""
        try:
            logger.info("开始从数据库重建 Faiss 索引...")
            
            # 创建新索引
            new_index = faiss.IndexHNSWFlat(self.dimension, 32)
            new_index.hnsw.efConstruction = 200
            new_index.hnsw.efSearch = 50
            
            # 重新生成所有向量
            vectors = []
            vector_id_mapping = {}  # 旧ID -> 新ID映射
            new_next_id = 0
            
            for old_vector_id, metadata in self.id_to_metadata.items():
                content = metadata['content']
                if content and content.strip():
                    # 重新生成向量
                    vector = await self._get_embedding(content)
                    if vector:
                        vectors.append(vector)
                        vector_id_mapping[old_vector_id] = new_next_id
                        
                        # 更新元数据中的向量ID
                        metadata_copy = metadata.copy()
                        self.id_to_metadata[new_next_id] = metadata_copy
                        
                        new_next_id += 1
                
                # 删除旧的元数据条目
                if old_vector_id != vector_id_mapping.get(old_vector_id):
                    if old_vector_id in self.id_to_metadata:
                        del self.id_to_metadata[old_vector_id]
            
            # 批量添加向量到新索引
            if vectors:
                vectors_np = np.array(vectors, dtype=np.float32)
                new_index.add(vectors_np)
                logger.info(f"重建索引完成: 添加了 {len(vectors)} 个向量")
            
            # 替换索引
            self.index = new_index
            self.next_id = new_next_id
            
            # 保存重建后的索引
            await self._save_index_and_metadata()
            
            logger.info(f"✅ 索引重建完成: {self.index.ntotal} 个向量")
            
        except Exception as e:
            logger.error(f"重建索引失败: {e}")
    
    async def add_or_update_content(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        content: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """添加或更新内容"""
        try:
            if not content.strip():
                return False
            
            # 获取章节标题
            title = metadata.get('title', '') if metadata else ''
            word_count = metadata.get('word_count', len(content)) if metadata else len(content)
            
            # 生成章节分析（结构化元数据）
            try:
                from app.services.search.chapter_analyzer import get_chapter_analyzer
                analyzer = await get_chapter_analyzer()
                analysis = await analyzer.analyze_chapter(title, content, word_count)
                
                # 将分析结果添加到元数据
                if metadata is None:
                    metadata = {}
                metadata['analysis'] = analysis
                
                logger.debug(f"章节分析完成: {title} - {analysis['summary'][:50]}...")
            except Exception as e:
                logger.warning(f"章节分析失败: {e}")
                analysis = {}
            
            # 组合标题和内容用于索引（Cursor 策略：标题权重更高）
            # 标题重复3次以提高权重
            # 添加摘要以增强语义理解
            summary = analysis.get('summary', '') if analysis else ''
            indexable_text = f"{title} {title} {title}\n{summary}\n\n{content}" if title else content
            
            # 计算内容哈希（包含标题）
            content_hash = hashlib.sha256(indexable_text.encode()).hexdigest()
            
            # 检查是否已存在
            if content_hash in self.content_hash_to_id:
                logger.debug(f"内容未变化，跳过: {chapter_id}")
                return True
            
            # 生成向量（基于标题+摘要+内容）
            vector = await self._get_embedding(indexable_text)
            if vector is None:
                logger.warning(f"无法生成向量: {chapter_id}")
                return False
            
            # 添加到 Faiss 索引
            vector_id = self.next_id
            self.next_id += 1
            
            # 验证向量维度
            vector_np = np.array([vector], dtype=np.float32)
            expected_dim = self.index.d  # Faiss 索引的维度
            actual_dim = vector_np.shape[1]
            
            if actual_dim != expected_dim:
                logger.error(
                    f"向量维度不匹配: chapter_id={chapter_id}\n"
                    f"   期望维度: {expected_dim}\n"
                    f"   实际维度: {actual_dim}\n"
                    f"   向量形状: {vector_np.shape}"
                )
                return False
            
            self.index.add(vector_np)
            


            meta_dict = {
                'chapter_id': chapter_id,
                'work_id': work_id,
                'user_id': user_id,
                'content': content,
                'content_hash': content_hash,
                'created_at': datetime.now().isoformat()
            }
            
            # 将 metadata 中的字段提升到顶层
            if metadata:
                meta_dict['title'] = metadata.get('title', '')
                meta_dict['word_count'] = metadata.get('word_count', 0)
                meta_dict['analysis'] = metadata.get('analysis', {})
                # 保留原始 metadata 以防需要
                meta_dict['_original_metadata'] = metadata
            
            self.id_to_metadata[vector_id] = meta_dict
            self.content_hash_to_id[content_hash] = vector_id
            
            # 保存到数据库
            await self._save_to_database(vector_id, chapter_id, work_id, user_id, content, content_hash, metadata)
            
            # 定期保存索引和元数据
            if self.index.ntotal % 10 == 0:  # 每10个向量保存一次
                await self._save_index_and_metadata()
            
            # 立即保存（确保数据不丢失）
            await self._save_index_and_metadata()
            
            logger.info(f"✅ 向量添加成功: {chapter_id}, 索引大小: {self.index.ntotal}")
            return True
            
        except Exception as e:
            logger.error(
                f"添加内容失败 {chapter_id}:\n"
                f"   错误类型: {type(e).__name__}\n"
                f"   错误信息: {str(e)}\n"
                f"   work_id: {work_id}\n"
                f"   user_id: {user_id}\n"
                f"   content_length: {len(content) if content else 0}",
                exc_info=True
            )
            return False
    
    async def search_similar(
        self,
        query: str,
        work_id: Optional[str] = None,
        user_id: Optional[int] = None,
        limit: int = 10,
        score_threshold: float = 0.7
    ) -> List[Dict[str, Any]]:
        """搜索相似内容"""
        try:
            if self.index.ntotal == 0:
                return []
            
            # 生成查询向量
            query_vector = await self._get_embedding(query)
            if query_vector is None:
                return []
            
            # 搜索
            query_np = np.array([query_vector], dtype=np.float32)
            
            # 搜索更多结果，然后过滤
            search_limit = min(limit * 3, self.index.ntotal)
            distances, indices = self.index.search(query_np, search_limit)
            
            results = []
            for i, (distance, idx) in enumerate(zip(distances[0], indices[0])):
                if idx == -1:  # Faiss 返回 -1 表示无效结果
                    continue
                
                # 计算相似度分数 (距离越小，相似度越高)
                similarity = 1.0 / (1.0 + distance)
                
                if similarity < score_threshold:
                    continue
                
                # 获取元数据
                metadata = self.id_to_metadata.get(idx)
                if not metadata:
                    continue
                
                # 应用过滤条件
                if work_id and metadata['work_id'] != work_id:
                    continue
                if user_id and metadata['user_id'] != user_id:
                    continue
                
                result = {
                    'chapter_id': metadata['chapter_id'],
                    'work_id': metadata['work_id'],
                    'user_id': metadata['user_id'],
                    'content': metadata['content'],
                    'similarity': similarity,
                    'distance': float(distance),
                    'metadata': {
                        'title': metadata.get('title', ''),
                        'word_count': metadata.get('word_count', 0),
                        'analysis': metadata.get('analysis', {})
                    }
                }
                results.append(result)
                
                if len(results) >= limit:
                    break
            
            # 按相似度排序
            results.sort(key=lambda x: x['similarity'], reverse=True)
            
            logger.info(f"向量搜索完成: 查询='{query}', 结果={len(results)}")
            return results
            
        except Exception as e:
            logger.error(f"向量搜索失败: {e}")
            return []
    
    async def _get_embedding(self, text: str) -> Optional[List[float]]:
        """获取文本嵌入向量"""
        try:
            if not self.embedding_service:
                return None
            
            vector = await self.embedding_service.get_embedding(text)
            return vector
            
        except Exception as e:
            logger.error(f"获取嵌入向量失败: {e}")
            return None
    
    def _save_db_sync(self, vector_id, chapter_id, work_id, user_id, content, content_hash, metadata):
        """同步保存到数据库"""
        try:
            # 序列化 metadata
            metadata_json = None
            if metadata:
                try:
                    metadata_json = json.dumps(metadata)
                except (TypeError, ValueError) as e:
                    logger.error(f"metadata 序列化失败: {e}, metadata={metadata}")
                    metadata_json = json.dumps({"error": "serialization_failed"})
            
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO vector_entries
                    (vector_id, chapter_id, work_id, user_id, content, content_hash, metadata, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    vector_id, chapter_id, work_id, user_id, content, content_hash,
                    metadata_json,
                    datetime.now().isoformat()
                ))
                conn.commit()
        except Exception as e:
            logger.error(
                f"数据库保存失败:\n"
                f"   错误类型: {type(e).__name__}\n"
                f"   错误信息: {str(e)}\n"
                f"   chapter_id: {chapter_id}\n"
                f"   vector_id: {vector_id}",
                exc_info=True
            )
            raise

    async def _save_to_database(
        self,
        vector_id: int,
        chapter_id: str,
        work_id: str,
        user_id: int,
        content: str,
        content_hash: str,
        metadata: Optional[Dict[str, Any]]
    ):
        """保存到数据库"""
        try:
            await self._execute_async(
                self._save_db_sync,
                vector_id, chapter_id, work_id, user_id, content, content_hash, metadata
            )
        except Exception as e:
            logger.error(f"保存到数据库失败: {e}")
    
    def _save_index_sync(self, index_copy, metadata):
        """同步保存索引和元数据"""
        try:
            faiss.write_index(index_copy, str(self.index_path))
            with open(self.metadata_path, 'wb') as f:
                pickle.dump(metadata, f)
        except Exception as e:
            logger.error(f"同步保存失败: {e}")
            raise

    async def _save_index_and_metadata(self):
        """保存索引和元数据（异步包装）"""
        try:
            # 浅拷贝 metadata 避免线程竞争
            metadata = {
                'id_to_metadata': self.id_to_metadata.copy(),
                'content_hash_to_id': self.content_hash_to_id.copy(),
                'next_id': self.next_id
            }
            
            # 由于 Faiss 索引对象不能轻易拷贝且 write_index 可能不线程安全（取决于实现），
            # 但这里我们是在 asyncio executor 中运行，只要没有其他线程同时写 index 应该还好。
            # 为安全起见，我们直接传递 self.index。
            # 注意：如果 write_index 期间 vector 被添加，可能会有竞争，但 Faiss 通常处理得当，
            # 或者我们可以加锁，但这里为了性能先简单处理。
            
            await self._execute_async(self._save_index_sync, self.index, metadata)
            
            logger.debug("索引和元数据已保存")
            
        except Exception as e:
            logger.error(f"保存索引和元数据失败: {e}")
    
    def _get_stats_sync(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT COUNT(*) as total FROM vector_entries")
            return cursor.fetchone()[0]

    async def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        try:
            db_count = await self._execute_async(self._get_stats_sync)
            
            return {
                'faiss_index_size': self.index.ntotal if self.index else 0,
                'database_entries': db_count,
                'metadata_entries': len(self.id_to_metadata),
                'dimension': self.dimension,
                'index_type': type(self.index).__name__ if self.index else None
            }
            
        except Exception as e:
            logger.error(f"获取统计信息失败: {e}")
            return {}
    
    def _get_content_ids_sync(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT DISTINCT chapter_id FROM vector_entries")
            return [row[0] for row in cursor.fetchall()]

    async def get_all_content_ids(self) -> List[str]:
        """
        获取所有已索引的章节ID
        
        用于索引清理服务检查孤立索引
        
        Returns:
            所有章节ID列表
        """
        try:
            return await self._execute_async(self._get_content_ids_sync)
        except Exception as e:
            logger.error(f"获取章节ID列表失败: {e}")
            return []
    
    async def delete_content(self, chapter_id: str) -> bool:
        """
        删除指定章节的索引
        
        用于索引清理服务删除孤立索引
        
        Args:
            chapter_id: 章节ID
            
        Returns:
            是否成功删除
        """
        return await self.remove_content(chapter_id)
    
    def _remove_content_sync(self, chapter_id):
        removed_ids = []
        removed_hashes = []
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT vector_id, content_hash FROM vector_entries WHERE chapter_id = ?", (chapter_id,))
            rows = cursor.fetchall()
            
            for vector_id, content_hash in rows:
                removed_ids.append(vector_id)
                removed_hashes.append(content_hash)
            
            # 从数据库删除
            conn.execute("DELETE FROM vector_entries WHERE chapter_id = ?", (chapter_id,))
            conn.commit()
        return removed_ids, removed_hashes

    async def remove_content(self, chapter_id: str) -> bool:
        """删除内容（注意：Faiss 不支持直接删除，需要重建索引）"""
        try:
            # 从数据库删除
            removed_ids, removed_hashes = await self._execute_async(self._remove_content_sync, chapter_id)
            
            for vector_id in removed_ids:
                if vector_id in self.id_to_metadata:
                    del self.id_to_metadata[vector_id]
            
            for content_hash in removed_hashes:
                if content_hash in self.content_hash_to_id:
                    del self.content_hash_to_id[content_hash]
            
            # 注意：这里没有从 Faiss 索引中删除，因为 Faiss 不支持删除
            # 如果需要真正删除，需要重建整个索引
            logger.info(f"内容已从元数据中删除: {chapter_id}")
            return True
            
        except Exception as e:
            logger.error(f"删除内容失败 {chapter_id}: {e}")
            return False
    
            
    def _fetch_rebuild_data_sync(self, work_id=None, user_id=None):
        results = []
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            
            query = "SELECT * FROM vector_entries"
            params = []
            
            if work_id or user_id:
                conditions = []
                if work_id:
                    conditions.append("work_id = ?")
                    params.append(work_id)
                if user_id:
                    conditions.append("user_id = ?")
                    params.append(user_id)
                query += " WHERE " + " AND ".join(conditions)
            
            cursor = conn.execute(query, params)
            for row in cursor:
                results.append({
                    'chapter_id': row['chapter_id'],
                    'work_id': row['work_id'],
                    'user_id': row['user_id'],
                    'content': row['content'],
                    'content_hash': row['content_hash'],
                    'metadata': row['metadata'],
                    'created_at': row['created_at']
                })
        return results

    async def rebuild_index(self, work_id: Optional[str] = None, user_id: Optional[int] = None):
        """重建索引（用于删除操作后的清理）"""
        try:
            logger.info("开始重建 Faiss 索引...")
            
            # 创建新索引
            new_index = faiss.IndexHNSWFlat(self.dimension, 32)
            new_index.hnsw.efConstruction = 200
            new_index.hnsw.efSearch = 50
            
            new_id_to_metadata = {}
            new_content_hash_to_id = {}
            new_next_id = 0
            
            # 从数据库重新加载所有数据
            rows = await self._execute_async(self._fetch_rebuild_data_sync, work_id, user_id)
            
            vectors = []
            for row in rows:
                # 重新生成向量
                vector = await self._get_embedding(row['content'])
                if vector:
                    vectors.append(vector)
                    
                    # 更新元数据
                    new_id_to_metadata[new_next_id] = {
                        'chapter_id': row['chapter_id'],
                        'work_id': row['work_id'],
                        'user_id': row['user_id'],
                        'content': row['content'],
                        'content_hash': row['content_hash'],
                        'metadata': json.loads(row['metadata']) if row['metadata'] else {},
                        'created_at': row['created_at']
                    }
                    new_content_hash_to_id[row['content_hash']] = new_next_id
                    new_next_id += 1
            
            # 批量添加向量
            if vectors:
                vectors_np = np.array(vectors, dtype=np.float32)
                new_index.add(vectors_np)
            
            # 替换旧索引
            self.index = new_index
            self.id_to_metadata = new_id_to_metadata
            self.content_hash_to_id = new_content_hash_to_id
            self.next_id = new_next_id
            
            # 保存新索引
            await self._save_index_and_metadata()
            
            logger.info(f"✅ 索引重建完成: {self.index.ntotal} 个向量")
            
        except Exception as e:
            logger.error(f"重建索引失败: {e}")
    
    async def close(self):
        """关闭服务"""
        try:
            # 保存索引和元数据
            await self._save_index_and_metadata()
            logger.info("Faiss 本地搜索服务已关闭")
            
        except Exception as e:
            logger.error(f"关闭服务失败: {e}")


# 全局实例
_vector_index: Optional[VectorIndexEngine] = None


async def get_vector_index() -> Optional[VectorIndexEngine]:
    """获取 Faiss 搜索服务单例"""
    global _vector_index
    
    if not FAISS_AVAILABLE:
        logger.warning("Faiss 不可用，请安装: pip install faiss-cpu")
        return None
    
    if _vector_index is None:
        try:
            _vector_index = VectorIndexEngine()
            await _vector_index.initialize()
        except Exception as e:
            logger.error(f"Faiss 搜索服务初始化失败: {e}")
            return None
    
    return _vector_index

"""
角色索引服务
为角色信息建立向量索引，支持语义搜索
"""

import asyncio
import sqlite3
import numpy as np
import json
import pickle
from typing import Dict, List, Optional, Any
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
from app.services.search.openai_embedding_service import get_openai_embedding_service
from app.services.search.smart_index_base import SmartIndexExtractor, IndexConfig, IndexMetadata
from app.services.search.bm25_search import get_bm25_search_service

logger = get_logger(__name__)


@dataclass
class CharacterIndexEntry:
    """角色索引条目"""
    id: str
    character_id: str
    work_id: str
    user_id: int
    name: str
    content: str  # 组合的角色信息文本
    content_hash: str
    vector: np.ndarray
    metadata: Dict[str, Any]
    created_at: datetime


class CharacterIndexService:
    """角色索引服务"""
    
    def __init__(self, data_dir: str = "./data/character_index"):
        if not FAISS_AVAILABLE:
            raise ImportError("Faiss not available. Install with: pip install faiss-cpu")
        
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # 数据库和索引文件
        self.db_path = self.data_dir / "characters.db"
        self.index_path = self.data_dir / "character_faiss.index"
        self.metadata_path = self.data_dir / "character_metadata.pkl"
        
        # Faiss 索引
        self.dimension = 3072  # OpenAI text-embedding-3-large 维度
        self.index: Optional[faiss.Index] = None
        self.id_to_metadata: Dict[int, Dict[str, Any]] = {}
        self.character_hash_to_id: Dict[str, int] = {}
        self.next_id = 0
        
        # 嵌入服务
        self.embedding_service = None
        self.extractor = SmartIndexExtractor()
        self.bm25_service = None  # BM25 搜索服务
        
        # 智能索引提取器
        self.extractor = SmartIndexExtractor(IndexConfig(
            indexed_fields=['name', 'background', 'personality', 'appearance', 
                          'relationship', 'status', 'other', 'description'],
            field_formatters={
                'name': lambda v: f"角色名称：{v}",
                'background': lambda v: f"背景：{v}",
                'personality': lambda v: f"性格：{v}",
                'appearance': lambda v: f"外貌：{v}",
                'relationship': lambda v: f"关系：{v}",
                'status': lambda v: f"状态：{v}",
                'other': lambda v: f"其他：{v}",
                'description': lambda v: f"描述：{v}",
            }
        ))
        
    async def initialize(self):
        """初始化角色索引服务"""
        try:
            # 初始化嵌入服务
            self.embedding_service = get_openai_embedding_service()
            
            # 初始化 BM25 服务
            try:
                self.bm25_service = await get_bm25_search_service()
                logger.info("✅ 角色 BM25 搜索服务已初始化")
            except Exception as e:
                logger.warning(f"⚠️ 角色 BM25 服务初始化失败: {e}")
            
            # 加载或创建 Faiss 索引
            await self._load_or_create_index()
            
            # 加载元数据
            await self._load_metadata()
            
            logger.info(f"✅ 角色索引服务初始化完成，索引大小: {self.index.ntotal}")
            
        except Exception as e:
            logger.error(f"❌ 角色索引初始化失败: {e}")
            raise
    
    async def _init_database(self):
        """初始化 SQLite 数据库"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS character_index (
                    id INTEGER PRIMARY KEY,
                    character_id TEXT NOT NULL,
                    work_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    content TEXT NOT NULL,
                    content_hash TEXT UNIQUE NOT NULL,
                    vector_id INTEGER NOT NULL,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 创建索引
            conn.execute("CREATE INDEX IF NOT EXISTS idx_character_hash ON character_index(content_hash)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_work ON character_index(user_id, work_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_character_id ON character_index(character_id)")
            
            conn.commit()
    
    async def _load_or_create_index(self):
        """加载或创建 Faiss 索引"""
        if self.index_path.exists():
            self.index = faiss.read_index(str(self.index_path))
            logger.info(f"加载现有角色索引: {self.index.ntotal} 个向量")
        else:
            # 使用 HNSW 算法
            self.index = faiss.IndexHNSWFlat(self.dimension, 32)
            self.index.hnsw.efConstruction = 200
            self.index.hnsw.efSearch = 50
            logger.info("创建新的角色 HNSW 索引")
    
    async def _load_metadata(self):
        """加载元数据"""
        try:
            if self.metadata_path.exists():
                with open(self.metadata_path, 'rb') as f:
                    data = pickle.load(f)
                    self.id_to_metadata = data.get('id_to_metadata', {})
                    self.character_hash_to_id = data.get('character_hash_to_id', {})
                    self.next_id = data.get('next_id', 0)
                    logger.info(f"加载角色元数据: {len(self.id_to_metadata)} 个条目")
        except Exception as e:
            logger.error(f"加载角色元数据失败: {e}")
            self.id_to_metadata = {}
            self.character_hash_to_id = {}
            self.next_id = 0
    
    async def _save_metadata(self):
        """保存元数据"""
        try:
            data = {
                'id_to_metadata': self.id_to_metadata,
                'character_hash_to_id': self.character_hash_to_id,
                'next_id': self.next_id
            }
            with open(self.metadata_path, 'wb') as f:
                pickle.dump(data, f)
        except Exception as e:
            logger.error(f"保存角色元数据失败: {e}")
    
    def _build_character_content(self, character_data: Dict[str, Any], relationships: Optional[List[Dict[str, Any]]] = None) -> str:
        """构建角色的完整文本内容用于索引（使用智能提取器）"""
        # 基础角色信息
        content = self.extractor.extract_from_dict(character_data)
        
        # 添加关系网信息
        if relationships:
            rel_parts = []
            for rel in relationships:
                source_name = rel.get('source_character_name', '')
                target_name = rel.get('target_character_name', '')
                rel_label = rel.get('relationship_label', '')
                rel_type = rel.get('relationship_type', '')
                
                if source_name and target_name:
                    rel_text = f"{source_name} 与 {target_name}"
                    if rel_label:
                        rel_text += f" - {rel_label}"
                    if rel_type:
                        rel_text += f" ({rel_type})"
                    rel_parts.append(rel_text)
            
            if rel_parts:
                content += "\n\n角色关系网络：\n" + "\n".join(rel_parts)
        
        return content
    
    async def index_character(
        self,
        character_id: str,
        work_id: str,
        user_id: int,
        character_data: Dict[str, Any],
        relationships: Optional[List[Dict[str, Any]]] = None
    ) -> bool:
        """索引单个角色（包含关系网信息）"""
        try:
            # 构建角色内容（包含关系网）
            content = self._build_character_content(character_data, relationships)
            if not content.strip():
                logger.warning(f"角色 {character_id} 没有可索引的内容")
                return False
            
            # 计算内容哈希（使用智能提取器）
            content_hash = self.extractor.compute_content_hash(content)
            
            # 检查是否已存在
            if content_hash in self.character_hash_to_id:
                logger.debug(f"角色 {character_id} 内容未变化，跳过索引")
                return True
            
            # 生成嵌入向量
            embedding = await self.embedding_service.get_embedding(content)
            vector = np.array(embedding, dtype=np.float32).reshape(1, -1)
            
            # 添加到 Faiss 索引
            vector_id = self.next_id
            self.index.add(vector)
            
            # 同时添加到 BM25 索引
            if self.bm25_service:
                try:
                    await self.bm25_service.add_or_update_document(
                        chapter_id=f"char_{character_id}",
                        work_id=work_id,
                        user_id=user_id,
                        title=character_data.get('name', ''),
                        content=content,
                        metadata={'type': 'character', 'character_id': character_id}
                    )
                except Exception as e:
                    logger.warning(f"添加角色到 BM25 失败: {e}")
            
            # 保存元数据
            metadata = {
                'character_id': character_id,
                'work_id': work_id,
                'user_id': user_id,
                'name': character_data.get('name', ''),
                'content': content,
                'content_hash': content_hash,
                'created_at': datetime.now().isoformat()
            }
            
            self.id_to_metadata[vector_id] = metadata
            self.character_hash_to_id[content_hash] = vector_id
            self.next_id += 1
            
            # 保存到数据库
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO character_index 
                    (character_id, work_id, user_id, name, content, content_hash, vector_id, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    character_id,
                    work_id,
                    user_id,
                    character_data.get('name', ''),
                    content,
                    content_hash,
                    vector_id,
                    json.dumps(metadata)
                ))
                conn.commit()
            
            # 持久化索引和元数据
            await self._save_index()
            await self._save_metadata()
            
            logger.info(f"✅ 角色 {character_data.get('name')} 索引成功")
            return True
            
        except Exception as e:
            logger.error(f"❌ 索引角色失败: {e}")
            return False
    
    async def _save_index(self):
        """保存 Faiss 索引"""
        try:
            faiss.write_index(self.index, str(self.index_path))
        except Exception as e:
            logger.error(f"保存角色索引失败: {e}")
    
    async def search_characters(
        self,
        query: str,
        user_id: int,
        work_id: Optional[str] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索相关角色（混合搜索：BM25 + 向量）"""
        try:
            if self.index.ntotal == 0:
                return []
            
            # 如果 BM25 可用，使用混合搜索
            if self.bm25_service:
                return await self._hybrid_search_characters(query, user_id, work_id, top_k)
            
            # 回退到纯向量搜索
            return await self._vector_search_characters(query, user_id, work_id, top_k)
            
        except Exception as e:
            logger.error(f"搜索角色失败: {e}")
            return []
    
    async def _vector_search_characters(
        self,
        query: str,
        user_id: int,
        work_id: Optional[str],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """纯向量搜索（回退方案）"""
        # 生成查询向量
        query_embedding = await self.embedding_service.get_embedding(query)
        query_vector = np.array(query_embedding, dtype=np.float32).reshape(1, -1)
        
        # 搜索
        distances, indices = self.index.search(query_vector, min(top_k * 3, self.index.ntotal))
        
        # 过滤结果
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx == -1:
                continue
            
            metadata = self.id_to_metadata.get(int(idx))
            if not metadata:
                continue
            
            # 用户隔离
            if metadata['user_id'] != user_id:
                continue
            
            # 作品过滤
            if work_id and metadata['work_id'] != work_id:
                continue
            
            results.append({
                'character_id': metadata['character_id'],
                'name': metadata['name'],
                'content': metadata['content'],
                'score': float(dist),
                'metadata': metadata
            })
            
            if len(results) >= top_k:
                break
        
        return results
    
    async def _hybrid_search_characters(
        self,
        query: str,
        user_id: int,
        work_id: Optional[str],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """混合搜索（BM25 + 向量）"""
        # BM25 关键词搜索
        bm25_results = await self.bm25_service.search(
            query=query,
            work_id=work_id,
            user_id=user_id,
            limit=top_k * 2
        )
        
        # 过滤出角色类型
        bm25_char_results = [
            r for r in bm25_results 
            if r.get('metadata', {}).get('type') == 'character'
        ]
        
        # 向量搜索
        vector_results = await self._vector_search_characters(query, user_id, work_id, top_k * 2)
        
        # 归一化分数
        if bm25_char_results:
            max_bm25 = max(r['score'] for r in bm25_char_results)
            for r in bm25_char_results:
                r['bm25_score'] = r['score'] / max_bm25 if max_bm25 > 0 else 0
                r['vector_score'] = 0
        
        if vector_results:
            max_vector = max(r['score'] for r in vector_results)
            for r in vector_results:
                r['vector_score'] = r['score'] / max_vector if max_vector > 0 else 0
                r['bm25_score'] = 0
        
        # 合并结果（按 character_id）
        merged = {}
        for r in bm25_char_results:
            char_id = r['metadata'].get('character_id')
            if char_id:
                merged[char_id] = {
                    'character_id': char_id,
                    'name': r['title'],
                    'content': r['content'],
                    'bm25_score': r['bm25_score'],
                    'vector_score': 0,
                    'metadata': r['metadata']
                }
        
        for r in vector_results:
            char_id = r['character_id']
            if char_id in merged:
                merged[char_id]['vector_score'] = r['vector_score']
            else:
                merged[char_id] = {
                    'character_id': char_id,
                    'name': r['name'],
                    'content': r['content'],
                    'bm25_score': 0,
                    'vector_score': r['vector_score'],
                    'metadata': r['metadata']
                }
        
        # 计算最终分数（角色搜索：BM25 权重更高）
        for char_id, data in merged.items():
            data['final_score'] = 0.6 * data['bm25_score'] + 0.4 * data['vector_score']
        
        # 排序并返回
        results = sorted(merged.values(), key=lambda x: x['final_score'], reverse=True)[:top_k]
        
        logger.info(f"角色混合搜索完成: 查询='{query}', BM25={len(bm25_char_results)}, 向量={len(vector_results)}, 最终={len(results)}")
        
        return results
    
    async def delete_character(self, character_id: str, user_id: int) -> bool:
        """删除角色索引"""
        try:
            # 从数据库删除
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    DELETE FROM character_index 
                    WHERE character_id = ? AND user_id = ?
                """, (character_id, user_id))
                conn.commit()
            
            # 注意：Faiss 不支持直接删除，需要重建索引
            # 这里我们只标记删除，定期重建索引
            logger.info(f"✅ 角色 {character_id} 索引已标记删除")
            return True
            
        except Exception as e:
            logger.error(f"删除角色索引失败: {e}")
            return False
    
    async def rebuild_index(self, user_id: int, work_id: Optional[str] = None):
        """重建索引（清理已删除的角色）"""
        try:
            logger.info("开始重建角色索引...")
            
            # 创建新索引
            new_index = faiss.IndexHNSWFlat(self.dimension, 32)
            new_index.hnsw.efConstruction = 200
            new_index.hnsw.efSearch = 50
            
            new_id_to_metadata = {}
            new_character_hash_to_id = {}
            new_next_id = 0
            
            # 从数据库重新加载
            with sqlite3.connect(self.db_path) as conn:
                query = "SELECT * FROM character_index WHERE user_id = ?"
                params = [user_id]
                
                if work_id:
                    query += " AND work_id = ?"
                    params.append(work_id)
                
                cursor = conn.execute(query, params)
                
                for row in cursor:
                    content = row[5]  # content 字段
                    content_hash = row[6]  # content_hash 字段
                    metadata_json = row[8]  # metadata 字段
                    
                    # 重新生成嵌入
                    embedding = await self.embedding_service.get_embedding(content)
                    vector = np.array(embedding, dtype=np.float32).reshape(1, -1)
                    
                    # 添加到新索引
                    new_index.add(vector)
                    
                    metadata = json.loads(metadata_json)
                    new_id_to_metadata[new_next_id] = metadata
                    new_character_hash_to_id[content_hash] = new_next_id
                    new_next_id += 1
            
            # 替换旧索引
            self.index = new_index
            self.id_to_metadata = new_id_to_metadata
            self.character_hash_to_id = new_character_hash_to_id
            self.next_id = new_next_id
            
            # 保存
            await self._save_index()
            await self._save_metadata()
            
            logger.info(f"✅ 角色索引重建完成，共 {self.index.ntotal} 个向量")
            
        except Exception as e:
            logger.error(f"重建角色索引失败: {e}")


# 全局单例
_character_index_service: Optional[CharacterIndexService] = None


def get_character_index_service() -> CharacterIndexService:
    """获取角色索引服务单例"""
    global _character_index_service
    if _character_index_service is None:
        _character_index_service = CharacterIndexService()
    return _character_index_service

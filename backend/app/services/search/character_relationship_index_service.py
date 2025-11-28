"""
角色关系网索引服务

负责索引角色之间的关系网络数据，支持语义搜索和关系查询。
"""

import json
import pickle
import sqlite3
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import hashlib

import numpy as np

from app.core.logging_config import get_logger
from app.services.search.openai_embedding_service import get_openai_embedding_service

logger = get_logger(__name__)

# Faiss 可选依赖
try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    logger.warning("Faiss not available. Install with: pip install faiss-cpu")


class CharacterRelationshipIndexService:
    """角色关系网索引服务"""
    
    def __init__(self, data_dir: str = "./data/relationship_index"):
        if not FAISS_AVAILABLE:
            raise ImportError("Faiss not available. Install with: pip install faiss-cpu")
        
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # 数据库和索引文件
        self.db_path = self.data_dir / "relationships.db"
        self.index_path = self.data_dir / "relationship_faiss.index"
        self.metadata_path = self.data_dir / "relationship_metadata.pkl"
        
        # Faiss 索引
        self.dimension = 3072  # OpenAI text-embedding-3-large 维度
        self.index: Optional[faiss.Index] = None
        self.id_to_metadata: Dict[int, Dict[str, Any]] = {}
        self.relationship_hash_to_id: Dict[str, int] = {}
        self.next_id = 0
        
        # 嵌入服务
        self.embedding_service = None
        
    async def initialize(self):
        """初始化关系网索引服务"""
        try:
            # 初始化嵌入服务
            self.embedding_service = get_openai_embedding_service()
            
            # 初始化数据库
            await self._init_database()
            
            # 加载或创建 Faiss 索引
            await self._load_or_create_index()
            
            # 加载元数据
            await self._load_metadata()
            
            logger.info(f"✅ 角色关系网索引服务初始化完成，索引大小: {self.index.ntotal}")
            
        except Exception as e:
            logger.error(f"❌ 角色关系网索引初始化失败: {e}")
            raise
    
    async def _init_database(self):
        """初始化 SQLite 数据库"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS relationship_index (
                    id INTEGER PRIMARY KEY,
                    relationship_id TEXT NOT NULL,
                    work_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    source_character_id TEXT NOT NULL,
                    target_character_id TEXT NOT NULL,
                    source_character_name TEXT,
                    target_character_name TEXT,
                    relationship_type TEXT,
                    relationship_label TEXT,
                    content TEXT NOT NULL,
                    content_hash TEXT UNIQUE NOT NULL,
                    vector_id INTEGER NOT NULL,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 创建索引
            conn.execute("CREATE INDEX IF NOT EXISTS idx_relationship_hash ON relationship_index(content_hash)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_work ON relationship_index(user_id, work_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_relationship_id ON relationship_index(relationship_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_characters ON relationship_index(source_character_id, target_character_id)")
            
            conn.commit()
    
    async def _load_or_create_index(self):
        """加载或创建 Faiss 索引"""
        if self.index_path.exists():
            self.index = faiss.read_index(str(self.index_path))
            logger.info(f"加载现有关系网索引: {self.index.ntotal} 个向量")
        else:
            # 使用 HNSW 算法
            self.index = faiss.IndexHNSWFlat(self.dimension, 32)
            self.index.hnsw.efConstruction = 200
            self.index.hnsw.efSearch = 50
            logger.info("创建新的关系网 HNSW 索引")
    
    async def _load_metadata(self):
        """加载元数据"""
        try:
            if self.metadata_path.exists():
                with open(self.metadata_path, 'rb') as f:
                    data = pickle.load(f)
                    self.id_to_metadata = data.get('id_to_metadata', {})
                    self.relationship_hash_to_id = data.get('relationship_hash_to_id', {})
                    self.next_id = data.get('next_id', 0)
                    logger.info(f"加载关系网元数据: {len(self.id_to_metadata)} 个条目")
        except Exception as e:
            logger.error(f"加载关系网元数据失败: {e}")
            self.id_to_metadata = {}
            self.relationship_hash_to_id = {}
            self.next_id = 0
    
    async def _save_metadata(self):
        """保存元数据"""
        try:
            data = {
                'id_to_metadata': self.id_to_metadata,
                'relationship_hash_to_id': self.relationship_hash_to_id,
                'next_id': self.next_id
            }
            with open(self.metadata_path, 'wb') as f:
                pickle.dump(data, f)
        except Exception as e:
            logger.error(f"保存关系网元数据失败: {e}")
    
    def _build_relationship_content(self, relationship_data: Dict[str, Any]) -> str:
        """构建关系的完整文本内容用于索引"""
        parts = []
        
        # 基本关系信息
        source_name = relationship_data.get('source_character_name', '')
        target_name = relationship_data.get('target_character_name', '')
        rel_type = relationship_data.get('relationship_type', '')
        rel_label = relationship_data.get('relationship_label', '')
        
        if source_name and target_name:
            parts.append(f"角色关系：{source_name} 与 {target_name}")
        
        if rel_type:
            parts.append(f"关系类型：{rel_type}")
        
        if rel_label:
            parts.append(f"关系标签：{rel_label}")
        
        # 关系描述
        description = relationship_data.get('description', '')
        if description:
            parts.append(f"关系描述：{description}")
        
        # 关系强度
        strength = relationship_data.get('strength', 0)
        if strength:
            parts.append(f"关系强度：{strength}/10")
        
        # 是否双向
        is_bidirectional = relationship_data.get('is_bidirectional', False)
        if is_bidirectional:
            parts.append("双向关系")
        
        return "\n".join(parts)
    
    async def index_relationship(
        self,
        relationship_id: str,
        work_id: str,
        user_id: int,
        relationship_data: Dict[str, Any]
    ) -> bool:
        """索引单个角色关系"""
        try:
            # 构建关系内容
            content = self._build_relationship_content(relationship_data)
            if not content.strip():
                logger.warning(f"关系 {relationship_id} 没有可索引的内容")
                return False
            
            # 计算内容哈希
            content_hash = hashlib.sha256(content.encode()).hexdigest()
            
            # 检查是否已存在
            if content_hash in self.relationship_hash_to_id:
                logger.debug(f"关系 {relationship_id} 内容未变化，跳过索引")
                return True
            
            # 生成嵌入向量
            embedding = await self.embedding_service.get_embedding(content)
            vector = np.array(embedding, dtype=np.float32).reshape(1, -1)
            
            # 添加到 Faiss 索引
            vector_id = self.next_id
            self.index.add(vector)
            
            # 保存元数据
            metadata = {
                'relationship_id': relationship_id,
                'work_id': work_id,
                'user_id': user_id,
                'source_character_id': relationship_data.get('source_character_id', ''),
                'target_character_id': relationship_data.get('target_character_id', ''),
                'source_character_name': relationship_data.get('source_character_name', ''),
                'target_character_name': relationship_data.get('target_character_name', ''),
                'relationship_type': relationship_data.get('relationship_type', ''),
                'relationship_label': relationship_data.get('relationship_label', ''),
                'content': content,
                'content_hash': content_hash,
                'created_at': datetime.now().isoformat()
            }
            
            self.id_to_metadata[vector_id] = metadata
            self.relationship_hash_to_id[content_hash] = vector_id
            self.next_id += 1
            
            # 保存到数据库
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO relationship_index 
                    (relationship_id, work_id, user_id, source_character_id, target_character_id,
                     source_character_name, target_character_name, relationship_type, relationship_label,
                     content, content_hash, vector_id, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    relationship_id,
                    work_id,
                    user_id,
                    relationship_data.get('source_character_id', ''),
                    relationship_data.get('target_character_id', ''),
                    relationship_data.get('source_character_name', ''),
                    relationship_data.get('target_character_name', ''),
                    relationship_data.get('relationship_type', ''),
                    relationship_data.get('relationship_label', ''),
                    content,
                    content_hash,
                    vector_id,
                    json.dumps(metadata)
                ))
                conn.commit()
            
            # 持久化索引和元数据
            await self._save_index()
            await self._save_metadata()
            
            logger.info(f"✅ 关系 {relationship_data.get('source_character_name')} → {relationship_data.get('target_character_name')} 索引成功")
            return True
            
        except Exception as e:
            logger.error(f"❌ 索引关系失败: {e}")
            return False
    
    async def _save_index(self):
        """保存 Faiss 索引"""
        try:
            faiss.write_index(self.index, str(self.index_path))
        except Exception as e:
            logger.error(f"保存关系网索引失败: {e}")
    
    async def search_relationships(
        self,
        query: str,
        user_id: int,
        work_id: Optional[str] = None,
        character_id: Optional[str] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索相关关系（混合搜索：BM25 + 向量）"""
        try:
            if self.index.ntotal == 0:
                return []
            
            # 尝试使用混合搜索
            try:
                from app.services.search.bm25_search import get_bm25_search_service
                bm25_service = await get_bm25_search_service()
                
                # BM25 搜索
                bm25_results = await bm25_service.search(
                    query=query,
                    work_id=work_id,
                    user_id=user_id,
                    limit=top_k * 2
                )
                
                # 过滤出关系类型
                bm25_rel_results = [
                    r for r in bm25_results
                    if r.get('metadata', {}).get('type') == 'relationship'
                ]
                
                logger.info(f"关系 BM25 搜索: 查询='{query}', 结果={len(bm25_rel_results)}")
                
            except Exception as e:
                logger.warning(f"BM25 搜索失败: {e}")
                bm25_rel_results = []
            
            # 生成查询向量
            query_embedding = await self.embedding_service.get_embedding(query)
            query_vector = np.array(query_embedding, dtype=np.float32).reshape(1, -1)
            
            # 向量搜索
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
                
                # 角色过滤
                if character_id and (
                    metadata['source_character_id'] != character_id and
                    metadata['target_character_id'] != character_id
                ):
                    continue
                
                results.append({
                    'relationship_id': metadata['relationship_id'],
                    'source_character_name': metadata['source_character_name'],
                    'target_character_name': metadata['target_character_name'],
                    'relationship_type': metadata['relationship_type'],
                    'relationship_label': metadata['relationship_label'],
                    'content': metadata['content'],
                    'score': float(dist),
                    'metadata': metadata
                })
                
                if len(results) >= top_k:
                    break
            
            return results
            
        except Exception as e:
            logger.error(f"搜索关系失败: {e}")
            return []
    
    async def delete_relationship(self, relationship_id: str, user_id: int) -> bool:
        """删除关系索引"""
        try:
            # 从数据库删除
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    DELETE FROM relationship_index 
                    WHERE relationship_id = ? AND user_id = ?
                """, (relationship_id, user_id))
                conn.commit()
            
            logger.info(f"✅ 关系 {relationship_id} 索引已标记删除")
            return True
            
        except Exception as e:
            logger.error(f"删除关系索引失败: {e}")
            return False
    
    async def delete_character_relationships(self, character_id: str, user_id: int) -> bool:
        """删除角色的所有关系索引"""
        try:
            # 从数据库删除
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    DELETE FROM relationship_index 
                    WHERE (source_character_id = ? OR target_character_id = ?) AND user_id = ?
                """, (character_id, character_id, user_id))
                conn.commit()
            
            logger.info(f"✅ 角色 {character_id} 的所有关系索引已标记删除")
            return True
            
        except Exception as e:
            logger.error(f"删除角色关系索引失败: {e}")
            return False
    
    async def rebuild_work_relationships(self, work_id: str, user_id: int, relationships: List[Dict[str, Any]]) -> bool:
        """重建作品的关系网索引"""
        try:
            logger.info(f"开始重建作品 {work_id} 的关系网索引...")
            
            # 删除旧索引
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    DELETE FROM relationship_index 
                    WHERE work_id = ? AND user_id = ?
                """, (work_id, user_id))
                conn.commit()
            
            # 重新索引所有关系
            success_count = 0
            for rel in relationships:
                if await self.index_relationship(rel['id'], work_id, user_id, rel):
                    success_count += 1
            
            logger.info(f"✅ 作品 {work_id} 关系网索引重建完成，成功 {success_count}/{len(relationships)}")
            return True
            
        except Exception as e:
            logger.error(f"重建作品关系网索引失败: {e}")
            return False


# 全局单例
_relationship_index_service: Optional[CharacterRelationshipIndexService] = None


def get_relationship_index_service() -> CharacterRelationshipIndexService:
    """获取关系网索引服务单例"""
    global _relationship_index_service
    if _relationship_index_service is None:
        _relationship_index_service = CharacterRelationshipIndexService()
    return _relationship_index_service

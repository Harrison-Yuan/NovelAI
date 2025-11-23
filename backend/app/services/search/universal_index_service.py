"""
通用索引服务
支持索引任何 SQLAlchemy 模型
"""

import asyncio
import sqlite3
import numpy as np
import json
import pickle
from typing import Dict, List, Optional, Any, Type
from pathlib import Path
from datetime import datetime

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False

from sqlalchemy.orm import Session
from app.core.logging_config import get_logger
from app.services.search.openai_embedding_service import get_openai_embedding_service
from app.services.search.smart_index_base import SmartIndexExtractor, IndexConfig, IndexMetadata

logger = get_logger(__name__)


class UniversalIndexService:
    """通用索引服务 - 可以索引任何模型"""
    
    def __init__(
        self, 
        entity_type: str,
        index_config: IndexConfig = None,
        data_dir: str = None
    ):
        """
        Args:
            entity_type: 实体类型（如 'character', 'chapter', 'outline'）
            index_config: 索引配置
            data_dir: 数据目录
        """
        if not FAISS_AVAILABLE:
            raise ImportError("Faiss not available. Install with: pip install faiss-cpu")
        
        self.entity_type = entity_type
        self.config = index_config or IndexConfig()
        
        # 数据目录
        if data_dir is None:
            data_dir = f"./data/{entity_type}_index"
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # 数据库和索引文件
        self.db_path = self.data_dir / f"{entity_type}.db"
        self.index_path = self.data_dir / f"{entity_type}_faiss.index"
        self.metadata_path = self.data_dir / f"{entity_type}_metadata.pkl"
        
        # Faiss 索引
        self.dimension = 3072  # OpenAI text-embedding-3-large 维度
        self.index: Optional[faiss.Index] = None
        self.id_to_metadata: Dict[int, Dict[str, Any]] = {}
        self.content_hash_to_id: Dict[str, int] = {}
        self.next_id = 0
        
        # 服务
        self.embedding_service = None
        self.extractor = SmartIndexExtractor(self.config)
        
    async def initialize(self):
        """初始化索引服务"""
        try:
            # 初始化嵌入服务
            self.embedding_service = get_openai_embedding_service()
            
            # 初始化数据库
            await self._init_database()
            
            # 加载或创建 Faiss 索引
            await self._load_or_create_index()
            
            # 加载元数据
            await self._load_metadata()
            
            logger.info(f"✅ {self.entity_type} 索引服务初始化完成，索引大小: {self.index.ntotal}")
            
        except Exception as e:
            logger.error(f"❌ {self.entity_type} 索引初始化失败: {e}")
            raise
    
    async def _init_database(self):
        """初始化 SQLite 数据库"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.entity_type}_index (
                    id INTEGER PRIMARY KEY,
                    entity_id TEXT NOT NULL,
                    work_id TEXT,
                    user_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    content_hash TEXT UNIQUE NOT NULL,
                    vector_id INTEGER NOT NULL,
                    indexed_fields TEXT,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 创建索引
            conn.execute(f"CREATE INDEX IF NOT EXISTS idx_content_hash ON {self.entity_type}_index(content_hash)")
            conn.execute(f"CREATE INDEX IF NOT EXISTS idx_user_work ON {self.entity_type}_index(user_id, work_id)")
            conn.execute(f"CREATE INDEX IF NOT EXISTS idx_entity_id ON {self.entity_type}_index(entity_id)")
            
            conn.commit()
    
    async def _load_or_create_index(self):
        """加载或创建 Faiss 索引"""
        if self.index_path.exists():
            self.index = faiss.read_index(str(self.index_path))
            logger.info(f"加载现有 {self.entity_type} 索引: {self.index.ntotal} 个向量")
        else:
            # 使用 HNSW 算法
            self.index = faiss.IndexHNSWFlat(self.dimension, 32)
            self.index.hnsw.efConstruction = 200
            self.index.hnsw.efSearch = 50
            logger.info(f"创建新的 {self.entity_type} HNSW 索引")
    
    async def _load_metadata(self):
        """加载元数据"""
        try:
            if self.metadata_path.exists():
                with open(self.metadata_path, 'rb') as f:
                    data = pickle.load(f)
                    self.id_to_metadata = data.get('id_to_metadata', {})
                    self.content_hash_to_id = data.get('content_hash_to_id', {})
                    self.next_id = data.get('next_id', 0)
                    logger.info(f"加载 {self.entity_type} 元数据: {len(self.id_to_metadata)} 个条目")
        except Exception as e:
            logger.error(f"加载 {self.entity_type} 元数据失败: {e}")
            self.id_to_metadata = {}
            self.content_hash_to_id = {}
            self.next_id = 0
    
    async def _save_metadata(self):
        """保存元数据"""
        try:
            data = {
                'id_to_metadata': self.id_to_metadata,
                'content_hash_to_id': self.content_hash_to_id,
                'next_id': self.next_id
            }
            with open(self.metadata_path, 'wb') as f:
                pickle.dump(data, f)
        except Exception as e:
            logger.error(f"保存 {self.entity_type} 元数据失败: {e}")
    
    async def _save_index(self):
        """保存 Faiss 索引"""
        try:
            faiss.write_index(self.index, str(self.index_path))
        except Exception as e:
            logger.error(f"保存 {self.entity_type} 索引失败: {e}")
    
    async def index_entity(
        self,
        entity_id: str,
        entity_data: Any,  # 可以是模型实例或字典
        user_id: int,
        work_id: Optional[str] = None,
        model_class: Type = None
    ) -> bool:
        """
        索引单个实体
        
        Args:
            entity_id: 实体ID
            entity_data: 实体数据（模型实例或字典）
            user_id: 用户ID
            work_id: 作品ID（可选）
            model_class: 模型类（如果 entity_data 是模型实例）
        """
        try:
            # 提取内容
            if isinstance(entity_data, dict):
                content = self.extractor.extract_from_dict(entity_data)
                indexed_fields = list(entity_data.keys())
            else:
                content = self.extractor.extract_from_model(entity_data, model_class)
                indexed_fields = self.config.indexed_fields or []
            
            if not content.strip():
                logger.warning(f"{self.entity_type} {entity_id} 没有可索引的内容")
                return False
            
            # 计算内容哈希
            content_hash = self.extractor.compute_content_hash(content)
            
            # 检查是否已存在
            if content_hash in self.content_hash_to_id:
                logger.debug(f"{self.entity_type} {entity_id} 内容未变化，跳过索引")
                return True
            
            # 生成嵌入向量
            embedding = await self.embedding_service.get_embedding(content)
            vector = np.array(embedding, dtype=np.float32).reshape(1, -1)
            
            # 添加到 Faiss 索引
            vector_id = self.next_id
            self.index.add(vector)
            
            # 创建元数据
            metadata = IndexMetadata.create_metadata(
                entity_id=entity_id,
                entity_type=self.entity_type,
                content=content,
                content_hash=content_hash,
                indexed_fields=indexed_fields,
                user_id=user_id,
                work_id=work_id
            )
            
            self.id_to_metadata[vector_id] = metadata
            self.content_hash_to_id[content_hash] = vector_id
            self.next_id += 1
            
            # 保存到数据库
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(f"""
                    INSERT OR REPLACE INTO {self.entity_type}_index 
                    (entity_id, work_id, user_id, content, content_hash, vector_id, indexed_fields, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    entity_id,
                    work_id,
                    user_id,
                    content,
                    content_hash,
                    vector_id,
                    json.dumps(indexed_fields),
                    json.dumps(metadata)
                ))
                conn.commit()
            
            # 持久化索引和元数据
            await self._save_index()
            await self._save_metadata()
            
            logger.info(f"✅ {self.entity_type} {entity_id} 索引成功")
            return True
            
        except Exception as e:
            logger.error(f"❌ 索引 {self.entity_type} 失败: {e}")
            return False
    
    async def search(
        self,
        query: str,
        user_id: int,
        work_id: Optional[str] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索实体"""
        try:
            if self.index.ntotal == 0:
                return []
            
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
                if work_id and metadata.get('work_id') != work_id:
                    continue
                
                results.append({
                    'entity_id': metadata['entity_id'],
                    'entity_type': metadata['entity_type'],
                    'content': metadata['content'],
                    'score': float(dist),
                    'indexed_fields': metadata.get('indexed_fields', []),
                    'metadata': metadata
                })
                
                if len(results) >= top_k:
                    break
            
            return results
            
        except Exception as e:
            logger.error(f"搜索 {self.entity_type} 失败: {e}")
            return []
    
    async def delete_entity(self, entity_id: str, user_id: int) -> bool:
        """删除实体索引"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(f"""
                    DELETE FROM {self.entity_type}_index 
                    WHERE entity_id = ? AND user_id = ?
                """, (entity_id, user_id))
                conn.commit()
            
            logger.info(f"✅ {self.entity_type} {entity_id} 索引已标记删除")
            return True
            
        except Exception as e:
            logger.error(f"删除 {self.entity_type} 索引失败: {e}")
            return False


# 全局索引服务注册表
_index_services: Dict[str, UniversalIndexService] = {}


def get_universal_index_service(
    entity_type: str,
    index_config: IndexConfig = None
) -> UniversalIndexService:
    """获取通用索引服务"""
    global _index_services
    
    if entity_type not in _index_services:
        _index_services[entity_type] = UniversalIndexService(
            entity_type=entity_type,
            index_config=index_config
        )
    
    return _index_services[entity_type]

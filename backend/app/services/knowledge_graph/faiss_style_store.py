"""
FAISS文风向量存储服务

职责:
1. 管理FAISS向量索引
2. 存储文本切片及元数据
3. 提供向量检索功能
4. 支持文风、对话、情感等标签

注意: 这是独立的FAISS实例,专门用于文风模仿
"""

import os
import json
import uuid
from typing import List, Dict, Any, Optional
import numpy as np
import faiss

from app.core.logging_config import get_logger
from app.services.search.embedding_service import get_embedding_service

logger = get_logger(__name__)


class FAISSStyleStore:
    """FAISS文风向量存储"""
    
    def __init__(self, index_path: str = None):
        """
        初始化FAISS存储
        
        Args:
            index_path: 索引路径,默认为 ./data/faiss_style
        """
        if index_path is None:
            index_path = os.path.join(os.getcwd(), "data", "faiss_style")
        
        self.index_path = index_path
        self.index: Optional[faiss.Index] = None
        self.metadata: List[Dict[str, Any]] = []
        
        # 从embedding service获取维度，避免硬编码
        embedding_service = get_embedding_service()
        self.dimension = embedding_service.dimension
        
        logger.info(f"🎨 FAISS文风存储路径: {self.index_path}")
        logger.info(f"📐 向量维度: {self.dimension}")
    
    async def initialize(self):
        """初始化FAISS索引"""
        try:
            # 确保目录存在
            os.makedirs(self.index_path, exist_ok=True)
            
            index_file = os.path.join(self.index_path, "style.index")
            metadata_file = os.path.join(self.index_path, "metadata.json")
            
            if os.path.exists(index_file) and os.path.exists(metadata_file):
                # 加载现有索引
                self.index = faiss.read_index(index_file)
                with open(metadata_file, 'r', encoding='utf-8') as f:
                    self.metadata = json.load(f)
                logger.info(f"✅ 加载FAISS索引: {self.index.ntotal} 个向量")
            else:
                # 创建新索引
                self.index = faiss.IndexFlatL2(self.dimension)
                logger.info("✅ 创建新FAISS索引")
            
        except Exception as e:
            logger.error(f"❌ FAISS初始化失败: {e}", exc_info=True)
            raise
    
    async def add_chunks(
        self,
        chunks: List[Dict[str, Any]],
        embeddings: List[List[float]]
    ) -> int:
        """
        添加文本切片和向量（异步优化）
        
        Args:
            chunks: 文本切片列表,每个包含text, chunk_type, tags等
            embeddings: 对应的向量列表
            
        Returns:
            添加的数量
        """
        if not chunks or not embeddings:
            return 0
        
        try:
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _add_to_index():
                """在线程池中执行 FAISS 添加操作"""
                # 转换为numpy数组
                vectors = np.array(embeddings, dtype='float32')
                
                # 添加到索引（CPU 密集型）
                self.index.add(vectors)
                
                # 添加元数据
                self.metadata.extend(chunks)
                
                return len(chunks)
            
            # ✅ 在线程池中执行 FAISS 操作
            count = await loop.run_in_executor(None, _add_to_index)
            
            # 保存（也在线程池中）
            await self._save()
            
            logger.info(f"✅ 添加 {count} 个文风切片到FAISS")
            return count
            
        except Exception as e:
            logger.error(f"❌ 添加文风切片失败: {e}", exc_info=True)
            logger.error(f"   chunks数量: {len(chunks)}, embeddings数量: {len(embeddings)}")
            if embeddings:
                logger.error(f"   embedding维度: {len(embeddings[0])}, 预期维度: {self.dimension}")
            return 0
    
    
    async def search(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        搜索相似文本切片
        
        Args:
            query_embedding: 查询向量
            top_k: 返回数量
            filters: 过滤条件,如 {"chunk_type": "dialogue", "character": "张三"}
            
        Returns:
            相似切片列表
        """
        try:
            if self.index.ntotal == 0:
                return []
            
            query_vector = np.array([query_embedding], dtype='float32')
            
            # 搜索(多取一些用于过滤)
            distances, indices = self.index.search(query_vector, min(top_k * 3, self.index.ntotal))
            
            # 应用过滤器
            results = []
            for dist, idx in zip(distances[0], indices[0]):
                if idx >= len(self.metadata):
                    continue
                
                meta = self.metadata[idx]
                
                # 应用过滤器
                if filters:
                    if "chunk_type" in filters and meta.get("chunk_type") != filters["chunk_type"]:
                        continue
                    if "character" in filters and filters["character"] not in meta.get("characters", []):
                        continue
                    if "emotion" in filters and meta.get("emotion") != filters["emotion"]:
                        continue
                    if "scene_type" in filters and meta.get("scene_type") != filters["scene_type"]:
                        continue
                
                results.append({
                    **meta,
                    "distance": float(dist),
                    "similarity": 1 / (1 + float(dist))
                })
                
                if len(results) >= top_k:
                    break
            
            return results
            
        except Exception as e:
            logger.error(f"❌ 搜索文风切片失败: {e}")
            return []
    
    async def _save(self):
        """保存索引和元数据（异步优化）"""
        try:
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _save_sync():
                """在线程池中执行文件写入"""
                index_file = os.path.join(self.index_path, "style.index")
                metadata_file = os.path.join(self.index_path, "metadata.json")
                
                # FAISS 索引写入（I/O 密集型）
                faiss.write_index(self.index, index_file)
                
                # JSON 元数据写入（I/O 密集型）
                with open(metadata_file, 'w', encoding='utf-8') as f:
                    json.dump(self.metadata, f, ensure_ascii=False, indent=2)
            
            # ✅ 在线程池中执行文件写入
            await loop.run_in_executor(None, _save_sync)
            
        except Exception as e:
            logger.error(f"❌ 保存FAISS索引失败: {e}")
    
    
    async def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "total_chunks": self.index.ntotal if self.index else 0,
            "dimension": self.dimension,
            "index_path": self.index_path
        }


# 全局单例
_faiss_store: Optional[FAISSStyleStore] = None


async def get_faiss_store() -> FAISSStyleStore:
    """获取FAISS存储单例"""
    global _faiss_store
    
    if _faiss_store is None:
        _faiss_store = FAISSStyleStore()
        await _faiss_store.initialize()
    
    return _faiss_store

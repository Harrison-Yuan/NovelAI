"""
FAISS 章节内容向量存储服务

职责:
1. 管理章节摘要的 FAISS 向量索引
2. 管理矛盾信息的 FAISS 向量索引
3. 提供语义检索功能
4. 支持多维度过滤（work_id, chapter_id, type等）

注意: 这是独立的 FAISS 实例，专门用于章节内容检索
"""

import os
import json
import uuid
from typing import List, Dict, Any, Optional
import numpy as np
import faiss

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class FAISSChapterStore:
    """FAISS 章节内容向量存储"""
    
    def __init__(self, index_path: str = None):
        """
        初始化 FAISS 存储
        
        Args:
            index_path: 索引路径，默认为 ./data/faiss_chapter
        """
        if index_path is None:
            index_path = os.path.join(os.getcwd(), "data", "faiss_chapter")
        
        self.index_path = index_path
        self.index: Optional[faiss.Index] = None
        self.metadata: List[Dict[str, Any]] = []
        self.dimension = 1024  # BGE-M3 embedding dimension
        
        logger.info(f"📚 FAISS章节存储路径: {self.index_path}")
    
    async def initialize(self):
        """初始化 FAISS 索引"""
        try:
            # 确保目录存在
            os.makedirs(self.index_path, exist_ok=True)
            
            index_file = os.path.join(self.index_path, "chapter.index")
            metadata_file = os.path.join(self.index_path, "metadata.json")
            
            if os.path.exists(index_file) and os.path.exists(metadata_file):
                # 加载现有索引
                self.index = faiss.read_index(index_file)
                with open(metadata_file, 'r', encoding='utf-8') as f:
                    self.metadata = json.load(f)
                logger.info(f"✅ 加载章节FAISS索引: {self.index.ntotal} 个向量")
            else:
                # 创建新索引
                self.index = faiss.IndexFlatL2(self.dimension)
                logger.info("✅ 创建新的章节FAISS索引")
            
        except Exception as e:
            logger.error(f"❌ 章节FAISS初始化失败: {e}", exc_info=True)
            raise
    
    async def add_chapter_summary(
        self,
        chapter_id: str,
        work_id: str,
        chapter_order: int,
        chapter_title: str,  # ✅ 新增参数
        summary_data: Dict[str, Any],
        embedding: List[float]
    ) -> bool:
        """
        添加章节摘要向量
        
        Args:
            chapter_id: 章节ID
            work_id: 作品ID
            chapter_order: 章节顺序
            chapter_title: 章节标题  # ✅ 新增
            summary_data: 摘要数据（包含事件、人物、矛盾等）
            embedding: 向量
            
        Returns:
            是否成功
        """
        try:
            # 构建元数据
            metadata = {
                "vector_id": f"summary_{chapter_id}",
                "type": "chapter_summary",
                "chapter_id": chapter_id,
                "work_id": work_id,
                "chapter_order": chapter_order,
                "chapter_title": chapter_title,  # ✅ 新增
                "summary": summary_data,
                "timestamp": self._get_timestamp()
            }
            
            # 添加向量
            vector = np.array([embedding], dtype='float32')
            self.index.add(vector)
            
            # 添加元数据
            self.metadata.append(metadata)
            
            # 保存
            await self._save()
            
            logger.info(f"✅ 添加章节摘要向量: {chapter_id}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加章节摘要失败: {e}")
            return False
    
    async def add_conflict(
        self,
        conflict_id: str,
        chapter_id: str,
        work_id: str,
        conflict_data: Dict[str, Any],
        embedding: List[float]
    ) -> bool:
        """
        添加矛盾向量
        
        Args:
            conflict_id: 矛盾ID
            chapter_id: 章节ID
            work_id: 作品ID
            conflict_data: 矛盾数据
            embedding: 向量
            
        Returns:
            是否成功
        """
        try:
            # 构建元数据
            metadata = {
                "vector_id": f"conflict_{conflict_id}",
                "type": "conflict",
                "conflict_id": conflict_id,
                "chapter_id": chapter_id,
                "work_id": work_id,
                "conflict_type": conflict_data.get("conflict_type", "未知"),
                "description": conflict_data.get("description", ""),
                "parties": conflict_data.get("parties", []),
                "status": conflict_data.get("status", "未知"),
                "importance": conflict_data.get("importance", 5),
                "timestamp": self._get_timestamp()
            }
            
            # 添加向量
            vector = np.array([embedding], dtype='float32')
            self.index.add(vector)
            
            # 添加元数据
            self.metadata.append(metadata)
            
            # 保存
            await self._save()
            
            logger.info(f"✅ 添加矛盾向量: {conflict_data.get('conflict_type', '未知')}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 添加矛盾向量失败: {e}")
            return False
    
    async def search_chapters(
        self,
        query_embedding: List[float],
        work_id: str = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        搜索相关章节
        
        Args:
            query_embedding: 查询向量
            work_id: 作品ID过滤
            top_k: 返回数量
            
        Returns:
            相关章节列表
        """
        try:
            if self.index.ntotal == 0:
                return []
            
            query_vector = np.array([query_embedding], dtype='float32')
            
            # 搜索（多取一些用于过滤）
            search_k = min(top_k * 3, self.index.ntotal)
            distances, indices = self.index.search(query_vector, search_k)
            
            # 应用过滤器
            results = []
            for dist, idx in zip(distances[0], indices[0]):
                if idx >= len(self.metadata):
                    continue
                
                meta = self.metadata[idx]
                
                # 只返回章节摘要类型
                if meta.get("type") != "chapter_summary":
                    continue
                
                # 过滤 work_id
                if work_id and meta.get("work_id") != work_id:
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
            logger.error(f"❌ 搜索章节失败: {e}")
            return []
    
    async def search_conflicts(
        self,
        query_embedding: List[float],
        work_id: str = None,
        conflict_type: str = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        搜索相关矛盾
        
        Args:
            query_embedding: 查询向量
            work_id: 作品ID过滤
            conflict_type: 矛盾类型过滤
            top_k: 返回数量
            
        Returns:
            相关矛盾列表
        """
        try:
            if self.index.ntotal == 0:
                return []
            
            query_vector = np.array([query_embedding], dtype='float32')
            
            # 搜索（多取一些用于过滤）
            search_k = min(top_k * 3, self.index.ntotal)
            distances, indices = self.index.search(query_vector, search_k)
            
            # 应用过滤器
            results = []
            for dist, idx in zip(distances[0], indices[0]):
                if idx >= len(self.metadata):
                    continue
                
                meta = self.metadata[idx]
                
                # 只返回矛盾类型
                if meta.get("type") != "conflict":
                    continue
                
                # 过滤 work_id
                if work_id and meta.get("work_id") != work_id:
                    continue
                
                # 过滤矛盾类型
                if conflict_type and meta.get("conflict_type") != conflict_type:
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
            logger.error(f"❌ 搜索矛盾失败: {e}")
            return []
    
    async def delete_chapter_data(self, chapter_id: str) -> bool:
        """
        删除章节的所有向量数据
        
        Args:
            chapter_id: 章节ID
            
        Returns:
            是否成功
        """
        try:
            # 找到需要删除的索引
            indices_to_keep = []
            metadata_to_keep = []
            
            for i, meta in enumerate(self.metadata):
                if meta.get("chapter_id") != chapter_id:
                    indices_to_keep.append(i)
                    metadata_to_keep.append(meta)
            
            if len(indices_to_keep) == len(self.metadata):
                logger.info(f"章节 {chapter_id} 没有向量数据")
                return True
            
            # 重建索引
            new_index = faiss.IndexFlatL2(self.dimension)
            
            if indices_to_keep:
                # 提取保留的向量
                vectors_to_keep = []
                for i in indices_to_keep:
                    # 从原索引中重构向量
                    vector = faiss.vector_to_array(self.index.reconstruct(i))
                    vectors_to_keep.append(vector)
                
                # 添加到新索引
                vectors_np = np.array(vectors_to_keep, dtype='float32')
                new_index.add(vectors_np)
            
            # 替换索引和元数据
            self.index = new_index
            self.metadata = metadata_to_keep
            
            # 保存
            await self._save()
            
            deleted_count = len(self.metadata) - len(metadata_to_keep)
            logger.info(f"✅ 删除章节 {chapter_id} 的 {deleted_count} 个向量")
            return True
            
        except Exception as e:
            logger.error(f"❌ 删除章节数据失败: {e}")
            return False
    
    async def _save(self):
        """保存索引和元数据"""
        try:
            index_file = os.path.join(self.index_path, "chapter.index")
            metadata_file = os.path.join(self.index_path, "metadata.json")
            
            faiss.write_index(self.index, index_file)
            
            with open(metadata_file, 'w', encoding='utf-8') as f:
                json.dump(self.metadata, f, ensure_ascii=False, indent=2)
            
        except Exception as e:
            logger.error(f"❌ 保存章节FAISS索引失败: {e}")
    
    def _get_timestamp(self) -> str:
        """获取当前时间戳"""
        from datetime import datetime
        return datetime.now().isoformat()
    
    async def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        chapter_count = sum(1 for m in self.metadata if m.get("type") == "chapter_summary")
        conflict_count = sum(1 for m in self.metadata if m.get("type") == "conflict")
        
        return {
            "total_vectors": self.index.ntotal if self.index else 0,
            "chapter_summaries": chapter_count,
            "conflicts": conflict_count,
            "dimension": self.dimension,
            "index_path": self.index_path
        }


# 全局单例
_chapter_store: Optional[FAISSChapterStore] = None


async def get_chapter_store() -> FAISSChapterStore:
    """获取章节存储单例"""
    global _chapter_store
    
    if _chapter_store is None:
        _chapter_store = FAISSChapterStore()
        await _chapter_store.initialize()
    
    return _chapter_store

"""
World Bible 向量化服务

将 World Bible 的结构化数据（JSON/KuzuDB）转换为向量索引
用于续写时的语义检索
"""

import json
from pathlib import Path
from typing import List, Dict, Optional, Any
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig
from app.services.world_bible import WorldBibleStore
from app.services.search.openai_embedding_service import OpenAIEmbeddingService

logger = get_logger(__name__)


class WorldBibleVectorizer:
    """
    World Bible 向量化服务
    
    将 entities/relations/hooks/concepts 等数据向量化存入 FAISS
    """
    
    def __init__(self, project_path: Path):
        self.project_path = project_path
        self.vector_dir = StorageConfig.get_world_bible_vector_dir(project_path)
        self.index_path = self.vector_dir / "index.faiss"
        self.metadata_path = self.vector_dir / "metadata.json"
        self.embedding_service = OpenAIEmbeddingService()
        
        # 内存中的索引和元数据
        self._index = None
        self._metadata: List[Dict] = []
    
    async def vectorize_all(self) -> int:
        """
        全量向量化 World Bible 数据
        
        Returns:
            向量化的文档数量
        """
        import faiss
        import numpy as np
        
        logger.info(f"🔄 开始向量化 World Bible: {self.project_path}")
        
        # 1. 收集所有文档
        documents = await self._collect_documents()
        
        if not documents:
            logger.warning("⚠️ 没有数据需要向量化")
            return 0
        
        logger.info(f"📚 收集到 {len(documents)} 个文档")
        
        # 2. 批量生成向量
        texts = [doc["text"] for doc in documents]
        embeddings = await self._batch_embed(texts)
        
        if not embeddings:
            logger.error("❌ 向量生成失败")
            return 0
        
        # 3. 构建 FAISS 索引
        dimension = len(embeddings[0])
        index = faiss.IndexFlatIP(dimension)  # 内积相似度
        
        # 归一化向量（用于余弦相似度）
        vectors = np.array(embeddings).astype('float32')
        faiss.normalize_L2(vectors)
        index.add(vectors)
        
        # 4. 保存索引和元数据
        faiss.write_index(index, str(self.index_path))
        
        metadata = [{"id": i, **doc} for i, doc in enumerate(documents)]
        with open(self.metadata_path, 'w', encoding='utf-8') as f:
            json.dump({
                "count": len(metadata),
                "dimension": dimension,
                "updated_at": datetime.now().isoformat(),
                "documents": metadata
            }, f, ensure_ascii=False, indent=2)
        
        logger.info(f"✅ 向量化完成: {len(documents)} 个文档, 维度 {dimension}")
        return len(documents)
    
    async def _collect_documents(self) -> List[Dict]:
        """收集所有需要向量化的文档"""
        documents = []
        
        # 1. 从 World Bible JSON 收集
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if wb:
            # 1.1 实体（人物/地点/物品/组织）
            for char in wb.entities.characters:
                documents.append({
                    "text": f"人物：{char.name}。{char.description or ''}",
                    "type": "entity",
                    "subtype": "character",
                    "name": char.name
                })
            
            for loc in wb.entities.locations:
                documents.append({
                    "text": f"地点：{loc.name}。{loc.description or ''}",
                    "type": "entity",
                    "subtype": "location",
                    "name": loc.name
                })
            
            for item in wb.entities.items:
                documents.append({
                    "text": f"物品：{item.name}。{item.description or ''}",
                    "type": "entity",
                    "subtype": "item",
                    "name": item.name
                })
            
            for org in wb.entities.organizations:
                documents.append({
                    "text": f"组织：{org.name}。{org.description or ''}",
                    "type": "entity",
                    "subtype": "organization",
                    "name": org.name
                })
            
            # 1.2 伏笔（只索引活跃的）
            for hook in wb.hooks.hooks:
                if hook.status == "Active":
                    documents.append({
                        "text": f"伏笔：{hook.desc}",
                        "type": "hook",
                        "id": hook.id,
                        "status": hook.status
                    })
            
            # 1.3 冲突
            for conflict in wb.hooks.conflicts:
                if conflict.status == "Active":
                    participants = ", ".join(conflict.participants) if conflict.participants else ""
                    documents.append({
                        "text": f"冲突：{conflict.desc}。参与者：{participants}",
                        "type": "conflict",
                        "id": conflict.id,
                        "status": conflict.status
                    })
            
            # 1.4 概念/设定
            for concept in wb.world.concepts:
                documents.append({
                    "text": f"设定-{concept.category}：{concept.name}。{concept.description}",
                    "type": "concept",
                    "category": concept.category,
                    "name": concept.name
                })
            
            # 1.5 Timeline（arcs 摘要）
            for arc in wb.timeline.arcs:
                if arc.summary:
                    documents.append({
                        "text": f"剧情弧-{arc.arc_id}：{arc.summary}",
                        "type": "arc",
                        "arc_id": arc.arc_id
                    })
        
        # 2. 从 KuzuDB 收集关系
        try:
            from app.services.knowledge_graph.kuzu_client import KuzuGraphClient
            
            kuzu_path = StorageConfig.get_kuzu_graph_dir(self.project_path)
            if kuzu_path.exists():
                kuzu_client = KuzuGraphClient(str(kuzu_path))
                await kuzu_client.initialize()
                
                results = await kuzu_client.execute_query("""
                    MATCH (a:Person)-[r:Interact]->(b:Person)
                    RETURN a.name AS source, b.name AS target, r.type AS type
                """)
                
                for rel in results:
                    documents.append({
                        "text": f"关系：{rel['source']} 与 {rel['target']} - {rel['type']}",
                        "type": "relation",
                        "source": rel["source"],
                        "target": rel["target"],
                        "relation_type": rel["type"]
                    })
        except Exception as e:
            logger.warning(f"⚠️ 读取 KuzuDB 关系失败: {e}")
        
        return documents
    
    async def _batch_embed(self, texts: List[str], batch_size: int = 50) -> List[List[float]]:
        """批量生成向量"""
        embeddings = []
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            try:
                for text in batch:
                    emb = await self.embedding_service.get_embedding(text)
                    if emb:
                        embeddings.append(emb)
                    else:
                        # 生成零向量作为占位
                        embeddings.append([0.0] * 1536)
            except Exception as e:
                logger.error(f"❌ 批量向量化失败: {e}")
                # 填充零向量
                embeddings.extend([[0.0] * 1536] * len(batch))
        
        return embeddings
    
    async def search(self, query: str, top_k: int = 10) -> List[Dict]:
        """
        语义搜索 World Bible
        
        Args:
            query: 搜索查询
            top_k: 返回数量
            
        Returns:
            匹配的文档列表
        """
        import faiss
        import numpy as np
        
        if not self.index_path.exists():
            logger.warning("⚠️ 向量索引不存在，请先调用 vectorize_all()")
            return []
        
        # 加载索引
        if self._index is None:
            self._index = faiss.read_index(str(self.index_path))
            with open(self.metadata_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self._metadata = data.get("documents", [])
        
        # 生成查询向量
        query_emb = await self.embedding_service.get_embedding(query)
        if not query_emb:
            return []
        
        query_vec = np.array([query_emb]).astype('float32')
        faiss.normalize_L2(query_vec)
        
        # 搜索
        scores, indices = self._index.search(query_vec, min(top_k, len(self._metadata)))
        
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx >= 0 and idx < len(self._metadata):
                doc = self._metadata[idx].copy()
                doc["score"] = float(score)
                results.append(doc)
        
        return results


async def vectorize_world_bible(project_path: Path) -> int:
    """便捷函数：向量化 World Bible"""
    vectorizer = WorldBibleVectorizer(project_path)
    return await vectorizer.vectorize_all()


async def search_world_bible(project_path: Path, query: str, top_k: int = 10) -> List[Dict]:
    """便捷函数：搜索 World Bible"""
    vectorizer = WorldBibleVectorizer(project_path)
    return await vectorizer.search(query, top_k)

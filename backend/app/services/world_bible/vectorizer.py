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
    
    async def vectorize_all(self, force: bool = False) -> int:
        """
        全量向量化 World Bible 数据（支持断点续传）
        
        Args:
            force: 是否强制重新向量化（忽略已有索引和检查点）
        
        Returns:
            向量化的文档数量
        """
        import faiss
        import numpy as np
        
        logger.info(f"🔄 开始向量化 World Bible: {self.project_path}")
        
        # 检查点文件路径
        checkpoint_path = self.vector_dir / "checkpoint.json"
        
        # 1. 收集所有文档
        documents = await self._collect_documents()
        
        if not documents:
            logger.warning("⚠️ 没有数据需要向量化")
            return 0
        
        logger.info(f"📚 收集到 {len(documents)} 个文档")
        
        # 2. 尝试恢复检查点（断点续传）
        processed_embeddings = {}  # text -> embedding
        if not force and checkpoint_path.exists():
            try:
                with open(checkpoint_path, 'r', encoding='utf-8') as f:
                    checkpoint = json.load(f)
                    processed_embeddings = checkpoint.get("embeddings", {})
                logger.info(f"📦 从检查点恢复 {len(processed_embeddings)} 个已处理向量")
            except Exception as e:
                logger.warning(f"⚠️ 读取检查点失败: {e}")
        
        # 3. 分批生成向量（每批保存检查点）
        texts = [doc["text"] for doc in documents]
        embeddings = []
        batch_size = 100
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batch_embeddings = []
            
            for text in batch:
                # 检查是否已有缓存
                if text in processed_embeddings:
                    batch_embeddings.append(processed_embeddings[text])
                else:
                    # 需要生成新向量
                    batch_embeddings.append(None)  # 标记需要生成
            
            # 找出需要生成的文本
            texts_to_embed = [t for t, e in zip(batch, batch_embeddings) if e is None]
            
            if texts_to_embed:
                batch_num = i // batch_size + 1
                total_batches = (len(texts) + batch_size - 1) // batch_size
                logger.info(f"  📦 处理批次 {batch_num}/{total_batches} ({len(texts_to_embed)} 个新增)")
                
                try:
                    # 调用 OpenAI 批量 API
                    new_embeddings = await self.embedding_service.get_embeddings_batch(texts_to_embed)
                    
                    if new_embeddings:
                        # 填充到对应位置
                        embed_idx = 0
                        for j, emb in enumerate(batch_embeddings):
                            if emb is None:
                                batch_embeddings[j] = new_embeddings[embed_idx]
                                # 更新检查点缓存
                                processed_embeddings[batch[j]] = new_embeddings[embed_idx]
                                embed_idx += 1
                    else:
                        # API 失败，填充零向量
                        for j, emb in enumerate(batch_embeddings):
                            if emb is None:
                                batch_embeddings[j] = [0.0] * 1536
                                
                except Exception as e:
                    logger.error(f"❌ 批次 {batch_num} 错误: {e}")
                    for j, emb in enumerate(batch_embeddings):
                        if emb is None:
                            batch_embeddings[j] = [0.0] * 1536
                
                # 🔥 每批处理后保存检查点
                with open(checkpoint_path, 'w', encoding='utf-8') as f:
                    json.dump({
                        "updated_at": datetime.now().isoformat(),
                        "processed_count": len(processed_embeddings),
                        "embeddings": processed_embeddings
                    }, f, ensure_ascii=False)
                logger.info(f"  💾 检查点已保存 ({len(processed_embeddings)} 个向量)")
            
            embeddings.extend(batch_embeddings)
        
        logger.info(f"✅ 向量生成完成: {len(embeddings)} 个")
        
        # 4. 构建 FAISS 索引
        dimension = len(embeddings[0]) if embeddings else 1536
        index = faiss.IndexFlatIP(dimension)
        
        vectors = np.array(embeddings).astype('float32')
        faiss.normalize_L2(vectors)
        index.add(vectors)
        
        # 5. 保存索引和元数据
        faiss.write_index(index, str(self.index_path))
        
        metadata = [{"id": i, **doc} for i, doc in enumerate(documents)]
        with open(self.metadata_path, 'w', encoding='utf-8') as f:
            json.dump({
                "count": len(metadata),
                "dimension": dimension,
                "updated_at": datetime.now().isoformat(),
                "documents": metadata
            }, f, ensure_ascii=False, indent=2)
        
        # 6. 清理检查点（成功完成后删除）
        if checkpoint_path.exists():
            checkpoint_path.unlink()
            logger.info("  🗑️ 检查点已清理")
        
        logger.info(f"✅ 向量化完成: {len(documents)} 个文档, 维度 {dimension}")
        return len(documents)
    
    async def _collect_documents(self) -> List[Dict]:
        """收集所有需要向量化的文档"""
        documents = []
        
        # 1. 从 World Bible JSON 收集
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if wb:
            # 1.1 实体（统一从 items 列表获取，按 type 分类）
            for entity in wb.entities.items:
                entity_type = getattr(entity, 'type', 'unknown')
                type_label = {
                    'Person': '人物',
                    'Location': '地点',
                    'Item': '物品',
                    'Organization': '组织'
                }.get(entity_type, entity_type)
                
                documents.append({
                    "text": f"{type_label}：{entity.name}。{entity.description or ''}",
                    "type": "entity",
                    "subtype": entity_type.lower() if entity_type else "unknown",
                    "name": entity.name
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
                        "text": f"剧情弧-{arc.id}：{arc.summary}",
                        "type": "arc",
                        "arc_id": arc.id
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
        """批量生成向量（串行，已弃用）"""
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
    
    async def _batch_embed_concurrent(self, texts: List[str], batch_size: int = 100) -> List[List[float]]:
        """
        批量生成向量（使用 OpenAI 原生批量 API）
        
        Args:
            texts: 文本列表
            batch_size: 每批大小（OpenAI 最大 2048）
        """
        embeddings = []
        total = len(texts)
        
        logger.info(f"🚀 批量向量化 {total} 个文档（每批 {batch_size} 个）...")
        
        for i in range(0, total, batch_size):
            batch = texts[i:i + batch_size]
            batch_num = i // batch_size + 1
            total_batches = (total + batch_size - 1) // batch_size
            
            logger.info(f"  📦 处理批次 {batch_num}/{total_batches} ({len(batch)} 个)")
            
            try:
                # 使用 OpenAI 原生批量 API
                batch_embeddings = await self.embedding_service.get_embeddings_batch(batch)
                
                if batch_embeddings:
                    embeddings.extend(batch_embeddings)
                else:
                    # 批量失败，填充零向量
                    logger.warning(f"⚠️ 批次 {batch_num} 失败，填充零向量")
                    embeddings.extend([[0.0] * 1536] * len(batch))
                    
            except Exception as e:
                logger.error(f"❌ 批次 {batch_num} 错误: {e}")
                embeddings.extend([[0.0] * 1536] * len(batch))
        
        logger.info(f"✅ 向量生成完成: {len(embeddings)} 个")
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

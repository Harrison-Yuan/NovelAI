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
    
    将 entities/relations/foreshadowing/conflicts/concepts 等数据向量化存入 FAISS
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
            for hook in wb.foreshadowing.items:
                if hook.status == "Active":
                    documents.append({
                        "text": f"伏笔：{hook.desc}",
                        "type": "foreshadowing",
                        "id": hook.id,
                        "status": hook.status
                    })
            
            # 1.3 冲突
            for conflict in wb.conflicts.items:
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
        
        # 加载索引和元数据
        if self._index is None:
            self._index = faiss.read_index(str(self.index_path))
            with open(self.metadata_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self._metadata = data.get("documents", [])
            
            # 🔥 构建 faiss_id 到 metadata 索引的映射
            self._faiss_id_to_meta_idx = {}
            for i, doc in enumerate(self._metadata):
                faiss_id = doc.get("faiss_id")
                if faiss_id is not None:
                    self._faiss_id_to_meta_idx[faiss_id] = i
            logger.debug(f"📊 加载索引: {self._index.ntotal} 向量, {len(self._metadata)} 文档, {len(self._faiss_id_to_meta_idx)} 映射")
        
        # 生成查询向量
        query_emb = await self.embedding_service.get_embedding(query)
        if not query_emb:
            logger.warning("⚠️ 无法获取查询向量")
            return []
        
        query_vec = np.array([query_emb]).astype('float32')
        faiss.normalize_L2(query_vec)
        
        # 搜索
        scores, indices = self._index.search(query_vec, min(top_k * 2, self._index.ntotal))  # 多取一些以防映射缺失
        
        results = []
        for score, faiss_id in zip(scores[0], indices[0]):
            if faiss_id < 0:
                continue
            
            # 🔥 使用映射查找 metadata 索引
            if hasattr(self, '_faiss_id_to_meta_idx') and self._faiss_id_to_meta_idx:
                meta_idx = self._faiss_id_to_meta_idx.get(faiss_id)
                if meta_idx is not None and meta_idx < len(self._metadata):
                    doc = self._metadata[meta_idx].copy()
                    doc["score"] = float(score)
                    results.append(doc)
            else:
                # 🔥 回退：尝试直接用 idx 作为索引（旧的连续 ID 模式）
                if faiss_id < len(self._metadata):
                    doc = self._metadata[faiss_id].copy()
                    doc["score"] = float(score)
                    results.append(doc)
            
            if len(results) >= top_k:
                break
        
        if not results:
            logger.debug(f"📭 搜索无结果 (query={query[:20]}..., top indices={list(indices[0][:5])})")
        
        return results
    
    # ==================== 增量更新 API ====================
    
    # FAISS ID 区间划分（确保不同类型数据不冲突）
    # 章节相关数据：0 - 10_000_000_000
    #   - 伏笔 (loop): chapter_num * 100000 + 0 + seq
    #   - 冲突 (cfl): chapter_num * 100000 + 10000 + seq
    #   - 事件 (evt): chapter_num * 100000 + 20000 + seq
    # 实体: 10_000_000_000 - 20_000_000_000
    # 概念: 20_000_000_000 - 30_000_000_000
    # 关系: 30_000_000_000 - 40_000_000_000
    # 剧情弧: 40_000_000_000 - 50_000_000_000
    # 篇章: 50_000_000_000 - 60_000_000_000
    # 时间线事件: 60_000_000_000 - 70_000_000_000
    # 卷大纲: 70_000_000_000 - 80_000_000_000
    # 章节大纲: 80_000_000_000 - 90_000_000_000
    
    TYPE_OFFSETS = {
        "entity": 10_000_000_000,
        "concept": 20_000_000_000,
        "relation": 30_000_000_000,
        "arc": 40_000_000_000,
        "section": 50_000_000_000,
        "timeline_event": 60_000_000_000,
        "volume": 70_000_000_000,
        "chapter_outline": 80_000_000_000,
    }
    
    def _doc_id_to_faiss_id(self, doc_id: str, doc_type: str = None) -> int:
        """
        将文档 ID 转换为 FAISS int64 ID（保证唯一、可推测、可回溯）
        
        策略：
        1. 章节格式 ID（如 chapter_00001_loop_0003）：
           - FAISS ID = chapter_num * 100000 + type_offset + seq
           - loop: 0, cfl: 10000, evt: 20000
           
        2. 实体 ID（如 entity_person_罗峰）：
           - FAISS ID = 10_000_000_000 + hash(name) % 10_000_000_000
           
        3. 概念 ID（如 concept_力量体系_武者）：
           - FAISS ID = 20_000_000_000 + hash(name) % 10_000_000_000
           
        4. 其他类型使用对应区间
        """
        import re
        import hashlib
        
        # 1. 尝试解析章节格式：chapter_00001_loop_0003
        match = re.match(r'chapter_(\d+)_(\w+)_(\d+)', doc_id)
        if match:
            chapter_num = int(match.group(1))
            id_type = match.group(2)
            seq_num = int(match.group(3))
            
            # 章节内类型偏移量
            chapter_type_offsets = {
                "loop": 0,      # 伏笔
                "cfl": 10000,   # 冲突
                "evt": 20000,   # 事件
                "conflict": 10000,
            }
            offset = chapter_type_offsets.get(id_type, 30000)
            
            # FAISS ID = 章节号 * 100000 + 类型偏移 + 序号
            return chapter_num * 100000 + offset + seq_num
        
        # 2. 非章节格式：使用类型区间 + 哈希
        hash_bytes = hashlib.md5(doc_id.encode()).digest()[:8]
        hash_value = int.from_bytes(hash_bytes, byteorder='big', signed=False)
        
        # 根据 doc_type 或 doc_id 前缀确定类型
        detected_type = doc_type
        if not detected_type:
            if doc_id.startswith("entity_"):
                detected_type = "entity"
            elif doc_id.startswith("concept_"):
                detected_type = "concept"
            elif doc_id.startswith("relation_"):
                detected_type = "relation"
            elif doc_id.startswith("L") and "_arc_" in doc_id:
                detected_type = "arc"
        
        # 获取类型偏移
        type_offset = self.TYPE_OFFSETS.get(detected_type, 50_000_000_000)  # 未知类型用 50亿区间
        
        # 在类型区间内取模，确保不超出区间
        return type_offset + (hash_value % 10_000_000_000)
    
    async def upsert_documents(self, documents: List[Dict], doc_type: str = None) -> int:
        """
        增量添加/更新文档（不影响其他文档）
        
        Args:
            documents: 文档列表，每个文档必须包含 'id' 和 'text' 字段
            doc_type: 可选的文档类型过滤（如 'foreshadowing', 'conflict'）
            
        Returns:
            更新的文档数量
            
        说明:
            - FAISS 要求 int64 ID，我们通过 _doc_id_to_faiss_id() 转换
            - doc_id 保存在 metadata.json 中，搜索时可直接获取
            - 不需要额外的 id_mapping.json
        """
        import faiss
        import numpy as np
        
        if not documents:
            return 0
        
        logger.info(f"🔄 增量更新 {len(documents)} 个文档 (type={doc_type})")
        
        # 1. 加载现有索引或创建新索引
        if self.index_path.exists():
            base_index = faiss.read_index(str(self.index_path))
            # 检查是否已经是 IndexIDMap
            if hasattr(base_index, 'id_map'):
                index = base_index
            else:
                # 迁移到 IndexIDMap
                logger.info("  🔄 迁移索引到 IndexIDMap...")
                new_index = faiss.IndexIDMap(faiss.IndexFlatIP(1536))
                if base_index.ntotal > 0:
                    vectors = faiss.rev_swig_ptr(base_index.get_xb(), base_index.ntotal * 1536).reshape(-1, 1536)
                    ids = np.arange(base_index.ntotal, dtype=np.int64)
                    new_index.add_with_ids(vectors, ids)
                index = new_index
        else:
            self.vector_dir.mkdir(parents=True, exist_ok=True)
            index = faiss.IndexIDMap(faiss.IndexFlatIP(1536))
        
        # 2. 加载现有元数据（使用 doc_id 作为 key）
        metadata_by_doc_id = {}  # doc_id -> doc (保存原始 doc_id)
        metadata_by_faiss_id = {}  # faiss_id -> doc (用于 FAISS 搜索)
        
        if self.metadata_path.exists():
            with open(self.metadata_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                for doc in data.get("documents", []):
                    doc_id = doc.get("doc_id") or doc.get("id")
                    if doc_id:
                        metadata_by_doc_id[doc_id] = doc
                        if "faiss_id" in doc:
                            metadata_by_faiss_id[doc["faiss_id"]] = doc
        
        # 3. 处理每个文档
        texts_to_embed = []
        new_docs = []
        faiss_ids_to_add = []
        
        for doc in documents:
            doc_id = doc.get("id")
            if not doc_id:
                continue
            
            faiss_id = self._doc_id_to_faiss_id(doc_id)
            
            # 如果文档已存在，删除旧向量
            if doc_id in metadata_by_doc_id:
                old_doc = metadata_by_doc_id[doc_id]
                old_faiss_id = old_doc.get("faiss_id", faiss_id)
                try:
                    index.remove_ids(np.array([old_faiss_id], dtype=np.int64))
                except:
                    pass
            
            texts_to_embed.append(doc["text"])
            faiss_ids_to_add.append(faiss_id)
            
            # 更新元数据（doc_id 作为业务 ID，faiss_id 作为索引 ID）
            new_doc = {
                "doc_id": doc_id,  # 原始业务 ID（如 chapter_00001_loop_0001）
                "faiss_id": faiss_id,  # FAISS 索引 ID（int64）
                **doc
            }
            new_docs.append(new_doc)
            metadata_by_doc_id[doc_id] = new_doc
            metadata_by_faiss_id[faiss_id] = new_doc
        
        # 4. 批量生成向量
        if texts_to_embed:
            embeddings = await self.embedding_service.get_embeddings_batch(texts_to_embed)
            
            if embeddings:
                vectors = np.array(embeddings).astype('float32')
                faiss.normalize_L2(vectors)
                ids = np.array(faiss_ids_to_add, dtype=np.int64)
                index.add_with_ids(vectors, ids)
                logger.info(f"  ✅ 添加 {len(embeddings)} 个向量")
        
        # 5. 保存索引和元数据
        faiss.write_index(index, str(self.index_path))
        
        with open(self.metadata_path, 'w', encoding='utf-8') as f:
            json.dump({
                "count": len(metadata_by_doc_id),
                "dimension": 1536,
                "updated_at": datetime.now().isoformat(),
                "documents": list(metadata_by_doc_id.values())
            }, f, ensure_ascii=False, indent=2)
        
        # 6. 清空内存缓存
        self._index = None
        self._metadata = []
        
        logger.info(f"✅ 增量更新完成: {len(documents)} 个文档")
        return len(documents)
    
    async def delete_documents(self, doc_ids: List[str]) -> int:
        """
        按 doc_id 删除文档
        
        Args:
            doc_ids: 要删除的文档 ID 列表（原始业务 ID）
            
        Returns:
            删除的文档数量
        """
        import faiss
        import numpy as np
        
        if not doc_ids:
            return 0
        
        if not self.index_path.exists():
            return 0
        
        logger.info(f"🗑️ 删除 {len(doc_ids)} 个文档")
        
        # 1. 加载索引和元数据
        index = faiss.read_index(str(self.index_path))
        
        metadata_by_doc_id = {}
        if self.metadata_path.exists():
            with open(self.metadata_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                for doc in data.get("documents", []):
                    doc_id = doc.get("doc_id") or doc.get("id")
                    if doc_id:
                        metadata_by_doc_id[doc_id] = doc
        
        # 2. 收集要删除的 FAISS ID
        faiss_ids_to_delete = []
        doc_ids_to_delete = set(doc_ids)
        
        for doc_id in doc_ids:
            if doc_id in metadata_by_doc_id:
                faiss_id = metadata_by_doc_id[doc_id].get("faiss_id")
                if faiss_id:
                    faiss_ids_to_delete.append(faiss_id)
                del metadata_by_doc_id[doc_id]
        
        # 3. 删除向量
        if faiss_ids_to_delete and hasattr(index, 'remove_ids'):
            index.remove_ids(np.array(faiss_ids_to_delete, dtype=np.int64))
        
        # 4. 保存更新后的索引和元数据
        faiss.write_index(index, str(self.index_path))
        
        with open(self.metadata_path, 'w', encoding='utf-8') as f:
            json.dump({
                "count": len(metadata_by_doc_id),
                "dimension": 1536,
                "updated_at": datetime.now().isoformat(),
                "documents": list(metadata_by_doc_id.values())
            }, f, ensure_ascii=False, indent=2)
        
        # 5. 清空内存缓存
        self._index = None
        self._metadata = []
        
        logger.info(f"✅ 删除完成: {len(faiss_ids_to_delete)} 个文档")
        return len(faiss_ids_to_delete)
    
    async def sync_foreshadowing(self) -> int:
        """
        单独同步伏笔数据到向量索引
        
        从 World Bible 的 foreshadowing.json 读取数据并增量更新
        """
        logger.info("🔄 同步伏笔数据...")
        
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.foreshadowing or not wb.foreshadowing.items:
            logger.warning("⚠️ 没有伏笔数据")
            return 0
        
        documents = []
        for hook in wb.foreshadowing.items:
            if hook.status == "Active":
                documents.append({
                    "id": hook.id,
                    "text": f"伏笔：{hook.desc}",
                    "type": "foreshadowing",
                    "status": hook.status,
                    "planted_at_chapter": hook.planted_at_chapter
                })
        
        return await self.upsert_documents(documents, doc_type="foreshadowing")
    
    async def sync_conflicts(self) -> int:
        """
        单独同步冲突数据到向量索引
        
        从 World Bible 的 conflicts.json 读取数据并增量更新
        """
        logger.info("🔄 同步冲突数据...")
        
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.conflicts or not wb.conflicts.items:
            logger.warning("⚠️ 没有冲突数据")
            return 0
        
        documents = []
        for conflict in wb.conflicts.items:
            if conflict.status == "Active":
                participants = ", ".join(conflict.participants) if conflict.participants else ""
                documents.append({
                    "id": conflict.id,
                    "text": f"冲突：{conflict.desc}。参与者：{participants}",
                    "type": "conflict",
                    "status": conflict.status,
                    "started_at_chapter": conflict.started_at_chapter
                })
        
        return await self.upsert_documents(documents, doc_type="conflict")
    
    async def sync_entities(self) -> int:
        """同步实体数据（人物、地点、物品、组织）到向量索引"""
        logger.info("🔄 同步实体数据...")
        
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.entities or not wb.entities.items:
            logger.warning("⚠️ 没有实体数据")
            return 0
        
        documents = []
        for entity in wb.entities.items:
            entity_type = getattr(entity, 'type', 'unknown')
            type_label = {
                'Person': '人物',
                'Location': '地点',
                'Item': '物品',
                'Organization': '组织'
            }.get(entity_type, entity_type)
            
            # 为实体生成唯一 ID
            entity_id = f"entity_{entity_type.lower()}_{entity.name}"
            
            documents.append({
                "id": entity_id,
                "text": f"{type_label}：{entity.name}。{entity.description or ''}",
                "type": "entity",
                "subtype": entity_type.lower() if entity_type else "unknown",
                "name": entity.name
            })
        
        return await self.upsert_documents(documents, doc_type="entity")
    
    async def sync_concepts(self) -> int:
        """同步概念/设定数据到向量索引"""
        logger.info("🔄 同步概念数据...")
        
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.world or not wb.world.concepts:
            logger.warning("⚠️ 没有概念数据")
            return 0
        
        documents = []
        for concept in wb.world.concepts:
            concept_id = f"concept_{concept.category}_{concept.name}"
            
            documents.append({
                "id": concept_id,
                "text": f"设定-{concept.category}：{concept.name}。{concept.description}",
                "type": "concept",
                "category": concept.category,
                "name": concept.name
            })
        
        return await self.upsert_documents(documents, doc_type="concept")
    
    async def sync_arcs(self) -> int:
        """同步剧情弧数据到向量索引"""
        logger.info("🔄 同步剧情弧数据...")
        
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.timeline or not wb.timeline.arcs:
            logger.warning("⚠️ 没有剧情弧数据")
            return 0
        
        documents = []
        for arc in wb.timeline.arcs:
            if arc.summary:
                documents.append({
                    "id": arc.id,
                    "text": f"剧情弧-{arc.id}：{arc.summary}",
                    "type": "arc",
                    "arc_id": arc.id,
                    "name": arc.name
                })
        
        return await self.upsert_documents(documents, doc_type="arc")
    
    async def sync_relations(self) -> int:
        """同步关系数据到向量索引"""
        logger.info("🔄 同步关系数据...")
        documents = await self._collect_relation_docs()
        if not documents:
            logger.warning("⚠️ 没有关系数据")
            return 0
        return await self.upsert_documents(documents, doc_type="relation")
    
    async def sync_sections(self) -> int:
        """同步篇章数据到向量索引"""
        logger.info("🔄 同步篇章数据...")
        documents = await self._collect_section_docs()
        if not documents:
            logger.warning("⚠️ 没有篇章数据")
            return 0
        return await self.upsert_documents(documents, doc_type="section")
    
    async def sync_timeline_events(self) -> int:
        """同步时间线事件数据到向量索引"""
        logger.info("🔄 同步时间线事件数据...")
        documents = await self._collect_timeline_event_docs()
        if not documents:
            logger.warning("⚠️ 没有时间线事件数据")
            return 0
        return await self.upsert_documents(documents, doc_type="timeline_event")
    
    async def sync_volumes(self) -> int:
        """同步卷大纲数据到向量索引"""
        logger.info("🔄 同步卷大纲数据...")
        documents = await self._collect_volume_docs()
        if not documents:
            logger.warning("⚠️ 没有卷大纲数据")
            return 0
        return await self.upsert_documents(documents, doc_type="volume")
    
    async def sync_chapter_outlines(self) -> int:
        """同步章节大纲数据到向量索引"""
        logger.info("🔄 同步章节大纲数据...")
        documents = await self._collect_chapter_outline_docs()
        if not documents:
            logger.warning("⚠️ 没有章节大纲数据")
            return 0
        return await self.upsert_documents(documents, doc_type="chapter_outline")
    
    async def sync_all(self, parallel: bool = True) -> Dict[str, int]:
        """
        增量同步所有 World Bible 数据到向量索引
        
        Args:
            parallel: 是否并发执行（默认 True）
        
        Returns:
            各类型同步数量的字典
            
        并发策略（用户方案）：
        1. 并发收集各类型文档
        2. 并发调用 OpenAI API 生成向量（真正的并发！）
        3. 统一合并写入 FAISS 索引
        """
        import asyncio
        import faiss
        import numpy as np
        
        logger.info(f"🔄 开始同步所有 World Bible 数据... (并发={parallel})")
        
        if not parallel:
            # 串行执行（兼容模式）
            results = {}
            results["entities"] = await self.sync_entities()
            results["foreshadowing"] = await self.sync_foreshadowing()
            results["conflicts"] = await self.sync_conflicts()
            results["concepts"] = await self.sync_concepts()
            results["arcs"] = await self.sync_arcs()
            # 新增5种
            results["relations"] = len(await self._collect_relation_docs())
            results["sections"] = len(await self._collect_section_docs())
            results["timeline_events"] = len(await self._collect_timeline_event_docs())
            results["volumes"] = len(await self._collect_volume_docs())
            results["chapter_outlines"] = len(await self._collect_chapter_outline_docs())
        else:
            # 🚀 用户方案：真正的并发
            # Step 1: 并发收集所有 10 种类型的文档
            logger.info("  📄 Step 1: 并发收集文档（10种类型）...")
            doc_tasks = await asyncio.gather(
                self._collect_entity_docs(),
                self._collect_foreshadowing_docs(),
                self._collect_conflict_docs(),
                self._collect_concept_docs(),
                self._collect_arc_docs(),
                self._collect_relation_docs(),
                self._collect_section_docs(),
                self._collect_timeline_event_docs(),
                self._collect_volume_docs(),
                self._collect_chapter_outline_docs(),
                return_exceptions=True
            )
            
            type_names = [
                "entities", "foreshadowing", "conflicts", "concepts", "arcs",
                "relations", "sections", "timeline_events", "volumes", "chapter_outlines"
            ]
            doc_lists = []
            results = {name: 0 for name in type_names}
            
            for i, docs in enumerate(doc_tasks):
                if isinstance(docs, Exception):
                    logger.error(f"❌ 收集 {type_names[i]} 失败: {docs}")
                    doc_lists.append([])
                else:
                    doc_lists.append(docs)
                    results[type_names[i]] = len(docs)
            
            # Step 2: 并发生成向量（真正的并发 OpenAI 调用！）
            logger.info("  🧠 Step 2: 并发生成向量...")
            
            async def embed_docs(docs: List[Dict]) -> List[tuple]:
                """生成向量，返回 (faiss_id, vector, doc) 三元组列表"""
                if not docs:
                    return []
                texts = [d["text"] for d in docs]
                embeddings = await self.embedding_service.get_embeddings_batch(texts)
                if not embeddings:
                    return []
                result = []
                for doc, emb in zip(docs, embeddings):
                    faiss_id = self._doc_id_to_faiss_id(doc["id"], doc.get("type"))
                    result.append((faiss_id, emb, doc))
                return result
            
            embed_tasks = await asyncio.gather(
                *[embed_docs(docs) for docs in doc_lists],
                return_exceptions=True
            )
            
            # Step 3: 合并所有向量并写入 FAISS 索引
            logger.info("  💾 Step 3: 合并写入 FAISS 索引...")
            
            all_vectors = []
            all_ids = []
            all_metadata = {}
            
            for i, task_result in enumerate(embed_tasks):
                if isinstance(task_result, Exception):
                    logger.error(f"❌ 向量化 {type_names[i]} 失败: {task_result}")
                    continue
                for faiss_id, vector, doc in task_result:
                    all_ids.append(faiss_id)
                    all_vectors.append(vector)
                    all_metadata[doc["id"]] = {
                        "doc_id": doc["id"],
                        "faiss_id": faiss_id,
                        **doc
                    }
            
            if all_vectors:
                # 创建/重建索引
                self.vector_dir.mkdir(parents=True, exist_ok=True)
                index = faiss.IndexIDMap(faiss.IndexFlatIP(1536))
                
                vectors = np.array(all_vectors).astype('float32')
                faiss.normalize_L2(vectors)
                ids = np.array(all_ids, dtype=np.int64)
                index.add_with_ids(vectors, ids)
                
                # 保存
                faiss.write_index(index, str(self.index_path))
                
                with open(self.metadata_path, 'w', encoding='utf-8') as f:
                    json.dump({
                        "count": len(all_metadata),
                        "dimension": 1536,
                        "updated_at": datetime.now().isoformat(),
                        "documents": list(all_metadata.values())
                    }, f, ensure_ascii=False, indent=2)
                
                # 清空缓存
                self._index = None
                self._metadata = []
        
        total = sum(results.values())
        logger.info(f"✅ 全量同步完成: {total} 条向量")
        logger.info(f"   - 实体: {results.get('entities', 0)}")
        logger.info(f"   - 伏笔: {results.get('foreshadowing', 0)}")
        logger.info(f"   - 冲突: {results.get('conflicts', 0)}")
        logger.info(f"   - 概念: {results.get('concepts', 0)}")
        logger.info(f"   - 剧情弧: {results.get('arcs', 0)}")
        logger.info(f"   - 关系: {results.get('relations', 0)}")
        logger.info(f"   - 篇章: {results.get('sections', 0)}")
        logger.info(f"   - 时间线事件: {results.get('timeline_events', 0)}")
        logger.info(f"   - 卷大纲: {results.get('volumes', 0)}")
        logger.info(f"   - 章节大纲: {results.get('chapter_outlines', 0)}")
        
        return results
    
    async def _collect_entity_docs(self) -> List[Dict]:
        """收集实体文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.entities or not wb.entities.items:
            return []
        
        documents = []
        for entity in wb.entities.items:
            entity_type = getattr(entity, 'type', 'unknown')
            type_label = {
                'Person': '人物', 'Location': '地点',
                'Item': '物品', 'Organization': '组织'
            }.get(entity_type, entity_type)
            
            documents.append({
                "id": f"entity_{entity_type.lower()}_{entity.name}",
                "text": f"{type_label}：{entity.name}。{entity.description or ''}",
                "type": "entity",
                "subtype": entity_type.lower() if entity_type else "unknown",
                "name": entity.name
            })
        return documents
    
    async def _collect_foreshadowing_docs(self) -> List[Dict]:
        """收集伏笔文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.foreshadowing or not wb.foreshadowing.items:
            return []
        
        documents = []
        for hook in wb.foreshadowing.items:
            if hook.status == "Active":
                documents.append({
                    "id": hook.id,
                    "text": f"伏笔：{hook.desc}",
                    "type": "foreshadowing",
                    "status": hook.status
                })
        return documents
    
    async def _collect_conflict_docs(self) -> List[Dict]:
        """收集冲突文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.conflicts or not wb.conflicts.items:
            return []
        
        documents = []
        for conflict in wb.conflicts.items:
            if conflict.status == "Active":
                participants = ", ".join(conflict.participants) if conflict.participants else ""
                documents.append({
                    "id": conflict.id,
                    "text": f"冲突：{conflict.desc}。参与者：{participants}",
                    "type": "conflict",
                    "status": conflict.status
                })
        return documents
    
    async def _collect_concept_docs(self) -> List[Dict]:
        """收集概念文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.world or not wb.world.concepts:
            return []
        
        documents = []
        for concept in wb.world.concepts:
            documents.append({
                "id": f"concept_{concept.category}_{concept.name}",
                "text": f"设定-{concept.category}：{concept.name}。{concept.description}",
                "type": "concept",
                "category": concept.category,
                "name": concept.name
            })
        return documents
    
    async def _collect_arc_docs(self) -> List[Dict]:
        """收集剧情弧文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.timeline or not wb.timeline.arcs:
            return []
        
        documents = []
        for arc in wb.timeline.arcs:
            if arc.summary:
                documents.append({
                    "id": arc.id,
                    "text": f"剧情弧-{arc.id}：{arc.summary}",
                    "type": "arc",
                    "arc_id": arc.id,
                    "name": arc.name
                })
        return documents
    
    async def _collect_relation_docs(self) -> List[Dict]:
        """收集关系文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.relations or not wb.relations.edges:
            return []
        
        documents = []
        for i, rel in enumerate(wb.relations.edges):
            rel_id = f"relation_{rel.source}_{rel.target}_{i}"
            documents.append({
                "id": rel_id,
                "text": f"关系：{rel.source} 与 {rel.target} - {rel.type}（情感倾向：{rel.sentiment}）",
                "type": "relation",
                "source": rel.source,
                "target": rel.target,
                "relation_type": rel.type
            })
        return documents
    
    async def _collect_section_docs(self) -> List[Dict]:
        """收集篇章文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.timeline or not wb.timeline.sections:
            return []
        
        documents = []
        for section in wb.timeline.sections:
            if section.summary:
                documents.append({
                    "id": section.id,
                    "text": f"篇章-{section.name}：{section.summary}",
                    "type": "section",
                    "name": section.name
                })
        return documents
    
    async def _collect_timeline_event_docs(self) -> List[Dict]:
        """收集时间线事件文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.timeline or not wb.timeline.events:
            return []
        
        documents = []
        for event in wb.timeline.events:
            participants = ", ".join(event.participants) if event.participants else ""
            documents.append({
                "id": event.id,
                "text": f"事件-{event.type}：{event.summary}。参与者：{participants}",
                "type": "timeline_event",
                "event_type": event.type,
                "importance": event.importance
            })
        return documents
    
    async def _collect_volume_docs(self) -> List[Dict]:
        """收集卷大纲文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.outline or not wb.outline.volumes:
            return []
        
        documents = []
        for vol in wb.outline.volumes:
            documents.append({
                "id": vol.id,
                "text": f"卷大纲-{vol.name}：{vol.summary}。主要矛盾：{vol.main_conflict}",
                "type": "volume",
                "name": vol.name,
                "status": vol.status
            })
        return documents
    
    async def _collect_chapter_outline_docs(self) -> List[Dict]:
        """收集章节大纲文档（不写入）"""
        wb_store = WorldBibleStore(str(self.project_path))
        wb = wb_store.load()
        
        if not wb or not wb.outline or not wb.outline.chapters:
            return []
        
        documents = []
        for ch in wb.outline.chapters:
            characters = ", ".join(ch.characters) if ch.characters else ""
            ch_id = f"chapter_outline_{ch.chapter_number:05d}"
            documents.append({
                "id": ch_id,
                "text": f"章节大纲-第{ch.chapter_number}章 {ch.title}：{ch.summary}。出场角色：{characters}",
                "type": "chapter_outline",
                "chapter_number": ch.chapter_number,
                "status": ch.status
            })
        return documents


async def vectorize_world_bible(project_path: Path) -> int:
    """便捷函数：向量化 World Bible"""
    vectorizer = WorldBibleVectorizer(project_path)
    return await vectorizer.vectorize_all()


async def search_world_bible(project_path: Path, query: str, top_k: int = 10) -> List[Dict]:
    """便捷函数：搜索 World Bible"""
    vectorizer = WorldBibleVectorizer(project_path)
    return await vectorizer.search(query, top_k)


async def sync_world_bible_vectors(project_path: Path) -> Dict[str, int]:
    """便捷函数：增量同步所有 World Bible 向量"""
    vectorizer = WorldBibleVectorizer(project_path)
    return await vectorizer.sync_all()


async def sync_foreshadowing_vectors(project_path: Path) -> int:
    """便捷函数：同步伏笔向量"""
    vectorizer = WorldBibleVectorizer(project_path)
    return await vectorizer.sync_foreshadowing()


async def sync_conflicts_vectors(project_path: Path) -> int:
    """便捷函数：同步冲突向量"""
    vectorizer = WorldBibleVectorizer(project_path)
    return await vectorizer.sync_conflicts()



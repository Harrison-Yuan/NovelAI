"""
LN 向量索引 - 以 L1/Ln 为核心数据源

设计原则：
- 从 L1/Ln 数据直接构建向量索引，不再依赖 World Bible 派生数据
- 按集合分层：l1_summary / l1_events / l1_concepts / ln_arcs / ln_global
- 支持增量更新（每章 L1 提取后立即索引，Ln 构建后批量更新）
- 搜索时支持按集合过滤，降级友好（Ln 未构建时只用 L1）
- 完全复用 WorldBibleVectorizer 的 FAISS IndexIDMap 机制
"""

import json
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


# ==================== 集合类型 ====================

class LnCollection:
    """向量索引集合名称常量"""
    L1_SUMMARY = "l1_summary"       # 每章 detailed_summary (~200字)，最常用
    L1_EVENTS = "l1_events"         # L1 重要事件摘要（importance>=7）
    L1_CONCEPTS = "l1_concepts"     # L1 世界观概念/设定
    LN_ARCS = "ln_arcs"            # L2 剧情弧摘要（宏观）
    LN_GLOBAL = "ln_global"        # L3+ 高层摘要
    WB_USER = "wb_user"            # 用户维护的 World Bible 数据

    # 续写常用集合（快速路径）
    CONTINUATION_FAST = [L1_SUMMARY, LN_ARCS, WB_USER]
    # 一致性检查集合（覆盖更广）
    CONSISTENCY_CHECK = [L1_SUMMARY, L1_EVENTS, L1_CONCEPTS, LN_ARCS, WB_USER]
    # 全量检索
    ALL = [L1_SUMMARY, L1_EVENTS, L1_CONCEPTS, LN_ARCS, LN_GLOBAL, WB_USER]


# ID 空间划分（每个集合独立区间，避免碰撞）
# L1 章节号最大约 10000 章，每章可有多个条目
_COLLECTION_BASE_IDS = {
    LnCollection.L1_SUMMARY:  0,
    LnCollection.L1_EVENTS:   100_000_000,    # 1亿起
    LnCollection.L1_CONCEPTS: 200_000_000,    # 2亿起
    LnCollection.LN_ARCS:     300_000_000,    # 3亿起
    LnCollection.LN_GLOBAL:   400_000_000,    # 4亿起
    LnCollection.WB_USER:     500_000_000,    # 5亿起
}


class LnVectorIndex:
    """
    L1/Ln 统一向量索引

    替代 WorldBibleVectorizer，直接从 L1/Ln 数据构建向量索引。
    使用 FAISS IndexIDMap 支持增量更新，每个集合复用同一个 FAISS 索引文件。
    """

    def __init__(self, project_path: Path):
        if isinstance(project_path, str):
            project_path = Path(project_path)
        self.project_path = project_path
        self.vector_dir = StorageConfig.get_ln_vector_dir(project_path)
        self.index_path = self.vector_dir / "index.faiss"
        self.metadata_path = self.vector_dir / "metadata.json"

        # 🔥 统一 embedding 入口：懒加载（构造为同步，无法 await）
        self.embedding_service = None
        self.dimension = 1536  # 默认维度，_ensure_embedding 后以实际服务为准

        # 内存缓存
        self._index = None
        self._metadata: List[Dict] = []  # [{doc_id, faiss_id, collection, text, ...}]

    async def _ensure_embedding(self):
        """懒加载统一 embedding 服务（幂等）"""
        if self.embedding_service is None:
            from app.services.search.embedding_service import get_embedding_service
            self.embedding_service = await get_embedding_service()
            self.dimension = getattr(self.embedding_service, "dimension", 1536)

    # ==================== L1 核心入口 ====================

    async def index_l1(self, l1_data: Dict) -> int:
        """
        索引单章 L1 数据（每章提取后立即调用）

        从 L1 原子单元中提取：
        - 章节详细摘要 → l1_summary 集合
        - 重要事件（importance>=7） → l1_events 集合
        - 世界观概念 → l1_concepts 集合

        Returns:
            索引的文档数量
        """
        docs = []

        # 获取章节元数据
        meta = l1_data.get("metadata", l1_data)
        chapter_id = meta.get("chapter_id", "")
        chapter_order = meta.get("chapter_order", 0)
        chapter_title = meta.get("title", f"第{chapter_order}章")

        if not chapter_id:
            logger.warning("⚠️ LnVectorIndex: L1 数据缺少 chapter_id，跳过")
            return 0

        # 1. 章节摘要（l1_summary）
        tree_data = l1_data.get("tree_data", {})
        summary_obj = tree_data.get("summary", {})
        detailed_summary = (
            summary_obj.get("plot_flow", "")
            if isinstance(summary_obj, dict)
            else str(summary_obj)
        )
        if not detailed_summary:
            # 兜底：从顶层 summary 字段
            detailed_summary = l1_data.get("summary", "")

        if detailed_summary and len(detailed_summary.strip()) > 10:
            doc_id = f"l1_summary_{chapter_id}"
            docs.append({
                "id": doc_id,
                "collection": LnCollection.L1_SUMMARY,
                "text": f"第{chapter_order}章《{chapter_title}》：{detailed_summary}",
                "chapter_id": chapter_id,
                "chapter_order": chapter_order,
                "chapter_title": chapter_title,
            })

        # 2. 重要事件（l1_events，importance>=7）
        events = tree_data.get("events", l1_data.get("events", []))
        for i, evt in enumerate(events):
            if not isinstance(evt, dict):
                continue
            importance = evt.get("importance", 5)
            if importance < 7:
                continue
            summary = evt.get("summary", "")
            if not summary:
                continue
            participants = evt.get("participants", [])
            evt_id = evt.get("id", f"evt_{i:03d}")
            doc_id = f"l1_evt_{chapter_id}_{evt_id}"
            pstr = "、".join(participants[:3]) if participants else ""
            docs.append({
                "id": doc_id,
                "collection": LnCollection.L1_EVENTS,
                "text": f"事件（第{chapter_order}章）：{summary}" + (f"【{pstr}】" if pstr else ""),
                "chapter_id": chapter_id,
                "chapter_order": chapter_order,
                "importance": importance,
                "participants": participants,
            })

        # 3. 世界观概念（l1_concepts）
        concepts = l1_data.get("concepts", [])
        for concept in concepts:
            if not isinstance(concept, dict):
                continue
            name = concept.get("name", "")
            desc = concept.get("description", "")
            category = concept.get("category", "")
            if not name or not desc:
                continue
            doc_id = f"l1_concept_{hashlib.md5(name.encode()).hexdigest()[:8]}"
            docs.append({
                "id": doc_id,
                "collection": LnCollection.L1_CONCEPTS,
                "text": f"设定-{category}：{name}。{desc}",
                "name": name,
                "category": category,
                "chapter_id": chapter_id,
            })

        if not docs:
            logger.info(f"  ℹ️  {chapter_id}: 无可索引内容")
            return 0

        count = await self._upsert(docs)
        logger.info(f"✅ LnVectorIndex: {chapter_id} 索引 {count} 个文档")
        return count

    # ==================== Ln 核心入口 ====================

    async def index_ln_unit(self, ln_unit: Dict, layer: str) -> int:
        """
        索引单个 Ln 聚合单元（L2/L3/...构建完成后调用）

        L2 → ln_arcs 集合
        L3+ → ln_global 集合

        Returns:
            索引的文档数量
        """
        docs = []
        unit_id = ln_unit.get("unit_id", "")
        tree_data = ln_unit.get("tree_data", {})
        summary_obj = tree_data.get("summary", {})
        summary_text = (
            summary_obj.get("plot_flow", "")
            if isinstance(summary_obj, dict)
            else str(summary_obj)
        )

        if not summary_text or len(summary_text.strip()) < 10:
            return 0

        # 章节范围
        source_range = ln_unit.get("source_range", {})
        start = source_range.get("start", 0)
        end = source_range.get("end", 0)

        is_l2 = layer.upper() == "L2"
        collection = LnCollection.LN_ARCS if is_l2 else LnCollection.LN_GLOBAL
        label = "剧情弧" if is_l2 else f"{layer}篇章"
        doc_id = f"ln_{layer.lower()}_{unit_id}"

        docs.append({
            "id": doc_id,
            "collection": collection,
            "text": f"{label}（第{start}-{end}章）：{summary_text}",
            "unit_id": unit_id,
            "layer": layer,
            "chapter_start": start,
            "chapter_end": end,
        })

        count = await self._upsert(docs)
        logger.info(f"✅ LnVectorIndex: {layer} 单元 {unit_id} 索引 {count} 个文档")
        return count

    async def index_all_ln(self, all_ln_units: List[Dict], layer: str) -> int:
        """批量索引 Ln 层（build_all_layers 完成后调用）"""
        total = 0
        for unit in all_ln_units:
            total += await self.index_ln_unit(unit, layer)
        return total

    # ==================== World Bible 用户数据入口 ====================

    async def index_wb_characters(self, characters: Any) -> int:
        """索引用户维护角色数据（world_bible/characters.json）"""
        docs = []
        for char in getattr(characters, "characters", []):
            traits = "、".join(getattr(char.personality, "traits", [])[:5])
            occupation = getattr(char.basic_info, "occupation", "") or ""
            desc = getattr(char.personality, "description", "") or ""
            state = getattr(char.current_state, "status", "") or ""
            text = f"角色：{char.name}。职业：{occupation}。性格：{traits}。描述：{desc}。状态：{state}".strip()
            if len(text) < 12:
                continue
            docs.append({
                "id": f"wb_char_{char.id}",
                "collection": LnCollection.WB_USER,
                "text": text,
                "wb_type": "character",
                "name": char.name,
                "source": getattr(char.source, "value", str(getattr(char, "source", "user"))),
            })

        if not docs:
            return 0
        return await self._upsert(docs)

    async def index_wb_conflicts(self, conflicts: Any) -> int:
        """索引用户维护矛盾数据（world_bible/conflicts.json）"""
        docs = []
        for conflict in getattr(conflicts, "conflicts", []):
            participants = "、".join([p.entity for p in getattr(conflict, "participants", [])[:5]])
            text = (
                f"矛盾：{conflict.name}。类型：{getattr(conflict.type, 'value', conflict.type)}。"
                f"描述：{conflict.description}。参与者：{participants}。"
                f"状态：{getattr(conflict.status, 'value', conflict.status)}。"
            )
            if len(text) < 12:
                continue
            docs.append({
                "id": f"wb_conflict_{conflict.id}",
                "collection": LnCollection.WB_USER,
                "text": text,
                "wb_type": "conflict",
                "name": conflict.name,
                "source": getattr(conflict.source, "value", str(getattr(conflict, "source", "user"))),
            })

        if not docs:
            return 0
        return await self._upsert(docs)

    async def index_wb_foreshadowing(self, foreshadowing: Any) -> int:
        """索引用户维护伏笔数据（world_bible/foreshadowing.json）"""
        docs = []
        for hook in getattr(foreshadowing, "foreshadowing", []):
            text = (
                f"伏笔：{hook.title}。描述：{hook.description}。"
                f"埋设章节：{hook.planted_at}。"
                f"状态：{getattr(hook.status, 'value', hook.status)}。"
            )
            if len(text) < 12:
                continue
            docs.append({
                "id": f"wb_hook_{hook.id}",
                "collection": LnCollection.WB_USER,
                "text": text,
                "wb_type": "foreshadowing",
                "name": hook.title,
                "source": getattr(hook.source, "value", str(getattr(hook, "source", "user"))),
            })

        if not docs:
            return 0
        return await self._upsert(docs)

    async def index_wb_worldbuilding(self, worldbuilding: Any) -> int:
        """索引用户维护设定数据（world_bible/worldbuilding.json）"""
        docs = []

        for p in getattr(worldbuilding, "power_systems", []):
            levels = "、".join([lvl.name for lvl in getattr(p, "levels", [])[:6]])
            text = f"力量体系：{p.name}。类型：{p.type}。等级：{levels}"
            docs.append({
                "id": f"wb_power_{p.id}",
                "collection": LnCollection.WB_USER,
                "text": text,
                "wb_type": "power_system",
                "name": p.name,
                "source": getattr(p.source, "value", str(getattr(p, "source", "user"))),
            })

        for loc in getattr(worldbuilding, "locations", []):
            text = f"地点：{loc.name}。类型：{loc.type}。描述：{loc.description}"
            docs.append({
                "id": f"wb_location_{loc.id}",
                "collection": LnCollection.WB_USER,
                "text": text,
                "wb_type": "location",
                "name": loc.name,
                "source": getattr(loc.source, "value", str(getattr(loc, "source", "user"))),
            })

        for org in getattr(worldbuilding, "organizations", []):
            text = f"组织：{org.name}。类型：{org.type}。描述：{org.description}"
            docs.append({
                "id": f"wb_org_{org.id}",
                "collection": LnCollection.WB_USER,
                "text": text,
                "wb_type": "organization",
                "name": org.name,
                "source": getattr(org.source, "value", str(getattr(org, "source", "user"))),
            })

        for concept in getattr(worldbuilding, "concepts", []):
            text = f"设定概念：{concept.name}。分类：{concept.category}。描述：{concept.description}"
            docs.append({
                "id": f"wb_concept_{concept.id}",
                "collection": LnCollection.WB_USER,
                "text": text,
                "wb_type": "concept",
                "name": concept.name,
                "source": getattr(concept.source, "value", str(getattr(concept, "source", "user"))),
            })

        docs = [d for d in docs if len(d.get("text", "").strip()) >= 12]
        if not docs:
            return 0
        return await self._upsert(docs)

    # ==================== 搜索 ====================

    async def search(
        self,
        query: str,
        top_k: int = 10,
        collections: Optional[List[str]] = None,
    ) -> List[Dict]:
        """
        语义检索

        Args:
            query: 查询文本
            top_k: 返回数量
            collections: 限定集合，None 表示全量检索
                         推荐使用 LnCollection.CONTINUATION_FAST 等预设

        Returns:
            按相关度排序的结果列表，每项包含 {text, collection, score, ...metadata}
        """
        try:
            import faiss
            import numpy as np
        except ImportError:
            logger.error("faiss-cpu 未安装")
            return []

        if not self.index_path.exists():
            logger.warning("⚠️ LnVectorIndex: 索引不存在，请先构建")
            return []

        # 懒加载
        if self._index is None:
            await self._load_index()

        if self._index is None or self._index.ntotal == 0:
            return []

        # 生成查询向量
        await self._ensure_embedding()
        query_emb = await self.embedding_service.get_embedding(query)
        if not query_emb:
            return []

        query_vec = np.array([query_emb], dtype="float32")
        faiss.normalize_L2(query_vec)

        # 检索更多，再按集合过滤
        fetch_k = min(top_k * 4, self._index.ntotal)
        scores, indices = self._index.search(query_vec, fetch_k)

        # 建立 faiss_id → metadata 的快速映射
        faiss_id_map = {d.get("faiss_id"): d for d in self._metadata if "faiss_id" in d}

        results = []
        for score, fid in zip(scores[0], indices[0]):
            if fid < 0:
                continue
            doc = faiss_id_map.get(int(fid))
            if doc is None:
                continue
            if collections and doc.get("collection") not in collections:
                continue
            result = dict(doc)
            result["score"] = float(score)
            results.append(result)
            if len(results) >= top_k:
                break

        return results

    async def delete_chapter(self, chapter_id: str) -> int:
        """删除某章的所有 L1 文档（章节重新提取时调用）"""
        if not self.metadata_path.exists():
            return 0

        meta_data = self._load_metadata_file()
        to_delete_fids = []
        remaining = []

        for doc in meta_data.get("documents", []):
            if doc.get("chapter_id") == chapter_id:
                fid = doc.get("faiss_id")
                if fid is not None:
                    to_delete_fids.append(fid)
            else:
                remaining.append(doc)

        if not to_delete_fids:
            return 0

        try:
            import faiss
            import numpy as np

            index = faiss.read_index(str(self.index_path))
            if hasattr(index, "remove_ids"):
                index.remove_ids(np.array(to_delete_fids, dtype=np.int64))
                faiss.write_index(index, str(self.index_path))

            # 更新 metadata
            meta_data["documents"] = remaining
            meta_data["count"] = len(remaining)
            meta_data["updated_at"] = datetime.now().isoformat()
            with open(self.metadata_path, "w", encoding="utf-8") as f:
                json.dump(meta_data, f, ensure_ascii=False, indent=2)

            self._index = None  # 清缓存
            self._metadata = []
            logger.info(f"🗑️  LnVectorIndex: 删除 {chapter_id} → {len(to_delete_fids)} 条")
            return len(to_delete_fids)
        except Exception as e:
            logger.error(f"❌ LnVectorIndex.delete_chapter 失败: {e}")
            return 0

    # ==================== 内部方法 ====================

    async def _upsert(self, docs: List[Dict]) -> int:
        """增量写入文档（存在则覆盖）"""
        try:
            import faiss
            import numpy as np
        except ImportError:
            logger.error("faiss-cpu 未安装，无法索引")
            return 0

        if not docs:
            return 0

        # 🔥 懒加载统一 embedding 服务
        await self._ensure_embedding()

        # 加载现有索引（或创建）
        if self.index_path.exists():
            base = faiss.read_index(str(self.index_path))
            if hasattr(base, "id_map"):
                index = base
            else:
                # 迁移旧式 FlatIP → IndexIDMap
                new_idx = faiss.IndexIDMap(faiss.IndexFlatIP(self.dimension))
                index = new_idx
        else:
            self.vector_dir.mkdir(parents=True, exist_ok=True)
            index = faiss.IndexIDMap(faiss.IndexFlatIP(self.dimension))

        # 加载现有 metadata（doc_id 作 key）
        meta_file = self._load_metadata_file()
        meta_by_doc_id = {d.get("doc_id"): d for d in meta_file.get("documents", [])}
        meta_by_faiss_id = {d.get("faiss_id"): d for d in meta_file.get("documents", []) if "faiss_id" in d}

        texts = [d["text"] for d in docs]
        embeddings = await self.embedding_service.get_embeddings_batch(texts)
        if not embeddings or len(embeddings) != len(docs):
            logger.error("❌ 向量生成失败，跳过本批")
            return 0

        faiss_ids = []
        new_docs_meta = []

        for doc, emb in zip(docs, embeddings):
            doc_id = doc["id"]
            collection = doc.get("collection", "unknown")
            faiss_id = self._make_faiss_id(doc_id, collection)

            # 删除旧向量
            if doc_id in meta_by_doc_id:
                old_fid = meta_by_doc_id[doc_id].get("faiss_id")
                if old_fid is not None and hasattr(index, "remove_ids"):
                    try:
                        index.remove_ids(np.array([old_fid], dtype=np.int64))
                    except Exception:
                        pass

            faiss_ids.append(faiss_id)
            new_doc = {"doc_id": doc_id, "faiss_id": faiss_id, **doc}
            new_docs_meta.append(new_doc)
            meta_by_doc_id[doc_id] = new_doc
            meta_by_faiss_id[faiss_id] = new_doc

        vectors = np.array(embeddings, dtype="float32")
        faiss.normalize_L2(vectors)
        ids = np.array(faiss_ids, dtype=np.int64)
        index.add_with_ids(vectors, ids)

        # 持久化
        faiss.write_index(index, str(self.index_path))
        all_docs = list(meta_by_doc_id.values())
        with open(self.metadata_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "count": len(all_docs),
                    "dimension": self.dimension,
                    "updated_at": datetime.now().isoformat(),
                    "documents": all_docs,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )

        # 清内存缓存
        self._index = None
        self._metadata = []
        return len(docs)

    def _make_faiss_id(self, doc_id: str, collection: str) -> int:
        """将 doc_id 映射到 int64 FAISS ID（集合内唯一）"""
        base = _COLLECTION_BASE_IDS.get(collection, 500_000_000)
        h = int.from_bytes(hashlib.md5(doc_id.encode()).digest()[:8], "big", signed=False)
        return base + (h % 100_000_000)  # 每个集合最多 1 亿条

    async def _load_index(self):
        """懒加载 FAISS 索引和 metadata"""
        try:
            import faiss

            self._index = faiss.read_index(str(self.index_path))
            meta_file = self._load_metadata_file()
            self._metadata = meta_file.get("documents", [])
            logger.info(f"📂 LnVectorIndex 加载: {self._index.ntotal} 向量, {len(self._metadata)} 文档")
        except Exception as e:
            logger.error(f"❌ LnVectorIndex 加载失败: {e}")

    def _load_metadata_file(self) -> Dict:
        """读取 metadata.json，不存在则返回空结构"""
        if not self.metadata_path.exists():
            return {"count": 0, "dimension": self.dimension, "documents": []}
        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"count": 0, "dimension": self.dimension, "documents": []}

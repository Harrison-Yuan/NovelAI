"""
NovelContextService - 统一上下文查询门面

设计原则：
- L1 层：精确记录，用于近期剧情、事件、状态变更
- Ln 层：宏观摘要，用于全局剧情弧、全书背景
- WB 层：仅读取 outline（创作大纲）和 style（文风）

所有 Agent 通过本服务获取上下文，不再直接依赖 WorldBibleStore。
用法示例：
    service = NovelContextService(project_path)
    chapters = await service.get_recent_chapters(5, before_chapter=201)
    hooks = await service.get_active_hooks()
    context_text = service.format_for_agent([chapters, hooks])
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig
from app.novel_services.data.l1_reader import L1IndexReader

logger = get_logger(__name__)


# ==================== 数据结构 ====================

@dataclass
class ChapterContext:
    """单章精确上下文（来自 L1）"""
    order: int
    chapter_id: str
    title: str
    summary: str              # plot_flow 详细摘要
    key_events: List[str]     # importance>=7 的事件摘要
    open_loops: List[str]     # 本章新增伏笔
    conflicts: List[str]      # 本章冲突
    state_changes: List[dict] # events[].effects 状态变更


@dataclass
class ArcContext:
    """剧情弧上下文（来自 Ln L2）"""
    unit_id: str
    chapter_start: int
    chapter_end: int
    summary: str
    core_conflict: str = ""


@dataclass
class HookContext:
    """活跃伏笔"""
    id: str
    desc: str
    planted_at_chapter: int
    status: str = "Active"


@dataclass
class ConflictContext:
    """活跃冲突"""
    id: str
    type: str
    desc: str
    participants: List[str] = field(default_factory=list)
    started_at_chapter: int = 0


@dataclass
class SearchResult:
    """向量检索结果"""
    text: str
    collection: str
    score: float
    chapter_id: str = ""
    chapter_order: int = 0
    metadata: dict = field(default_factory=dict)


# ==================== 主服务 ====================

class NovelContextService:
    """
    Novel 上下文查询服务

    核心原则：
    1. 近期章节 → 直读 L1（精确、实时）
    2. 宏观背景 → 直读 Ln（弧摘要）
    3. 语义检索 → LnVectorIndex（L1+Ln 混合索引）
    4. WB 仅读 style.json 和 outline.json（不再读派生数据）
    """

    def __init__(self, project_path: Path):
        if isinstance(project_path, str):
            project_path = Path(project_path)
        self.project_path = project_path
        self._l1_reader = L1IndexReader(project_path)
        self._l1_index_dir = StorageConfig.get_l1_index_dir(project_path)
        self._ln_index_dir = StorageConfig.get_ln_index_dir(project_path)

    # ==================== L1 层直查 ====================

    async def get_recent_chapters(
        self,
        n: int = 5,
        before_chapter: Optional[int] = None,
    ) -> List[ChapterContext]:
        """
        获取最近 N 章的精确上下文（直读 L1）

        Args:
            n: 获取章节数
            before_chapter: 排他上界（本章不包含），None 表示从最新章往前取

        Returns:
            按章节号升序排列的 ChapterContext 列表
        """
        results = []

        if not self._l1_index_dir.exists():
            logger.warning(f"L1 索引目录不存在: {self._l1_index_dir}")
            return results

        # 收集所有 L1 文件并按章节号排序
        l1_files = sorted(
            self._l1_index_dir.glob("chapter_*.json"),
            key=lambda p: p.stem,
        )

        if not l1_files:
            return results

        # 过滤 before_chapter
        if before_chapter is not None:
            l1_files = [
                f for f in l1_files
                if self._extract_order_from_stem(f.stem) < before_chapter
            ]

        # 取最后 N 个
        target_files = l1_files[-n:]

        for filepath in target_files:
            try:
                with open(filepath, "r", encoding="utf-8") as fp:
                    l1_data = json.load(fp)
                ctx = self._parse_chapter_context(l1_data)
                if ctx:
                    results.append(ctx)
            except Exception as e:
                logger.error(f"读取 L1 文件失败 {filepath}: {e}")

        logger.info(
            f"📖 NovelContextService.get_recent_chapters: "
            f"n={n}, before={before_chapter} → {len(results)} 章"
        )
        return results

    async def get_chapter_context(self, chapter_id: str) -> Optional[ChapterContext]:
        """获取指定章节 ID 的上下文"""
        l1_data = self._l1_reader.read_l1(chapter_id)
        if not l1_data:
            return None
        return self._parse_chapter_context(l1_data)

    async def get_active_hooks(self) -> List[HookContext]:
        """
        从所有 L1 数据聚合活跃伏笔

        策略：
        - 扫描所有 L1 的 open_loops / foreshadowing
        - 按 desc 模糊去重（避免 LLM 表述不一致导致重复）
        - Active: LLM 最近没有将其标记为 Resolved 的
        """
        hooks_by_key: Dict[str, HookContext] = {}

        if not self._l1_index_dir.exists():
            return []

        for filepath in sorted(self._l1_index_dir.glob("chapter_*.json")):
            try:
                with open(filepath, "r", encoding="utf-8") as fp:
                    l1_data = json.load(fp)

                order = self._extract_order_from_stem(filepath.stem)
                raw_hooks = l1_data.get("open_loops", l1_data.get("foreshadowing", []))

                for h in raw_hooks:
                    if not isinstance(h, dict):
                        continue
                    desc = h.get("desc", "")
                    if not desc:
                        continue
                    status = h.get("status", "Active")
                    hook_id = h.get("id", f"loop_{filepath.stem}_{len(hooks_by_key)}")

                    # 去重 key：取前40字
                    key = desc[:40].strip()

                    if status == "Resolved":
                        # 标记已解决
                        if key in hooks_by_key:
                            del hooks_by_key[key]
                    else:
                        # 新增或保持
                        if key not in hooks_by_key:
                            hooks_by_key[key] = HookContext(
                                id=hook_id,
                                desc=desc,
                                planted_at_chapter=order,
                                status=status,
                            )

            except Exception as e:
                logger.error(f"聚合伏笔失败 {filepath}: {e}")

        active = list(hooks_by_key.values())
        logger.info(f"🧩 活跃伏笔: {len(active)} 个")
        return active

    async def get_active_conflicts(self) -> List[ConflictContext]:
        """从所有 L1 数据聚合活跃冲突"""
        conflicts_by_id: Dict[str, ConflictContext] = {}

        if not self._l1_index_dir.exists():
            return []

        for filepath in sorted(self._l1_index_dir.glob("chapter_*.json")):
            try:
                with open(filepath, "r", encoding="utf-8") as fp:
                    l1_data = json.load(fp)

                order = self._extract_order_from_stem(filepath.stem)
                raw_conflicts = l1_data.get("conflicts", [])

                for c in raw_conflicts:
                    if not isinstance(c, dict):
                        continue
                    cid = c.get("id", "")
                    if not cid:
                        continue
                    status = c.get("status", "Active")

                    if status == "Resolved":
                        if cid in conflicts_by_id:
                            del conflicts_by_id[cid]
                    else:
                        if cid not in conflicts_by_id:
                            conflicts_by_id[cid] = ConflictContext(
                                id=cid,
                                type=c.get("type", ""),
                                desc=c.get("desc", ""),
                                participants=c.get("participants", []),
                                started_at_chapter=order,
                            )

            except Exception as e:
                logger.error(f"聚合冲突失败 {filepath}: {e}")

        active = list(conflicts_by_id.values())
        logger.info(f"⚔️  活跃冲突: {len(active)} 个")
        return active

    async def get_world_concepts(
        self,
        category: Optional[str] = None,
        limit: int = 30,
    ) -> List[Dict]:
        """
        从 L1 聚合世界观概念/设定

        Args:
            category: 按分类过滤（如 "能力系统"、"势力组织"）
            limit: 返回条数上限
        """
        seen: Dict[str, Dict] = {}

        if not self._l1_index_dir.exists():
            return []

        for filepath in sorted(self._l1_index_dir.glob("chapter_*.json")):
            try:
                with open(filepath, "r", encoding="utf-8") as fp:
                    l1_data = json.load(fp)

                for c in l1_data.get("concepts", []):
                    if not isinstance(c, dict):
                        continue
                    name = c.get("name", "")
                    if not name:
                        continue
                    if category and c.get("category", "") != category:
                        continue
                    if name not in seen:
                        seen[name] = c

            except Exception:
                pass

        result = list(seen.values())[:limit]
        logger.info(f"🌍 世界观概念: {len(result)} 个")
        return result

    # ==================== Ln 层直查 ====================

    async def get_arc_summaries(
        self,
        chapter_range: Optional[Tuple[int, int]] = None,
        limit: int = 10,
    ) -> List[ArcContext]:
        """
        获取 L2 弧摘要列表

        Args:
            chapter_range: (start, end) 章节范围过滤
            limit: 返回数量上限
        """
        arcs = []
        l2_dir = self._ln_index_dir / "L2"
        if not l2_dir.exists():
            logger.warning(f"L2 索引目录不存在: {l2_dir}")
            return arcs

        # 🔥 按文件名排序（新格式：L2_001-010.json 会自然排序）
        for filepath in sorted(l2_dir.glob("*.json")):
            if len(arcs) >= limit:
                break
            try:
                with open(filepath, "r", encoding="utf-8") as fp:
                    ln_unit = json.load(fp)
                arc = self._parse_arc_context(ln_unit)
                if arc is None:
                    continue
                if chapter_range:
                    start, end = chapter_range
                    if arc.chapter_end < start or arc.chapter_start > end:
                        continue
                arcs.append(arc)
            except Exception as e:
                logger.error(f"读取 L2 文件失败 {filepath}: {e}")

        logger.info(f"📚 剧情弧: {len(arcs)} 个")
        return arcs
    
    def get_ln_stats(self) -> Dict:
        """
        获取 Ln 索引统计信息
        
        Returns:
            {
                "layers": ["L1", "L2", "L3"],
                "counts": {"L1": 100, "L2": 10, "L3": 1},
                "top_layer": "L3"
            }
        """
        stats = {
            "layers": [],
            "counts": {},
            "top_layer": None
        }
        
        # 统计 L1
        if self._l1_index_dir.exists():
            l1_files = list(self._l1_index_dir.glob("chapter_*.json"))
            if l1_files:
                stats["layers"].append("L1")
                stats["counts"]["L1"] = len(l1_files)
        
        # 统计 L2+
        for layer_num in range(2, 10):  # 最多检查到 L9
            layer_name = f"L{layer_num}"
            layer_dir = self._ln_index_dir / layer_name
            if layer_dir.exists():
                files = list(layer_dir.glob("*.json"))
                if files:
                    stats["layers"].append(layer_name)
                    stats["counts"][layer_name] = len(files)
                    stats["top_layer"] = layer_name
            else:
                break  # 没有更高层级了
        
        # 尝试从 layers_summary.json 读取
        summary_file = self._ln_index_dir / "layers_summary.json"
        if summary_file.exists():
            try:
                with open(summary_file, "r", encoding="utf-8") as f:
                    summary_data = json.load(f)
                    stats["top_layer"] = summary_data.get("top_layer", stats["top_layer"])
            except Exception:
                pass
        
        return stats

    # ==================== 语义检索 ====================

    async def search_semantic(
        self,
        query: str,
        top_k: int = 10,
        collections: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        """
        语义检索（LnVectorIndex，L1+Ln+WB_USER 混合）

        Ln 索引不存在时优雅降级为"仅 L1 检索"
        """
        try:
            from app.services.summary.ln_vector_index import LnVectorIndex, LnCollection

            index = LnVectorIndex(self.project_path)
            if collections is None:
                collections = LnCollection.CONTINUATION_FAST
            raw = await index.search(query, top_k=top_k, collections=collections)

            results = []
            for item in raw:
                results.append(
                    SearchResult(
                        text=item.get("text", ""),
                        collection=item.get("collection", ""),
                        score=item.get("score", 0.0),
                        chapter_id=item.get("chapter_id", ""),
                        chapter_order=item.get("chapter_order", 0),
                        metadata={k: v for k, v in item.items()
                                  if k not in {"text", "collection", "score", "chapter_id", "chapter_order"}},
                    )
                )
            return results

        except Exception as e:
            logger.warning(f"⚠️ 语义检索失败（降级返回空）: {e}")
            return []

    # ==================== WB 轻量读取 ====================

    def get_style(self) -> Optional[Dict]:
        """读取文风配置（WB style.json）"""
        try:
            from app.services.world_bible import WorldBibleStore
            store = WorldBibleStore(str(self.project_path))
            style = store.load_style()
            if style and style.features:
                return style.features.model_dump()
        except Exception:
            pass
        return None

    def get_outline(self) -> Optional[Dict]:
        """读取创作大纲（.novelai/creation/outline.json 或旧 world_bible/outline.json）"""
        # 先找新路径
        new_path = StorageConfig.get_creation_dir(self.project_path) / "outline.json"
        if new_path.exists():
            try:
                with open(new_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass

        # 降级旧路径
        old_dir = StorageConfig.get_world_bible_dir(self.project_path)
        old_path = old_dir / "outline.json"
        if old_path.exists():
            try:
                with open(old_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass

        return None

    # ==================== 格式化输出 ====================

    def format_for_agent(
        self,
        contexts: List[Any],
        max_chars: int = 5000,
    ) -> str:
        """
        将上下文对象列表格式化为 Agent 可用的 Markdown 文本

        支持传入 ChapterContext / ArcContext / HookContext / ConflictContext / SearchResult
        """
        sections = []

        for ctx in contexts:
            if isinstance(ctx, list):
                for item in ctx:
                    s = self._format_single(item)
                    if s:
                        sections.append(s)
            else:
                s = self._format_single(ctx)
                if s:
                    sections.append(s)

        full = "\n\n---\n\n".join(sections)
        if len(full) > max_chars:
            full = full[:max_chars] + "\n\n...[上下文已截断]"
        return full

    def _format_single(self, ctx: Any) -> str:
        if isinstance(ctx, ChapterContext):
            lines = [f"## 第{ctx.order}章《{ctx.title}》"]
            if ctx.summary:
                lines.append(ctx.summary)
            if ctx.key_events:
                lines.append("\n**关键事件：**")
                for e in ctx.key_events[:3]:
                    lines.append(f"- {e}")
            if ctx.open_loops:
                lines.append("\n**新增伏笔：**")
                for h in ctx.open_loops[:3]:
                    lines.append(f"- {h}")
            return "\n".join(lines)

        elif isinstance(ctx, ArcContext):
            lines = [f"## 剧情弧（第{ctx.chapter_start}-{ctx.chapter_end}章）"]
            if ctx.summary:
                lines.append(ctx.summary[:500])
            return "\n".join(lines)

        elif isinstance(ctx, HookContext):
            return f"- 【伏笔】{ctx.desc}（第{ctx.planted_at_chapter}章埋）"

        elif isinstance(ctx, ConflictContext):
            pstr = "、".join(ctx.participants[:3]) if ctx.participants else ""
            return f"- 【冲突/{ctx.type}】{ctx.desc}" + (f"（{pstr}）" if pstr else "")

        elif isinstance(ctx, SearchResult):
            return f"- [相关|{ctx.collection}] {ctx.text[:120]}"

        elif isinstance(ctx, str):
            return ctx

        return ""

    # ==================== 私有工具 ====================

    def _parse_chapter_context(self, l1_data: Dict) -> Optional[ChapterContext]:
        """从 L1 数据解析 ChapterContext"""
        meta = l1_data.get("metadata", l1_data)
        chapter_id = meta.get("chapter_id", "")
        order = meta.get("chapter_order", 0)
        title = meta.get("title", f"第{order}章")

        # 摘要
        tree_data = l1_data.get("tree_data", {})
        summary_obj = tree_data.get("summary", {})
        if isinstance(summary_obj, dict):
            summary = summary_obj.get("plot_flow", "")
        else:
            summary = str(summary_obj) if summary_obj else ""
        if not summary:
            summary = l1_data.get("summary", "")

        # 关键事件
        events = tree_data.get("events", l1_data.get("events", []))
        key_events = []
        state_changes = []
        for evt in events:
            if not isinstance(evt, dict):
                continue
            if evt.get("importance", 5) >= 7:
                key_events.append(evt.get("summary", ""))
            # 收集状态变更
            for effect in evt.get("effects", []):
                if isinstance(effect, dict):
                    state_changes.append(effect)

        # 伏笔
        open_loops = [
            h.get("desc", "")
            for h in l1_data.get("open_loops", l1_data.get("foreshadowing", []))
            if isinstance(h, dict) and h.get("desc")
        ]

        # 冲突
        conflicts_raw = [
            c.get("desc", "")
            for c in l1_data.get("conflicts", [])
            if isinstance(c, dict) and c.get("desc")
        ]

        return ChapterContext(
            order=order,
            chapter_id=chapter_id,
            title=title,
            summary=summary,
            key_events=key_events,
            open_loops=open_loops,
            conflicts=conflicts_raw,
            state_changes=state_changes,
        )

    def _parse_arc_context(self, ln_unit: Dict) -> Optional[ArcContext]:
        """从 Ln 单元解析 ArcContext（兼容新旧命名格式）"""
        unit_id = ln_unit.get("unit_id", "")
        tree_data = ln_unit.get("tree_data", {})
        summary_obj = tree_data.get("summary", {})
        if isinstance(summary_obj, dict):
            summary = summary_obj.get("plot_flow", "")
            core_conflict = summary_obj.get("core_conflict", "")
        else:
            summary = str(summary_obj) if summary_obj else ""
            core_conflict = ""

        if not summary:
            return None

        # 🔥 优先从 metadata 读取章节范围（新格式）
        metadata = ln_unit.get("metadata", {})
        chapter_start = metadata.get("first_chapter", 0)
        chapter_end = metadata.get("last_chapter", 0)
        
        # 🔥 兼容旧格式：从 source_range 读取
        if chapter_start == 0 and chapter_end == 0:
            source_range = ln_unit.get("source_range", {})
            chapter_start = source_range.get("start", 0)
            chapter_end = source_range.get("end", 0)
        
        # 🔥 兼容新格式：从 unit_id 解析（如 L2_001-010）
        if chapter_start == 0 and chapter_end == 0 and unit_id:
            import re
            match = re.match(r'L\d+_(\d+)-(\d+)', unit_id)
            if match:
                chapter_start = int(match.group(1))
                chapter_end = int(match.group(2))

        return ArcContext(
            unit_id=unit_id,
            chapter_start=chapter_start,
            chapter_end=chapter_end,
            summary=summary,
            core_conflict=core_conflict,
        )

    @staticmethod
    def _extract_order_from_stem(stem: str) -> int:
        """从文件名 chapter_00201 提取章节号 201"""
        import re
        m = re.match(r"chapter_0*(\d+)", stem)
        return int(m.group(1)) if m else 0

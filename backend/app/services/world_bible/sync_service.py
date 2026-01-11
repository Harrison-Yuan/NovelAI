"""
World Bible 同步服务

负责从 L1/Ln 提取结果填充 World Bible

==================== 文件结构与更新策略 ====================

┌─────────────────┬──────────┬─────────────────────────────────────┐
│ 文件            │ 更新策略 │ 说明                                 │
├─────────────────┼──────────┼─────────────────────────────────────┤
│ meta.json       │ 替换     │ 版本号、最新章节等元数据              │
│ world.json      │ 增量     │ L1 concepts 直接追加                 │
│ entities.json   │ 增量     │ L1 entities 直接追加，累计出现次数    │
│ relations.json  │ 增量     │ L1 relations 直接追加，累计频率       │
│ timeline.json   │ 增量     │ L2+ 聚合后追加（已发生事件记录）       │
│ outline.json    │ 编辑     │ Agent/用户创建的创作规划（未来）       │
│ state.json      │ 替换     │ 每次更新为最新状态快照                │
│ hooks.json      │ 增量+更新│ 新伏笔追加，状态可更新为 Resolved     │
│ style.json      │ 替换     │ 统计完成后整体替换                   │
└─────────────────┴──────────┴─────────────────────────────────────┘

==================== 数据来源 ====================

L1 直接填充（每章提取后立即追加）:
  - entities      → entities.json
  - relations     → relations.json
  - concepts      → world.json
  - open_loops    → hooks.json (hooks)
  - conflicts     → hooks.json (conflicts)
  - style_features→ style.json (统计众数)

Ln 聚合填充（L2+ 完成后填充）:
  - L2 arcs       → timeline.json (arcs)
  - L2 events     → timeline.json (events)
  - L3+ sections  → timeline.json (sections)
  - 顶层 summary  → timeline.json (book_summary)
  - 最新状态      → state.json

用户/Agent 编辑:
  - outline.json  → 创作规划，手动管理
"""

from typing import List, Dict, Optional
from collections import Counter

from app.core.logging_config import get_logger
from app.services.world_bible.models import (
    WorldBible,
    Entity,
    Relation,
    Concept,
    Hook,
    Conflict,
    StyleFeatures,
    Style,
    Arc,
    Section,
    TimelineEvent,
    CharacterState,
)
from app.services.world_bible.world_bible_store import WorldBibleStore

logger = get_logger(__name__)


class WorldBibleSyncService:
    """
    World Bible 同步服务
    
    提供 L1 直接填充和 Ln 聚合填充两种填充方式
    """
    
    def __init__(self, project_path: str):
        self.store = WorldBibleStore(project_path)
        self._style_samples: List[Dict] = []  # 用于统计文风众数
    
    # ==================== L1 直接填充 ====================
    
    def sync_from_l1(self, l1_data: Dict, chapter_num: int) -> bool:
        """
        从单章 L1 数据填充 World Bible
        
        Args:
            l1_data: L1 提取结果
            chapter_num: 章节号
            
        Returns:
            是否成功
        """
        try:
            # 加载或创建 World Bible
            wb = self.store.load()
            if not wb:
                wb = WorldBible.create_empty(
                    project_id=self.store.project_path.name
                )
            
            # 更新章节号
            wb.meta.latest_chapter = max(wb.meta.latest_chapter, chapter_num)
            
            # 填充各模块
            self._sync_entities(wb, l1_data.get("entities", []), chapter_num)
            # 🔥 移除：关系数据改由 L2 阶段从 KuzuDB 导出，确保数据一致性
            # self._sync_relations(wb, l1_data.get("relations", []), chapter_num)
            self._sync_concepts(wb, l1_data.get("concepts", []), chapter_num)
            self._sync_hooks(wb, l1_data.get("open_loops", []), chapter_num)
            self._sync_conflicts(wb, l1_data.get("conflicts", []), chapter_num)
            self._collect_style(l1_data.get("style_features", {}))
            
            # 保存
            self.store.save(wb)
            logger.info(f"✅ L1 → World Bible 同步成功: 第{chapter_num}章")
            return True
            
        except Exception as e:
            logger.error(f"❌ L1 同步失败: {e}")
            return False
    
    def _sync_entities(self, wb: WorldBible, entities: List[Dict], chapter_num: int):
        """同步实体（去重合并）"""
        existing = {e.name: e for e in wb.entities.items}
        
        for entity_data in entities:
            name = entity_data.get("name", "")
            if not name:
                continue
                
            if name in existing:
                # 已存在，增加出现次数
                existing[name].appearances += 1
            else:
                # 新实体
                entity = Entity(
                    name=name,
                    type=entity_data.get("type", "人物"),
                    description=entity_data.get("description", ""),
                    first_appearance=chapter_num,
                    appearances=1
                )
                wb.entities.items.append(entity)
                existing[name] = entity
    
    def _sync_relations(self, wb: WorldBible, relations: List[Dict], chapter_num: int):
        """同步关系（去重合并）"""
        # 使用 (source, target, type) 作为唯一键
        existing = {
            (r.source, r.target, r.type): r 
            for r in wb.relations.edges
        }
        
        for rel_data in relations:
            source = rel_data.get("source", "")
            target = rel_data.get("target", "")
            rel_type = rel_data.get("type", "互动")
            
            if not source or not target:
                continue
            
            key = (source, target, rel_type)
            
            if key in existing:
                # 已存在，增加频率
                existing[key].frequency += 1
            else:
                # 新关系
                relation = Relation(
                    source=source,
                    target=target,
                    type=rel_type,
                    sentiment=rel_data.get("sentiment", 0.0),
                    event_id=rel_data.get("event_id"),
                    chapter_num=chapter_num,
                    frequency=1
                )
                wb.relations.edges.append(relation)
                existing[key] = relation
    
    def _sync_concepts(self, wb: WorldBible, concepts: List[Dict], chapter_num: int):
        """同步概念/设定（去重合并）"""
        existing = {c.name: c for c in wb.world.concepts}
        
        for concept_data in concepts:
            name = concept_data.get("name", "")
            if not name:
                continue
                
            if name not in existing:
                concept = Concept(
                    name=name,
                    category=concept_data.get("category", "其他"),
                    description=concept_data.get("description", ""),
                    importance=concept_data.get("importance", 5),
                    first_appearance=chapter_num
                )
                wb.world.concepts.append(concept)
                existing[name] = concept
    
    def _sync_hooks(self, wb: WorldBible, open_loops: List[Dict], chapter_num: int):
        """同步伏笔（去重合并）"""
        existing = {h.desc: h for h in wb.hooks.hooks}
        
        for loop_data in open_loops:
            desc = loop_data.get("desc", "")
            if not desc:
                continue
            
            if desc in existing:
                # 更新状态
                if loop_data.get("status") == "Resolved":
                    existing[desc].status = "Resolved"
                    existing[desc].resolved_at_chapter = chapter_num
            else:
                # 新伏笔
                hook = Hook(
                    id=loop_data.get("id"),
                    desc=desc,
                    status=loop_data.get("status", "Active"),
                    planted_at_chapter=chapter_num
                )
                wb.hooks.hooks.append(hook)
                existing[desc] = hook
    
    def _sync_conflicts(self, wb: WorldBible, conflicts: List[Dict], chapter_num: int):
        """同步冲突（去重合并）"""
        existing = {c.id: c for c in wb.hooks.conflicts if c.id}
        
        for conflict_data in conflicts:
            conflict_id = conflict_data.get("id", "")
            if not conflict_id:
                continue
            
            if conflict_id in existing:
                # 更新状态
                if conflict_data.get("status") == "Resolved":
                    existing[conflict_id].status = "Resolved"
                    existing[conflict_id].resolved_at_chapter = chapter_num
            else:
                # 新冲突
                conflict = Conflict(
                    id=conflict_id,
                    type=conflict_data.get("type", "Interpersonal"),
                    desc=conflict_data.get("desc", ""),
                    participants=conflict_data.get("participants", []),
                    status=conflict_data.get("status", "Active"),
                    started_at_chapter=chapter_num
                )
                wb.hooks.conflicts.append(conflict)
                existing[conflict_id] = conflict
    
    def _collect_style(self, style_data: Dict):
        """收集文风样本（用于统计众数）"""
        if style_data:
            self._style_samples.append(style_data)
    
    def finalize_style(self) -> bool:
        """
        完成文风统计（在所有 L1 处理完后调用）
        
        统计众数并保存到 style.json
        """
        if not self._style_samples:
            return True
            
        try:
            wb = self.store.load()
            if not wb:
                return False
            
            # 统计各字段的众数
            pov_counter = Counter(s.get("pov", "第三人称") for s in self._style_samples)
            perspective_counter = Counter(s.get("perspective", "限知视角") for s in self._style_samples)
            tone_counter = Counter(s.get("tone", "热血") for s in self._style_samples)
            pace_counter = Counter(s.get("pace", "中节奏") for s in self._style_samples)
            
            # 合并 focus 列表
            all_focus = []
            for s in self._style_samples:
                all_focus.extend(s.get("focus", []))
            focus_counter = Counter(all_focus)
            top_focus = [f for f, _ in focus_counter.most_common(5)]
            
            wb.style = Style(
                features=StyleFeatures(
                    pov=pov_counter.most_common(1)[0][0] if pov_counter else "第三人称",
                    perspective=perspective_counter.most_common(1)[0][0] if perspective_counter else "限知视角",
                    focus=top_focus,
                    tone=tone_counter.most_common(1)[0][0] if tone_counter else "热血",
                    pace=pace_counter.most_common(1)[0][0] if pace_counter else "中节奏"
                ),
                samples=len(self._style_samples)
            )
            
            self.store.save_style(wb.style)
            logger.info(f"✅ 文风统计完成: {len(self._style_samples)} 个样本")
            return True
            
        except Exception as e:
            logger.error(f"❌ 文风统计失败: {e}")
            return False
    
    # ==================== Ln 聚合填充 ====================
    
    def sync_from_ln(self, ln_data: Dict, layer: str) -> bool:
        """
        从 Ln 聚合数据填充 World Bible
        
        Args:
            ln_data: Ln 层数据 {"arcs": [...], "events": [...], ...}
            layer: 层级名称 (L2/L3/L4...)
            
        Returns:
            是否成功
        """
        try:
            wb = self.store.load()
            if not wb:
                logger.error("World Bible 不存在，无法填充 Ln 数据")
                return False
            
            if layer == "L2":
                self._sync_arcs(wb, ln_data.get("arcs", []))
                self._sync_timeline_events(wb, ln_data.get("events", []))
            elif layer.startswith("L") and int(layer[1:]) >= 3:
                self._sync_sections(wb, ln_data.get("sections", []))
            
            # 更新 book_summary（顶层）
            if "book_summary" in ln_data:
                wb.timeline.book_summary = ln_data["book_summary"]
            
            self.store.save(wb)
            logger.info(f"✅ {layer} → World Bible 同步成功")
            return True
            
        except Exception as e:
            logger.error(f"❌ Ln 同步失败: {e}")
            return False
    
    def _sync_arcs(self, wb: WorldBible, arcs: List[Dict]):
        """同步剧情弧（L2）"""
        existing = {a.id: a for a in wb.timeline.arcs}
        
        for arc_data in arcs:
            arc_id = arc_data.get("id", "")
            if not arc_id:
                continue
            
            if arc_id not in existing:
                arc = Arc(
                    id=arc_id,
                    name=arc_data.get("name", ""),
                    summary=arc_data.get("summary", ""),
                    chapter_range=arc_data.get("chapter_range", []),
                    key_events=arc_data.get("key_events", []),
                    status=arc_data.get("status", "active")
                )
                wb.timeline.arcs.append(arc)
    
    def _sync_timeline_events(self, wb: WorldBible, events: List[Dict]):
        """同步时间线事件（L2 压缩后的关键事件）"""
        existing = {e.id: e for e in wb.timeline.events}
        
        for event_data in events:
            event_id = event_data.get("id", "")
            if not event_id or event_id in existing:
                continue
            
            event = TimelineEvent(
                id=event_id,
                summary=event_data.get("summary", ""),
                type=event_data.get("type", "Setup"),
                importance=event_data.get("importance", 5),
                participants=event_data.get("participants", []),
                chapter_range=event_data.get("chapter_range", [])
            )
            wb.timeline.events.append(event)
    
    def _sync_sections(self, wb: WorldBible, sections: List[Dict]):
        """同步篇章（L3+）"""
        existing = {s.id: s for s in wb.timeline.sections}
        
        for section_data in sections:
            section_id = section_data.get("id", "")
            if not section_id or section_id in existing:
                continue
            
            section = Section(
                id=section_id,
                name=section_data.get("name", ""),
                summary=section_data.get("summary", ""),
                arc_ids=section_data.get("arc_ids", []),
                status=section_data.get("status", "active")
            )
            wb.timeline.sections.append(section)
    
    # ==================== 状态更新 ====================
    
    def update_state_from_latest_chapter(self, l1_data: Dict, chapter_num: int) -> bool:
        """
        从最新章节更新角色状态
        
        Args:
            l1_data: 最新章节的 L1 数据
            chapter_num: 章节号
        """
        try:
            wb = self.store.load()
            if not wb:
                return False
            
            # 🔥 章节号排序保护：只有更新的章节才能更新状态
            if chapter_num < wb.state.current_chapter:
                logger.info(f"⏭️ 跳过状态更新: 第{chapter_num}章 < 当前第{wb.state.current_chapter}章")
                return True  # 不是错误，只是跳过
            
            # 更新当前章节
            wb.state.current_chapter = chapter_num
            
            # 🔥 从 graph_data.edges[CHANGES_STATE] 提取状态变更
            graph_data = l1_data.get("graph_data", {})
            edges = graph_data.get("edges", [])
            
            for edge in edges:
                if edge.get("label") == "CHANGES_STATE":
                    props = edge.get("properties", {})
                    entity_name = props.get("entity", "")
                    
                    if entity_name:
                        state_change = {
                            "attribute": props.get("attribute", ""),
                            "old_value": props.get("old_value", ""),
                            "new_value": props.get("new_value", ""),
                            "description": props.get("description", "")
                        }
                        self._update_character_state(wb, entity_name, state_change, chapter_num)
            
            # 更新活跃伏笔和冲突
            wb.state.active_hooks = [
                h.id for h in wb.hooks.hooks 
                if h.status == "Active" and h.id
            ]
            wb.state.active_conflicts = [
                c.id for c in wb.hooks.conflicts 
                if c.status == "Active"
            ]
            
            self.store.save_state(wb.state)
            logger.info(f"✅ 状态更新成功: 第{chapter_num}章")
            return True
            
        except Exception as e:
            logger.error(f"❌ 状态更新失败: {e}")
            return False
    
    def _update_character_state(self, wb: WorldBible, name: str, state_change: Dict, chapter_num: int = 0):
        """更新单个角色状态"""
        # 查找或创建角色状态
        char_state = next(
            (c for c in wb.state.characters if c.name == name), 
            None
        )
        
        if not char_state:
            char_state = CharacterState(name=name)
            wb.state.characters.append(char_state)
        
        # 根据属性类型更新
        attr = state_change.get("attribute", "")
        new_value = state_change.get("new_value", "")
        
        if attr == "等级" or attr == "境界":
            char_state.level = new_value
        elif attr == "位置" or attr == "地点":
            char_state.location = new_value
        else:
            # 其他属性存入 attributes
            char_state.attributes[attr] = new_value
        
        # 🔥 记录最后更新的章节号
        char_state.attributes["_last_updated_chapter"] = str(chapter_num)

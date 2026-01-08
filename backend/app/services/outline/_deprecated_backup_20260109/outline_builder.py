"""
大纲构建器

从L1/L2提取数据填充大纲结构
这是核心的数据填充逻辑

填充策略：
1. entities - 从L1 graph_data.entities提取
2. relations - 从L1 graph_data.relations提取
3. timeline - 从L1 events构建
4. plot_hooks - 从L1 open_loops提取
5. cache_current_state - 通过状态操作计算
"""

import hashlib
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.outline.outline_schema import (
    NovelOutline,
    Entity, EntityType,
    Relation,
    VolumeTimeline, ChapterTimeline, TimelineEvent,
    StateOp, StateOpType,
    EventVerification, VerificationStatus,
    PlotHook, HookStatus,
    StateSnapshot
)
from app.services.outline.outline_store import OutlineStore

logger = get_logger(__name__)


class OutlineBuilder:
    """大纲构建器"""
    
    def __init__(self, project_path: Optional[Path] = None):
        self.store = OutlineStore(project_path)
        self.outline = self.store.load()
        
        # 实体ID映射（name -> entity_id）
        self._entity_name_map: Dict[str, str] = {}
        self._next_entity_id = 1
        self._next_relation_id = 1
        self._next_hook_id = 1
    
    def _get_or_create_entity_id(self, name: str, entity_type: str = "Character") -> str:
        """获取或创建实体ID"""
        if name in self._entity_name_map:
            return self._entity_name_map[name]
        
        # 生成ID
        type_prefix = {
            "Character": "char",
            "Person": "char",
            "Item": "item",
            "Location": "loc",
            "Organization": "org",
            "Concept": "concept"
        }.get(entity_type, "ent")
        
        entity_id = f"{type_prefix}_{self._next_entity_id:04d}"
        self._next_entity_id += 1
        self._entity_name_map[name] = entity_id
        return entity_id
    
    def _init_from_existing(self):
        """从现有大纲初始化映射"""
        if not self.outline:
            return
        
        for entity_id, entity in self.outline.entities.items():
            self._entity_name_map[entity.name] = entity_id
            # 更新计数器
            try:
                num = int(entity_id.split('_')[-1])
                self._next_entity_id = max(self._next_entity_id, num + 1)
            except:
                pass
    
    def build_from_l1_list(self, l1_data_list: List[Dict[str, Any]], project_id: str, title: str = "") -> NovelOutline:
        """
        从L1数据列表构建大纲
        
        Args:
            l1_data_list: L1原子单元列表
            project_id: 项目ID
            title: 作品标题
        
        Returns:
            构建完成的大纲
        """
        # 获取或创建大纲
        self.outline = self.store.get_or_create(project_id, title)
        self._init_from_existing()
        
        # 按章节号排序
        sorted_l1 = sorted(l1_data_list, key=lambda x: x.get('metadata', {}).get('chapter_num', 0))
        
        for l1_data in sorted_l1:
            self._process_l1(l1_data)
        
        # 更新元数据
        if sorted_l1:
            last_chapter = sorted_l1[-1].get('metadata', {}).get('chapter_num', 0)
            self.outline.meta.latest_chapter_processed = last_chapter
        
        # 计算状态快照
        self._compute_state_snapshot()
        
        # 计算哈希
        self.outline.meta.snapshot_valid_hash = self._compute_hash()
        
        # 保存
        self.store.save(self.outline)
        
        logger.info(f"✅ 大纲构建完成: {len(self.outline.entities)} 实体, "
                   f"{len(self.outline.relations)} 关系, "
                   f"{len(self.outline.plot_hooks.active)} 活跃伏笔")
        
        return self.outline
    
    def _process_l1(self, l1_data: Dict[str, Any]):
        """处理单个L1数据"""
        metadata = l1_data.get('metadata', {})
        chapter_num = metadata.get('chapter_num', 0)
        chapter_title = metadata.get('chapter_title', '')
        
        # 1. 提取实体
        graph_data = l1_data.get('graph_data', {})
        self._extract_entities(graph_data, chapter_num)
        
        # 2. 提取关系
        self._extract_relations(graph_data, chapter_num)
        
        # 3. 构建时间线事件
        self._build_timeline_events(l1_data, chapter_num, chapter_title)
        
        # 4. 提取伏笔
        tree_data = l1_data.get('tree_data', {})
        self._extract_plot_hooks(tree_data, chapter_num)
    
    def _extract_entities(self, graph_data: Dict[str, Any], chapter_num: int):
        """提取实体到entities库"""
        entities = graph_data.get('entities', {})
        
        # 处理人物
        for person in entities.get('persons', []):
            name = person.get('name', '')
            if not name:
                continue
            
            entity_id = self._get_or_create_entity_id(name, 'Character')
            
            if entity_id not in self.outline.entities:
                self.outline.entities[entity_id] = Entity(
                    entity_id=entity_id,
                    type=EntityType.CHARACTER,
                    name=name,
                    description=person.get('description', ''),
                    first_appeared_chapter=chapter_num,
                    static_traits=person.get('traits', []),
                    components={}
                )
        
        # 处理物品
        for item in entities.get('items', []):
            name = item.get('name', '')
            if not name:
                continue
            
            entity_id = self._get_or_create_entity_id(name, 'Item')
            
            if entity_id not in self.outline.entities:
                self.outline.entities[entity_id] = Entity(
                    entity_id=entity_id,
                    type=EntityType.ITEM,
                    name=name,
                    description=item.get('description', ''),
                    first_appeared_chapter=chapter_num,
                    components={}
                )
    
    def _extract_relations(self, graph_data: Dict[str, Any], chapter_num: int):
        """提取关系到relations图谱"""
        relationships = graph_data.get('relationships', [])
        
        for rel in relationships:
            source_name = rel.get('source', '')
            target_name = rel.get('target', '')
            rel_type = rel.get('type', 'ALLY')
            
            if not source_name or not target_name:
                continue
            
            source_id = self._get_or_create_entity_id(source_name)
            target_id = self._get_or_create_entity_id(target_name)
            
            # 检查是否已存在
            existing = None
            for r in self.outline.relations:
                if r.source == source_id and r.target == target_id and r.type == rel_type:
                    existing = r
                    break
            
            if existing:
                # 更新
                existing.last_updated_at_chapter = chapter_num
                existing.attributes.update(rel.get('attributes', {}))
            else:
                # 新增
                relation_id = f"rel_{self._next_relation_id:04d}"
                self._next_relation_id += 1
                
                self.outline.relations.append(Relation(
                    relation_id=relation_id,
                    source=source_id,
                    target=target_id,
                    type=rel_type,
                    attributes=rel.get('attributes', {}),
                    established_at_chapter=chapter_num,
                    last_updated_at_chapter=chapter_num,
                    confidence=rel.get('confidence', 0.7)
                ))
    
    def _build_timeline_events(self, l1_data: Dict[str, Any], chapter_num: int, chapter_title: str):
        """构建时间线事件"""
        graph_data = l1_data.get('graph_data', {})
        tree_data = l1_data.get('tree_data', {})
        events = graph_data.get('events', [])
        
        # 查找或创建卷
        vol_id = (chapter_num - 1) // 100 + 1  # 每100章一卷
        volume = None
        for vol in self.outline.timeline:
            if vol.vol_id == vol_id:
                volume = vol
                break
        
        if not volume:
            volume = VolumeTimeline(vol_id=vol_id, vol_title=f"第{vol_id}卷")
            self.outline.timeline.append(volume)
            self.outline.timeline.sort(key=lambda x: x.vol_id)
        
        # 查找或创建章节
        chapter = None
        for ch in volume.chapters:
            if ch.chapter_num == chapter_num:
                chapter = ch
                break
        
        if not chapter:
            chapter = ChapterTimeline(
                chapter_num=chapter_num,
                chapter_title=chapter_title,
                summary=tree_data.get('detailed_summary', '')
            )
            volume.chapters.append(chapter)
            volume.chapters.sort(key=lambda x: x.chapter_num)
        
        # 添加事件
        for idx, event in enumerate(events):
            event_id = f"evt_{chapter_num:04d}_{idx+1:02d}"
            
            # 检查是否已存在
            if any(e.event_id == event_id for e in chapter.events):
                continue
            
            # 构建状态操作
            state_ops = []
            for effect in event.get('effects', []):
                entity_name = effect.get('entity', '')
                state_change = effect.get('state_change', {})
                if entity_name and state_change:
                    entity_id = self._entity_name_map.get(entity_name, entity_name)
                    attr = state_change.get('attribute', '')
                    new_val = state_change.get('new_value', '')
                    if attr:
                        state_ops.append(StateOp(
                            op=StateOpType.SET,
                            target=f"{entity_id}.components.{attr}",
                            value=new_val
                        ))
            
            # 获取参与者ID
            participants = []
            for p_name in event.get('participants', []):
                if p_name in self._entity_name_map:
                    participants.append(self._entity_name_map[p_name])
            
            timeline_event = TimelineEvent(
                event_id=event_id,
                description=event.get('summary', event.get('description', '')),
                importance=event.get('importance', 5),
                state_ops=state_ops,
                verification=EventVerification(
                    status=VerificationStatus.UNVERIFIED,
                    confidence=0.7
                ),
                participants=participants
            )
            
            chapter.events.append(timeline_event)
    
    def _extract_plot_hooks(self, tree_data: Dict[str, Any], chapter_num: int):
        """提取伏笔"""
        open_loops = tree_data.get('open_loops', [])
        
        for loop in open_loops:
            hook_id = loop.get('id', f"hook_{self._next_hook_id:04d}")
            self._next_hook_id += 1
            
            description = loop.get('desc', loop.get('description', ''))
            status_str = loop.get('status', 'Active')
            
            # 检查是否已存在
            existing = None
            for h in self.outline.plot_hooks.active + self.outline.plot_hooks.resolved:
                if h.description == description:
                    existing = h
                    break
            
            if existing:
                # 更新状态
                if status_str == 'Resolved' and existing.status == HookStatus.ACTIVE:
                    existing.status = HookStatus.RESOLVED
                    existing.resolved_at_chapter = chapter_num
                    # 移动到resolved列表
                    self.outline.plot_hooks.active.remove(existing)
                    self.outline.plot_hooks.resolved.append(existing)
            else:
                # 新增
                hook = PlotHook(
                    hook_id=hook_id,
                    description=description,
                    planted_at_chapter=chapter_num,
                    status=HookStatus.ACTIVE if status_str == 'Active' else HookStatus.RESOLVED,
                    related_entities=[]
                )
                
                if hook.status == HookStatus.ACTIVE:
                    self.outline.plot_hooks.active.append(hook)
                else:
                    hook.resolved_at_chapter = chapter_num
                    self.outline.plot_hooks.resolved.append(hook)
    
    def _compute_state_snapshot(self):
        """计算状态快照（通过回放state_ops）"""
        entity_states = {}
        
        # 初始化实体状态
        for entity_id, entity in self.outline.entities.items():
            entity_states[entity_id] = dict(entity.components)
        
        # 按时间顺序回放事件
        for volume in sorted(self.outline.timeline, key=lambda x: x.vol_id):
            for chapter in sorted(volume.chapters, key=lambda x: x.chapter_num):
                for event in chapter.events:
                    for op in event.state_ops:
                        self._apply_state_op(entity_states, op)
        
        # 更新快照
        last_chapter = self.outline.meta.latest_chapter_processed
        self.outline.cache_current_state = StateSnapshot(
            valid_until_chapter=last_chapter,
            entity_states=entity_states
        )
    
    def _apply_state_op(self, entity_states: Dict, op: StateOp):
        """应用状态操作"""
        parts = op.target.split('.')
        if len(parts) < 2:
            return
        
        entity_id = parts[0]
        if entity_id not in entity_states:
            entity_states[entity_id] = {}
        
        # 简化处理：直接设置值
        state = entity_states[entity_id]
        path = '.'.join(parts[1:])
        
        if op.op == StateOpType.SET:
            state[path] = op.value
        elif op.op == StateOpType.ADD:
            if path not in state:
                state[path] = []
            if isinstance(state[path], list):
                state[path].append(op.value)
        elif op.op == StateOpType.REMOVE:
            if path in state and isinstance(state[path], list):
                if op.value in state[path]:
                    state[path].remove(op.value)
    
    def _compute_hash(self) -> str:
        """计算大纲哈希"""
        import json
        content = json.dumps(self.outline.model_dump(), sort_keys=True, ensure_ascii=False)
        return hashlib.md5(content.encode()).hexdigest()[:16]

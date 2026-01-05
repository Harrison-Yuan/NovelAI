"""
图数据聚合器

纯代码聚合，不调用LLM
"""

from typing import List, Dict, Any
from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client

logger = get_logger(__name__)


class GraphAggregator:
    """图数据聚合器（纯代码，不调用LLM）"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.kuzu_client = None
    
    async def initialize(self):
        """初始化 Kuzu 客户端"""
        try:
            self.kuzu_client = await get_kuzu_client()  # 🔥 移除 work_id 参数
            logger.info(f"✅ GraphAggregator Kuzu 客户端初始化成功")
        except Exception as e:
            logger.error(f"❌ GraphAggregator Kuzu 客户端初始化失败: {e}")
            self.kuzu_client = None
    
    async def aggregate_chapters_to_arc(
        self,
        chapter_ids: List[str],
        arc_id: str,
        importance_threshold: int = 7
    ) -> Dict:
        """
        聚合章节图为剧情弧图
        
        策略：
        1. 合并所有章节的图数据
        2. 过滤低重要性节点（importance < threshold）
        3. 保留关键事件链
        4. 统计核心人物
        
        Args:
            chapter_ids: 章节ID列表
            arc_id: 剧情弧ID
            importance_threshold: 重要性阈值（默认7）
            
        Returns:
            剧情弧图摘要
        """
        try:
            logger.info(f"🔄 聚合章节图为剧情弧: {arc_id} ({len(chapter_ids)}章)")
            
            if not self.kuzu_client:
                await self.initialize()
            
            # 1. 查询所有章节的事件
            all_events = []
            for chapter_id in chapter_ids:
                try:
                    events = await self.kuzu_client.execute_query(f"""
                        MATCH (e:Event {{chapter_id: '{chapter_id}'}})
                        RETURN e.id AS id, e.summary AS summary, 
                               e.importance AS importance, e.temporal_order AS temporal_order,
                               e.conflict_type AS conflict_type, e.conflict_intensity AS conflict_intensity
                        ORDER BY e.temporal_order
                    """)
                    all_events.extend(events)
                except Exception as e:
                    logger.warning(f"查询章节事件失败: {chapter_id}, {e}")
            
            # 2. 过滤：只保留重要事件
            key_events = [
                {
                    "id": e.get("id"),
                    "summary": e.get("summary"),
                    "importance": e.get("importance", 0),
                    "temporal_order": e.get("temporal_order", 0),
                    "conflict_type": e.get("conflict_type"),
                    "conflict_intensity": e.get("conflict_intensity", 0)
                }
                for e in all_events
                if e.get("importance", 0) >= importance_threshold
            ]
            
            logger.info(f"   事件过滤: {len(all_events)} → {len(key_events)} (阈值={importance_threshold})")
            
            # 3. 查询关键事件的因果链
            causality = []
            if key_events:
                event_ids = [e["id"] for e in key_events]
                event_ids_str = "['" + "','".join(event_ids) + "']"
                
                try:
                    causality_result = await self.kuzu_client.execute_query(f"""
                        MATCH (e1:Event)-[r:CAUSED]->(e2:Event)
                        WHERE e1.id IN {event_ids_str} AND e2.id IN {event_ids_str}
                        RETURN e1.id AS from_event, e2.id AS to_event, r.causality_type AS causality_type
                    """)
                    causality = [
                        {
                            "from_event": c.get("from_event"),
                            "to_event": c.get("to_event"),
                            "causality_type": c.get("causality_type")
                        }
                        for c in causality_result
                    ]
                except Exception as e:
                    logger.warning(f"查询因果链失败: {e}")
            
            # 4. 统计核心人物（参与关键事件最多的）
            person_participation = []
            if key_events:
                event_ids = [e["id"] for e in key_events]
                event_ids_str = "['" + "','".join(event_ids) + "']"
                
                try:
                    person_result = await self.kuzu_client.execute_query(f"""
                        MATCH (p:Person)-[r:PARTICIPATED]->(e:Event)
                        WHERE e.id IN {event_ids_str}
                        RETURN p.name AS name, COUNT(*) AS participation_count
                        ORDER BY participation_count DESC
                        LIMIT 10
                    """)
                    person_participation = [
                        {
                            "name": p.get("name"),
                            "participation_count": p.get("participation_count", 0)
                        }
                        for p in person_result
                    ]
                except Exception as e:
                    logger.warning(f"查询核心人物失败: {e}")
            
            # 5. 查询核心人物之间的关系
            relationships = []
            if person_participation:
                core_persons = [p["name"] for p in person_participation]
                core_persons_str = "['" + "','".join(core_persons) + "']"
                
                try:
                    rel_result = await self.kuzu_client.execute_query(f"""
                        MATCH (p1:Person)-[r:Interact]->(p2:Person)
                        WHERE p1.name IN {core_persons_str} AND p2.name IN {core_persons_str}
                        RETURN p1.name AS source, p2.name AS target,
                               r.type AS relation_type, r.strength AS strength
                    """)
                    relationships = [
                        {
                            "source": r.get("source"),
                            "target": r.get("target"),
                            "relation_type": r.get("relation_type"),
                            "strength": r.get("strength", 0)
                        }
                        for r in rel_result
                    ]
                except Exception as e:
                    logger.warning(f"查询关系失败: {e}")
            
            # 6. 构建剧情弧图摘要
            arc_graph = {
                "arc_id": arc_id,
                "chapter_range": (chapter_ids[0], chapter_ids[-1]),
                "key_events": key_events,
                "causality_chain": causality,
                "core_persons": person_participation,
                "relationships": relationships,
                "statistics": {
                    "total_events": len(all_events),
                    "filtered_events": len(key_events),
                    "filter_rate": f"{len(key_events)/len(all_events)*100:.1f}%" if all_events else "0%",
                    "core_person_count": len(person_participation),
                    "relationship_count": len(relationships)
                }
            }
            
            logger.info(f"✅ 剧情弧图聚合完成: {arc_id}")
            logger.info(f"   统计: 事件{len(key_events)}, 人物{len(person_participation)}, 关系{len(relationships)}")
            
            return arc_graph
            
        except Exception as e:
            logger.error(f"❌ 剧情弧图聚合失败: {arc_id}, 错误: {e}", exc_info=True)
            raise
    
    async def aggregate_arcs_to_global(
        self,
        l2_arcs: List[Dict],
        importance_threshold: int = 9
    ) -> Dict:
        """
        聚合剧情弧图为全局图
        
        策略：再次过滤，只保留最重要的节点
        
        Args:
            l2_arcs: L2 剧情弧列表
            importance_threshold: 重要性阈值（默认9）
            
        Returns:
            全局图摘要
        """
        try:
            logger.info(f"🌍 聚合剧情弧为全局图 ({len(l2_arcs)}个剧情弧)")
            
            # 1. 合并所有剧情弧的关键事件
            # 🔥 L2使用tree_data.events，不是graph_summary
            all_key_events = []
            for arc in l2_arcs:
                tree_data = arc.get("tree_data", {})
                if tree_data:
                    events = tree_data.get("events", [])
                    all_key_events.extend(events)
            
            # 2. 过滤：处理事件ID（字符串）而不是事件对象
            global_events = all_key_events  # 直接使用所有事件
            
            logger.info(f"   全局事件: {len(global_events)}个事件")
            
            # 3. 统计核心人物（跨剧情弧）
            # 🔥 从tree_data.entities提取人物
            person_freq = {}
            for arc in l2_arcs:
                tree_data = arc.get("tree_data", {})
                if not tree_data:
                    continue
                entities = tree_data.get("entities", [])
                for entity in entities:
                    if entity.get("type") == "Person":
                        name = entity.get("name", "")
                        if name:
                            person_freq[name] = person_freq.get(name, 0) + 1
            
            core_persons = sorted(
                [{"name": name, "appearance_count": count} for name, count in person_freq.items()],
                key=lambda x: x["appearance_count"],
                reverse=True
            )[:10]
            
            # 4. 构建全局图
            global_graph = {
                "global_events": global_events,
                "core_persons": core_persons,
                "statistics": {
                    "total_arcs": len(l2_arcs),
                    "total_events": len(all_key_events),
                    "global_events": len(global_events),
                    "core_person_count": len(core_persons)
                }
            }
            
            logger.info(f"✅ 全局图聚合完成")
            logger.info(f"   统计: 事件{len(global_events)}, 核心人物{len(core_persons)}")
            
            return global_graph
            
        except Exception as e:
            logger.error(f"❌ 全局图聚合失败: 错误: {e}", exc_info=True)
            raise


def aggregate_summaries_to_arc(l1_summaries: List[Dict]) -> Dict:
    """
    聚合 L1 摘要为 L2 摘要（纯代码）
    
    策略：
    1. 拼接所有 core_conflict
    2. 合并所有 key_events_summary
    3. 合并所有 state_updates
    
    Args:
        l1_summaries: L1 摘要列表
        
    Returns:
        L2 摘要
    """
    # 1. 拼接核心冲突
    conflicts = [
        s["summary_data"]["summary"]["core_conflict"]
        for s in l1_summaries
        if "summary_data" in s and "summary" in s["summary_data"]
    ]
    arc_conflict = " → ".join(conflicts)
    
    # 2. 合并关键事件
    all_key_events = []
    for s in l1_summaries:
        if "summary_data" in s:
            all_key_events.extend(s["summary_data"].get("key_events_summary", []))
    
    # 3. 合并状态变更
    all_state_updates = []
    for s in l1_summaries:
        if "summary_data" in s:
            all_state_updates.extend(s["summary_data"].get("state_updates", []))
    
    # 4. 提取关键词（去重）
    all_keywords = set()
    for s in l1_summaries:
        if "summary_data" in s:
            all_keywords.update(s["summary_data"].get("keywords", []))
    
    arc_summary = {
        "arc_conflict": arc_conflict,
        "key_events": all_key_events,
        "state_updates": all_state_updates,
        "keywords": list(all_keywords)
    }
    
    return arc_summary


def aggregate_arcs_to_global_summary(l2_arcs: List[Dict]) -> Dict:
    """
    聚合 L2 为 L3 全局摘要（纯代码）
    
    Args:
        l2_arcs: L2 剧情弧列表
        
    Returns:
        L3 全局摘要
    """
    # 1. 拼接所有剧情弧的冲突
    arc_conflicts = [
        arc["text_summary"]["arc_conflict"]
        for arc in l2_arcs
        if "text_summary" in arc
    ]
    
    # 2. 合并所有关键事件
    all_key_events = []
    for arc in l2_arcs:
        if "text_summary" in arc:
            all_key_events.extend(arc["text_summary"].get("key_events", []))
    
    # 3. 合并所有状态变更
    all_state_updates = []
    for arc in l2_arcs:
        if "text_summary" in arc:
            all_state_updates.extend(arc["text_summary"].get("state_updates", []))
    
    global_summary = {
        "main_plotline": " → ".join(arc_conflicts),
        "milestone_events": all_key_events,
        "major_state_changes": all_state_updates
    }
    
    return global_summary

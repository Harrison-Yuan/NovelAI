"""
ESM Graph 构建器

从 tree_data 的 ESM 数据生成 Graph 数据
包含三种边类型：
1. 时序边 (NEXT_TO)
2. 物理因果边 (ENABLES)
3. 心理动机边 (TRIGGERS_EMOTION, MOTIVATED_BY)
"""

from typing import Dict, List, Any
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ESMGraphBuilder:
    """ESM Graph 构建器"""
    
    @staticmethod
    def build_graph(tree_data: Dict) -> Dict:
        """
        从 tree_data 构建 ESM Graph
        
        Args:
            tree_data: L1 tree_data（包含 events 等）
            
        Returns:
            graph_data: {"nodes": [...], "edges": [...]}
        """
        nodes = []
        edges = []
        
        events = tree_data.get("events", [])
        
        # 1. 生成事件节点
        for event in events:
            nodes.append({
                "id": event["id"],
                "label": "Event",
                "properties": {
                    "summary": event["summary"],
                    "type": event["type"],
                    "importance": event.get("importance", 5)
                }
            })
        
        # 2. 生成三种边类型
        for event in events:
            event_id = event["id"]
            
            # 2.1 时序边 (NEXT_TO) - 从 caused_by 推导
            if event.get("caused_by"):
                edges.append({
                    "from": event["caused_by"],
                    "to": event_id,
                    "label": "NEXT_TO",
                    "properties": {
                        "type": "sequence"
                    }
                })
            
            # 2.2 物理因果边 (ENABLES) - 从 preconditions
            for precond in event.get("preconditions", []):
                if precond.get("event_id"):
                    edges.append({
                        "from": precond["event_id"],
                        "to": event_id,
                        "label": "ENABLES",
                        "properties": {
                            "type": "physical_causality",
                            "relation": precond.get("relation", "ENABLES"),
                            "description": precond.get("description", "")
                        }
                    })
            
            # 2.3 心理动机边 (TRIGGERS_EMOTION, MOTIVATED_BY)
            for motivation in event.get("motivations", []):
                source_event = motivation.get("source_event")
                
                if source_event:
                    # 有明确的触发事件
                    relation = motivation.get("relation", "MOTIVATED_BY")
                    
                    # 根据 relation 类型选择边标签
                    if "TRIGGER" in relation or "EMOTION" in relation:
                        label = "TRIGGERS_EMOTION"
                    else:
                        label = "MOTIVATED_BY"
                    
                    edges.append({
                        "from": source_event,
                        "to": event_id,
                        "label": label,
                        "properties": {
                            "type": "psychological",
                            "relation": relation,
                            "emotion": motivation.get("emotion", ""),
                            "entity": motivation.get("entity", ""),
                            "description": motivation.get("description", "")
                        }
                    })
            
            # 2.4 状态变更节点和边
            for effect in event.get("effects", []):
                entity = effect.get("entity")
                state_change = effect.get("state_change", {})
                
                if entity and state_change:
                    # 生成状态节点 ID
                    state_id = f"state_{event_id}_{entity}_{state_change.get('attribute', 'unknown')}"
                    
                    # 状态节点
                    nodes.append({
                        "id": state_id,
                        "label": "State",
                        "properties": {
                            "entity": entity,
                            "attribute": state_change.get("attribute", ""),
                            "value": state_change.get("new_value", ""),
                            "old_value": state_change.get("old_value", "")
                        }
                    })
                    
                    # 状态变更边
                    edges.append({
                        "from": event_id,
                        "to": state_id,
                        "label": "CHANGES_STATE",
                        "properties": {
                            "type": "state_change",
                            "entity": entity,
                            "attribute": state_change.get("attribute", ""),
                            "old_value": state_change.get("old_value", ""),
                            "new_value": state_change.get("new_value", ""),
                            "description": state_change.get("description", "")
                        }
                    })
        
        # 3. 添加实体节点（从 entities）
        for entity in tree_data.get("entities", []):
            nodes.append({
                "id": entity["name"],
                "label": entity.get("type", "Person"),
                "properties": {
                    "name": entity["name"],
                    "type": entity.get("type", "Person"),
                    "description": entity.get("description", "")
                }
            })
        
        # 4. 添加关系边（从 relations）
        for relation in tree_data.get("relations", []):
            edges.append({
                "from": relation["source"],
                "to": relation["target"],
                "label": relation.get("type", "INTERACTS"),
                "properties": {
                    "type": "relationship",
                    "relation_type": relation.get("type", ""),
                    "sentiment": relation.get("sentiment", 0.0),
                    "event_id": relation.get("event_id", "")
                }
            })
        
        logger.info(f"✅ ESM Graph 构建完成: {len(nodes)} 个节点, {len(edges)} 条边")
        logger.info(f"   - 事件节点: {len([n for n in nodes if n['label'] == 'Event'])}")
        logger.info(f"   - 状态节点: {len([n for n in nodes if n['label'] == 'State'])}")
        logger.info(f"   - 实体节点: {len([n for n in nodes if n['label'] != 'Event' and n['label'] != 'State'])}")
        logger.info(f"   - 时序边: {len([e for e in edges if e['label'] == 'NEXT_TO'])}")
        logger.info(f"   - 物理因果边: {len([e for e in edges if e['label'] == 'ENABLES'])}")
        logger.info(f"   - 心理动机边: {len([e for e in edges if e['label'] in ['TRIGGERS_EMOTION', 'MOTIVATED_BY']])}")
        logger.info(f"   - 状态变更边: {len([e for e in edges if e['label'] == 'CHANGES_STATE'])}")
        
        return {
            "nodes": nodes,
            "edges": edges
        }

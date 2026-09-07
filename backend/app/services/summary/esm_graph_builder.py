"""
ESM Graph 构建器

从 tree_data 的 ESM 数据生成 Graph 数据
包含三种边类型：
1. 时序边 (NEXT_TO)
2. 物理因果边 (ENABLES)
3. 心理动机边 (TRIGGERS_EMOTION, MOTIVATED_BY)
"""

import json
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
        
        # 1. 生成事件节点（包含完整的关联实体信息）
        for event in events:
            # 🔥 统一格式：Event schema 为顶层 participants（location/time/items 不在 schema 中）
            participants = event.get("participants", [])
            
            nodes.append({
                "id": event["id"],
                "label": "Event",
                "properties": {
                    "summary": event.get("summary", ""),
                    "type": event.get("type", ""),
                    "importance": event.get("importance", 5),
                    "persons": participants,
                    "location": "",
                    "time": "",
                    "items": []
                }
            })
        
        # 2. 生成三种边类型
        for event in events:
            event_id = event["id"]
            
            # 2.1 物理因果边 (ENABLES) - 从 preconditions（同时作为时序边）
            # 🔥 preconditions 现在替代原来的 caused_by
            for precond in event.get("preconditions", []):
                if precond.get("event_id"):
                    relation = precond.get("relation", "ENABLES")
                    # 根据关系类型选择边标签
                    if relation == "REQUIRES":
                        label = "REQUIRES"
                    else:
                        label = "ENABLES"
                    
                    edges.append({
                        "from": precond["event_id"],
                        "to": event_id,
                        "label": label,
                        "properties": {
                            "type": "physical_causality",
                            "relation": relation,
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
        
        # 3. 添加实体节点（从 entities，包含 name、type、description）
        for entity in tree_data.get("entities", []):
            entity_name = entity.get("name", "")
            entity_type = entity.get("type", "Person")  # 🔥 从LLM返回的type获取
            description = entity.get("description", "")
            
            nodes.append({
                "id": entity_name,
                "label": entity_type,
                "properties": {
                    "name": entity_name,
                    "type": entity_type,  # 🔥 保留type字段
                    "description": description  # 详细描述（50-100字）
                }
            })
        
        # 4. 添加关系边（从 relations）
        #
        # 这里吃的是 LLM 直接吐出的 dict（Pydantic 没过校验时走的就是不过校验那条路），
        # 缺字段是可能的 —— 但**不许**替它兜一个默认值。旧写法缺 `type` 时把 label 兜成
        # "INTERACTS"、relation_type 兜成空串，于是一条连类型都没有的边照样进图：
        # 看上去有数据，实际是噪声，而且正好把"提示词与校验模型的键名不一致"盖住了
        # （真实事故：同一个 prompt 里一处教 `relation_type`+英文枚举、一处教 `type`+中文）。
        # 现在宁可不画，也要把它报出来。
        dropped = []
        for relation in tree_data.get("relations", []):
            src, dst = relation.get("source"), relation.get("target")
            rel_type = relation.get("type")
            if not src or not dst:
                dropped.append(f"缺端点: {json.dumps(relation, ensure_ascii=False)[:80]}")
                continue
            if not rel_type:
                dropped.append(f"{src}→{dst} 缺关系类型(收到的键: {sorted(relation)})")
                continue
            edges.append({
                "from": src,
                "to": dst,
                "label": rel_type,
                "properties": {
                    "type": "relationship",
                    "relation_type": rel_type,
                    "sentiment": relation.get("sentiment", 0.0),
                    "event_id": relation.get("event_id", "")
                }
            })

        if dropped:
            logger.warning(
                f"⚠️ {len(dropped)} 条 relation 没有建成边（不兜默认值，宁可少画也要报）："
            )
            for line in dropped[:5]:
                logger.warning(f"   - {line}")
            if len(dropped) > 5:
                logger.warning(f"   …… 另有 {len(dropped) - 5} 条同类")
        
        logger.info(f"✅ ESM Graph 构建完成: {len(nodes)} 个节点, {len(edges)} 条边")
        logger.info(f"   - 事件节点: {len([n for n in nodes if n['label'] == 'Event'])}")
        logger.info(f"   - 状态节点: {len([n for n in nodes if n['label'] == 'State'])}")
        logger.info(f"   - 实体节点: {len([n for n in nodes if n['label'] != 'Event' and n['label'] != 'State'])}")
        logger.info(f"   - 物理因果边: {len([e for e in edges if e['label'] in ['ENABLES', 'REQUIRES']])}")
        logger.info(f"   - 心理动机边: {len([e for e in edges if e['label'] in ['TRIGGERS_EMOTION', 'MOTIVATED_BY']])}")
        logger.info(f"   - 状态变更边: {len([e for e in edges if e['label'] == 'CHANGES_STATE'])}")
        
        return {
            "nodes": nodes,
            "edges": edges
        }

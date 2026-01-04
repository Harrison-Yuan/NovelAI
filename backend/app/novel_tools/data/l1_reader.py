"""L1索引读取器 - 纯IO，无业务逻辑"""

from pathlib import Path
from typing import Optional, Dict
import json
from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class L1IndexReader:
    """L1索引读取器
    
    职责：
    - 读取L1索引JSON文件
    - 不包含任何业务逻辑
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        # 🔥 使用StorageConfig统一管理路径
        self.index_dir = StorageConfig.get_l1_index_dir(project_path)
    
    def read_l1(self, chapter_id: str) -> Optional[Dict]:
        """读取L1索引数据
        
        Args:
            chapter_id: 章节ID（如 chapter_001 或 kXRYra）
            
        Returns:
            L1索引数据字典，不存在返回 None
        """
        # 移除可能的 .md 后缀
        if chapter_id.endswith('.md'):
            chapter_id = chapter_id[:-3]
        
        index_file = self.index_dir / f"{chapter_id}.json"
        
        if not index_file.exists():
            logger.debug(f"L1索引文件不存在: {index_file.name}")
            return None
        
        try:
            with open(index_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            logger.debug(f"读取L1索引: {index_file.name}")
            return data
        except Exception as e:
            logger.error(f"读取L1索引失败: {e}")
            return None
    
    def exists(self, chapter_id: str) -> bool:
        """检查L1索引是否存在
        
        Args:
            chapter_id: 章节ID
            
        Returns:
            是否存在
        """
        if chapter_id.endswith('.md'):
            chapter_id = chapter_id[:-3]
        
        index_file = self.index_dir / f"{chapter_id}.json"
        return index_file.exists()
    
    async def query_all_entities(
        self,
        entity_name: str,
        entity_type: Optional[str] = None,
        limit: int = 50
    ) -> list:
        """从所有 L1 文件中查询实体
        
        Args:
            entity_name: 实体名称（模糊匹配）
            entity_type: 实体类型
            limit: 返回数量限制
            
        Returns:
            实体列表
        """
        results = []
        file_count = 0
        
        logger.info(f"🔍 开始 L1 全局查询: entity_name={entity_name}, entity_type={entity_type}, limit={limit}")
        logger.info(f"📂 L1 索引目录: {self.index_dir}")
        
        if not self.index_dir.exists():
            logger.warning(f"L1 索引目录不存在: {self.index_dir}")
            return []
        
        # 遍历所有 JSON 文件
        for json_file in sorted(self.index_dir.glob("*.json")):
            file_count += 1
            
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    l1_data = json.load(f)
                
                graph_data = l1_data.get("graph_data", {})
                
                # 🔥 兼容新旧格式
                nodes = graph_data.get("nodes", [])
                entities = graph_data.get("entities", [])
                
                if file_count <= 3:  # 只记录前3个文件
                    logger.debug(f"📄 {json_file.name}: nodes={len(nodes)}, entities={len(entities)}")
                
                if nodes:
                    # 新格式：从 nodes 中提取实体
                    for node in nodes:
                        node_label = node.get("label", "")
                        if node_label in ["Event", "State"]:
                            continue  # 跳过事件和状态节点
                        
                        node_id = node.get("id", "")
                        node_props = node.get("properties", {})
                        
                        if entity_name and entity_name.lower() not in node_id.lower():
                            continue
                        
                        if entity_type and node_label != entity_type:
                            continue
                        
                        results.append({
                            "chapter_id": json_file.stem,
                            "name": node_id,
                            "type": node_label,
                            "description": node_props.get("description", "")
                        })
                        
                        if len(results) >= limit:
                            break
                else:
                    # 旧格式：从 entities 中提取
                    for entity in entities:
                        entity_name_in_data = entity.get("name", "")
                        
                        if entity_name and entity_name.lower() not in entity_name_in_data.lower():
                            continue
                        
                        if entity_type and entity.get("type") != entity_type:
                            continue
                        
                        results.append({
                            "chapter_id": json_file.stem,
                            **entity
                        })
                        
                        if len(results) >= limit:
                            break
            
            except Exception as e:
                logger.error(f"读取 L1 文件失败 {json_file}: {e}")
                continue
            
            if len(results) >= limit:
                break
        
        logger.info(f"🔍 全局 L1 查询: 搜索了 {file_count} 个文件，找到 {len(results)} 个实体")
        
        return results

    async def get_entity_graph_data(
        self,
        entity_name: str,
        chapter_ids: Optional[list] = None
    ) -> Dict:
        """获取实体的完整图数据（关系、事件等）
        
        Args:
            entity_name: 实体名称
            chapter_ids: 章节ID列表（如果为空，则搜索所有章节）
            
        Returns:
            {
                "entity": {...},
                "relations": [...],
                "events": [...],
                "state_changes": [...],
                "chapters": [...]
            }
        """
        result = {
            "entity": None,
            "relations": [],
            "events": [],
            "state_changes": [],
            "chapters": []
        }
        
        if not self.index_dir.exists():
            return result
        
        # 确定要搜索的文件
        if chapter_ids:
            files_to_search = [self.index_dir / f"{cid}.json" for cid in chapter_ids]
            files_to_search = [f for f in files_to_search if f.exists()]
        else:
            files_to_search = list(self.index_dir.glob("*.json"))
        
        for json_file in sorted(files_to_search):
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    l1_data = json.load(f)
                
                graph_data = l1_data.get("graph_data", {})
                
                # 🔥 兼容新旧格式
                # 新格式：ESM图格式 {nodes: [...], edges: [...]}
                # 旧格式：{entities: [...], relations: [...], events: [...]}
                nodes = graph_data.get("nodes", [])
                edges = graph_data.get("edges", [])
                
                if nodes or edges:
                    # 新格式：从 nodes 和 edges 中提取
                    # 从 nodes 中提取实体（label != "Event" and label != "State"）
                    for node in nodes:
                        node_label = node.get("label", "")
                        if node_label not in ["Event", "State"]:
                            # 这是一个实体节点
                            node_id = node.get("id", "")
                            if node_id == entity_name:
                                if not result["entity"]:
                                    result["entity"] = {
                                        "name": node_id,
                                        "type": node_label,
                                        "description": node.get("properties", {}).get("description", "")
                                    }
                                result["chapters"].append(json_file.stem)
                    
                    # 从 edges 中提取关系（type == "relationship"）
                    for edge in edges:
                        edge_props = edge.get("properties", {})
                        if edge_props.get("type") == "relationship":
                            source = edge.get("from", "")
                            target = edge.get("to", "")
                            if source == entity_name or target == entity_name:
                                result["relations"].append({
                                    "source": source,
                                    "target": target,
                                    "type": edge_props.get("relation_type", edge.get("label", "")),
                                    "sentiment": edge_props.get("sentiment", 0.0),
                                    "chapter_id": json_file.stem
                                })
                    
                    # 从 nodes 中提取事件（label == "Event"）
                    for node in nodes:
                        if node.get("label") == "Event":
                            # 检查这个事件是否与实体相关
                            event_id = node.get("id", "")
                            is_related = False
                            
                            for edge in edges:
                                if (edge.get("from") == event_id or edge.get("to") == event_id) and \
                                   (edge.get("from") == entity_name or edge.get("to") == entity_name):
                                    is_related = True
                                    break
                            
                            if is_related:
                                result["events"].append({
                                    "id": event_id,
                                    "type": node.get("properties", {}).get("type", ""),
                                    "description": node.get("properties", {}).get("summary", ""),
                                    "importance": node.get("properties", {}).get("importance", 5),
                                    "chapter_id": json_file.stem
                                })
                    
                    # 从 nodes 中提取状态变化（label == "State"）
                    for node in nodes:
                        if node.get("label") == "State":
                            node_props = node.get("properties", {})
                            if node_props.get("entity") == entity_name:
                                result["state_changes"].append({
                                    "entity": entity_name,
                                    "attribute": node_props.get("attribute", ""),
                                    "old_value": node_props.get("old_value", ""),
                                    "new_value": node_props.get("value", ""),
                                    "chapter_id": json_file.stem
                                })
                else:
                    # 旧格式：从 entities/relations/events 中提取
                    entities = graph_data.get("entities", [])
                    for entity in entities:
                        if entity.get("name") == entity_name:
                            if not result["entity"]:
                                result["entity"] = entity
                            result["chapters"].append(json_file.stem)
                            break
                    
                    relations = graph_data.get("relations", [])
                    for relation in relations:
                        if relation.get("source") == entity_name or relation.get("target") == entity_name:
                            result["relations"].append({
                                **relation,
                                "chapter_id": json_file.stem
                            })
                    
                    events = graph_data.get("events", [])
                    for event in events:
                        # 🔥 兼容新旧格式：优先从entities.persons获取
                        event_entities = event.get("entities", {})
                        participants = event_entities.get("persons", event.get("participants", []))
                        
                        if entity_name in participants:
                            result["events"].append({
                                "id": event.get("id", ""),
                                "summary": event.get("summary", ""),
                                "type": event.get("type", ""),
                                "importance": event.get("importance", 5),
                                # 🔥 包含完整的关联实体信息
                                "entities": event_entities if event_entities else {"persons": participants},
                                "chapter_id": json_file.stem
                            })
                    
                    state_changes = graph_data.get("state_changes", [])
                    for state in state_changes:
                        if state.get("entity") == entity_name:
                            result["state_changes"].append({
                                **state,
                                "chapter_id": json_file.stem
                            })
            
            except Exception as e:
                logger.error(f"读取 L1 文件失败 {json_file}: {e}")
                continue
        
        logger.info(f"📊 实体图数据: {entity_name} - {len(result['relations'])} 个关系, {len(result['events'])} 个事件")
        
        return result

"""L1索引读取器 - 使用 ChapterRegistry 定位索引"""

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
    - 支持按章节序号或ID查询
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        self.project_path = project_path  # 🔥 保存项目路径
        self.index_dir = StorageConfig.get_l1_index_dir(project_path)
    
    def read_l1_by_order(self, order: int) -> Optional[Dict]:
        """根据章节序号读取 L1 索引
        
        Args:
            order: 章节序号（1-based）
            
        Returns:
            L1索引数据字典，不存在返回 None
        """
        from app.novel_services import chapter_utils
        
        l1_path = chapter_utils.get_l1_index_path(self.project_path, order)
        if l1_path and l1_path.exists():
            return self._read_l1_file(l1_path)
        
        logger.debug(f"L1索引不存在: order={order}")
        return None
    
    def _read_l1_file(self, file_path: Path) -> Optional[Dict]:
        """读取 L1 索引文件内容"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            logger.debug(f"读取L1索引: {file_path.name}")
            return data
        except Exception as e:
            logger.error(f"读取L1索引失败: {e}")
            return None
    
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
        
        # 🔥 优先使用 Registry 获取路径
        from app.novel_services import chapter_utils
        l1_path = chapter_utils.get_l1_index_path_by_id(self.project_path, chapter_id)
        if l1_path and l1_path.exists():
            return self._read_l1_file(l1_path)
        
        # 降级：直接用 chapter_id 作为文件名
        index_file = self.index_dir / f"{chapter_id}.json"
        if index_file.exists():
            return self._read_l1_file(index_file)
        
        logger.debug(f"L1索引文件不存在: {chapter_id}")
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
        
        搜索范围（新格式 nodes/edges）：
        1. nodes(label!=Event&&State) - 实体节点
        2. edges(type=relationship) - 关系边中的实体
        3. nodes(label=Event).participants - 事件参与者
        
        Args:
            entity_name: 实体名称（模糊匹配）
            entity_type: 实体类型（Person/Location/Item）
            limit: 返回数量限制
            
        Returns:
            实体列表
        """
        results = []
        seen_keys = set()
        file_count = 0
        
        logger.info(f"🔍 L1查询实体: name={entity_name}, type={entity_type}")
        
        if not self.index_dir.exists():
            logger.warning(f"L1索引目录不存在: {self.index_dir}")
            return []
        
        for json_file in sorted(self.index_dir.glob("*.json")):
            file_count += 1
            chapter_id = json_file.stem
            
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    l1_data = json.load(f)
                
                graph_data = l1_data.get("graph_data", {})
                nodes = graph_data.get("nodes", [])
                edges = graph_data.get("edges", [])
                
                # ========== 1. 从 nodes 搜索实体 ==========
                for node in nodes:
                    node_label = node.get("label", "")
                    # 跳过事件和状态节点
                    if node_label in ["Event", "State"]:
                        continue
                    
                    node_id = node.get("id", "")
                    node_props = node.get("properties", {})
                    
                    # 名称匹配
                    if entity_name and entity_name.lower() not in node_id.lower():
                        continue
                    
                    # 类型匹配
                    if entity_type and node_label != entity_type:
                        continue
                    
                    key = f"{node_id}_{chapter_id}"
                    if key not in seen_keys:
                        seen_keys.add(key)
                        results.append({
                            "chapter_id": chapter_id,
                            "name": node_id,
                            "type": node_label,
                            "description": node_props.get("description", ""),
                            "source": "entity"
                        })
                
                # ========== 2. 从 edges(relationship) 搜索实体 ==========
                for edge in edges:
                    edge_props = edge.get("properties", {})
                    if edge_props.get("type") != "relationship":
                        continue
                    
                    for field in ["from", "to"]:
                        name = edge.get(field, "")
                        if entity_name and entity_name.lower() in name.lower():
                            key = f"{name}_{chapter_id}_rel"
                            if key not in seen_keys:
                                seen_keys.add(key)
                                other = edge.get("to" if field == "from" else "from", "")
                                results.append({
                                    "chapter_id": chapter_id,
                                    "name": name,
                                    "type": "Person",
                                    "description": f"与 {other} 有 {edge_props.get('relation_type', '')} 关系",
                                    "source": "relationship"
                                })
                
                # ========== 3. 从 Event 节点的参与者搜索 ==========
                for node in nodes:
                    if node.get("label") != "Event":
                        continue
                    
                    event_id = node.get("id", "")
                    event_props = node.get("properties", {})
                    
                    # 查找与该事件相关的实体
                    for edge in edges:
                        if edge.get("from") == event_id or edge.get("to") == event_id:
                            other = edge.get("to") if edge.get("from") == event_id else edge.get("from")
                            
                            if entity_name and entity_name.lower() in other.lower():
                                key = f"{other}_{chapter_id}_event"
                                if key not in seen_keys:
                                    seen_keys.add(key)
                                    results.append({
                                        "chapter_id": chapter_id,
                                        "name": other,
                                        "type": "Person",
                                        "description": f"参与事件: {event_props.get('summary', event_id)[:50]}",
                                        "source": "event_participant",
                                        "event_id": event_id
                                    })
                
                if len(results) >= limit:
                    break
                    
            except Exception as e:
                logger.error(f"读取L1文件失败 {json_file}: {e}")
                continue
        
        logger.info(f"🔍 L1查询完成: 搜索{file_count}个文件, 找到{len(results)}个实体")
        return results[:limit]

    async def get_entity_graph_data(
        self,
        entity_name: str,
        chapter_ids: Optional[list] = None
    ) -> Dict:
        """获取实体的完整上下文数据（包含完整事件对象）
        
        用于：查询到实体后，将完整的事件和上下文给LLM进行回复
        
        Args:
            entity_name: 实体名称
            chapter_ids: 章节ID列表（如果为空，则搜索所有章节）
            
        Returns:
            {
                "entity": {...},          # 实体基本信息
                "events": [...],          # 完整事件对象列表
                "related_entities": [...], # 相关实体
                "state_changes": [...],   # 状态变化
                "chapters": [...]         # 出现章节
            }
        """
        result = {
            "entity": None,
            "events": [],
            "related_entities": [],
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
        
        seen_entities = set()
        
        for json_file in sorted(files_to_search):
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    l1_data = json.load(f)
                
                graph_data = l1_data.get("graph_data", {})
                nodes = graph_data.get("nodes", [])
                edges = graph_data.get("edges", [])
                
                # 1. 从 nodes 中提取实体信息
                for node in nodes:
                    node_label = node.get("label", "")
                    node_id = node.get("id", "")
                    
                    if node_label not in ["Event", "State"] and node_id == entity_name:
                        if not result["entity"]:
                            result["entity"] = {
                                "name": node_id,
                                "type": node_label,
                                "description": node.get("properties", {}).get("description", "")
                            }
                        result["chapters"].append(json_file.stem)
                
                # 2. 从 Event 节点提取完整事件对象（如果实体参与）
                for node in nodes:
                    if node.get("label") != "Event":
                        continue
                    
                    event_props = node.get("properties", {})
                    participants = event_props.get("persons", [])
                    
                    # 检查实体是否参与此事件
                    if entity_name in participants:
                        # 返回完整的事件对象
                        result["events"].append({
                            "id": node.get("id", ""),
                            "summary": event_props.get("summary", ""),
                            "type": event_props.get("type", ""),
                            "importance": event_props.get("importance", 5),
                            # 🔥 完整的关联实体信息
                            "persons": participants,
                            "location": event_props.get("location", ""),
                            "time": event_props.get("time", ""),
                            "items": event_props.get("items", []),
                            "chapter_id": json_file.stem
                        })
                        
                        # 收集相关实体
                        for p in participants:
                            if p != entity_name and p not in seen_entities:
                                seen_entities.add(p)
                                result["related_entities"].append({
                                    "name": p,
                                    "type": "Person",
                                    "relation": f"与{entity_name}共同参与事件"
                                })
                
                # 3. 从 edges 提取关系信息（type=relationship）
                for edge in edges:
                    edge_props = edge.get("properties", {})
                    if edge_props.get("type") != "relationship":
                        continue
                    
                    source = edge.get("from", "")
                    target = edge.get("to", "")
                    
                    if source == entity_name or target == entity_name:
                        other = target if source == entity_name else source
                        if other not in seen_entities:
                            seen_entities.add(other)
                            result["related_entities"].append({
                                "name": other,
                                "type": "Person",
                                "relation": edge_props.get("relation_type", ""),
                                "sentiment": edge_props.get("sentiment", 0.0)
                            })
                
                # 4. 从 State 节点提取状态变化
                for node in nodes:
                    if node.get("label") != "State":
                        continue
                    
                    state_props = node.get("properties", {})
                    if state_props.get("entity") == entity_name:
                        result["state_changes"].append({
                            "attribute": state_props.get("attribute", ""),
                            "old_value": state_props.get("old_value", ""),
                            "new_value": state_props.get("value", ""),
                            "chapter_id": json_file.stem
                        })
            
            except Exception as e:
                logger.error(f"读取L1文件失败 {json_file}: {e}")
                continue
        
        logger.info(f"📊 实体上下文: {entity_name} - {len(result['events'])}个事件, {len(result['related_entities'])}个相关实体")
        
        return result

    async def query_all_relationships(
        self,
        person_name: Optional[str] = None,
        relationship_type: Optional[str] = None,
        limit: int = 50
    ) -> list:
        """从所有 L1 文件中查询关系
        
        Args:
            person_name: 人物名称（模糊匹配）
            relationship_type: 关系类型
            limit: 返回数量限制
            
        Returns:
            关系列表
        """
        results = []
        
        if not self.index_dir.exists():
            return []
        
        for json_file in sorted(self.index_dir.glob("*.json")):
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    l1_data = json.load(f)
                
                graph_data = l1_data.get("graph_data", {})
                edges = graph_data.get("edges", [])
                
                # 从 edges 中提取关系
                for edge in edges:
                    edge_props = edge.get("properties", {})
                    if edge_props.get("type") != "relationship":
                        continue
                    
                    source = edge.get("from", "")
                    target = edge.get("to", "")
                    rel_type = edge_props.get("relation_type", edge.get("label", ""))
                    
                    # 过滤条件
                    if person_name:
                        if person_name.lower() not in source.lower() and person_name.lower() not in target.lower():
                            continue
                    
                    if relationship_type and relationship_type.lower() not in rel_type.lower():
                        continue
                    
                    results.append({
                        "source": source,
                        "target": target,
                        "type": rel_type,
                        "description": edge_props.get("description", ""),
                        "sentiment": edge_props.get("sentiment", 0.0),
                        "chapter_id": json_file.stem,
                        "data_source": "L1"
                    })
                
                if len(results) >= limit:
                    break
                    
            except Exception as e:
                logger.error(f"读取L1文件失败 {json_file}: {e}")
                continue
        
        logger.info(f"🔍 L1关系查询: 找到{len(results)}个关系")
        return results[:limit]

    async def query_all_events(
        self,
        participant: Optional[str] = None,
        event_type: Optional[str] = None,
        chapter_range: Optional[int] = None,
        limit: int = 50
    ) -> list:
        """从所有 L1 文件中查询事件
        
        Args:
            participant: 参与者名称（模糊匹配）
            event_type: 事件类型
            chapter_range: 只查询前N章
            limit: 返回数量限制
            
        Returns:
            事件列表
        """
        results = []
        chapter_count = 0
        
        if not self.index_dir.exists():
            return []
        
        for json_file in sorted(self.index_dir.glob("*.json")):
            chapter_count += 1
            
            if chapter_range and chapter_count > chapter_range:
                break
            
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    l1_data = json.load(f)
                
                graph_data = l1_data.get("graph_data", {})
                nodes = graph_data.get("nodes", [])
                edges = graph_data.get("edges", [])
                
                # 从 nodes 中提取 Event 类型节点
                for node in nodes:
                    if node.get("label") != "Event":
                        continue
                    
                    node_props = node.get("properties", {})
                    event_id = node.get("id", "")
                    evt_type = node_props.get("type", "")
                    
                    # 过滤事件类型
                    if event_type and event_type.lower() not in evt_type.lower():
                        continue
                    
                    # 从 properties.persons 获取参与者
                    participants = node_props.get("persons", [])
                    
                    # 过滤参与者
                    if participant:
                        if not any(participant.lower() in p.lower() for p in participants):
                            continue
                    
                    results.append({
                        "id": event_id,
                        "type": evt_type,
                        "summary": node_props.get("summary", ""),
                        "importance": node_props.get("importance", 5),
                        "participants": participants,
                        "location": node_props.get("location", ""),
                        "time": node_props.get("time", ""),
                        "chapter_id": json_file.stem,
                        "data_source": "L1"
                    })
                
                if len(results) >= limit:
                    break
                    
            except Exception as e:
                logger.error(f"读取L1文件失败 {json_file}: {e}")
                continue
        
        logger.info(f"🔍 L1事件查询: 搜索{chapter_count}章, 找到{len(results)}个事件")
        return results[:limit]

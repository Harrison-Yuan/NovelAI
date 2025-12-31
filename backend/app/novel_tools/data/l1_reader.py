"""L1索引读取器 - 纯IO，无业务逻辑"""

from pathlib import Path
from typing import Optional, Dict
import json
from app.core.logging_config import get_logger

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
        self.index_dir = project_path / ".novelai" / "l1_index"
    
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
                
                # 🔥 实体在 graph_data 下，不是顶层
                graph_data = l1_data.get("graph_data", {})
                entities = graph_data.get("entities", [])
                
                if file_count <= 3:  # 只记录前3个文件
                    logger.debug(f"📄 {json_file.name}: 找到 {len(entities)} 个实体")
                
                for entity in entities:
                    entity_name_in_data = entity.get("name", "")
                    
                    # 名称匹配（如果提供了 entity_name，则过滤；否则返回所有）
                    if entity_name:
                        if entity_name.lower() not in entity_name_in_data.lower():
                            continue
                        else:
                            logger.debug(f"✅ 匹配: '{entity_name}' in '{entity_name_in_data}'")
                    
                    # 类型匹配
                    if entity_type and entity.get("type") != entity_type:
                        continue
                    
                    # 添加章节信息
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
                
                # 查找实体
                entities = graph_data.get("entities", [])
                for entity in entities:
                    if entity.get("name") == entity_name:
                        if not result["entity"]:
                            result["entity"] = entity
                        result["chapters"].append(json_file.stem)
                        break
                
                # 查找相关关系
                relations = graph_data.get("relations", [])
                for relation in relations:
                    if relation.get("source") == entity_name or relation.get("target") == entity_name:
                        result["relations"].append({
                            **relation,
                            "chapter_id": json_file.stem
                        })
                
                # 查找相关事件
                events = graph_data.get("events", [])
                for event in events:
                    participants = event.get("participants", [])
                    if entity_name in participants:
                        result["events"].append({
                            **event,
                            "chapter_id": json_file.stem
                        })
                
                # 查找状态变化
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

"""
实体消歧服务

功能：
1. 识别同一实体的不同表述
2. 合并重复实体
3. 建立别名映射
4. 标准化实体名称
"""

from typing import List, Dict, Set
from pathlib import Path
import json
import re
from collections import defaultdict
from datetime import datetime

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class EntityDisambiguation:
    """实体消歧服务"""
    
    def __init__(self, project_path: Path):
        self.project_path = Path(project_path) if isinstance(project_path, str) else project_path
        
        # 别名映射：{"罗": "罗峰", "峰哥": "罗峰"}
        self.alias_map: Dict[str, str] = {}
        
        # 实体信息：{"罗峰": {"type": "Person", "aliases": ["罗", "峰哥"]}}
        self.entity_info: Dict[str, Dict] = {}
        
        # 加载已有的别名映射
        self._load_alias_map()
    
    def disambiguate_entities(
        self, 
        entities: List[Dict],
        auto_merge: bool = True
    ) -> List[Dict]:
        """
        实体消歧主方法
        
        Args:
            entities: 原始实体列表
            auto_merge: 是否自动合并（基于规则）
        
        Returns:
            消歧后的实体列表
        """
        if not entities:
            return []
        
        # 1. 识别别名
        alias_groups = self._identify_aliases(entities)
        
        # 2. 合并实体
        merged_entities = self._merge_entities(entities, alias_groups)
        
        # 3. 更新别名映射
        self._update_alias_map(alias_groups)
        
        # 4. 保存别名映射
        self._save_alias_map()
        
        logger.info(
            f"实体消歧完成: "
            f"原始 {len(entities)} 个 → "
            f"合并后 {len(merged_entities)} 个"
        )
        
        return merged_entities
    
    def _identify_aliases(self, entities: List[Dict]) -> Dict[str, Set[str]]:
        """
        识别别名（基于规则）
        
        Returns:
            别名组：{"罗峰": {"罗", "峰哥", "小峰"}}
        """
        alias_groups = defaultdict(set)
        
        # 按名称分组
        name_to_entities = defaultdict(list)
        for entity in entities:
            name = entity.get("name", "")
            if name:
                name_to_entities[name].append(entity)
        
        # 规则 1：单字名 → 双字名
        # "罗" → "罗峰"
        for short_name in list(name_to_entities.keys()):
            if len(short_name) == 1:
                # 查找包含此字的双字名
                for long_name in name_to_entities.keys():
                    if len(long_name) >= 2 and short_name in long_name:
                        # 检查类型是否一致
                        if self._same_type(
                            name_to_entities[short_name],
                            name_to_entities[long_name]
                        ):
                            alias_groups[long_name].add(short_name)
                            logger.debug(f"识别别名: {short_name} → {long_name}")
        
        # 规则 2：昵称/称呼 → 正式名
        # "峰哥" → "罗峰"
        nickname_patterns = [
            (r"(.+)哥", r"\1"),      # 峰哥 → 峰
            (r"(.+)姐", r"\1"),      # 芳姐 → 芳
            (r"(.+)师兄", r"\1"),    # 罗师兄 → 罗
            (r"(.+)师姐", r"\1"),    # 芳师姐 → 芳
            (r"(.+)大哥", r"\1"),    # 洪大哥 → 洪
            (r"小(.+)", r"\1"),      # 小峰 → 峰
            (r"老(.+)", r"\1"),      # 老王 → 王
        ]
        
        for nickname in list(name_to_entities.keys()):
            for pattern, replacement in nickname_patterns:
                match = re.match(pattern, nickname)
                if match:
                    base_name = re.sub(pattern, replacement, nickname)
                    
                    # 查找匹配的正式名
                    for formal_name in name_to_entities.keys():
                        if base_name in formal_name and nickname != formal_name:
                            if self._same_type(
                                name_to_entities[nickname],
                                name_to_entities[formal_name]
                            ):
                                alias_groups[formal_name].add(nickname)
                                logger.debug(f"识别别名: {nickname} → {formal_name}")
        
        # 规则 3：职位/头衔 → 正式名
        # "洪馆主" → "洪"
        title_patterns = [
            r"(.+)馆主",
            r"(.+)会长",
            r"(.+)议长",
            r"(.+)长老",
            r"(.+)宗主",
        ]
        
        for titled_name in list(name_to_entities.keys()):
            for pattern in title_patterns:
                match = re.match(pattern, titled_name)
                if match:
                    base_name = match.group(1)
                    
                    # 查找匹配的正式名
                    if base_name in name_to_entities:
                        if self._same_type(
                            name_to_entities[titled_name],
                            name_to_entities[base_name]
                        ):
                            alias_groups[base_name].add(titled_name)
                            logger.debug(f"识别别名: {titled_name} → {base_name}")
        
        # 规则 4：使用已有的别名映射
        for name in name_to_entities.keys():
            if name in self.alias_map:
                canonical_name = self.alias_map[name]
                if canonical_name in name_to_entities:
                    alias_groups[canonical_name].add(name)
        
        return dict(alias_groups)
    
    def _same_type(
        self, 
        entities1: List[Dict], 
        entities2: List[Dict]
    ) -> bool:
        """检查两组实体是否类型一致"""
        types1 = {e.get("type") for e in entities1}
        types2 = {e.get("type") for e in entities2}
        
        # 如果有交集，认为类型一致
        return bool(types1 & types2)
    
    def _merge_entities(
        self,
        entities: List[Dict],
        alias_groups: Dict[str, Set[str]]
    ) -> List[Dict]:
        """
        合并实体
        
        Args:
            entities: 原始实体列表
            alias_groups: 别名组
        
        Returns:
            合并后的实体列表
        """
        # 构建反向映射：别名 → 标准名
        alias_to_canonical = {}
        for canonical, aliases in alias_groups.items():
            for alias in aliases:
                alias_to_canonical[alias] = canonical
        
        # 按标准名分组
        canonical_entities = defaultdict(list)
        for entity in entities:
            name = entity.get("name", "")
            canonical_name = alias_to_canonical.get(name, name)
            canonical_entities[canonical_name].append(entity)
        
        # 合并每组实体
        merged = []
        for canonical_name, entity_group in canonical_entities.items():
            merged_entity = self._merge_entity_group(
                canonical_name,
                entity_group,
                alias_groups.get(canonical_name, set())
            )
            merged.append(merged_entity)
        
        return merged
    
    def _merge_entity_group(
        self,
        canonical_name: str,
        entities: List[Dict],
        aliases: Set[str]
    ) -> Dict:
        """
        合并一组实体
        
        策略：
        - name: 使用标准名
        - type: 取众数
        - description: 合并所有描述
        - importance: 取最大值
        - aliases: 记录所有别名
        """
        # 取类型众数
        types = [e.get("type") for e in entities if e.get("type")]
        entity_type = max(set(types), key=types.count) if types else "Person"
        
        # 合并描述（去重）
        descriptions = []
        seen = set()
        for e in entities:
            desc = e.get("description", "")
            if desc and desc not in seen:
                descriptions.append(desc)
                seen.add(desc)
        
        merged_description = "；".join(descriptions) if descriptions else ""
        
        # 取最大重要性
        importances = [e.get("importance", 5) for e in entities]
        max_importance = max(importances) if importances else 5
        
        return {
            "name": canonical_name,
            "type": entity_type,
            "description": merged_description,
            "importance": max_importance,
            "aliases": list(aliases),  # 记录别名
            "merged_from": len(entities)  # 记录合并了多少个实体
        }
    
    def _update_alias_map(self, alias_groups: Dict[str, Set[str]]):
        """更新别名映射"""
        for canonical, aliases in alias_groups.items():
            for alias in aliases:
                self.alias_map[alias] = canonical
            
            # 标准名也映射到自己
            self.alias_map[canonical] = canonical
    
    def _load_alias_map(self):
        """加载别名映射"""
        try:
            from app.services.summary.storage_config import StorageConfig
            
            alias_file = (
                StorageConfig.get_project_storage_dir(self.project_path) /
                "entity_aliases.json"
            )
            
            if alias_file.exists():
                with open(alias_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.alias_map = data.get("alias_map", {})
                    self.entity_info = data.get("entity_info", {})
                
                logger.info(f"加载别名映射: {len(self.alias_map)} 条")
        
        except Exception as e:
            logger.warning(f"加载别名映射失败: {e}")
    
    def _save_alias_map(self):
        """保存别名映射"""
        try:
            from app.services.summary.storage_config import StorageConfig
            
            alias_file = (
                StorageConfig.get_project_storage_dir(self.project_path) /
                "entity_aliases.json"
            )
            
            data = {
                "alias_map": self.alias_map,
                "entity_info": self.entity_info,
                "updated_at": datetime.now().isoformat()
            }
            
            with open(alias_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"保存别名映射: {len(self.alias_map)} 条")
        
        except Exception as e:
            logger.warning(f"保存别名映射失败: {e}")
    
    def get_canonical_name(self, name: str) -> str:
        """获取标准名称"""
        return self.alias_map.get(name, name)
    
    def get_aliases(self, canonical_name: str) -> List[str]:
        """获取所有别名"""
        aliases = []
        for alias, canonical in self.alias_map.items():
            if canonical == canonical_name and alias != canonical_name:
                aliases.append(alias)
        return aliases
    
    def disambiguate_relationships(
        self,
        relationships: List[Dict]
    ) -> List[Dict]:
        """消歧关系中的实体名"""
        result = []
        
        for rel in relationships:
            source = rel.get("source", "")
            target = rel.get("target", "")
            
            # 转换为标准名
            canonical_source = self.get_canonical_name(source)
            canonical_target = self.get_canonical_name(target)
            
            result.append({
                "source": canonical_source,
                "target": canonical_target,
                "relation_type": rel.get("relation_type", ""),
                "original_source": source,  # 保留原始名称
                "original_target": target
            })
        
        return result

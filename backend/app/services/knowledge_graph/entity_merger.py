"""
实体合并工具

合并多个片段提取的实体，去重
"""
from typing import List, Dict


def merge_entities(all_results: List[Dict]) -> Dict:
    """
    Python整合所有片段的实体，去重
    
    Args:
        all_results: 所有片段的提取结果列表
        
    Returns:
        合并后的实体字典
    """
    merged = {
        "persons": {},
        "locations": {},
        "items": {},
        "concepts": {}
    }
    
    for result in all_results:
        if not result.get("success", True):
            continue
        
        entities = result.get("entities", {})
        
        # 合并人物（按name去重）
        for person in entities.get("persons", []):
            name = person.get("name")
            if name and name not in merged["persons"]:
                merged["persons"][name] = person
        
        # 合并地点
        for location in entities.get("locations", []):
            name = location.get("name")
            if name and name not in merged["locations"]:
                merged["locations"][name] = location
        
        # 合并物品
        for item in entities.get("items", []):
            name = item.get("name")
            if name and name not in merged["items"]:
                merged["items"][name] = item
        
        # 合并概念
        for concept in entities.get("concepts", []):
            name = concept.get("name")
            if name and name not in merged["concepts"]:
                merged["concepts"][name] = concept
    
    # 转换为列表
    return {
        "persons": list(merged["persons"].values()),
        "locations": list(merged["locations"].values()),
        "items": list(merged["items"].values()),
        "concepts": list(merged["concepts"].values())
    }

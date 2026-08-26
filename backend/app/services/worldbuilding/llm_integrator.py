"""
世界观设定处理器

三级分类方案：
- 一级：category（8个固定分类）
- 二级：parent_name（父级设定）
- 三级：具体设定

聚合流程：
1. 从L1收集concepts
2. 智能去重（按name，保留importance最高）
3. 自动补全缺失父级
4. 入库 + 生成MD视图
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from collections import defaultdict

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context

logger = get_logger(__name__)

# 8个主分类（中文）
CATEGORIES = {
    '等级体系': '等级体系',
    '空间地理': '空间地理',
    '势力组织': '势力组织',
    '种族物种': '种族物种',
    '物品装备': '物品装备',
    '能力系统': '能力系统',
    '自然法则': '自然法则',
    '历史时代': '历史时代',
    '其他': '其他'
}


def get_worldbuilding_dir(project_path: Optional[Path] = None) -> Path:
    """获取worldbuilding目录路径"""
    from app.services.summary.storage_config import StorageConfig
    
    if project_path is None:
        project_path = project_context.get_project_path()
    
    return StorageConfig.get_worldbuilding_dir(project_path)


def normalize_category(category: str) -> str:
    """规范化分类名称"""
    if not category:
        return '其他'
    
    category = category.strip()
    
    # 直接匹配中文分类
    if category in CATEGORIES:
        return category
    
    # 兼容旧的中文名称
    legacy_map = {
        '等级': '等级体系',
        '境界': '等级体系',
        '空间': '空间地理',
        '地理': '空间地理',
        '地图': '空间地理',
        '势力': '势力组织',
        '组织': '势力组织',
        '门派': '势力组织',
        '种族': '种族物种',
        '物种': '种族物种',
        '怪兽': '种族物种',
        '物品': '物品装备',
        '装备': '物品装备',
        '能力': '能力系统',
        '功法': '能力系统',
        '技能': '能力系统',
        '法则': '自然法则',
        '规则': '自然法则',
        '世界观': '自然法则',
        '历史': '历史时代',
        '时代': '历史时代',
    }
    
    return legacy_map.get(category, '其他')


def deduplicate_and_aggregate(concepts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    智能去重和聚合
    
    1. 按name去重，保留importance最高的
    2. 合并source_chapters
    3. 规范化category
    """
    by_name: Dict[str, Dict[str, Any]] = {}
    
    for c in concepts:
        name = c.get('name', '').strip()
        if not name:
            continue
        
        # 规范化category
        c['category'] = normalize_category(c.get('category', ''))
        
        if name in by_name:
            existing = by_name[name]
            # 合并source_chapters
            existing_chapters = set(existing.get('source_chapters', []))
            new_chapters = set(c.get('source_chapters', []))
            existing['source_chapters'] = sorted(list(existing_chapters | new_chapters))
            
            # 保留更高importance
            if c.get('importance', 0) > existing.get('importance', 0):
                existing['description'] = c.get('description', existing.get('description'))
                existing['importance'] = c.get('importance')
        else:
            by_name[name] = {
                'name': name,
                'category': c.get('category', '其他'),
                'description': c.get('description', ''),
                'importance': c.get('importance', 5),
                'source_chapters': c.get('source_chapters', [])
            }
    
    result = list(by_name.values())
    result.sort(key=lambda x: (-x.get('importance', 0), x.get('name', '')))
    
    logger.info(f"📊 聚合完成: {len(concepts)} → {len(result)} 个concepts")
    return result


async def rebuild_worldbuilding(project_path=None) -> int:
    """
    重建worldbuilding（三级分类方案）
    
    流程：
    1. 从L1聚合concepts
    2. 智能去重和父级补全
    3. 入库
    4. 生成MD视图
    """
    from app.services.worldbuilding.aggregator import ConceptAggregator
    from app.services.worldbuilding.md_generator import generate_worldbuilding_markdown
    
    logger.info("🔄 开始重建Worldbuilding（三级分类）...")
    
    if project_path is None:
        project_path = project_context.get_project_path()
    
    wb_dir = get_worldbuilding_dir(project_path)
    
    # 1. 聚合L1 concepts
    aggregator = ConceptAggregator(project_path)
    raw_concepts = aggregator.collect_all_concepts()
    
    if not raw_concepts:
        logger.warning("⚠️ 没有收集到concepts")
        return 0
    
    logger.info(f"📥 收集到 {len(raw_concepts)} 个原始concepts")
    
    # 保存原始数据
    raw_path = wb_dir / "concepts_raw.json"
    with open(raw_path, 'w', encoding='utf-8') as f:
        json.dump(raw_concepts, f, ensure_ascii=False, indent=2)
    
    # 2. 智能去重和聚合
    final_concepts = deduplicate_and_aggregate(raw_concepts)
    
    # 保存最终数据
    final_path = wb_dir / "concepts_final.json"
    with open(final_path, 'w', encoding='utf-8') as f:
        json.dump(final_concepts, f, ensure_ascii=False, indent=2)
    logger.info(f"📄 已保存: {final_path}")
    
    # 3. 合并进世界圣经 concepts（保留手动数据，L1 概念按 name 去重追加）
    import uuid as uuid_lib
    from app.services.world_bible.manager import WorldBible
    from app.services.world_bible.models import Concept

    wb = WorldBible(project_path)
    existing_names = {c.name for c in wb.worldbuilding.concepts}
    added = 0
    for fc in final_concepts:
        name = str(fc.get("name", "")).strip()
        if not name or name in existing_names:
            continue
        props = dict(fc.get("properties") or {})
        props.setdefault("importance", fc.get("importance", 5))
        props.setdefault("source_chapters", fc.get("source_chapters", []))
        wb.worldbuilding.concepts.append(Concept(
            id=uuid_lib.uuid4().hex[:6],
            name=name,
            category=fc.get("category", "其他"),
            description=fc.get("description", ""),
            properties=props,
        ))
        existing_names.add(name)
        added += 1
    wb.save_module("worldbuilding")
    count = added

    # 4. 生成MD视图（基于世界圣经 concepts）
    all_concepts = [
        {
            "id": c.id, "name": c.name, "category": c.category,
            "description": c.description,
            "importance": (c.properties or {}).get("importance", 5),
            "source_chapters": (c.properties or {}).get("source_chapters", []),
        }
        for c in wb.worldbuilding.concepts
    ]
    md_content = generate_worldbuilding_markdown(all_concepts, project_path)
    
    md_path = wb_dir / "worldbuilding.md"
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(md_content)
    
    logger.info(f"✅ Worldbuilding重建完成，共 {count} 个concepts")
    logger.info(f"📂 文件保存在: {wb_dir}")
    return count

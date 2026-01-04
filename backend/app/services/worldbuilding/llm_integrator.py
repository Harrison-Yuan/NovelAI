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
    if project_path is None:
        project_path = project_context.get_project_path()
    
    wb_dir = Path(project_path) / ".novelai" / "worldbuilding"
    wb_dir.mkdir(parents=True, exist_ok=True)
    return wb_dir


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
    4. 智能推断层级关系
    5. 自动补全缺失的父级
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
                # 更新parent_name（如果新的更具体）
                if c.get('parent_name') and not existing.get('parent_name'):
                    existing['parent_name'] = c.get('parent_name')
        else:
            by_name[name] = {
                'name': name,
                'category': c.get('category', '其他'),
                'parent_name': c.get('parent_name'),
                'description': c.get('description', ''),
                'importance': c.get('importance', 5),
                'source_chapters': c.get('source_chapters', [])
            }
    
    # 智能推断层级关系
    _infer_hierarchy(by_name)
    
    # 自动补全缺失的父级
    parents_to_add = {}
    for c in by_name.values():
        parent = c.get('parent_name')
        if parent and parent not in by_name and parent not in parents_to_add:
            parents_to_add[parent] = {
                'name': parent,
                'category': c.get('category', '其他'),
                'parent_name': None,
                'description': f'{parent}',
                'importance': 8,
                'source_chapters': c.get('source_chapters', [])[:3]
            }
    
    by_name.update(parents_to_add)
    
    result = list(by_name.values())
    result.sort(key=lambda x: (-x.get('importance', 0), x.get('name', '')))
    
    logger.info(f"📊 聚合完成: {len(concepts)} → {len(result)} 个concepts（补全 {len(parents_to_add)} 个父级）")
    return result


def _infer_hierarchy(by_name: Dict[str, Dict[str, Any]]):
    """
    智能推断层级关系
    
    规则：
    1. 等级体系：根据名称模式推断（如"战将"是"武者"的子级）
    2. 势力组织：包含关系的推断
    3. 种族物种：怪兽等级体系
    """
    # 等级体系关键词映射
    hierarchy_patterns = {
        '等级体系': {
            # 武者等级
            '武者': ['战士', '战将', '战神', '超级战神', '准武者', '学徒', '初级武者', '中级武者', '高级武者'],
            '宇宙级': ['行星级', '恒星级', '宇宙级', '域主级', '界主级', '不朽'],
            # 怪兽等级
            '怪兽': ['兽兵', '兽将', '兽王', '兽皇', '兽兵级', '兽将级', '兽王级', '兽皇级'],
        },
        '种族物种': {
            '怪兽': ['兽兵级怪兽', '兽将级怪兽', '兽王级怪兽', '兽皇级怪兽'],
        }
    }
    
    # 遍历所有concept，尝试推断parent
    for name, concept in by_name.items():
        if concept.get('parent_name'):
            continue  # 已有parent_name，跳过
        
        category = concept.get('category', '')
        
        # 检查等级体系
        if category in hierarchy_patterns:
            for parent, children in hierarchy_patterns[category].items():
                # 检查是否匹配子级模式
                for child_pattern in children:
                    if child_pattern in name or name in child_pattern:
                        # 确保父级存在
                        if parent in by_name:
                            concept['parent_name'] = parent
                            logger.debug(f"  推断层级: {name} → {parent}")
                            break
                if concept.get('parent_name'):
                    break
        
        # 基于名称后缀推断（如"XX级"、"XX阶"）
        if not concept.get('parent_name') and category == '等级体系':
            # 检查是否包含级别后缀
            suffixes = ['级', '阶', '层', '境', '期']
            for suffix in suffixes:
                if suffix in name and len(name) > 2:
                    # 尝试找到基础名称
                    base_candidates = ['武者', '怪兽', '战士', '修炼者']
                    for base in base_candidates:
                        if base in by_name and name != base:
                            concept['parent_name'] = base
                            break
                    break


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
    from app.services.worldbuilding.db import WorldbuildingDB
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
    
    # 3. 入库
    db = WorldbuildingDB(project_path)
    db.clear_all()
    count = db.bulk_insert(final_concepts)
    
    # 4. 生成MD视图
    all_concepts = db.get_all()
    md_content = generate_worldbuilding_markdown(all_concepts, project_path)
    
    md_path = wb_dir / "worldbuilding.md"
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(md_content)
    
    logger.info(f"✅ Worldbuilding重建完成，共 {count} 个concepts")
    logger.info(f"📂 文件保存在: {wb_dir}")
    return count

"""
世界观设定处理器

简化方案：Python去重 + 直接入库
- 从L1提取concepts
- 按name去重，保留importance最高的
- 直接入库，生成MD视图
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from collections import defaultdict

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context

logger = get_logger(__name__)


def get_worldbuilding_dir(project_path: Optional[Path] = None) -> Path:
    """获取worldbuilding目录路径（统一配置）"""
    if project_path is None:
        project_path = project_context.get_project_path()
    
    wb_dir = Path(project_path) / ".novelai" / "worldbuilding"
    wb_dir.mkdir(parents=True, exist_ok=True)
    return wb_dir


def deduplicate_concepts(concepts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    对concepts进行去重
    
    规则：
    1. 按name精确匹配
    2. 保留importance最高的
    3. 合并source_chapters
    """
    by_name: Dict[str, Dict[str, Any]] = {}
    
    for concept in concepts:
        name = concept.get('name', '').strip()
        if not name:
            continue
        
        if name in by_name:
            existing = by_name[name]
            # 保留importance更高的
            if concept.get('importance', 0) > existing.get('importance', 0):
                # 合并source_chapters
                existing_chapters = set(existing.get('source_chapters', []))
                new_chapters = set(concept.get('source_chapters', []))
                concept['source_chapters'] = list(existing_chapters | new_chapters)
                by_name[name] = concept
            else:
                # 只合并source_chapters
                existing_chapters = set(existing.get('source_chapters', []))
                new_chapters = set(concept.get('source_chapters', []))
                existing['source_chapters'] = list(existing_chapters | new_chapters)
        else:
            by_name[name] = concept
    
    result = list(by_name.values())
    
    # 按importance排序
    result.sort(key=lambda x: -x.get('importance', 0))
    
    logger.info(f"📊 去重: {len(concepts)} → {len(result)} 个concepts")
    return result


async def rebuild_worldbuilding(project_path=None) -> int:
    """
    重建worldbuilding（简化方案）
    
    流程：
    1. 从L1聚合concepts
    2. Python去重（按name，保留importance最高）
    3. 直接入库
    4. 生成MD视图
    
    保存文件到 .novelai/worldbuilding/:
    - concepts_raw.json: 去重前的原始数据
    - concepts_final.json: 去重后的最终数据
    - worldbuilding.md: MD视图
    
    Returns:
        插入的concept数量
    """
    from app.services.worldbuilding.aggregator import ConceptAggregator
    from app.services.worldbuilding.db import WorldbuildingDB
    from app.services.worldbuilding.md_generator import generate_worldbuilding_markdown
    
    logger.info("🔄 开始重建Worldbuilding（简化方案）...")
    
    # 获取项目路径
    if project_path is None:
        project_path = project_context.get_project_path()
    
    wb_dir = get_worldbuilding_dir(project_path)
    
    # 1. 聚合L1 concepts（获取原始列表）
    aggregator = ConceptAggregator(project_path)
    raw_concepts = aggregator.collect_all_concepts()  # 直接获取列表，不转MD
    
    if not raw_concepts:
        logger.warning("⚠️ 没有收集到concepts")
        return 0
    
    logger.info(f"📥 收集到 {len(raw_concepts)} 个原始concepts")
    
    # 保存原始数据
    raw_path = wb_dir / "concepts_raw.json"
    with open(raw_path, 'w', encoding='utf-8') as f:
        json.dump(raw_concepts, f, ensure_ascii=False, indent=2)
    logger.info(f"📄 已保存原始数据: {raw_path}")
    
    # 2. Python去重
    final_concepts = deduplicate_concepts(raw_concepts)
    
    # 保存最终数据
    final_path = wb_dir / "concepts_final.json"
    with open(final_path, 'w', encoding='utf-8') as f:
        json.dump(final_concepts, f, ensure_ascii=False, indent=2)
    logger.info(f"📄 已保存最终数据: {final_path}")
    
    # 3. 入库
    db = WorldbuildingDB(project_path)
    db.clear_all()
    count = db.bulk_insert(final_concepts)
    
    # 4. 生成MD视图
    all_concepts = db.get_all()
    md_content = generate_worldbuilding_markdown(all_concepts, project_path)
    
    # 同时保存到worldbuilding目录
    md_path = wb_dir / "worldbuilding.md"
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(md_content)
    
    logger.info(f"✅ Worldbuilding重建完成，共 {count} 个concepts")
    logger.info(f"📂 文件保存在: {wb_dir}")
    return count

"""
MD视图生成器

从SQLite生成worldbuilding.md供Agent查询
"""

from pathlib import Path
from typing import Optional, List, Dict, Any
from collections import defaultdict

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context

logger = get_logger(__name__)


def generate_worldbuilding_markdown(
    concepts: List[Dict[str, Any]],
    project_path: Optional[Path] = None
) -> str:
    """
    从concepts列表生成MD视图
    
    Args:
        concepts: concept列表
        project_path: 项目路径（用于保存文件）
        
    Returns:
        生成的MD字符串
    """
    if project_path is None:
        project_path = project_context.get_project_path()
    
    # 按category分组
    by_category = defaultdict(list)
    for concept in concepts:
        category = concept.get('category', '其他')
        by_category[category].append(concept)
    
    lines = [
        "# 世界观规则设定",
        "",
        f"> 共 {len(concepts)} 个设定项",
        ""
    ]
    
    # 按分类生成
    category_order = ['等级体系', '势力', '世界观', '规则', '其他']
    
    for category in category_order:
        if category not in by_category:
            continue
        
        category_concepts = by_category[category]
        lines.append(f"## {category}")
        lines.append("")
        
        # 构建层级结构
        hierarchy = _build_hierarchy(category_concepts)
        
        for root_name, children in hierarchy.items():
            root = next((c for c in category_concepts if c['name'] == root_name), None)
            if root:
                lines.extend(_format_concept(root, level=0))
                
                # 子节点
                for child in children:
                    lines.extend(_format_concept(child, level=1))
        
        lines.append("")
    
    markdown = '\n'.join(lines)
    
    # 保存到项目目录
    if project_path:
        from app.services.summary.storage_config import StorageConfig
        md_path = StorageConfig.get_worldbuilding_md_path(project_path)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(markdown)
        logger.info(f"📄 已生成worldbuilding.md: {md_path}")
    
    return markdown


def _build_hierarchy(concepts: List[Dict[str, Any]]) -> Dict[str, List[Dict]]:
    """构建层级结构"""
    hierarchy = {}
    children_map = defaultdict(list)
    
    for concept in concepts:
        parent = concept.get('parent_name')
        if parent:
            children_map[parent].append(concept)
        else:
            hierarchy[concept['name']] = []
    
    # 填充子节点
    for name in list(hierarchy.keys()):
        hierarchy[name] = sorted(
            children_map.get(name, []),
            key=lambda x: -x.get('importance', 5)
        )
    
    return hierarchy


def _format_concept(concept: Dict[str, Any], level: int = 0) -> List[str]:
    """格式化单个concept"""
    indent = "  " * level
    prefix = "###" if level == 0 else "####"
    
    lines = [
        f"{indent}{prefix} {concept['name']}",
        f"{indent}- **描述**: {concept.get('description', '无描述')}",
        f"{indent}- **重要性**: {concept.get('importance', 5)}/10",
    ]
    
    source_chapters = concept.get('source_chapters', [])
    if source_chapters:
        if isinstance(source_chapters, str):
            chapters_str = source_chapters
        else:
            chapters_str = ', '.join(map(str, source_chapters[:10]))
            if len(source_chapters) > 10:
                chapters_str += f" 等{len(source_chapters)}章"
        lines.append(f"{indent}- **来源章节**: {chapters_str}")
    
    lines.append("")
    return lines


def get_worldbuilding_markdown(project_path: Optional[Path] = None) -> Optional[str]:
    """
    读取已生成的worldbuilding.md
    
    Args:
        project_path: 项目路径
        
    Returns:
        MD内容，如果不存在返回None
    """
    if project_path is None:
        project_path = project_context.get_project_path()
    
    if not project_path:
        return None
    
    from app.services.summary.storage_config import StorageConfig
    md_path = StorageConfig.get_worldbuilding_md_path(project_path)
    
    if not md_path.exists():
        return None
    
    with open(md_path, 'r', encoding='utf-8') as f:
        return f.read()

"""
层级树数据结构

用于存储等级体系、组织架构等纯层级数据

数据结构：
- HierarchyTree: 树根节点，包含树类型和子节点
- HierarchyNode: 树节点，包含名称、描述、子节点

示例：
{
    "tree_type": "等级体系",
    "name": "武者等级",
    "children": [
        {"name": "战士", "description": "武者初级"},
        {"name": "战将", "description": "武者中级"},
        {"name": "战神", "description": "武者顶级"}
    ]
}
"""

import json
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context

logger = get_logger(__name__)


# ============ 数据模型 ============

class HierarchyNode(BaseModel):
    """层级树节点"""
    name: str = Field(..., description="节点名称")
    description: str = Field(default="", description="节点描述")
    importance: int = Field(default=5, ge=1, le=10, description="重要性")
    source_chapters: List[int] = Field(default_factory=list, description="来源章节")
    children: List["HierarchyNode"] = Field(default_factory=list, description="子节点")


class HierarchyTree(BaseModel):
    """层级树"""
    tree_type: str = Field(..., description="树类型：等级体系/组织架构")
    name: str = Field(..., description="树名称（如：武者等级、极限武馆）")
    description: str = Field(default="", description="树描述")
    root: HierarchyNode = Field(..., description="根节点")
    source_chapters: List[int] = Field(default_factory=list, description="来源章节")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())


# ============ 存储管理 ============

class HierarchyTreeDB:
    """层级树数据库"""
    
    def __init__(self, project_path: Optional[Path] = None):
        self.project_path = Path(project_path) if project_path else project_context.get_project_path()
        if not self.project_path:
            raise ValueError("没有打开的项目")
        
        self.storage_dir = self.project_path / ".novelai" / "worldbuilding"
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.trees_file = self.storage_dir / "hierarchy_trees.json"
        
        self._ensure_file()
    
    def _ensure_file(self):
        """确保存储文件存在"""
        if not self.trees_file.exists():
            self._save_trees([])
    
    def _load_trees(self) -> List[Dict[str, Any]]:
        """加载所有树"""
        try:
            with open(self.trees_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"加载层级树失败: {e}")
            return []
    
    def _save_trees(self, trees: List[Dict[str, Any]]):
        """保存所有树"""
        with open(self.trees_file, 'w', encoding='utf-8') as f:
            json.dump(trees, f, ensure_ascii=False, indent=2)
    
    def add_tree(self, tree: HierarchyTree) -> bool:
        """添加或更新树"""
        trees = self._load_trees()
        tree_dict = tree.model_dump()
        
        # 查找是否已存在
        for i, t in enumerate(trees):
            if t['tree_type'] == tree.tree_type and t['name'] == tree.name:
                trees[i] = tree_dict
                self._save_trees(trees)
                logger.info(f"🔄 更新层级树: {tree.tree_type}/{tree.name}")
                return True
        
        # 新增
        trees.append(tree_dict)
        self._save_trees(trees)
        logger.info(f"✅ 添加层级树: {tree.tree_type}/{tree.name}")
        return True
    
    def get_all(self) -> List[Dict[str, Any]]:
        """获取所有树"""
        return self._load_trees()
    
    def get_by_type(self, tree_type: str) -> List[Dict[str, Any]]:
        """按类型获取树"""
        trees = self._load_trees()
        return [t for t in trees if t['tree_type'] == tree_type]
    
    def get_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """按名称获取树"""
        trees = self._load_trees()
        for t in trees:
            if t['name'] == name:
                return t
        return None
    
    def delete_tree(self, tree_type: str, name: str) -> bool:
        """删除树"""
        trees = self._load_trees()
        original_len = len(trees)
        trees = [t for t in trees if not (t['tree_type'] == tree_type and t['name'] == name)]
        
        if len(trees) < original_len:
            self._save_trees(trees)
            logger.info(f"🗑️ 删除层级树: {tree_type}/{name}")
            return True
        return False
    
    def clear_all(self):
        """清空所有树"""
        self._save_trees([])
        logger.info("🗑️ 已清空所有层级树")


# ============ 辅助函数 ============

def build_tree_from_concepts(
    concepts: List[Dict[str, Any]], 
    tree_type: str,
    root_name: str
) -> Optional[HierarchyTree]:
    """
    从concepts构建层级树
    
    Args:
        concepts: 概念列表（需包含parent_name字段）
        tree_type: 树类型（等级体系/组织架构）
        root_name: 根节点名称
    
    Returns:
        HierarchyTree 或 None
    """
    # 找到根节点
    root_concept = None
    for c in concepts:
        if c.get('name') == root_name:
            root_concept = c
            break
    
    if not root_concept:
        return None
    
    # 递归构建子节点
    def build_children(parent_name: str) -> List[HierarchyNode]:
        children = []
        for c in concepts:
            if c.get('parent_name') == parent_name:
                node = HierarchyNode(
                    name=c['name'],
                    description=c.get('description', ''),
                    importance=c.get('importance', 5),
                    source_chapters=c.get('source_chapters', []),
                    children=build_children(c['name'])
                )
                children.append(node)
        return children
    
    root_node = HierarchyNode(
        name=root_name,
        description=root_concept.get('description', ''),
        importance=root_concept.get('importance', 5),
        source_chapters=root_concept.get('source_chapters', []),
        children=build_children(root_name)
    )
    
    # 合并所有章节来源
    all_chapters = set(root_concept.get('source_chapters', []))
    for c in concepts:
        if c.get('parent_name') == root_name or c.get('name') == root_name:
            all_chapters.update(c.get('source_chapters', []))
    
    return HierarchyTree(
        tree_type=tree_type,
        name=root_name,
        description=root_concept.get('description', ''),
        root=root_node,
        source_chapters=sorted(list(all_chapters))
    )

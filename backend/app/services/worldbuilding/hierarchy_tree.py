"""
层级树数据结构

用于存储等级体系、组织架构等纯层级数据
保存为Markdown格式，便于增量更新和人工编辑

存储位置：.novelai/worldbuilding/hierarchies/
文件格式：{tree_name}.md
"""

from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context

logger = get_logger(__name__)


class HierarchyTreeStore:
    """层级树MD存储"""
    
    def __init__(self, project_path: Optional[Path] = None):
        from app.services.summary.storage_config import StorageConfig
        
        self.project_path = Path(project_path) if project_path else project_context.get_project_path()
        if not self.project_path:
            raise ValueError("没有打开的项目")
        
        self.storage_dir = StorageConfig.get_worldbuilding_hierarchies_dir(self.project_path)
    
    def save_tree(self, tree: Dict[str, Any], layer: str = "L2") -> str:
        """
        保存层级树为Markdown
        
        Args:
            tree: 层级树数据 {tree_type, name, description, root: {name, description, children}}
            layer: 层级标识 (L2/L3/etc)
        
        Returns:
            保存的文件路径
        """
        tree_name = tree.get('name', 'unknown')
        tree_type = tree.get('tree_type', '等级体系')
        
        # 文件名：{tree_name}_{layer}.md
        safe_name = tree_name.replace('/', '_').replace('\\', '_')
        file_path = self.storage_dir / f"{safe_name}.md"
        
        # 生成Markdown内容
        md_content = self._tree_to_markdown(tree, layer)
        
        # 保存文件
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(md_content)
        
        logger.info(f"📝 保存层级树: {file_path}")
        return str(file_path)
    
    def _tree_to_markdown(self, tree: Dict[str, Any], layer: str) -> str:
        """将层级树转换为Markdown格式"""
        lines = []
        
        tree_name = tree.get('name', '未知')
        tree_type = tree.get('tree_type', '等级体系')
        description = tree.get('description', '')
        root = tree.get('root', {})
        
        # 头部
        lines.append(f"# {tree_name}")
        lines.append("")
        lines.append(f"**类型**: {tree_type}")
        lines.append(f"**最后更新层级**: {layer}")
        lines.append(f"**更新时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        lines.append("")
        
        if description:
            lines.append(f"> {description}")
            lines.append("")
        
        # 层级结构
        lines.append("## 层级结构")
        lines.append("")
        
        # 递归生成树形结构
        self._append_node(lines, root, 0)
        
        lines.append("")
        lines.append("---")
        lines.append("")
        lines.append("*此文件由系统自动生成，可手动编辑补充*")
        
        return "\n".join(lines)
    
    def _append_node(self, lines: List[str], node: Dict[str, Any], depth: int):
        """递归添加节点"""
        if not node:
            return
        
        name = node.get('name', '')
        description = node.get('description', '')
        children = node.get('children', [])
        
        # 缩进
        indent = "  " * depth
        
        # 节点行
        if description:
            lines.append(f"{indent}- **{name}**: {description}")
        else:
            lines.append(f"{indent}- **{name}**")
        
        # 子节点
        for child in children:
            self._append_node(lines, child, depth + 1)
    
    def get_all_trees(self) -> List[Dict[str, Any]]:
        """获取所有层级树（文件列表）"""
        trees = []
        for md_file in self.storage_dir.glob("*.md"):
            trees.append({
                "name": md_file.stem,
                "path": str(md_file),
                "modified": datetime.fromtimestamp(md_file.stat().st_mtime).isoformat()
            })
        return trees
    
    def load_tree(self, tree_name: str) -> Optional[str]:
        """加载层级树Markdown内容"""
        safe_name = tree_name.replace('/', '_').replace('\\', '_')
        file_path = self.storage_dir / f"{safe_name}.md"
        
        if not file_path.exists():
            return None
        
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    
    def delete_tree(self, tree_name: str) -> bool:
        """删除层级树"""
        safe_name = tree_name.replace('/', '_').replace('\\', '_')
        file_path = self.storage_dir / f"{safe_name}.md"
        
        if file_path.exists():
            file_path.unlink()
            logger.info(f"🗑️ 删除层级树: {file_path}")
            return True
        return False


def save_l2_hierarchies(hierarchies: List[Dict[str, Any]], project_path: Path = None):
    """
    保存L2提取的层级树
    
    Args:
        hierarchies: L2提取的层级树列表
        project_path: 项目路径
    """
    if not hierarchies:
        return
    
    store = HierarchyTreeStore(project_path)
    
    for tree in hierarchies:
        store.save_tree(tree, layer="L2")
    
    logger.info(f"✅ 保存了 {len(hierarchies)} 个层级树")

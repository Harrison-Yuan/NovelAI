"""
L2剧情弧存储服务
保存L2剧情弧到 ~/.novelai/works/{work_id}/l2_arcs/
使用分组目录：0-99, 100-199, 200-299...
"""

import json
from pathlib import Path
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class L2ArcStore:
    """L2剧情弧存储（使用分组目录）"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        
        # 使用用户主目录的 .novelai 文件夹
        home = Path.home()
        self.base_dir = home / ".novelai" / "works" / work_id
        self.l2_dir = self.base_dir / "l2_arcs"
        
        # 创建基础目录
        self.l2_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"✅ L2剧情弧存储初始化: {self.l2_dir}")
    
    def _get_group_dir(self, start_chapter: int) -> Path:
        """
        获取剧情弧的分组目录
        
        Args:
            start_chapter: 起始章节号
            
        Returns:
            分组目录路径（如 0-99, 100-199）
        """
        group_start = (start_chapter // 100) * 100
        group_end = group_start + 99
        group_name = f"{group_start}-{group_end}"
        
        group_dir = self.l2_dir / group_name
        group_dir.mkdir(parents=True, exist_ok=True)
        
        return group_dir
    
    def save_arc(self, l2_arc: Dict) -> None:
        """
        保存L2剧情弧（使用分组目录）
        
        Args:
            l2_arc: L2剧情弧数据
        """
        try:
            arc_id = l2_arc['arc_id']
            start_chapter = l2_arc['metadata']['start_chapter']
            
            # 获取分组目录
            group_dir = self._get_group_dir(start_chapter)
            
            # 保存文件
            filepath = group_dir / f"{arc_id}.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(l2_arc, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 L2剧情弧已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存L2剧情弧失败: {e}", exc_info=True)
            raise
    
    def get_arc(self, arc_id: str) -> Optional[Dict]:
        """
        获取L2剧情弧
        
        Args:
            arc_id: 剧情弧ID
            
        Returns:
            L2剧情弧数据，如果不存在返回None
        """
        try:
            # 遍历所有分组目录查找
            for group_dir in self.l2_dir.glob("*-*"):
                if not group_dir.is_dir():
                    continue
                
                filepath = group_dir / f"{arc_id}.json"
                if filepath.exists():
                    with open(filepath, 'r', encoding='utf-8') as f:
                        return json.load(f)
            
            return None
                
        except Exception as e:
            logger.error(f"❌ 读取L2剧情弧失败: {e}", exc_info=True)
            return None
    
    def get_all_arcs(self) -> List[Dict]:
        """
        获取所有L2剧情弧（按起始章节排序）
        
        Returns:
            L2剧情弧列表
        """
        try:
            arcs = []
            
            # 遍历所有分组目录
            for group_dir in sorted(self.l2_dir.glob("*-*")):
                if not group_dir.is_dir():
                    continue
                
                # 读取该分组下的所有JSON文件
                for filepath in sorted(group_dir.glob("arc_*.json")):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        arc = json.load(f)
                        arcs.append(arc)
            
            # 按起始章节排序
            arcs.sort(key=lambda x: x['metadata']['start_chapter'])
            
            logger.info(f"📚 读取了{len(arcs)}个L2剧情弧")
            
            return arcs
            
        except Exception as e:
            logger.error(f"❌ 读取L2剧情弧列表失败: {e}", exc_info=True)
            return []
    
    def delete_arc(self, arc_id: str) -> bool:
        """
        删除L2剧情弧
        
        Args:
            arc_id: 剧情弧ID
            
        Returns:
            是否删除成功
        """
        try:
            # 遍历所有分组目录查找并删除
            for group_dir in self.l2_dir.glob("*-*"):
                if not group_dir.is_dir():
                    continue
                
                filepath = group_dir / f"{arc_id}.json"
                if filepath.exists():
                    filepath.unlink()
                    logger.info(f"🗑️  L2剧情弧已删除: {arc_id}")
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"❌ 删除L2剧情弧失败: {e}", exc_info=True)
            return False
    
    def clear_all(self) -> None:
        """清空所有L2剧情弧"""
        try:
            import shutil
            if self.l2_dir.exists():
                shutil.rmtree(self.l2_dir)
                self.l2_dir.mkdir(parents=True, exist_ok=True)
                logger.info(f"🗑️  已清空所有L2剧情弧")
        except Exception as e:
            logger.error(f"❌ 清空L2剧情弧失败: {e}", exc_info=True)

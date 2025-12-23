"""
层级存储服务
L3包含L2，L2包含L1的嵌套目录结构
"""

import json
from pathlib import Path
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class HierarchicalStore:
    """层级存储（嵌套目录结构）"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        
        # 使用用户主目录的 .novelai 文件夹
        home = Path.home()
        self.base_dir = home / ".novelai" / "works" / work_id
        self.base_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"✅ 层级存储初始化: {self.base_dir}")
    
    # ==================== L1 原子单元 ====================
    
    def _get_l1_group_dir(self, section_id: str, chapter_num: int) -> Path:
        """
        获取L1的分组目录
        
        Args:
            section_id: 篇章ID
            chapter_num: 章节号
            
        Returns:
            L1分组目录路径
        """
        group_start = (chapter_num // 10) * 10
        group_end = group_start + 9
        group_name = f"{group_start}-{group_end}"
        
        # L1在L3目录下：l3_sections/{section_id}/l2_arcs/{arc_group}/l1_atomic_units/{chapter_group}/
        # 简化：直接放在section下
        l1_dir = self.base_dir / "l3_sections" / section_id / "l1_atomic_units" / group_name
        l1_dir.mkdir(parents=True, exist_ok=True)
        
        return l1_dir
    
    def save_l1_unit(self, section_id: str, atomic_unit: Dict) -> None:
        """
        保存L1原子单元到L3目录下
        
        Args:
            section_id: 所属篇章ID
            atomic_unit: 原子单元数据
        """
        try:
            unit_id = atomic_unit['unit_id']
            chapter_num = atomic_unit['metadata']['chapter_num']
            
            # 获取分组目录
            group_dir = self._get_l1_group_dir(section_id, chapter_num)
            
            # 保存文件
            filepath = group_dir / f"{unit_id}.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(atomic_unit, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 L1原子单元已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存L1原子单元失败: {e}", exc_info=True)
            raise
    
    def get_l1_units(self, section_id: str) -> List[Dict]:
        """
        获取L3篇章下的所有L1原子单元
        
        Args:
            section_id: 篇章ID
            
        Returns:
            L1原子单元列表
        """
        try:
            units = []
            l1_base = self.base_dir / "l3_sections" / section_id / "l1_atomic_units"
            
            if not l1_base.exists():
                return []
            
            # 遍历所有分组目录
            for group_dir in sorted(l1_base.glob("*-*")):
                if not group_dir.is_dir():
                    continue
                
                # 读取该分组下的所有JSON文件
                for filepath in sorted(group_dir.glob("chapter_*.json")):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        unit = json.load(f)
                        units.append(unit)
            
            # 按章节号排序
            units.sort(key=lambda x: x['metadata']['chapter_num'])
            
            return units
            
        except Exception as e:
            logger.error(f"❌ 读取L1原子单元失败: {e}", exc_info=True)
            return []
    
    # ==================== L2 剧情弧 ====================
    
    def _get_l2_group_dir(self, section_id: str, start_chapter: int) -> Path:
        """
        获取L2的分组目录
        
        Args:
            section_id: 篇章ID
            start_chapter: 起始章节号
            
        Returns:
            L2分组目录路径
        """
        group_start = (start_chapter // 100) * 100
        group_end = group_start + 99
        group_name = f"{group_start}-{group_end}"
        
        # L2在L3目录下：l3_sections/{section_id}/l2_arcs/{arc_group}/
        l2_dir = self.base_dir / "l3_sections" / section_id / "l2_arcs" / group_name
        l2_dir.mkdir(parents=True, exist_ok=True)
        
        return l2_dir
    
    def save_l2_arc(self, section_id: str, l2_arc: Dict) -> None:
        """
        保存L2剧情弧到L3目录下
        
        Args:
            section_id: 所属篇章ID
            l2_arc: L2剧情弧数据
        """
        try:
            arc_id = l2_arc['arc_id']
            start_chapter = l2_arc['metadata']['start_chapter']
            
            # 获取分组目录
            group_dir = self._get_l2_group_dir(section_id, start_chapter)
            
            # 保存文件
            filepath = group_dir / f"{arc_id}.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(l2_arc, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 L2剧情弧已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存L2剧情弧失败: {e}", exc_info=True)
            raise
    
    def get_l2_arcs(self, section_id: str) -> List[Dict]:
        """
        获取L3篇章下的所有L2剧情弧
        
        Args:
            section_id: 篇章ID
            
        Returns:
            L2剧情弧列表
        """
        try:
            arcs = []
            l2_base = self.base_dir / "l3_sections" / section_id / "l2_arcs"
            
            if not l2_base.exists():
                return []
            
            # 遍历所有分组目录
            for group_dir in sorted(l2_base.glob("*-*")):
                if not group_dir.is_dir():
                    continue
                
                # 读取该分组下的所有JSON文件
                for filepath in sorted(group_dir.glob("arc_*.json")):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        arc = json.load(f)
                        arcs.append(arc)
            
            # 按起始章节排序
            arcs.sort(key=lambda x: x['metadata']['start_chapter'])
            
            return arcs
            
        except Exception as e:
            logger.error(f"❌ 读取L2剧情弧失败: {e}", exc_info=True)
            return []
    
    # ==================== L3 篇章 ====================
    
    def save_l3_section(self, l3_section: Dict) -> None:
        """
        保存L3篇章
        
        Args:
            l3_section: L3篇章数据
        """
        try:
            section_id = l3_section['section_id']
            
            # L3目录
            section_dir = self.base_dir / "l3_sections" / section_id
            section_dir.mkdir(parents=True, exist_ok=True)
            
            # 保存L3数据
            filepath = section_dir / f"{section_id}.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(l3_section, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 L3篇章已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存L3篇章失败: {e}", exc_info=True)
            raise
    
    def get_l3_section(self, section_id: str) -> Optional[Dict]:
        """
        获取L3篇章
        
        Args:
            section_id: 篇章ID
            
        Returns:
            L3篇章数据
        """
        try:
            filepath = self.base_dir / "l3_sections" / section_id / f"{section_id}.json"
            
            if not filepath.exists():
                return None
            
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
                
        except Exception as e:
            logger.error(f"❌ 读取L3篇章失败: {e}", exc_info=True)
            return None
    
    def get_all_l3_sections(self) -> List[Dict]:
        """
        获取所有L3篇章
        
        Returns:
            L3篇章列表
        """
        try:
            sections = []
            l3_base = self.base_dir / "l3_sections"
            
            if not l3_base.exists():
                return []
            
            # 遍历所有篇章目录
            for section_dir in sorted(l3_base.glob("section_*")):
                if not section_dir.is_dir():
                    continue
                
                section_id = section_dir.name
                section_file = section_dir / f"{section_id}.json"
                
                if section_file.exists():
                    with open(section_file, 'r', encoding='utf-8') as f:
                        section = json.load(f)
                        sections.append(section)
            
            return sections
            
        except Exception as e:
            logger.error(f"❌ 读取L3篇章列表失败: {e}", exc_info=True)
            return []
    
    # ==================== ROOT 全局索引 ====================
    
    def save_root(self, root_data: Dict) -> None:
        """
        保存ROOT全局索引
        
        Args:
            root_data: ROOT数据
        """
        try:
            filepath = self.base_dir / "root.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(root_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 ROOT全局索引已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存ROOT失败: {e}", exc_info=True)
            raise
    
    def get_root(self) -> Optional[Dict]:
        """
        获取ROOT全局索引
        
        Returns:
            ROOT数据
        """
        try:
            filepath = self.base_dir / "root.json"
            
            if not filepath.exists():
                return None
            
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
                
        except Exception as e:
            logger.error(f"❌ 读取ROOT失败: {e}", exc_info=True)
            return None

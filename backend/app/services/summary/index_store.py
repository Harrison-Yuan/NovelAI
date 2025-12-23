"""
索引存储服务（平铺结构 + 引用关系）
性能最优，无数据冗余
"""

import json
from pathlib import Path
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class IndexStore:
    """索引存储（平铺结构）"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        
        # 使用用户主目录的 .novelai 文件夹
        home = Path.home()
        self.base_dir = home / ".novelai" / "works" / work_id
        
        # 创建各层级目录
        self.l1_dir = self.base_dir / "l1_atomic_units"
        self.l2_dir = self.base_dir / "l2_arcs"
        self.l3_dir = self.base_dir / "l3_sections"
        
        self.l1_dir.mkdir(parents=True, exist_ok=True)
        self.l2_dir.mkdir(parents=True, exist_ok=True)
        self.l3_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"✅ 索引存储初始化: {self.base_dir}")
    
    # ==================== L1 原子单元 ====================
    
    def _get_l1_group_dir(self, chapter_num: int) -> Path:
        """获取L1分组目录（0-9, 10-19...）"""
        group_start = (chapter_num // 10) * 10
        group_end = group_start + 9
        group_name = f"{group_start}-{group_end}"
        
        group_dir = self.l1_dir / group_name
        group_dir.mkdir(parents=True, exist_ok=True)
        
        return group_dir
    
    def save_l1(self, atomic_unit: Dict) -> None:
        """保存L1原子单元"""
        try:
            unit_id = atomic_unit['unit_id']
            chapter_num = atomic_unit['metadata']['chapter_num']
            
            group_dir = self._get_l1_group_dir(chapter_num)
            filepath = group_dir / f"{unit_id}.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(atomic_unit, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 L1已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存L1失败: {e}", exc_info=True)
            raise
    
    def get_l1(self, chapter_num: int) -> Optional[Dict]:
        """获取L1原子单元"""
        try:
            unit_id = f"chapter_{chapter_num:04d}"
            group_dir = self._get_l1_group_dir(chapter_num)
            filepath = group_dir / f"{unit_id}.json"
            
            if not filepath.exists():
                return None
            
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
                
        except Exception as e:
            logger.error(f"❌ 读取L1失败: {e}", exc_info=True)
            return None
    
    def get_all_l1(self) -> List[Dict]:
        """获取所有L1原子单元"""
        try:
            units = []
            
            for group_dir in sorted(self.l1_dir.glob("*-*")):
                if not group_dir.is_dir():
                    continue
                
                for filepath in sorted(group_dir.glob("chapter_*.json")):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        unit = json.load(f)
                        units.append(unit)
            
            units.sort(key=lambda x: x['metadata']['chapter_num'])
            
            logger.info(f"📚 读取了{len(units)}个L1")
            
            return units
            
        except Exception as e:
            logger.error(f"❌ 读取L1列表失败: {e}", exc_info=True)
            return []
    
    def get_l1_range(self, start: int, end: int) -> List[Dict]:
        """获取指定范围的L1"""
        all_units = self.get_all_l1()
        return [
            u for u in all_units
            if start <= u['metadata']['chapter_num'] <= end
        ]
    
    # ==================== L2 剧情弧 ====================
    
    def _get_l2_group_dir(self, start_chapter: int) -> Path:
        """获取L2分组目录（0-99, 100-199...）"""
        group_start = (start_chapter // 100) * 100
        group_end = group_start + 99
        group_name = f"{group_start}-{group_end}"
        
        group_dir = self.l2_dir / group_name
        group_dir.mkdir(parents=True, exist_ok=True)
        
        return group_dir
    
    def save_l2(self, l2_arc: Dict) -> None:
        """保存L2剧情弧"""
        try:
            arc_id = l2_arc['arc_id']
            start_chapter = l2_arc['metadata']['start_chapter']
            
            group_dir = self._get_l2_group_dir(start_chapter)
            filepath = group_dir / f"{arc_id}.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(l2_arc, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 L2已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存L2失败: {e}", exc_info=True)
            raise
    
    def get_l2(self, arc_id: str) -> Optional[Dict]:
        """获取L2剧情弧"""
        try:
            for group_dir in self.l2_dir.glob("*-*"):
                if not group_dir.is_dir():
                    continue
                
                filepath = group_dir / f"{arc_id}.json"
                if filepath.exists():
                    with open(filepath, 'r', encoding='utf-8') as f:
                        return json.load(f)
            
            return None
                
        except Exception as e:
            logger.error(f"❌ 读取L2失败: {e}", exc_info=True)
            return None
    
    def get_all_l2(self) -> List[Dict]:
        """获取所有L2剧情弧"""
        try:
            arcs = []
            
            for group_dir in sorted(self.l2_dir.glob("*-*")):
                if not group_dir.is_dir():
                    continue
                
                for filepath in sorted(group_dir.glob("arc_*.json")):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        arc = json.load(f)
                        arcs.append(arc)
            
            arcs.sort(key=lambda x: x['metadata']['start_chapter'])
            
            logger.info(f"📚 读取了{len(arcs)}个L2")
            
            return arcs
            
        except Exception as e:
            logger.error(f"❌ 读取L2列表失败: {e}", exc_info=True)
            return []
    
    # ==================== L3 篇章 ====================
    
    def save_l3(self, l3_section: Dict) -> None:
        """保存L3篇章"""
        try:
            section_id = l3_section['section_id']
            filepath = self.l3_dir / f"{section_id}.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(l3_section, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 L3已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存L3失败: {e}", exc_info=True)
            raise
    
    def get_l3(self, section_id: str) -> Optional[Dict]:
        """获取L3篇章"""
        try:
            filepath = self.l3_dir / f"{section_id}.json"
            
            if not filepath.exists():
                return None
            
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
                
        except Exception as e:
            logger.error(f"❌ 读取L3失败: {e}", exc_info=True)
            return None
    
    def get_all_l3(self) -> List[Dict]:
        """获取所有L3篇章"""
        try:
            sections = []
            
            for filepath in sorted(self.l3_dir.glob("section_*.json")):
                with open(filepath, 'r', encoding='utf-8') as f:
                    section = json.load(f)
                    sections.append(section)
            
            return sections
            
        except Exception as e:
            logger.error(f"❌ 读取L3列表失败: {e}", exc_info=True)
            return []
    
    # ==================== ROOT 全局索引 ====================
    
    def save_root(self, root_data: Dict) -> None:
        """保存ROOT全局索引"""
        try:
            filepath = self.base_dir / "root.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(root_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 ROOT已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存ROOT失败: {e}", exc_info=True)
            raise
    
    def get_root(self) -> Optional[Dict]:
        """获取ROOT全局索引"""
        try:
            filepath = self.base_dir / "root.json"
            
            if not filepath.exists():
                return None
            
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
                
        except Exception as e:
            logger.error(f"❌ 读取ROOT失败: {e}", exc_info=True)
            return None

"""
原子单元存储服务
保存L1原子单元到 ~/.novelai/works/{work_id}/l1_atomic_units/
使用分组目录：0-9, 10-19, 20-29...
"""

import json
from pathlib import Path
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class AtomicUnitStore:
    """原子单元存储（保存到用户主目录，使用分组目录）"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        
        # 使用用户主目录的 .novelai 文件夹
        home = Path.home()
        self.base_dir = home / ".novelai" / "works" / work_id
        self.l1_dir = self.base_dir / "l1_atomic_units"
        
        # 创建基础目录
        self.l1_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"✅ 原子单元存储初始化: {self.l1_dir}")
    
    def _get_group_dir(self, chapter_num: int) -> Path:
        """
        获取章节的分组目录
        
        Args:
            chapter_num: 章节号
            
        Returns:
            分组目录路径（如 0-9, 10-19）
        """
        group_start = (chapter_num // 10) * 10
        group_end = group_start + 9
        group_name = f"{group_start}-{group_end}"
        
        group_dir = self.l1_dir / group_name
        group_dir.mkdir(parents=True, exist_ok=True)
        
        return group_dir
    
    def save_atomic_unit(self, atomic_unit: Dict) -> None:
        """
        保存L1原子单元（使用分组目录）
        
        Args:
            atomic_unit: 原子单元数据
        """
        try:
            unit_id = atomic_unit['unit_id']
            chapter_num = atomic_unit['metadata']['chapter_num']
            
            # 获取分组目录
            group_dir = self._get_group_dir(chapter_num)
            
            # 保存文件
            filepath = group_dir / f"{unit_id}.json"
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(atomic_unit, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 原子单元已保存: {filepath}")
            
        except Exception as e:
            logger.error(f"❌ 保存原子单元失败: {e}", exc_info=True)
            raise
    
    def get_atomic_unit(self, chapter_num: int) -> Optional[Dict]:
        """
        获取L1原子单元
        
        Args:
            chapter_num: 章节号
            
        Returns:
            原子单元数据，如果不存在返回None
        """
        try:
            unit_id = f"chapter_{chapter_num:04d}"
            group_dir = self._get_group_dir(chapter_num)
            filepath = group_dir / f"{unit_id}.json"
            
            if not filepath.exists():
                return None
            
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
                
        except Exception as e:
            logger.error(f"❌ 读取原子单元失败: {e}", exc_info=True)
            return None
    
    def get_all_atomic_units(self) -> List[Dict]:
        """
        获取所有L1原子单元（按章节顺序）
        
        Returns:
            原子单元列表
        """
        try:
            units = []
            
            # 遍历所有分组目录
            for group_dir in sorted(self.l1_dir.glob("*-*")):
                if not group_dir.is_dir():
                    continue
                
                # 读取该分组下的所有JSON文件
                for filepath in sorted(group_dir.glob("chapter_*.json")):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        unit = json.load(f)
                        units.append(unit)
            
            # 按章节号排序
            units.sort(key=lambda x: x['metadata']['chapter_num'])
            
            logger.info(f"📚 读取了{len(units)}个原子单元")
            
            return units
            
        except Exception as e:
            logger.error(f"❌ 读取原子单元列表失败: {e}", exc_info=True)
            return []
    
    def get_units_in_range(self, start_chapter: int, end_chapter: int) -> List[Dict]:
        """
        获取指定范围的原子单元
        
        Args:
            start_chapter: 起始章节号
            end_chapter: 结束章节号
            
        Returns:
            原子单元列表
        """
        all_units = self.get_all_atomic_units()
        return [
            u for u in all_units
            if start_chapter <= u['metadata']['chapter_num'] <= end_chapter
        ]
    
    def delete_atomic_unit(self, chapter_num: int) -> bool:
        """
        删除L1原子单元
        
        Args:
            chapter_num: 章节号
            
        Returns:
            是否删除成功
        """
        try:
            unit_id = f"chapter_{chapter_num:04d}"
            group_dir = self._get_group_dir(chapter_num)
            filepath = group_dir / f"{unit_id}.json"
            
            if filepath.exists():
                filepath.unlink()
                logger.info(f"🗑️  原子单元已删除: {unit_id}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"❌ 删除原子单元失败: {e}", exc_info=True)
            return False
    
    def clear_all(self) -> None:
        """清空所有原子单元"""
        try:
            import shutil
            if self.l1_dir.exists():
                shutil.rmtree(self.l1_dir)
                self.l1_dir.mkdir(parents=True, exist_ok=True)
                logger.info(f"🗑️  已清空所有原子单元")
        except Exception as e:
            logger.error(f"❌ 清空原子单元失败: {e}", exc_info=True)

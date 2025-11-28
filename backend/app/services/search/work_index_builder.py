"""
作品索引构建服务
在创建作品时自动构建作品级索引
"""

import json
from typing import Dict, Any
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.models import Work, WorkWorldBuilding, WorkConflictSystem, Character, Volume, Chapter

logger = get_logger(__name__)


class WorkIndexBuilder:
    """作品索引构建器"""
    
    def __init__(self):
        pass
    
    async def build_work_index(
        self,
        db: Session,
        work_id: str,
        user_id: int
    ) -> Dict[str, Any]:
        """
        构建作品级索引
        
        在创建作品时调用，生成作品的完整索引结构
        类似 Cursor 在打开项目时构建项目索引
        """
        try:
            logger.info(f"开始构建作品索引: work_id={work_id}")
            
            # 1. 获取作品基本信息
            work = db.query(Work).filter(
                Work.id == work_id,
                Work.user_id == user_id
            ).first()
            
            if not work:
                logger.error(f"作品不存在: work_id={work_id}")
                return {}
            
            # 2. 构建作品级索引
            work_index = {
                "work_id": work.id,
                "work_name": work.work_name,
                "novel_genre": work.novel_genre,
                "writing_style": work.writing_style,
                
                # 核心元数据
                "core_metadata": {
                    "core_selling_point": work.core_selling_point or "",
                    "target_audience": work.target_audience or "",
                    "protagonist_archetype": work.protagonist_archetype or "",
                    "core_theme": work.core_theme or "",
                    "total_word_count": 0,  # 初始为0
                    "total_chapters": 0,    # 初始为0
                    "total_volumes": 0,     # 初始为0
                    "total_characters": 0   # 初始为0
                },
                
                # 世界观架构（对应"设定"模块）
                "worldbuilding_summary": self._extract_worldbuilding(db, work_id, user_id),
                
                # 矛盾体系
                "conflict_system": self._extract_conflict_system(db, work_id, user_id),
                
                # 角色关系网（初始为空）
                "character_network": {
                    "protagonist": None,
                    "main_characters": [],
                    "total_characters": 0
                },
                
                # 大纲结构（初始为空）
                "outline_structure": {
                    "volumes": []
                },
                
                # 索引元数据
                "indexed_at": datetime.now().isoformat(),
                "index_version": "1.0",
                "index_status": "initialized"
            }
            
            # 3. 保存索引到扩展字段
            work.basic_info_extra = work.basic_info_extra or {}
            work.basic_info_extra['work_index'] = work_index
            db.commit()
            
            logger.info(f"作品索引构建完成: work_id={work_id}")
            
            return work_index
            
        except Exception as e:
            logger.error(f"构建作品索引失败: {e}")
            return {}
    
    def _extract_worldbuilding(
        self,
        db: Session,
        work_id: str,
        user_id: int
    ) -> Dict[str, Any]:
        """提取世界观信息"""
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work_id,
            WorkWorldBuilding.user_id == user_id
        ).first()
        
        if not worldbuilding:
            return {
                "environment_setting": "",
                "social_structure": "",
                "rule_system": "",
                "historical_background": "",
                "extra": {}
            }
        
        return {
            "environment_setting": worldbuilding.environment_setting or "",
            "social_structure": worldbuilding.social_structure or "",
            "rule_system": worldbuilding.rule_system or "",
            "historical_background": worldbuilding.historical_background or "",
            "extra": worldbuilding.worldbuilding_extra or {}
        }
    
    def _extract_conflict_system(
        self,
        db: Session,
        work_id: str,
        user_id: int
    ) -> Dict[str, Any]:
        """提取矛盾体系"""
        conflict_system = db.query(WorkConflictSystem).filter(
            WorkConflictSystem.work_id == work_id,
            WorkConflictSystem.user_id == user_id
        ).first()
        
        if not conflict_system:
            return {
                "core_conflict": "",
                "core_conflict_theme": "",
                "main_plot_conflicts": [],
                "episodic_conflicts": [],
                "internal_conflicts": []
            }
        
        return {
            "core_conflict": conflict_system.core_conflict or "",
            "core_conflict_theme": conflict_system.core_conflict_theme or "",
            "main_plot_conflicts": conflict_system.main_plot_conflicts or [],
            "episodic_conflicts": conflict_system.episodic_conflicts or [],
            "internal_conflicts": conflict_system.internal_conflicts or []
        }
    
    async def update_work_index(
        self,
        db: Session,
        work_id: str,
        user_id: int
    ) -> Dict[str, Any]:
        """
        更新作品索引
        
        在作品内容变更时调用（如添加章节、角色等）
        类似 Cursor 的增量索引更新
        """
        try:
            logger.info(f"更新作品索引: work_id={work_id}")
            
            work = db.query(Work).filter(
                Work.id == work_id,
                Work.user_id == user_id
            ).first()
            
            if not work:
                return {}
            
            # 获取现有索引
            work_index = work.basic_info_extra.get('work_index', {}) if work.basic_info_extra else {}
            
            # 更新统计信息
            volumes = db.query(Volume).filter(
                Volume.work_id == work_id,
                Volume.user_id == user_id
            ).all()
            
            chapters = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user_id
            ).all()
            
            characters = db.query(Character).filter(
                Character.work_id == work_id,
                Character.user_id == user_id
            ).all()
            
            total_word_count = sum(ch.word_count or 0 for ch in chapters)
            
            # 更新核心元数据
            if 'core_metadata' not in work_index:
                work_index['core_metadata'] = {}
            
            work_index['core_metadata'].update({
                "total_word_count": total_word_count,
                "total_chapters": len(chapters),
                "total_volumes": len(volumes),
                "total_characters": len(characters)
            })
            
            # 更新角色关系网
            protagonist = next(
                (c for c in characters if c.character_relationship == "Protagonist"),
                None
            )
            
            work_index['character_network'] = {
                "protagonist": {
                    "id": protagonist.id if protagonist else None,
                    "name": protagonist.name if protagonist else ""
                },
                "main_characters": [
                    {"id": c.id, "name": c.name, "relationship": c.character_relationship}
                    for c in characters[:5]
                ],
                "total_characters": len(characters)
            }
            
            # 更新大纲结构
            work_index['outline_structure'] = {
                "volumes": [
                    {
                        "volume_id": vol.id,
                        "title": vol.title,
                        "order": vol.order,
                        "chapters_count": len([ch for ch in chapters if ch.volume_id == vol.id])
                    }
                    for vol in sorted(volumes, key=lambda v: v.order)
                ]
            }
            
            # 更新索引元数据
            work_index['indexed_at'] = datetime.now().isoformat()
            work_index['index_status'] = 'updated'
            
            # 保存更新
            work.basic_info_extra = work.basic_info_extra or {}
            work.basic_info_extra['work_index'] = work_index
            db.commit()
            
            logger.info(f"作品索引更新完成: work_id={work_id}")
            
            return work_index
            
        except Exception as e:
            logger.error(f"更新作品索引失败: {e}")
            return {}


# 全局单例
_work_index_builder = None


async def get_work_index_builder() -> WorkIndexBuilder:
    """获取作品索引构建器单例"""
    global _work_index_builder
    if _work_index_builder is None:
        _work_index_builder = WorkIndexBuilder()
    return _work_index_builder

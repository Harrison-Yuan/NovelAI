import json
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.core.logging_config import get_logger
from ..models import WorkConflictSystem, Work
from ..schemas.conflict_system import (
    ConflictSystemCreate,
    ConflictSystemUpdate,
    ConflictSystemResponse,
    SimplifiedConflictData,
    ConflictAnalysisResult
)

logger = get_logger(__name__)

class ConflictSystemService:
    def __init__(self, db: Session):
        self.db = db
    
    def get_work_conflict_system(self, user_id: int, work_id: str) -> Optional[WorkConflictSystem]:
        """获取指定作品的矛盾体系"""
        # 首先验证用户对作品的访问权限
        work = self.db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        if not work:
            return None
            
        return self.db.query(WorkConflictSystem).filter(
            WorkConflictSystem.work_id == work_id
        ).first()
    
    def create_conflict_system(self, user_id: int, conflict_data: ConflictSystemCreate) -> WorkConflictSystem:
        """创建矛盾体系"""
        # 验证用户对作品的访问权限
        work = self.db.query(Work).filter(
            Work.id == conflict_data.work_id,
            Work.user_id == user_id
        ).first()
        
        if not work:
            raise ValueError("作品不存在或无权限访问")
        
        # 检查是否已存在矛盾体系
        existing = self.db.query(WorkConflictSystem).filter(
            WorkConflictSystem.work_id == conflict_data.work_id
        ).first()
        
        if existing:
            raise ValueError("该作品已存在矛盾体系")
        
        # 创建新的矛盾体系
        db_conflict_system = WorkConflictSystem(
            work_id=conflict_data.work_id,
            core_conflict=conflict_data.core_conflict.dict() if conflict_data.core_conflict else None,
            main_plot_conflicts=[
                conflict.dict() for conflict in conflict_data.main_plot_conflicts
            ] if conflict_data.main_plot_conflicts else [],
            episodic_conflicts=[
                conflict.dict() for conflict in conflict_data.episodic_conflicts
            ] if conflict_data.episodic_conflicts else [],
            internal_conflicts=[
                conflict.dict() for conflict in conflict_data.internal_conflicts
            ] if conflict_data.internal_conflicts else [],
            story_structure_conflicts=[
                conflict.dict() for conflict in conflict_data.story_structure_conflicts
            ] if conflict_data.story_structure_conflicts else [],
            conflict_distribution_strategy=conflict_data.conflict_distribution_strategy.dict() if conflict_data.conflict_distribution_strategy else None,
            extended_fields=conflict_data.extended_fields or {},
            metadata=conflict_data.metadata or {}
        )
        
        self.db.add(db_conflict_system)
        self.db.commit()
        self.db.refresh(db_conflict_system)
        
        return db_conflict_system
    
    def update_conflict_system(self, user_id: int, work_id: str, conflict_data: ConflictSystemUpdate) -> Optional[WorkConflictSystem]:
        """更新矛盾体系"""
        conflict_system = self.get_work_conflict_system(user_id, work_id)
        
        if not conflict_system:
            return None
        
        # 更新字段
        if conflict_data.core_conflict is not None:
            conflict_system.core_conflict = conflict_data.core_conflict.dict() if conflict_data.core_conflict else None
        
        if conflict_data.main_plot_conflicts is not None:
            conflict_system.main_plot_conflicts = [
                conflict.dict() for conflict in conflict_data.main_plot_conflicts
            ] if conflict_data.main_plot_conflicts else []
        
        if conflict_data.episodic_conflicts is not None:
            conflict_system.episodic_conflicts = [
                conflict.dict() for conflict in conflict_data.episodic_conflicts
            ] if conflict_data.episodic_conflicts else []
        
        if conflict_data.internal_conflicts is not None:
            conflict_system.internal_conflicts = [
                conflict.dict() for conflict in conflict_data.internal_conflicts
            ] if conflict_data.internal_conflicts else []
        
        if conflict_data.story_structure_conflicts is not None:
            conflict_system.story_structure_conflicts = [
                conflict.dict() for conflict in conflict_data.story_structure_conflicts
            ] if conflict_data.story_structure_conflicts else []
        
        if conflict_data.conflict_distribution_strategy is not None:
            conflict_system.conflict_distribution_strategy = conflict_data.conflict_distribution_strategy.dict() if conflict_data.conflict_distribution_strategy else None
        
        if conflict_data.extended_fields is not None:
            conflict_system.extended_fields = conflict_data.extended_fields
        
        if conflict_data.metadata is not None:
            conflict_system.metadata = conflict_data.metadata
        
        self.db.commit()
        self.db.refresh(conflict_system)
        
        return conflict_system
    
    def delete_conflict_system(self, user_id: int, work_id: str) -> bool:
        """删除矛盾体系"""
        conflict_system = self.get_work_conflict_system(user_id, work_id)
        
        if conflict_system:
            self.db.delete(conflict_system)
            self.db.commit()
            return True
        
        return False
    
    def save_simplified_conflict_data(self, user_id: int, work_id: str, conflict_data: SimplifiedConflictData) -> WorkConflictSystem:
        """保存简化的矛盾体系数据（用于前端快速保存）"""
        # 验证用户对作品的访问权限
        work = self.db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        if not work:
            raise ValueError("作品不存在或无权限访问")
        
        # 查找现有的矛盾体系
        existing = self.db.query(WorkConflictSystem).filter(
            WorkConflictSystem.work_id == work_id
        ).first()
        
        if existing:
            # 更新现有数据
            existing.core_conflict = conflict_data.core_conflict
            existing.main_plot_conflicts = conflict_data.main_plot_conflicts or []
            existing.episodic_conflicts = conflict_data.episodic_conflicts or []
            existing.internal_conflicts = conflict_data.internal_conflicts or []
            existing.story_structure_conflicts = conflict_data.story_structure_conflicts or []
            existing.conflict_distribution_strategy = conflict_data.conflict_distribution_strategy
            existing.extended_fields = conflict_data.extended_fields or {}
            
            # 更新元数据
            if not existing.metadata:
                existing.metadata = {}
            existing.metadata.update({
                "last_updated_by": "simplified_save",
                "version": existing.metadata.get("version", 0) + 1
            })
            
            self.db.commit()
            self.db.refresh(existing)
            return existing
        else:
            # 创建新的矛盾体系
            new_conflict_system = WorkConflictSystem(
                work_id=work_id,
                core_conflict=conflict_data.core_conflict,
                main_plot_conflicts=conflict_data.main_plot_conflicts or [],
                episodic_conflicts=conflict_data.episodic_conflicts or [],
                internal_conflicts=conflict_data.internal_conflicts or [],
                story_structure_conflicts=conflict_data.story_structure_conflicts or [],
                conflict_distribution_strategy=conflict_data.conflict_distribution_strategy,
                extended_fields=conflict_data.extended_fields or {},
                metadata={
                    "created_by": "simplified_save",
                    "version": 1
                }
            )
            
            self.db.add(new_conflict_system)
            self.db.commit()
            self.db.refresh(new_conflict_system)
            return new_conflict_system
    
    def get_simplified_conflict_data(self, user_id: int, work_id: str) -> Optional[SimplifiedConflictData]:
        """获取简化的矛盾体系数据（用于前端显示）"""
        conflict_system = self.get_work_conflict_system(user_id, work_id)
        
        if not conflict_system:
            return None
        
        return SimplifiedConflictData(
            core_conflict=conflict_system.core_conflict,
            main_plot_conflicts=conflict_system.main_plot_conflicts,
            episodic_conflicts=conflict_system.episodic_conflicts,
            internal_conflicts=conflict_system.internal_conflicts,
            story_structure_conflicts=conflict_system.story_structure_conflicts,
            conflict_distribution_strategy=conflict_system.conflict_distribution_strategy,
            extended_fields=conflict_system.extended_fields
        )
    
    def analyze_conflicts(self, user_id: int, work_id: str) -> ConflictAnalysisResult:
        """分析矛盾体系的完整性和合理性"""
        conflict_system = self.get_work_conflict_system(user_id, work_id)
        
        if not conflict_system:
            return ConflictAnalysisResult(
                completeness_score=0,
                balance_score=0,
                suggestions=["尚未创建矛盾体系"],
                warnings=["请先创建矛盾体系"],
                strengths=[],
                weaknesses=["缺少矛盾体系"]
            )
        
        # 分析完整性
        completeness_score = 0
        suggestions = []
        warnings = []
        strengths = []
        weaknesses = []
        
        # 检查核心冲突
        if conflict_system.core_conflict:
            completeness_score += 30
            strengths.append("已定义核心冲突")
        else:
            warnings.append("缺少核心冲突定义")
            suggestions.append("建议定义明确的核心冲突")
        
        # 检查主线冲突
        if conflict_system.main_plot_conflicts:
            completeness_score += 25
            strengths.append(f"已定义{len(conflict_system.main_plot_conflicts)}个主线冲突")
        else:
            warnings.append("缺少主线冲突")
            suggestions.append("建议添加2-4个主线冲突")
        
        # 检查情景冲突
        if conflict_system.episodic_conflicts:
            completeness_score += 20
            strengths.append(f"已定义{len(conflict_system.episodic_conflicts)}个情景冲突")
        else:
            suggestions.append("可以添加一些情景冲突来丰富故事")
        
        # 检查内在冲突
        if conflict_system.internal_conflicts:
            completeness_score += 15
            strengths.append(f"已定义{len(conflict_system.internal_conflicts)}个内在冲突")
        else:
            suggestions.append("建议添加角色内在冲突来增加深度")
        
        # 检查故事结构冲突
        if conflict_system.story_structure_conflicts:
            completeness_score += 10
            strengths.append("已设置故事结构中的冲突分布")
        else:
            suggestions.append("建议在故事结构中合理分布冲突")
        
        # 分析平衡性
        balance_score = self._calculate_balance_score(conflict_system)
        
        return ConflictAnalysisResult(
            completeness_score=min(completeness_score, 100),
            balance_score=balance_score,
            suggestions=suggestions,
            warnings=warnings,
            strengths=strengths,
            weaknesses=weaknesses
        )
    
    def _calculate_balance_score(self, conflict_system: WorkConflictSystem) -> int:
        """计算矛盾体系的平衡性得分"""
        score = 0
        
        # 检查冲突类型的多样性
        conflict_types = 0
        if conflict_system.core_conflict:
            conflict_types += 1
        if conflict_system.main_plot_conflicts:
            conflict_types += 1
        if conflict_system.episodic_conflicts:
            conflict_types += 1
        if conflict_system.internal_conflicts:
            conflict_types += 1
        
        # 多样性得分（最高40分）
        score += min(conflict_types * 10, 40)
        
        # 数量平衡性得分（最高30分）
        total_conflicts = (
            len(conflict_system.main_plot_conflicts or []) +
            len(conflict_system.episodic_conflicts or []) +
            len(conflict_system.internal_conflicts or [])
        )
        
        if 3 <= total_conflicts <= 8:
            score += 30  # 理想数量
        elif 1 <= total_conflicts <= 10:
            score += 20  # 可接受数量
        elif total_conflicts > 0:
            score += 10  # 有冲突但数量不理想
        
        # 分布策略得分（最高30分）
        if conflict_system.conflict_distribution_strategy:
            score += 30
        
        return min(score, 100)
    
    def get_conflict_summary_for_outline(self, user_id: int, work_id: str) -> Optional[Dict[str, Any]]:
        """获取用于大纲生成的矛盾体系摘要"""
        conflict_system = self.get_work_conflict_system(user_id, work_id)
        
        if not conflict_system:
            return None
        
        summary = {
            "has_conflict_system": True,
            "core_conflict": conflict_system.core_conflict,
            "main_conflicts_count": len(conflict_system.main_plot_conflicts or []),
            "episodic_conflicts_count": len(conflict_system.episodic_conflicts or []),
            "internal_conflicts_count": len(conflict_system.internal_conflicts or []),
            "main_plot_conflicts": conflict_system.main_plot_conflicts[:3] if conflict_system.main_plot_conflicts else [],  # 只取前3个
            "distribution_strategy": conflict_system.conflict_distribution_strategy
        }
        
        return summary
"""
NST 验证器

验证 NST 结构的完整性和正确性
"""

from typing import List, Dict, Any
from .schema import NSTStructure


class ValidationError(Exception):
    """验证错误"""
    pass


class NSTValidator:
    """NST 验证器"""
    
    def validate(self, nst: NSTStructure, strict: bool = False) -> bool:
        """
        验证 NST 结构
        
        Args:
            nst: NST 结构
            strict: 是否严格模式
                - False: 只检查必需字段
                - True: 检查所有字段和数据质量
        
        Returns:
            是否有效
        
        Raises:
            ValidationError: 验证失败时抛出
        """
        
        errors = []
        
        # 检查必需字段
        errors.extend(self._validate_required_fields(nst))
        
        if strict:
            # 检查数据质量
            errors.extend(self._validate_data_quality(nst))
        
        if errors:
            raise ValidationError("\n".join(errors))
        
        return True
    
    def _validate_required_fields(self, nst: NSTStructure) -> List[str]:
        """验证必需字段"""
        errors = []
        
        # 叙事层
        nl = nst.narrative_layer
        if not nl.plot_point:
            errors.append("叙事层缺少 plot_point")
        if not nl.conflict:
            errors.append("叙事层缺少 conflict")
        if not nl.progression:
            errors.append("叙事层缺少 progression")
        
        # 故事层
        sl = nst.story_layer
        if not sl.scene:
            errors.append("故事层缺少 scene")
        if not sl.characters:
            errors.append("故事层缺少 characters")
        if not sl.location:
            errors.append("故事层缺少 location")
        if not sl.time:
            errors.append("故事层缺少 time")
        if not sl.atmosphere:
            errors.append("故事层缺少 atmosphere")
        
        # 文本层（枚举类型自动验证）
        
        # 摘要和关键词
        if not nst.summary:
            errors.append("缺少 summary")
        if not nst.keywords:
            errors.append("缺少 keywords")
        
        return errors
    
    def _validate_data_quality(self, nst: NSTStructure) -> List[str]:
        """验证数据质量"""
        errors = []
        
        # 摘要长度
        if len(nst.summary) > 200:
            errors.append(f"摘要过长（{len(nst.summary)}字），建议不超过200字")
        if len(nst.summary) < 20:
            errors.append(f"摘要过短（{len(nst.summary)}字），建议至少20字")
        
        # 关键词数量
        if len(nst.keywords) < 3:
            errors.append(f"关键词过少（{len(nst.keywords)}个），建议至少3个")
        if len(nst.keywords) > 10:
            errors.append(f"关键词过多（{len(nst.keywords)}个），建议不超过10个")
        
        # 人物数量
        if len(nst.story_layer.characters) > 10:
            errors.append(f"出场人物过多（{len(nst.story_layer.characters)}个），建议不超过10个")
        
        # 关键元素数量
        ke = nst.key_elements
        if len(ke.events) > 10:
            errors.append(f"关键事件过多（{len(ke.events)}个），建议不超过10个")
        
        return errors
    
    def get_completeness_score(self, nst: NSTStructure) -> float:
        """
        计算完整性评分（0-1）
        
        Returns:
            完整性评分
        """
        
        score = 0.0
        total = 0
        
        # 叙事层（权重 30%）
        nl = nst.narrative_layer
        if nl.plot_point: score += 0.1
        if nl.conflict: score += 0.1
        if nl.turning_point: score += 0.05
        if nl.progression: score += 0.05
        
        # 故事层（权重 30%）
        sl = nst.story_layer
        if sl.scene: score += 0.05
        if sl.characters: score += 0.1
        if sl.location: score += 0.05
        if sl.time: score += 0.05
        if sl.atmosphere: score += 0.05
        
        # 文本层（权重 10%）
        score += 0.1  # 枚举类型必填
        
        # 关键元素（权重 20%）
        ke = nst.key_elements
        if ke.characters: score += 0.05
        if ke.locations: score += 0.02
        if ke.events: score += 0.05
        if ke.emotions: score += 0.02
        if ke.objects: score += 0.02
        if ke.foreshadowing: score += 0.02
        if ke.themes: score += 0.02
        
        # 摘要和关键词（权重 10%）
        if nst.summary: score += 0.05
        if nst.keywords: score += 0.05
        
        return min(score, 1.0)
    
    def get_quality_report(self, nst: NSTStructure) -> Dict[str, Any]:
        """
        生成质量报告
        
        Returns:
            {
                "valid": bool,
                "completeness": float,
                "errors": List[str],
                "warnings": List[str],
                "suggestions": List[str]
            }
        """
        
        errors = []
        warnings = []
        suggestions = []
        
        # 必需字段检查
        try:
            self._validate_required_fields(nst)
        except ValidationError as e:
            errors.append(str(e))
        
        # 数据质量检查
        quality_issues = self._validate_data_quality(nst)
        warnings.extend(quality_issues)
        
        # 完整性评分
        completeness = self.get_completeness_score(nst)
        
        # 建议
        if completeness < 0.7:
            suggestions.append("建议补充更多关键元素信息")
        if not nst.narrative_layer.turning_point:
            suggestions.append("建议添加转折点信息")
        if not nst.key_elements.foreshadowing:
            suggestions.append("建议添加伏笔信息（如果有）")
        if not nst.key_elements.themes:
            suggestions.append("建议添加主题信息")
        
        return {
            "valid": len(errors) == 0,
            "completeness": completeness,
            "errors": errors,
            "warnings": warnings,
            "suggestions": suggestions
        }


# 便捷函数
def validate(nst: NSTStructure, strict: bool = False) -> bool:
    """
    验证 NST 结构（便捷函数）
    
    Args:
        nst: NST 结构
        strict: 是否严格模式
    
    Returns:
        是否有效
    """
    validator = NSTValidator()
    return validator.validate(nst, strict)


def get_quality_report(nst: NSTStructure) -> Dict[str, Any]:
    """
    生成质量报告（便捷函数）
    
    Args:
        nst: NST 结构
    
    Returns:
        质量报告
    """
    validator = NSTValidator()
    return validator.get_quality_report(nst)

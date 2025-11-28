"""
内容质量检查引擎

参考Cursor的多层次验证机制，实现小说创作的质量保证体系。

核心功能：
1. 多维度质量检查（大纲、矛盾、角色、世界观、逻辑、规范）
2. 问题分级（严重/警告/提示）
3. 生成质量报告
"""

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum
import asyncio

from app.models import Chapter

logger = logging.getLogger(__name__)


class IssueSeverity(str, Enum):
    """问题严重程度"""
    CRITICAL = "critical"  # 严重问题，必须修复
    WARNING = "warning"    # 警告问题，建议修复
    INFO = "info"          # 提示信息，可选修复


@dataclass
class Issue:
    """质量问题"""
    type: str  # 问题类型
    severity: IssueSeverity  # 严重程度
    description: str  # 问题描述
    detail: str  # 详细信息
    suggestion: str  # 修复建议
    location: Optional[str] = None  # 问题位置


@dataclass
class CheckResult:
    """检查结果"""
    checker_name: str
    issues: List[Issue]
    check_time: float = 0.0


@dataclass
class QualityReport:
    """质量报告"""
    overall_score: float  # 总体评分（0-100）
    critical_issues: List[Issue]
    warning_issues: List[Issue]
    info_issues: List[Issue]
    check_results: List[CheckResult]
    
    @property
    def has_critical_issues(self) -> bool:
        """是否有严重问题"""
        return len(self.critical_issues) > 0
    
    @property
    def total_issues(self) -> int:
        """总问题数"""
        return len(self.critical_issues) + len(self.warning_issues) + len(self.info_issues)


@dataclass
class CreationContext:
    """创作上下文"""
    work_id: str
    user_id: int
    chapter_number: int
    
    # 可选的上下文信息
    outline: Optional[Dict] = None
    characters: Optional[List[Dict]] = None
    worldbuilding: Optional[Dict] = None
    previous_chapters: Optional[List[Chapter]] = None


class BaseChecker:
    """检查器基类"""
    
    def __init__(self, llm_service=None):
        self.llm_service = llm_service
    
    async def check(
        self,
        chapter: Chapter,
        context: CreationContext
    ) -> CheckResult:
        """
        执行检查
        
        子类需要实现此方法
        """
        raise NotImplementedError


class OutlineConsistencyChecker(BaseChecker):
    """
    大纲一致性检查器
    
    检查内容是否符合大纲要求（已在outline_index_service中实现）
    """
    
    async def check(
        self,
        chapter: Chapter,
        context: CreationContext
    ) -> CheckResult:
        """检查大纲一致性"""
        import time
        start_time = time.time()
        
        issues = []
        
        # 使用已有的大纲冲突检测
        from app.services.analysis.outline_index_service import get_outline_index_service
        
        outline_service = get_outline_index_service()
        conflicts = await outline_service.detect_conflicts(chapter, context.user_id)
        
        # 转换为Issue格式
        for conflict in conflicts:
            severity = IssueSeverity.CRITICAL if conflict.severity == "high" else \
                       IssueSeverity.WARNING if conflict.severity == "medium" else \
                       IssueSeverity.INFO
            
            issues.append(Issue(
                type=f"outline_{conflict.conflict_type}",
                severity=severity,
                description=conflict.description,
                detail=f"大纲要求：{conflict.outline_requirement}\n实际内容：{conflict.actual_content}",
                suggestion=conflict.suggestion
            ))
        
        return CheckResult(
            checker_name="大纲一致性检查",
            issues=issues,
            check_time=time.time() - start_time
        )


class ConflictSystemChecker(BaseChecker):
    """
    矛盾体系检查器
    
    检查内容中的矛盾是否合理、是否符合设定
    """
    
    async def check(
        self,
        chapter: Chapter,
        context: CreationContext
    ) -> CheckResult:
        """检查矛盾体系"""
        import time
        start_time = time.time()
        
        issues = []
        
        if not self.llm_service:
            logger.warning("LLM服务未配置，跳过矛盾体系检查")
            return CheckResult(
                checker_name="矛盾体系检查",
                issues=[],
                check_time=time.time() - start_time
            )
        
        # 使用LLM分析矛盾
        prompt = f"""
请分析以下章节内容中的矛盾冲突，检查是否存在问题：

章节内容：
{chapter.content}

请检查：
1. 新增的矛盾是否合理
2. 矛盾升级是否自然
3. 矛盾解决是否符合逻辑
4. 是否与已有矛盾设定冲突

以JSON格式返回：
{{
    "issues": [
        {{
            "severity": "critical/warning/info",
            "description": "问题描述",
            "detail": "详细信息",
            "suggestion": "修复建议"
        }}
    ]
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            for issue_data in result.get('issues', []):
                issues.append(Issue(
                    type="conflict_system",
                    severity=IssueSeverity(issue_data.get('severity', 'info')),
                    description=issue_data.get('description', ''),
                    detail=issue_data.get('detail', ''),
                    suggestion=issue_data.get('suggestion', '')
                ))
        
        except Exception as e:
            logger.error(f"矛盾体系检查失败: {str(e)}")
        
        return CheckResult(
            checker_name="矛盾体系检查",
            issues=issues,
            check_time=time.time() - start_time
        )


class CharacterRelationshipChecker(BaseChecker):
    """
    角色关系检查器
    
    检查角色行为、对话、关系变化是否符合设定
    """
    
    async def check(
        self,
        chapter: Chapter,
        context: CreationContext
    ) -> CheckResult:
        """检查角色关系"""
        import time
        start_time = time.time()
        
        issues = []
        
        if not self.llm_service:
            logger.warning("LLM服务未配置，跳过角色关系检查")
            return CheckResult(
                checker_name="角色关系检查",
                issues=[],
                check_time=time.time() - start_time
            )
        
        # 获取角色设定
        character_info = ""
        if context.characters:
            character_info = "\n".join([
                f"- {c.get('name')}: {c.get('personality', '')} {c.get('background', '')}"
                for c in context.characters
            ])
        
        prompt = f"""
请分析以下章节内容中的角色表现，检查是否存在问题：

章节内容：
{chapter.content}

角色设定：
{character_info if character_info else "无角色设定"}

请检查：
1. 角色行为是否符合性格设定
2. 角色对话是否符合角色特点
3. 角色关系变化是否合理
4. 角色动机是否清晰

以JSON格式返回：
{{
    "issues": [
        {{
            "severity": "critical/warning/info",
            "description": "问题描述",
            "detail": "详细信息",
            "suggestion": "修复建议"
        }}
    ]
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            for issue_data in result.get('issues', []):
                issues.append(Issue(
                    type="character_relationship",
                    severity=IssueSeverity(issue_data.get('severity', 'info')),
                    description=issue_data.get('description', ''),
                    detail=issue_data.get('detail', ''),
                    suggestion=issue_data.get('suggestion', '')
                ))
        
        except Exception as e:
            logger.error(f"角色关系检查失败: {str(e)}")
        
        return CheckResult(
            checker_name="角色关系检查",
            issues=issues,
            check_time=time.time() - start_time
        )


class WorldBuildingChecker(BaseChecker):
    """
    世界观一致性检查器
    
    检查设定、地理、能力体系等是否前后一致
    """
    
    async def check(
        self,
        chapter: Chapter,
        context: CreationContext
    ) -> CheckResult:
        """检查世界观一致性"""
        import time
        start_time = time.time()
        
        issues = []
        
        if not self.llm_service:
            logger.warning("LLM服务未配置，跳过世界观检查")
            return CheckResult(
                checker_name="世界观一致性检查",
                issues=[],
                check_time=time.time() - start_time
            )
        
        # 获取世界观设定
        worldbuilding_info = ""
        if context.worldbuilding:
            worldbuilding_info = str(context.worldbuilding)
        
        prompt = f"""
请分析以下章节内容中的世界观设定，检查是否存在问题：

章节内容：
{chapter.content}

世界观设定：
{worldbuilding_info if worldbuilding_info else "无世界观设定"}

请检查：
1. 设定是否前后一致
2. 地理、时间是否合理
3. 能力体系是否遵守规则
4. 是否有设定冲突

以JSON格式返回：
{{
    "issues": [
        {{
            "severity": "critical/warning/info",
            "description": "问题描述",
            "detail": "详细信息",
            "suggestion": "修复建议"
        }}
    ]
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            for issue_data in result.get('issues', []):
                issues.append(Issue(
                    type="worldbuilding",
                    severity=IssueSeverity(issue_data.get('severity', 'info')),
                    description=issue_data.get('description', ''),
                    detail=issue_data.get('detail', ''),
                    suggestion=issue_data.get('suggestion', '')
                ))
        
        except Exception as e:
            logger.error(f"世界观检查失败: {str(e)}")
        
        return CheckResult(
            checker_name="世界观一致性检查",
            issues=issues,
            check_time=time.time() - start_time
        )


class LogicConsistencyChecker(BaseChecker):
    """
    逻辑一致性检查器
    
    检查因果关系、时间线、伏笔等逻辑问题
    """
    
    async def check(
        self,
        chapter: Chapter,
        context: CreationContext
    ) -> CheckResult:
        """检查逻辑一致性"""
        import time
        start_time = time.time()
        
        issues = []
        
        if not self.llm_service:
            logger.warning("LLM服务未配置，跳过逻辑检查")
            return CheckResult(
                checker_name="逻辑一致性检查",
                issues=[],
                check_time=time.time() - start_time
            )
        
        prompt = f"""
请分析以下章节内容的逻辑一致性，检查是否存在问题：

章节内容：
{chapter.content}

请检查：
1. 因果关系是否合理
2. 时间线是否一致
3. 事件发展是否符合逻辑
4. 是否有逻辑漏洞

以JSON格式返回：
{{
    "issues": [
        {{
            "severity": "critical/warning/info",
            "description": "问题描述",
            "detail": "详细信息",
            "suggestion": "修复建议"
        }}
    ]
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            for issue_data in result.get('issues', []):
                issues.append(Issue(
                    type="logic_consistency",
                    severity=IssueSeverity(issue_data.get('severity', 'info')),
                    description=issue_data.get('description', ''),
                    detail=issue_data.get('detail', ''),
                    suggestion=issue_data.get('suggestion', '')
                ))
        
        except Exception as e:
            logger.error(f"逻辑检查失败: {str(e)}")
        
        return CheckResult(
            checker_name="逻辑一致性检查",
            issues=issues,
            check_time=time.time() - start_time
        )


class ContentQualityChecker:
    """
    内容质量检查引擎
    
    参考Cursor的多层次验证机制
    """
    
    def __init__(self, llm_service=None):
        self.llm_service = llm_service
        
        # 初始化所有检查器
        self.checkers: List[BaseChecker] = [
            OutlineConsistencyChecker(llm_service),
            ConflictSystemChecker(llm_service),
            CharacterRelationshipChecker(llm_service),
            WorldBuildingChecker(llm_service),
            LogicConsistencyChecker(llm_service)
        ]
    
    async def check_quality(
        self,
        chapter: Chapter,
        context: CreationContext
    ) -> QualityReport:
        """
        全面质量检查
        
        Args:
            chapter: 待检查的章节
            context: 创作上下文
            
        Returns:
            质量报告
        """
        logger.info(f"🔍 开始质量检查: 章节 {chapter.id}")
        
        # 并行执行所有检查
        check_tasks = [
            checker.check(chapter, context)
            for checker in self.checkers
        ]
        
        check_results = await asyncio.gather(*check_tasks, return_exceptions=True)
        
        # 汇总所有问题
        all_issues = []
        valid_results = []
        
        for result in check_results:
            if isinstance(result, Exception):
                logger.error(f"检查器执行失败: {str(result)}")
                continue
            
            valid_results.append(result)
            all_issues.extend(result.issues)
        
        # 按严重程度分类
        critical_issues = [i for i in all_issues if i.severity == IssueSeverity.CRITICAL]
        warning_issues = [i for i in all_issues if i.severity == IssueSeverity.WARNING]
        info_issues = [i for i in all_issues if i.severity == IssueSeverity.INFO]
        
        # 计算总体评分
        overall_score = self._calculate_score(critical_issues, warning_issues, info_issues)
        
        logger.info(
            f"✅ 质量检查完成: 评分 {overall_score}/100, "
            f"严重问题 {len(critical_issues)}, "
            f"警告 {len(warning_issues)}, "
            f"提示 {len(info_issues)}"
        )
        
        return QualityReport(
            overall_score=overall_score,
            critical_issues=critical_issues,
            warning_issues=warning_issues,
            info_issues=info_issues,
            check_results=valid_results
        )
    
    def _calculate_score(
        self,
        critical_issues: List[Issue],
        warning_issues: List[Issue],
        info_issues: List[Issue]
    ) -> float:
        """
        计算总体评分
        
        评分规则：
        - 基础分：100
        - 每个严重问题：-20分
        - 每个警告问题：-5分
        - 每个提示问题：-1分
        - 最低分：0
        """
        score = 100.0
        
        score -= len(critical_issues) * 20
        score -= len(warning_issues) * 5
        score -= len(info_issues) * 1
        
        return max(0.0, score)


# ==================== 全局实例 ====================

_content_quality_checker: Optional[ContentQualityChecker] = None


def get_content_quality_checker(
    llm_service=None
) -> ContentQualityChecker:
    """获取内容质量检查器实例"""
    global _content_quality_checker
    
    if _content_quality_checker is None:
        _content_quality_checker = ContentQualityChecker(llm_service)
    
    return _content_quality_checker

"""
迭代修复引擎

参考Cursor的迭代修复机制，实现AI创作的自动修复和质量保证。

核心功能：
1. 迭代修复（最多3次）
2. AI反思机制
3. 质量验证
4. 修复历史记录
"""

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import time

from app.models import Chapter
from app.services.quality.content_quality_checker import (
    ContentQualityChecker,
    QualityReport,
    CreationContext,
    Issue
)

logger = logging.getLogger(__name__)


@dataclass
class FixIteration:
    """修复迭代记录"""
    iteration: int
    issues_found: int
    critical_count: int
    warning_count: int
    info_count: int
    issues_fixed: List[str]
    time_taken: float


@dataclass
class FixResult:
    """修复结果"""
    success: bool
    final_content: str
    iterations: int
    fix_history: List[FixIteration]
    final_quality_report: QualityReport
    remaining_issues: List[Issue]
    total_time: float


class IterativeFixEngine:
    """
    迭代修复引擎
    
    参考Cursor的迭代修复机制：
    1. 生成内容
    2. 质量检查
    3. 如果有严重问题，AI反思并修复
    4. 重新检查
    5. 重复2-4，最多3次
    6. 返回最终结果
    """
    
    def __init__(
        self,
        quality_checker: ContentQualityChecker,
        llm_service: Any
    ):
        self.quality_checker = quality_checker
        self.llm_service = llm_service
    
    async def fix_with_iteration(
        self,
        chapter: Chapter,
        context: CreationContext,
        max_iterations: int = 3
    ) -> FixResult:
        """
        迭代修复内容
        
        Args:
            chapter: 待修复的章节
            context: 创作上下文
            max_iterations: 最大迭代次数（默认3次，参考Cursor）
            
        Returns:
            修复结果
        """
        start_time = time.time()
        
        logger.info(f"🔄 开始迭代修复: 章节 {chapter.id}, 最大迭代次数 {max_iterations}")
        
        current_content = chapter.content
        iteration = 0
        fix_history: List[FixIteration] = []
        
        while iteration < max_iterations:
            iteration_start = time.time()
            
            logger.info(f"📍 第 {iteration + 1}/{max_iterations} 次迭代")
            
            # 1. 质量检查
            quality_report = await self.quality_checker.check_quality(
                Chapter(
                    id=chapter.id,
                    content=current_content,
                    work_id=chapter.work_id,
                    user_id=chapter.user_id,
                    order=chapter.order,
                    title=chapter.title
                ),
                context
            )
            
            # 2. 记录本次迭代的问题
            issues_descriptions = [
                issue.description
                for issue in quality_report.critical_issues
            ]
            
            fix_iteration = FixIteration(
                iteration=iteration + 1,
                issues_found=quality_report.total_issues,
                critical_count=len(quality_report.critical_issues),
                warning_count=len(quality_report.warning_issues),
                info_count=len(quality_report.info_issues),
                issues_fixed=issues_descriptions,
                time_taken=0.0  # 稍后更新
            )
            
            # 3. 如果没有严重问题，完成
            if not quality_report.has_critical_issues:
                logger.info(
                    f"✅ 质量检查通过! 评分: {quality_report.overall_score}/100, "
                    f"迭代次数: {iteration + 1}"
                )
                
                fix_iteration.time_taken = time.time() - iteration_start
                fix_history.append(fix_iteration)
                
                return FixResult(
                    success=True,
                    final_content=current_content,
                    iterations=iteration + 1,
                    fix_history=fix_history,
                    final_quality_report=quality_report,
                    remaining_issues=[],
                    total_time=time.time() - start_time
                )
            
            # 4. 生成修复提示词
            logger.info(
                f"⚠️ 发现 {len(quality_report.critical_issues)} 个严重问题, "
                f"{len(quality_report.warning_issues)} 个警告"
            )
            
            fix_prompt = self._generate_fix_prompt(
                current_content,
                quality_report,
                iteration + 1,
                max_iterations
            )
            
            # 5. AI反思并修复
            logger.info(f"🤔 AI反思中...")
            
            try:
                fixed_content = await self.llm_service.generate(fix_prompt)
                
                if not fixed_content or len(fixed_content) < 100:
                    logger.warning(f"修复内容过短，保留原内容")
                    fixed_content = current_content
                
            except Exception as e:
                logger.error(f"AI修复失败: {str(e)}")
                fixed_content = current_content
            
            # 6. 更新内容
            current_content = fixed_content
            
            # 7. 记录迭代时间
            fix_iteration.time_taken = time.time() - iteration_start
            fix_history.append(fix_iteration)
            
            iteration += 1
        
        # 达到最大迭代次数，进行最后一次检查
        logger.warning(f"⚠️ 达到最大迭代次数 {max_iterations}")
        
        final_quality_report = await self.quality_checker.check_quality(
            Chapter(
                id=chapter.id,
                content=current_content,
                work_id=chapter.work_id,
                user_id=chapter.user_id,
                order=chapter.order,
                title=chapter.title
            ),
            context
        )
        
        return FixResult(
            success=not final_quality_report.has_critical_issues,
            final_content=current_content,
            iterations=iteration,
            fix_history=fix_history,
            final_quality_report=final_quality_report,
            remaining_issues=final_quality_report.critical_issues,
            total_time=time.time() - start_time
        )
    
    def _generate_fix_prompt(
        self,
        content: str,
        quality_report: QualityReport,
        iteration: int,
        max_iterations: int
    ) -> str:
        """
        生成修复提示词
        
        参考Cursor的反思机制，使用Chain-of-Thought
        """
        prompt_parts = [
            f"# 第 {iteration}/{max_iterations} 次修复迭代",
            "",
            "## 📄 当前内容",
            "",
            content,
            "",
            "---",
            "",
            "## 🔍 质量检查报告",
            "",
            f"**总体评分**: {quality_report.overall_score}/100",
            ""
        ]
        
        # 严重问题（必须修复）
        if quality_report.critical_issues:
            prompt_parts.append("### 🔴 严重问题（必须修复）")
            prompt_parts.append("")
            
            for i, issue in enumerate(quality_report.critical_issues, 1):
                prompt_parts.append(f"#### {i}. {issue.description}")
                prompt_parts.append("")
                prompt_parts.append(f"**类型**: {issue.type}")
                prompt_parts.append(f"**详情**: {issue.detail}")
                prompt_parts.append(f"**建议**: {issue.suggestion}")
                prompt_parts.append("")
        
        # 警告问题（建议修复）
        if quality_report.warning_issues and iteration == 1:
            # 只在第一次迭代时显示警告，避免提示词过长
            prompt_parts.append("### 🟡 警告问题（建议修复）")
            prompt_parts.append("")
            
            for i, issue in enumerate(quality_report.warning_issues[:3], 1):  # 最多显示3个
                prompt_parts.append(f"#### {i}. {issue.description}")
                prompt_parts.append(f"**建议**: {issue.suggestion}")
                prompt_parts.append("")
        
        # AI反思指令
        prompt_parts.extend([
            "---",
            "",
            "## 🤔 反思与修复",
            "",
            "请仔细分析以上问题，进行深入反思：",
            "",
            "### 1. 问题根源分析",
            "- 为什么会出现这些问题？",
            "- 我的理解哪里有偏差？",
            "- 是否遗漏了重要信息？",
            "",
            "### 2. 修复策略",
            "- 如何修复这些问题？",
            "- 需要调整哪些部分？",
            "- 如何确保修复后不引入新问题？",
            "",
            "### 3. 质量保证",
            "- 修复后是否符合所有要求？",
            "- 是否保持了原有的优点？",
            "- 内容是否自然流畅？",
            "",
            "---",
            "",
            "## 📝 修复要求",
            "",
            "请基于以上反思，输出修复后的**完整章节内容**：",
            "",
            "**关键要求**：",
            f"1. **优先修复严重问题** - 必须解决所有 🔴 标记的问题",
            "2. **保持原有优点** - 保留创作中的精彩部分和亮点",
            "3. **自然流畅** - 修复后的内容要与原文自然衔接",
            "4. **不引入新问题** - 确保修复不会破坏其他部分",
            "5. **完整输出** - 输出完整的章节内容，不要省略",
            "",
            "**注意**：",
            f"- 这是第 {iteration} 次修复，请认真对待",
            f"- 还有 {max_iterations - iteration} 次机会",
            "- 只输出修复后的章节内容，不要包含其他说明",
            "",
            "---",
            "",
            "请开始修复："
        ])
        
        return '\n'.join(prompt_parts)


# ==================== 全局实例 ====================

_iterative_fix_engine: Optional[IterativeFixEngine] = None


def get_iterative_fix_engine(
    quality_checker=None,
    llm_service=None
) -> IterativeFixEngine:
    """获取迭代修复引擎实例"""
    global _iterative_fix_engine
    
    if _iterative_fix_engine is None:
        from app.services.quality.content_quality_checker import get_content_quality_checker
        
        if quality_checker is None:
            quality_checker = get_content_quality_checker(llm_service)
        
        _iterative_fix_engine = IterativeFixEngine(quality_checker, llm_service)
    
    return _iterative_fix_engine

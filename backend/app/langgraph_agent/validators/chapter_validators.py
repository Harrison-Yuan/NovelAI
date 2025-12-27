"""
章节相关验证器
验证章节创建、修改、删除和内容生成操作
"""

from typing import Dict, Any
from sqlalchemy.orm import Session

from app.langgraph_agent.validators.base import BaseValidator, ValidationResult
from app.models import Chapter
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class CreateChapterValidator(BaseValidator):
    """创建章节验证器"""
    
    async def validate(
        self,
        task: Dict[str, Any],
        result: Any,
        db: Session
    ) -> ValidationResult:
        """
        验证章节创建结果
        
        验证项:
        1. 检查返回的chapter_id
        2. 验证章节在数据库中存在
        3. 验证章节属性正确
        """
        
        # 1. 检查chapter_id
        if not hasattr(result, 'data') or not result.data:
            return ValidationResult(
                success=False,
                reason="未返回章节数据",
                severity="error",
                suggestions=["检查create_chapter工具返回值"]
            )
        
        chapter_id = result.data.get("chapter_id") or result.data.get("id")
        if not chapter_id:
            return ValidationResult(
                success=False,
                reason="未返回章节ID",
                severity="error",
                suggestions=["检查create_chapter工具返回值格式"]
            )
        
        
        # 2. 验证文件系统中是否存在（本地化版本）
        try:
            from app.services.project.project_context import project_context
            from pathlib import Path
            
            # 检查项目是否打开
            if not project_context.is_project_open():
                logger.warning("⚠️ 项目未打开，跳过章节验证")
                return ValidationResult(
                    success=True,
                    severity="warning",
                    reason="项目未打开，无法验证章节文件"
                )
            
            # 检查章节文件是否存在
            project_path = project_context.get_project_path()
            chapter_file = project_path / "chapters" / f"{chapter_id}.md"
            
            if not chapter_file.exists():
                return ValidationResult(
                    success=False,
                    reason=f"章节文件{chapter_id}.md未找到",
                    severity="error",
                    suggestions=[
                        "检查章节创建逻辑",
                        "检查文件系统权限",
                        "查看创建日志"
                    ]
                )
            
            # 3. 验证章节属性（读取文件标题）
            tool_args = task.get("tool_args", {})
            expected_title = tool_args.get("title")
            
            if expected_title:
                with open(chapter_file, 'r', encoding='utf-8') as f:
                    first_line = f.readline().strip()
                    actual_title = first_line[2:].strip() if first_line.startswith('# ') else ""
                
                if actual_title != expected_title:
                    return ValidationResult(
                        success=True,  # 不阻止执行
                        reason=f"章节标题不完全匹配: 期望'{expected_title}', 实际'{actual_title}'",
                        severity="warning",
                        suggestions=["检查标题是否被自动修改"]
                    )
            
            logger.info(f"✅ 章节验证通过: {chapter_id}")
            return ValidationResult(
                success=True,
                severity="info",
                data={"chapter_id": chapter_id}
            )
            
        except Exception as e:
            logger.error(f"章节验证失败: {e}")
            return ValidationResult(
                success=False,
                reason=f"验证过程出错: {str(e)}",
                severity="error",
                suggestions=["检查文件系统", "查看错误日志"]
            )


class GenerateContentValidator(BaseValidator):
    """生成内容验证器"""
    
    async def validate(
        self,
        task: Dict[str, Any],
        result: Any,
        db: Session
    ) -> ValidationResult:
        """
        验证内容生成结果
        
        验证项:
        1. 检查内容长度
        2. 检查内容质量
        3. 验证内容是否保存
        """
        
        # 1. 检查内容
        if not hasattr(result, 'data') or not result.data:
            return ValidationResult(
                success=False,
                reason="未返回生成内容",
                severity="error"
            )
        
        content = result.data.get("content", "")
        if not content or not content.strip():
            return ValidationResult(
                success=False,
                reason="生成的内容为空",
                severity="error",
                suggestions=["检查生成参数", "重新生成内容"]
            )
        
        # 2. 检查内容长度
        tool_args = task.get("tool_args", {})
        target_length = tool_args.get("target_word_count", 2000)
        actual_length = len(content)
        
        # 允许20%偏差
        min_length = int(target_length * 0.8)
        if actual_length < min_length:
            return ValidationResult(
                success=True,  # 不阻止执行
                reason=f"内容长度略短: 期望{target_length}字, 实际{actual_length}字",
                severity="warning",
                suggestions=["增加生成长度参数", "考虑重新生成"]
            )
        
        # 3. 验证内容是否保存(如果有chapter_id)
        chapter_id = tool_args.get("chapter_id")
        if chapter_id:
            try:
                chapter = db.query(Chapter).filter(
                    Chapter.id == chapter_id
                ).first()
                
                if not chapter:
                    return ValidationResult(
                        success=False,
                        reason=f"章节{chapter_id}不存在",
                        severity="error"
                    )
                
                if not chapter.content:
                    return ValidationResult(
                        success=False,
                        reason="内容未保存到数据库",
                        severity="error",
                        suggestions=["检查保存逻辑", "检查数据库事务"]
                    )
                    
            except Exception as e:
                logger.error(f"内容验证失败: {e}")
                return ValidationResult(
                    success=False,
                    reason=f"验证过程出错: {str(e)}",
                    severity="error"
                )
        
        logger.info(f"✅ 内容验证通过: {actual_length}字")
        return ValidationResult(
            success=True,
            severity="info",
            data={"content_length": actual_length}
        )


class ModifyChapterValidator(BaseValidator):
    """修改章节验证器"""
    
    async def validate(
        self,
        task: Dict[str, Any],
        result: Any,
        db: Session
    ) -> ValidationResult:
        """验证章节修改结果"""
        
        tool_args = task.get("tool_args", {})
        chapter_id = tool_args.get("chapter_id")
        
        if not chapter_id:
            return ValidationResult(
                success=False,
                reason="未提供章节ID",
                severity="error"
            )
        
        try:
            chapter = db.query(Chapter).filter(
                Chapter.id == chapter_id
            ).first()
            
            if not chapter:
                return ValidationResult(
                    success=False,
                    reason=f"章节{chapter_id}不存在",
                    severity="error"
                )
            
            # 验证修改是否生效
            updates = tool_args.get("updates", {})
            if "title" in updates:
                if chapter.title != updates["title"]:
                    return ValidationResult(
                        success=False,
                        reason="标题修改未生效",
                        severity="error",
                        suggestions=["检查更新逻辑", "检查数据库事务"]
                    )
            
            logger.info(f"✅ 章节修改验证通过: {chapter_id}")
            return ValidationResult(success=True, severity="info")
            
        except Exception as e:
            logger.error(f"章节修改验证失败: {e}")
            return ValidationResult(
                success=False,
                reason=f"验证过程出错: {str(e)}",
                severity="error"
            )

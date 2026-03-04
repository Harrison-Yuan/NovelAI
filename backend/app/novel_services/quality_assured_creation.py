"""
带质量保证的AI创作工具

完整的生成-检查-修改-验证循环
"""

import logging
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from app.models import Chapter, Work, Character, Outline
from app.services.quality.content_quality_checker import (
    get_content_quality_checker,
    CreationContext
)
from app.services.quality.iterative_fix_engine import get_iterative_fix_engine
from app.utils.id_generator import generate_unique_hash_id

logger = logging.getLogger(__name__)


async def create_chapter_with_quality_assurance(
    db: Session,
    work_id: str,
    chapter_number: int,
    user_id: int,
    llm_service: Any,
    chapter_title: Optional[str] = None,
    max_iterations: int = 3
) -> Dict[str, Any]:
    """
    带质量保证的AI创作流程
    
    完整流程：
    1. 获取创作上下文（大纲、角色、世界观）
    2. 获取大纲指引
    3. AI初始生成
    4. 质量检查
    5. 迭代修复（最多3次）
    6. 保存最终内容
    7. 返回质量报告
    
    Args:
        db: 数据库会话
        work_id: 作品ID
        chapter_number: 章节编号
        user_id: 用户ID
        llm_service: LLM服务
        chapter_title: 章节标题（可选）
        max_iterations: 最大迭代次数（默认3次）
        
    Returns:
        创作结果和质量报告
    """
    try:
        logger.info(f"🚀 开始创作第 {chapter_number} 章（带质量保证）")
        
        # ==================== 1. 获取创作上下文 ====================
        
        logger.info(f"📚 获取创作上下文...")
        
        # 获取作品信息
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        if not work:
            return {
                "success": False,
                "error": "作品不存在"
            }
        
        # 获取角色信息
        characters = db.query(Character).filter(
            Character.work_id == work_id,
            Character.user_id == user_id
        ).all()
        
        character_data = [
            {
                "name": c.name,
                "personality": c.personality,
                "background": c.background
            }
            for c in characters
        ]
        
        # 获取大纲信息
        outline = None
        if work.outline_template_id:
            outline = db.query(Outline).filter(
                Outline.id == work.outline_template_id
            ).first()
        
        # 获取前面的章节（用于上下文）
        previous_chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.order < chapter_number
        ).order_by(Chapter.order.desc()).limit(3).all()
        
        # 构建创作上下文
        context = CreationContext(
            work_id=work_id,
            user_id=user_id,
            chapter_number=chapter_number,
            outline=outline.structure if outline else None,
            characters=character_data,
            worldbuilding=work.worldbuilding.to_dict() if hasattr(work, 'worldbuilding') and work.worldbuilding else None,
            previous_chapters=list(reversed(previous_chapters))
        )
        
        # ==================== 2. 获取大纲指引 ====================
        
        logger.info(f"📖 获取大纲指引...")
        
        from app.novel_services.outline_guided_creation import get_outline_guidance_for_creation
        
        guidance = await get_outline_guidance_for_creation(
            db=db,
            work_id=work_id,
            chapter_number=chapter_number,
            user_id=user_id
        )
        
        # ==================== 3. AI初始生成 ====================
        
        logger.info(f"✍️ AI开始创作...")
        
        if guidance.get('has_outline'):
            creation_prompt = guidance['creation_prompt']
            title = guidance['guidance']['chapter_title']
        else:
            creation_prompt = f"""
请创作第 {chapter_number} 章的内容。

作品信息：
- 作品名称：{work.work_name}
- 作品类型：{work.novel_genre}
- 写作风格：{work.writing_style}

请创作一个精彩的章节。
"""
            title = chapter_title or f"第{chapter_number}章"
        
        initial_content = await llm_service.generate(creation_prompt)
        
        # ==================== 4. 创建章节（初始版本）====================
        
        chapter = Chapter(
            id=generate_unique_hash_id(),
            work_id=work_id,
            title=title,
            content=initial_content,
            order=chapter_number,
            word_count=len(initial_content),
            user_id=user_id
        )
        
        db.add(chapter)
        db.commit()
        db.refresh(chapter)
        
        logger.info(f"💾 初始版本已保存: {len(initial_content)} 字")
        
        # ==================== 5. 质量检查与迭代修复 ====================
        
        logger.info(f"🔍 开始质量检查与迭代修复...")
        
        # 获取质量检查器和修复引擎
        quality_checker = get_content_quality_checker(llm_service)
        fix_engine = get_iterative_fix_engine(quality_checker, llm_service)
        
        # 迭代修复
        fix_result = await fix_engine.fix_with_iteration(
            chapter=chapter,
            context=context,
            max_iterations=max_iterations
        )
        
        # ==================== 6. 保存最终内容 ====================
        
        if fix_result.iterations > 0:
            logger.debug(f"更新章节内容...")
            
            chapter.content = fix_result.final_content
            chapter.word_count = len(fix_result.final_content)
            
            db.commit()
            db.refresh(chapter)
        
        # ==================== 7. 生成结果报告 ====================
        
        quality_report = fix_result.final_quality_report
        
        result = {
            "success": True,
            "chapter": {
                "id": chapter.id,
                "title": chapter.title,
                "order": chapter.order,
                "word_count": chapter.word_count
            },
            "quality": {
                "overall_score": quality_report.overall_score,
                "critical_issues": len(quality_report.critical_issues),
                "warning_issues": len(quality_report.warning_issues),
                "info_issues": len(quality_report.info_issues),
                "has_critical_issues": quality_report.has_critical_issues
            },
            "fix_process": {
                "iterations": fix_result.iterations,
                "total_time": fix_result.total_time,
                "history": [
                    {
                        "iteration": h.iteration,
                        "issues_found": h.issues_found,
                        "critical_count": h.critical_count,
                        "time_taken": h.time_taken
                    }
                    for h in fix_result.fix_history
                ]
            },
            "issues": {
                "critical": [
                    {
                        "type": i.type,
                        "description": i.description,
                        "detail": i.detail,
                        "suggestion": i.suggestion
                    }
                    for i in quality_report.critical_issues
                ],
                "warning": [
                    {
                        "type": i.type,
                        "description": i.description,
                        "suggestion": i.suggestion
                    }
                    for i in quality_report.warning_issues[:5]  # 最多显示5个
                ]
            }
        }
        
        # 日志总结
        logger.info(
            f"✅ 创作完成! "
            f"评分: {quality_report.overall_score}/100, "
            f"迭代: {fix_result.iterations}次, "
            f"耗时: {fix_result.total_time:.2f}秒"
        )
        
        if quality_report.has_critical_issues:
            logger.warning(
                f"⚠️ 仍有 {len(quality_report.critical_issues)} 个严重问题未解决"
            )
        
        return result
        
    except Exception as e:
        logger.error(f"创作失败: {str(e)}", exc_info=True)
        db.rollback()
        return {
            "success": False,
            "error": str(e)
        }


async def check_chapter_quality(
    db: Session,
    chapter_id: str,
    user_id: int,
    llm_service: Any
) -> Dict[str, Any]:
    """
    检查已有章节的质量
    
    Args:
        db: 数据库会话
        chapter_id: 章节ID
        user_id: 用户ID
        llm_service: LLM服务
        
    Returns:
        质量报告
    """
    try:
        logger.info(f"🔍 检查章节质量: {chapter_id}")
        
        # 获取章节
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.user_id == user_id
        ).first()
        
        if not chapter:
            return {
                "success": False,
                "error": "章节不存在"
            }
        
        # 构建上下文（简化版）
        context = CreationContext(
            work_id=chapter.work_id,
            user_id=user_id,
            chapter_number=chapter.order
        )
        
        # 质量检查
        quality_checker = get_content_quality_checker(llm_service)
        quality_report = await quality_checker.check_quality(chapter, context)
        
        return {
            "success": True,
            "quality": {
                "overall_score": quality_report.overall_score,
                "critical_issues": len(quality_report.critical_issues),
                "warning_issues": len(quality_report.warning_issues),
                "info_issues": len(quality_report.info_issues)
            },
            "issues": {
                "critical": [
                    {
                        "type": i.type,
                        "description": i.description,
                        "detail": i.detail,
                        "suggestion": i.suggestion
                    }
                    for i in quality_report.critical_issues
                ],
                "warning": [
                    {
                        "type": i.type,
                        "description": i.description,
                        "suggestion": i.suggestion
                    }
                    for i in quality_report.warning_issues
                ],
                "info": [
                    {
                        "type": i.type,
                        "description": i.description
                    }
                    for i in quality_report.info_issues
                ]
            }
        }
        
    except Exception as e:
        logger.error(f"质量检查失败: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }


async def fix_chapter_quality(
    db: Session,
    chapter_id: str,
    user_id: int,
    llm_service: Any,
    max_iterations: int = 3
) -> Dict[str, Any]:
    """
    修复章节质量问题
    
    Args:
        db: 数据库会话
        chapter_id: 章节ID
        user_id: 用户ID
        llm_service: LLM服务
        max_iterations: 最大迭代次数
        
    Returns:
        修复结果
    """
    try:
        logger.info(f"🔧 开始修复章节: {chapter_id}")
        
        # 获取章节
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.user_id == user_id
        ).first()
        
        if not chapter:
            return {
                "success": False,
                "error": "章节不存在"
            }
        
        # 构建上下文（简化版）
        context = CreationContext(
            work_id=chapter.work_id,
            user_id=user_id,
            chapter_number=chapter.order
        )
        
        # 迭代修复
        quality_checker = get_content_quality_checker(llm_service)
        fix_engine = get_iterative_fix_engine(quality_checker, llm_service)
        
        fix_result = await fix_engine.fix_with_iteration(
            chapter=chapter,
            context=context,
            max_iterations=max_iterations
        )
        
        # 更新章节
        chapter.content = fix_result.final_content
        chapter.word_count = len(fix_result.final_content)
        
        db.commit()
        db.refresh(chapter)
        
        return {
            "success": True,
            "fixed": fix_result.success,
            "iterations": fix_result.iterations,
            "total_time": fix_result.total_time,
            "final_score": fix_result.final_quality_report.overall_score,
            "remaining_issues": len(fix_result.remaining_issues)
        }
        
    except Exception as e:
        logger.error(f"修复失败: {str(e)}", exc_info=True)
        db.rollback()
        return {
            "success": False,
            "error": str(e)
        }

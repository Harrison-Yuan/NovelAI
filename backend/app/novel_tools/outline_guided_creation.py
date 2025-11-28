"""
大纲驱动的AI创作工具

在AI创作前后提供大纲指引和冲突检测
"""

import logging
from typing import Dict, List, Optional, Any
from sqlalchemy.orm import Session

from app.models import Chapter, Work
from app.services.analysis.outline_index_service import (
    get_outline_index_service,
    OutlineGuidance,
    OutlineConflict
)

logger = logging.getLogger(__name__)


async def get_outline_guidance_for_creation(
    db: Session,
    work_id: str,
    chapter_number: int,
    user_id: int
) -> Dict[str, Any]:
    """
    获取AI创作前的大纲指引
    
    在AI开始创作章节前调用，获取大纲要求
    
    Args:
        db: 数据库会话
        work_id: 作品ID
        chapter_number: 章节编号
        user_id: 用户ID
        
    Returns:
        大纲指引信息
    """
    try:
        logger.info(f"📖 获取第 {chapter_number} 章的创作指引")
        
        # 1. 获取大纲索引服务
        outline_service = get_outline_index_service()
        
        # 2. 获取章节指引
        guidance = await outline_service.get_chapter_guidance(
            work_id, chapter_number, user_id
        )
        
        if not guidance:
            return {
                "has_outline": False,
                "message": "未找到大纲，可以自由创作"
            }
        
        # 3. 构建创作提示
        creation_prompt = _build_creation_prompt(guidance)
        
        return {
            "has_outline": True,
            "guidance": {
                "chapter_number": guidance.chapter_number,
                "chapter_title": guidance.chapter_title,
                "chapter_summary": guidance.chapter_summary,
                "key_events": guidance.key_events,
                "plot_requirements": guidance.plot_requirements,
                "character_requirements": guidance.character_requirements,
                "word_count_target": guidance.word_count_target,
                "previous_chapters_summary": guidance.previous_chapters_summary,
                "next_chapters_preview": guidance.next_chapters_preview
            },
            "creation_prompt": creation_prompt
        }
        
    except Exception as e:
        logger.error(f"获取创作指引失败: {str(e)}", exc_info=True)
        return {
            "has_outline": False,
            "error": str(e)
        }


def _build_creation_prompt(guidance: OutlineGuidance) -> str:
    """
    构建AI创作提示词
    
    基于大纲指引生成详细的创作要求
    """
    prompt_parts = [
        f"# 第{guidance.chapter_number}章 创作指引",
        "",
        f"## 📋 章节标题",
        f"{guidance.chapter_title}",
        "",
        f"## 📝 章节概要",
        f"{guidance.chapter_summary}",
        ""
    ]
    
    # 关键事件
    if guidance.key_events:
        prompt_parts.append("## 🎯 关键事件（必须包含）")
        for i, event in enumerate(guidance.key_events, 1):
            prompt_parts.append(f"{i}. {event}")
        prompt_parts.append("")
    
    # 角色要求
    if guidance.character_requirements:
        prompt_parts.append("## 👥 涉及角色")
        prompt_parts.append(", ".join(guidance.character_requirements))
        prompt_parts.append("")
    
    # 情节要求
    if guidance.plot_requirements:
        prompt_parts.append("## 📖 情节要求")
        for req in guidance.plot_requirements:
            prompt_parts.append(f"- {req}")
        prompt_parts.append("")
    
    # 上下文
    if guidance.previous_chapters_summary:
        prompt_parts.append("## 📚 前情回顾")
        prompt_parts.append(guidance.previous_chapters_summary)
        prompt_parts.append("")
    
    if guidance.next_chapters_preview:
        prompt_parts.append("## 🔮 后续预告")
        prompt_parts.append(guidance.next_chapters_preview)
        prompt_parts.append("")
    
    # 字数要求
    prompt_parts.append("## 📊 创作要求")
    prompt_parts.append(f"- 目标字数：{guidance.word_count_target} 字（允许 ±20%）")
    prompt_parts.append("- 必须包含所有关键事件")
    prompt_parts.append("- 必须让所有要求的角色出场")
    prompt_parts.append("- 保持与前后章节的逻辑一致性")
    
    if guidance.notes:
        prompt_parts.append("")
        prompt_parts.append("## 💡 备注")
        prompt_parts.append(guidance.notes)
    
    prompt_parts.extend([
        "",
        "---",
        "",
        "请严格按照以上大纲要求进行创作，确保所有关键要素都得到体现。"
    ])
    
    return '\n'.join(prompt_parts)


async def check_outline_conflicts_after_creation(
    db: Session,
    chapter_id: str,
    user_id: int
) -> Dict[str, Any]:
    """
    检查AI创作后的大纲冲突
    
    在AI完成章节创作后调用，检测是否符合大纲
    
    Args:
        db: 数据库会话
        chapter_id: 章节ID
        user_id: 用户ID
        
    Returns:
        冲突检测结果
    """
    try:
        logger.info(f"🔍 检测章节 {chapter_id} 的大纲冲突")
        
        # 1. 获取章节
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.user_id == user_id
        ).first()
        
        if not chapter:
            return {
                "success": False,
                "error": "章节不存在"
            }
        
        # 2. 获取大纲索引服务
        outline_service = get_outline_index_service()
        
        # 3. 检测冲突
        conflicts = await outline_service.detect_conflicts(
            chapter, user_id
        )
        
        # 4. 如果有冲突，生成调整提示
        adjustment_prompt = ""
        if conflicts:
            guidance = await outline_service.get_chapter_guidance(
                chapter.work_id, chapter.order, user_id
            )
            
            if guidance:
                adjustment_prompt = await outline_service.generate_adjustment_prompt(
                    chapter, conflicts, guidance
                )
        
        return {
            "success": True,
            "has_conflicts": len(conflicts) > 0,
            "conflict_count": len(conflicts),
            "conflicts": [
                {
                    "type": c.conflict_type,
                    "severity": c.severity,
                    "description": c.description,
                    "outline_requirement": c.outline_requirement,
                    "actual_content": c.actual_content,
                    "suggestion": c.suggestion
                }
                for c in conflicts
            ],
            "adjustment_prompt": adjustment_prompt,
            "needs_adjustment": len([c for c in conflicts if c.severity in ["high", "medium"]]) > 0
        }
        
    except Exception as e:
        logger.error(f"冲突检测失败: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }


async def adjust_chapter_with_outline(
    db: Session,
    chapter_id: str,
    user_id: int,
    llm_service: Any  # LLM服务
) -> Dict[str, Any]:
    """
    基于大纲自动调整章节内容
    
    使用LLM根据冲突报告调整章节
    
    Args:
        db: 数据库会话
        chapter_id: 章节ID
        user_id: 用户ID
        llm_service: LLM服务
        
    Returns:
        调整结果
    """
    try:
        logger.info(f"🔧 自动调整章节 {chapter_id}")
        
        # 1. 检测冲突
        conflict_result = await check_outline_conflicts_after_creation(
            db, chapter_id, user_id
        )
        
        if not conflict_result['success']:
            return conflict_result
        
        if not conflict_result['has_conflicts']:
            return {
                "success": True,
                "adjusted": False,
                "message": "章节符合大纲，无需调整"
            }
        
        # 2. 获取章节
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.user_id == user_id
        ).first()
        
        # 3. 使用LLM调整
        adjustment_prompt = conflict_result['adjustment_prompt']
        
        # 构建完整提示
        full_prompt = f"""
{adjustment_prompt}

---

## 原始章节内容

{chapter.content}

---

请基于以上冲突报告和大纲要求，对章节内容进行调整。
只输出调整后的完整章节内容，不要包含其他说明。
"""
        
        # 调用LLM
        adjusted_content = await llm_service.generate(full_prompt)
        
        # 4. 保存调整后的内容
        original_content = chapter.content
        chapter.content = adjusted_content
        chapter.word_count = len(adjusted_content)
        
        db.commit()
        
        logger.info(f"✅ 章节调整完成")
        
        return {
            "success": True,
            "adjusted": True,
            "original_word_count": len(original_content),
            "adjusted_word_count": len(adjusted_content),
            "conflicts_resolved": conflict_result['conflict_count'],
            "message": f"已根据大纲调整章节，解决了 {conflict_result['conflict_count']} 个冲突"
        }
        
    except Exception as e:
        logger.error(f"自动调整失败: {str(e)}", exc_info=True)
        db.rollback()
        return {
            "success": False,
            "error": str(e)
        }


# ==================== Agent工具注册 ====================

def register_outline_guided_tools():
    """
    注册大纲驱动的创作工具
    
    供AI Agent使用
    """
    return [
        {
            "name": "get_outline_guidance",
            "description": "获取章节创作的大纲指引，在开始创作前调用",
            "parameters": {
                "type": "object",
                "properties": {
                    "work_id": {
                        "type": "string",
                        "description": "作品ID"
                    },
                    "chapter_number": {
                        "type": "integer",
                        "description": "章节编号"
                    }
                },
                "required": ["work_id", "chapter_number"]
            },
            "function": get_outline_guidance_for_creation
        },
        {
            "name": "check_outline_conflicts",
            "description": "检查创作内容是否与大纲冲突，在创作完成后调用",
            "parameters": {
                "type": "object",
                "properties": {
                    "chapter_id": {
                        "type": "string",
                        "description": "章节ID"
                    }
                },
                "required": ["chapter_id"]
            },
            "function": check_outline_conflicts_after_creation
        },
        {
            "name": "adjust_with_outline",
            "description": "基于大纲自动调整章节内容，解决冲突",
            "parameters": {
                "type": "object",
                "properties": {
                    "chapter_id": {
                        "type": "string",
                        "description": "章节ID"
                    }
                },
                "required": ["chapter_id"]
            },
            "function": adjust_chapter_with_outline
        }
    ]

"""
NST API 端点

提供 NST 相关的查询和管理接口
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, TokenUser
from app.models import User
from app.core.logging_config import get_logger
from app.schemas.base import ApiResponse

logger = get_logger(__name__)

router = APIRouter()


@router.get("/works/{work_id}/chapters/{chapter_id}/nst")
async def get_chapter_nst(
    work_id: str,
    chapter_id: str,
    format: str = "full",  # full | compact | natural | markdown
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取章节的 NST 结构
    
    Args:
        work_id: 作品ID
        chapter_id: 章节ID
        format: 输出格式
            - full: 完整 NST 结构（JSON）
            - compact: 紧凑格式（用于 AI 上下文）
            - natural: 自然语言描述
            - markdown: Markdown 文档
    
    Returns:
        NST 数据
    """
    
    try:
        from app.services.core.nst_unified_index import get_nst_unified_index
        from app.nst import NSTDecompiler
        
        # 获取 NST
        nst_index = await get_nst_unified_index()
        nst = await nst_index.get_chapter_nst(chapter_id, current_user.id)
        
        if not nst:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="章节 NST 未找到，可能尚未索引"
            )
        
        # 根据格式返回
        if format == "full":
            return {
                "success": True,
                "data": nst.to_dict()
            }
        else:
            decompiler = NSTDecompiler()
            text = decompiler.decompile_to_text(nst, format=format)
            return {
                "success": True,
                "data": {
                    "format": format,
                    "text": text
                }
            }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取章节 NST 失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取 NST 失败: {str(e)}"
        )


@router.get("/works/{work_id}/nst/context")
async def get_work_nst_context(
    work_id: str,
    format: str = "compact",  # compact | natural
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品的 NST 上下文
    
    用于 AI 理解全文时提供结构化上下文
    
    Args:
        work_id: 作品ID
        format: 输出格式（compact | natural）
    
    Returns:
        作品的 NST 上下文文本
    """
    
    try:
        from app.services.core.nst_unified_index import get_nst_unified_index
        from app.nst import NSTDecompiler
        
        # 获取所有章节的 NST
        nst_index = await get_nst_unified_index()
        nst_list = await nst_index.get_work_nst_list(work_id, current_user.id)
        
        if not nst_list:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品尚未索引任何章节"
            )
        
        # 构建上下文
        decompiler = NSTDecompiler()
        context = decompiler.build_search_context(nst_list)
        
        return {
            "success": True,
            "data": {
                "work_id": work_id,
                "chapter_count": len(nst_list),
                "format": format,
                "context": context
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取作品 NST 上下文失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取上下文失败: {str(e)}"
        )


@router.post("/works/{work_id}/chapters/{chapter_id}/nst/reindex")
async def reindex_chapter_nst(
    work_id: str,
    chapter_id: str,
    force_llm: bool = False,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    重新索引章节的 NST
    
    Args:
        work_id: 作品ID
        chapter_id: 章节ID
        force_llm: 是否强制使用 LLM（提升质量）
    
    Returns:
        索引结果
    """
    
    try:
        from app.models import Chapter
        from app.services.core.nst_unified_index import get_nst_unified_index
        
        # 获取章节
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == current_user.id
        ).first()
        
        if not chapter:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="章节不存在"
            )
        
        # 获取 LLM 提供者（如果需要）
        llm_provider = None
        if force_llm:
            async def llm_provider(prompt: str, system_prompt: str) -> str:
                from app.services.deepseek_service import DeepSeekService
                deepseek = DeepSeekService(db)
                response, _, _ = await deepseek.call_deepseek_api(
                    user_input=prompt,
                    system_prompt=system_prompt,
                    max_tokens=2000,
                    temperature=0.7
                )
                return response
        
        # 重新索引
        nst_index = await get_nst_unified_index(llm_provider)
        result = await nst_index.reindex_chapter(
            chapter_id=chapter.id,
            work_id=chapter.work_id,
            user_id=current_user.id,
            title=chapter.title,
            content=chapter.content,
            word_count=chapter.word_count or 0,
            force_llm=force_llm
        )
        
        if result.get('success'):
            nst = result.get('nst')
            return {
                "success": True,
                "message": "重新索引成功",
                "data": {
                    "chapter_id": chapter_id,
                    "method": nst.source,
                    "confidence": nst.confidence,
                    "nst": nst.to_dict()
                }
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"重新索引失败: {result.get('error')}"
            )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"重新索引章节失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"重新索引失败: {str(e)}"
        )


@router.get("/works/{work_id}/nst/stats")
async def get_work_nst_stats(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品的 NST 统计信息
    
    Args:
        work_id: 作品ID
    
    Returns:
        统计信息
    """
    
    try:
        from app.services.core.nst_unified_index import get_nst_unified_index
        
        # 获取所有章节的 NST
        nst_index = await get_nst_unified_index()
        nst_list = await nst_index.get_work_nst_list(work_id, current_user.id)
        
        if not nst_list:
            return {
                "success": True,
                "data": {
                    "total_chapters": 0,
                    "indexed_chapters": 0,
                    "llm_generated": 0,
                    "rule_generated": 0,
                    "avg_confidence": 0
                }
            }
        
        # 统计
        llm_count = sum(1 for nst in nst_list if nst.source == "llm")
        rule_count = sum(1 for nst in nst_list if nst.source == "rule")
        confidences = [nst.confidence for nst in nst_list if nst.confidence]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0
        
        # 情节统计
        conflicts = [nst.narrative_layer.conflict for nst in nst_list]
        moods = [nst.text_layer.mood.value for nst in nst_list]
        
        return {
            "success": True,
            "data": {
                "total_chapters": len(nst_list),
                "indexed_chapters": len(nst_list),
                "llm_generated": llm_count,
                "rule_generated": rule_count,
                "avg_confidence": round(avg_confidence, 2),
                "most_common_mood": max(set(moods), key=moods.count) if moods else None,
                "conflict_types": list(set(conflicts))[:5]
            }
        }
    
    except Exception as e:
        logger.error(f"获取 NST 统计失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取统计失败: {str(e)}"
        )

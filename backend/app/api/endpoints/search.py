"""搜索 API 端点"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Optional
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.models import User
from app.core.logging_config import get_logger
from app.services.search.novel_context_manager import get_context_manager
from app.schemas.base import ApiResponse

logger = get_logger(__name__)
router = APIRouter()


class SearchRequest(BaseModel):
    """搜索请求"""
    query: str
    work_id: str
    max_results: Optional[int] = 5
    include_content: Optional[bool] = False


class SearchResponse(BaseModel):
    """搜索响应"""
    query: str
    context: str
    results_count: int


@router.post("/search", response_model=ApiResponse)
async def search_chapters(
    request: SearchRequest,
    current_user: User = Depends(get_current_user)
):
    """
    搜索章节
    
    - **query**: 搜索查询
    - **work_id**: 作品ID
    - **max_results**: 最大结果数（默认5）
    - **include_content**: 是否包含详细内容（默认False）
    """
    try:
        # 获取上下文管理器
        context_manager = await get_context_manager()
        
        # 获取相关上下文
        context = await context_manager.get_relevant_context(
            query=request.query,
            work_id=request.work_id,
            user_id=current_user.id,
            max_chapters=request.max_results,
            include_content=request.include_content
        )
        
        return {
            "success": True,
            "message": "搜索成功",
            "data": {
                "query": request.query,
                "context": context,
                "results_count": request.max_results
            }
        }
        
    except Exception as e:
        logger.error(f"搜索失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"搜索失败: {str(e)}"
        )


@router.get("/search/analyze")
async def analyze_query(
    query: str = Query(..., description="查询文本"),
    current_user: User = Depends(get_current_user)
):
    """
    分析查询意图
    
    - **query**: 查询文本
    """
    try:
        context_manager = await get_context_manager()
        analysis = await context_manager.analyze_query(query)
        
        return {
            "success": True,
            "message": "分析成功",
            "data": analysis
        }
        
    except Exception as e:
        logger.error(f"查询分析失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"查询分析失败: {str(e)}"
        )

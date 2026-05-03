"""搜索 API 端点"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Optional
from pydantic import BaseModel

from app.api.deps import get_current_user, TokenUser
from app.models import User
from app.core.logging_config import get_logger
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
    current_user: TokenUser = Depends(get_current_user)
):
    """
    搜索章节
    
    已废弃，使用 /api/search/semantic 或 /api/search/exact 替代
    """
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="此搜索端点已废弃，请使用 /api/search/semantic 或 /api/search/exact"
    )


@router.get("/search/analyze")
async def analyze_query(
    query: str = Query(..., description="查询文本"),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    分析查询意图（简化版）
    
    - **query**: 查询文本
    """
    try:
        # 简单的查询分析
        analysis = {
            "query": query,
            "query_length": len(query),
            "has_keywords": bool(query.strip()),
            "search_type": "hybrid"  # 使用混合搜索
        }
        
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

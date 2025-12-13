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
    搜索章节（使用混合搜索：Faiss + BM25）
    
    ⚠️ 此功能已移除，请使用双通道索引的 FAISS 搜索
    
    - **query**: 搜索查询
    - **work_id**: 作品ID
    - **max_results**: 最大结果数（默认5）
    - **include_content**: 是否包含详细内容（默认False）
    """
    try:
        # 全局索引已移除，建议使用双通道索引
        logger.warning("search_chapters API 已废弃，全局索引已移除")
        
        return {
            "success": False,
            "message": "此搜索功能已移除，请使用双通道索引的 FAISS 搜索",
            "data": {
                "query": request.query,
                "results": [],
                "results_count": 0,
                "deprecated": True,
                "alternative": "使用 /api/knowledge-graph/search 进行语义搜索"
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

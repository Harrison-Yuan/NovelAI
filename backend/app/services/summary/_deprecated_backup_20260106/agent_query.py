"""
Agent 查询 API 端点

为 Agent 提供混合索引查询接口
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any

from app.core.logging_config import get_logger
from app.services.summary.hybrid_index_query import HybridIndexQuery

logger = get_logger(__name__)

router = APIRouter(prefix="/agent-query", tags=["agent-query"])


class AgentQueryRequest(BaseModel):
    """Agent 查询请求"""
    work_id: str
    question: str
    context_level: str = "auto"  # auto/macro/meso/micro/relation


class AgentQueryResponse(BaseModel):
    """Agent 查询响应"""
    query_type: str
    found: bool
    data: Optional[Dict[str, Any]] = None
    source: Optional[str] = None
    message: Optional[str] = None
    error: Optional[str] = None


@router.post("/query", response_model=AgentQueryResponse)
async def agent_query(request: AgentQueryRequest):
    """
    Agent 查询接口
    
    自动分析问题类型，选择最优查询策略：
    - macro: 查询全局大纲（L3）
    - meso: 查询剧情弧（L2）
    - micro: 查询章节详情（L1 + KuzuDB）
    - relation: 查询人物关系（KuzuDB）
    - auto: 自动判断
    """
    try:
        query_service = HybridIndexQuery(request.work_id)
        result = await query_service.query(
            question=request.question,
            context_level=request.context_level
        )
        
        return AgentQueryResponse(**result)
        
    except Exception as e:
        logger.error(f"❌ Agent 查询失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/test/{work_id}")
async def test_query(work_id: str, question: str):
    """测试查询接口"""
    
    query_service = HybridIndexQuery(work_id)
    result = await query_service.query(question)
    
    return result

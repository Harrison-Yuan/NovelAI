"""
计划批准 API 端点

实现三流架构的 Plan Stream 交互：
1. 用户批准/修改计划
2. 恢复 Graph 执行
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

from app.core.logging_config import get_logger
from app.api.endpoints._graph_continuation import _continue_graph_execution

logger = get_logger(__name__)

router = APIRouter(prefix="/api/agent/plan", tags=["agent-plan"])


class PlanApprovalRequest(BaseModel):
    """计划批准请求"""
    session_id: str
    approved: bool
    modified_plan: Optional[List[Dict[str, Any]]] = None


@router.post("/approve")
async def approve_plan(request: PlanApprovalRequest):
    """
    用户批准/修改计划，恢复 Graph 执行
    
    三流架构 Plan Stream 的关键 API。
    
    流程：
    1. 获取暂停的 Graph 状态
    2. 如果用户修改了计划，更新状态
    3. 标记 plan_approved = True
    4. 推送批准事件（到原 SSE 连接）
    5. 客户端收到事件后继续执行
    
    Args:
        request: 批准请求
        
    Returns:
        批准结果
    """
    from app.langgraph_agent.graph import get_agent_graph
    from app.langgraph_agent.sse_helper import push_plan_approved
    from app.langgraph_agent.state import update_core
    
    logger.info(f"📋 收到计划批准请求: session={request.session_id}, approved={request.approved}")
    
    try:
        graph = get_agent_graph()
        config = {"configurable": {"thread_id": request.session_id}}
        
        # 获取暂停状态
        state = await graph.aget_state(config)
        if not state:
            logger.error(f"Session not found: {request.session_id}")
            raise HTTPException(status_code=404, detail="Session not found or not paused")
        
        # 检查是否在等待批准状态
        current_mode = state.values.get("core", {}).get("mode")
        if current_mode != "awaiting_approval":
            logger.warning(f"Session {request.session_id} not in awaiting_approval mode, current: {current_mode}")
        
        # 更新状态
        new_core = {**state.values["core"], "plan_approved": True}
        
        # 如果用户修改了计划
        if request.modified_plan:
            logger.info(f"用户修改了计划：{len(request.modified_plan)} 个步骤")
            new_core["high_level_plan"] = request.modified_plan
        
        # 切换模式为 execution（准备执行）
        new_core["mode"] = "execution"
        
        new_state = {
            **state.values,
            "core": new_core
        }
        
        # 更新状态
        await graph.aupdate_state(config, new_state)
        logger.info(f"✅ 状态已更新，plan_approved=True")
        
        # 推送批准事件（前端会收到并继续显示）
        await push_plan_approved(
            approved=request.approved,
            modified_plan=request.modified_plan
        )
        
        # 🔥 关键修复：恢复 Graph 执行
        logger.info(f"🚀 恢复 Graph 执行...")
        
        # 创建异步任务继续执行
        import asyncio
        asyncio.create_task(_continue_graph_execution(request.session_id))
        
        return {
            "status": "approved" if request.approved else "rejected",
            "session_id": request.session_id,
            "modified": request.modified_plan is not None,
            "message": "计划已批准，Graph 将继续执行"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 计划批准失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to approve plan: {str(e)}"
        )


@router.get("/status/{session_id}")
async def get_plan_status(session_id: str):
    """
    获取计划状态
    
    Args:
        session_id: 会话ID
        
    Returns:
        计划状态信息
    """
    from app.langgraph_agent.graph import get_agent_graph
    
    try:
        graph = get_agent_graph()
        config = {"configurable": {"thread_id": session_id}}
        
        state = await graph.aget_state(config)
        if not state:
            raise HTTPException(status_code=404, detail="Session not found")
        
        core = state.values.get("core", {})
        
        return {
            "session_id": session_id,
            "mode": core.get("mode"),
            "plan_approved": core.get("plan_approved", False),
            "high_level_plan": core.get("high_level_plan", []),
            "current_step_index": core.get("current_step_index", 0)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 获取计划状态失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get plan status: {str(e)}"
        )

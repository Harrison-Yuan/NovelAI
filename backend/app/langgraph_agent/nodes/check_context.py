"""
上下文检查节点

检查和获取全局上下文（work_id, work_name）
"""

from typing import Dict, Any
from app.core.logging_config import get_logger
from app.langgraph_agent.state import AgentState

logger = get_logger(__name__)


async def check_context_node(state: AgentState) -> Dict[str, Any]:
    """
    上下文检查节点
    
    参考 Cursor: 上下文优先级管理
    - 优先级 1: 显式传入（explicit_work_id）
    - 优先级 2: 全局上下文（context.work_id）
    - 优先级 3: 查询数据库（最后手段）
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🔍 开始上下文检查")
    
    thoughts = []
    
    # 优先级 1: 显式传入（最高优先级）
    explicit_work_id = state.get("explicit_work_id")
    if explicit_work_id:
        logger.info(f"✅ 使用显式传入的 work_id: {explicit_work_id}")
        thoughts.append(f"使用显式传入的 work_id: {explicit_work_id}")
        
        # TODO: 查询 work_name
        # work_name = await get_work_name(explicit_work_id)
        
        return {
            "current_work_id": explicit_work_id,
            "current_work_name": None,  # 暂时为 None，后续实现查询
            "thoughts": thoughts
        }
    
    # 优先级 2: 全局上下文
    context = state.get("context", {})
    work_id = context.get("work_id")
    
    if work_id:
        logger.info(f"✅ 从上下文获取 work_id: {work_id}")
        thoughts.append(f"从上下文获取 work_id: {work_id}")
        
        # TODO: 查询 work_name
        # work_name = await get_work_name(work_id)
        
        return {
            "current_work_id": work_id,
            "current_work_name": None,  # 暂时为 None，后续实现查询
            "thoughts": thoughts
        }
    
    # 优先级 3: 查询数据库（最后手段）
    # TODO: 实现查询最近作品
    logger.warning("⚠️ 无法确定当前作品，需要用户澄清")
    thoughts.append("无法确定当前作品")
    
    return {
        "current_work_id": None,
        "current_work_name": None,
        "needs_clarification": True,
        "clarification_question": "请问您想查询哪部作品？",
        "thoughts": thoughts
    }

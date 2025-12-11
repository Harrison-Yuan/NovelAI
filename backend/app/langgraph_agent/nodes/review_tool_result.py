"""
工具结果审查节点

基于 Cursor 架构：实现 OODA 循环（Observe-Orient-Decide-Act）
"""

from typing import Dict, Any
from app.langgraph_agent.state import AgentState
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def review_tool_result_node(state: AgentState) -> Dict[str, Any]:
    """
    审查工具执行结果（OODA 的 Observe 阶段）
    
    类似 Cursor 的 LSP 检查
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🔍 审查工具执行结果（OODA - Observe）")
    
    tool_results = state.get("tool_results", [])
    
    if not tool_results:
        return {"review_passed": True}
    
    last_result = tool_results[-1]
    
    # Observe: 检查执行是否成功
    if not last_result.get("success"):
        error = last_result.get("error", "")
        error_lower = error.lower()
        
        # Orient: 分析错误类型
        if "not found" in error_lower or "不存在" in error_lower:
            return {
                "review_passed": False,
                "review_action": "retry_with_search",
                "review_reason": "资源不存在"
            }
        elif "invalid" in error_lower or "参数" in error_lower:
            return {
                "review_passed": False,
                "review_action": "fix_parameters",
                "review_reason": "参数错误"
            }
        else:
            return {
                "review_passed": False,
                "review_action": "fail",
                "review_reason": error
            }
    
    # Observe: 检查结果是否为空
    data = last_result.get("data")
    if data is None or (isinstance(data, (list, str)) and len(data) == 0):
        return {
            "review_passed": False,
            "review_action": "expand_search",
            "review_reason": "结果为空"
        }
    
    logger.info("✅ 审查通过")
    return {"review_passed": True}

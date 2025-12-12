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
        
        # 🔥 关键修复：检测工具不存在错误
        if "tool not found" in error_lower or "工具不存在" in error_lower:
            logger.error(f"❌ 严重错误：调用了不存在的工具")
            return {
                "review_passed": False,
                "review_action": "fail",  # 🔥 工具不存在应该直接失败
                "review_reason": f"工具不存在：{error}"
            }
        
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
            # 🔥 其他未知错误也应该失败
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
    
    # ==================== Cursor 模式：连续错误检测 ====================
    # 此时 last_result 已经确定存在且是成功的，所以这里不需要重新获取
    # tool_results = state.get("tool_results", []) # 已经获取
    # last_result = tool_results[-1] if tool_results else None # 已经获取
    
    consecutive_errors = state.get("consecutive_errors", 0)
    max_consecutive_errors = state.get("max_consecutive_errors", 3)
    
    if last_result and not last_result.get("success"): # 这里的逻辑是针对失败的，但我们已经处理了失败的情况
        # 工具执行失败，增加错误计数
        consecutive_errors += 1
        logger.warning(f"⚠️ 工具执行失败，连续错误次数: {consecutive_errors}/{max_consecutive_errors}")
        
        if consecutive_errors >= max_consecutive_errors:
            # 达到最大连续错误次数，强制停止
            logger.error(f"❌ 连续失败 {consecutive_errors} 次，强制停止迭代")
            return {
                "consecutive_errors": consecutive_errors,
                "should_continue": False,
                "step_budget_exhausted": True,
                "completion_reason": "max_consecutive_errors",
                "error": f"连续失败 {consecutive_errors} 次，请检查工具参数或人工介入",
                "review_passed": False,
                "review_action": "fail"
            }
    else:
        # 工具执行成功，重置错误计数
        consecutive_errors = 0
    
    # ==================== 步数跟踪 ====================
    step_count = state.get("step_count", 0) + 1
    max_steps = state.get("max_steps", 15)
    
    logger.info(f"📊 当前步数: {step_count}/{max_steps}")
    
    if step_count >= max_steps:
        # 达到最大步数限制
        logger.warning(f"⚠️ 达到最大步数限制 {max_steps}，停止迭代")
        return {
            "step_count": step_count,
            "consecutive_errors": consecutive_errors,
            "should_continue": False,
            "step_budget_exhausted": True,
            "completion_reason": "max_steps_reached",
            "review_passed": True,  # 虽然达到限制，但不算失败
            "review_action": "continue"
        }
    
    # 返回更新后的状态
    logger.info("✅ 审查通过")
    return {
        "step_count": step_count,
        "consecutive_errors": consecutive_errors,
        "review_passed": True,
        "review_action": "continue"
    }

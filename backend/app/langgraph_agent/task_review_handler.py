"""
Task Review Handler - 任务审核处理器

职责：
1. 解析用户对任务的审核响应
2. 更新 Graph 状态
3. 恢复 Graph 执行
"""

from typing import Dict, Any
from sqlalchemy.orm import Session

from app.langgraph_agent.graph import get_agent_graph
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def handle_task_review(
    user_input: str,
    state: Any,
    session_id: str,
    db: Session
) -> Dict[str, Any]:
    """
    处理用户对任务的审核响应
    
    Args:
        user_input: 用户输入
        state: 当前 Graph 状态
        session_id: 会话ID
        db: 数据库会话
        
    Returns:
        处理结果字典
    """
    logger.info(f"📋 处理任务审核: session_id={session_id}, input={user_input[:50]}")
    
    user_input_lower = user_input.lower().strip()
    
    # 解析用户意图
    action = None
    
    # 继续执行
    if any(keyword in user_input_lower for keyword in ["继续", "continue", "ok", "好的", "可以"]):
        action = "continue"
        logger.info("✅ 用户选择：继续执行")
    
    # 跳过此步骤
    elif any(keyword in user_input_lower for keyword in ["跳过", "skip", "略过"]):
        action = "skip"
        logger.info("⏭️ 用户选择：跳过此步骤")
    
    # 调整计划
    elif any(keyword in user_input_lower for keyword in ["调整", "修改", "改", "adjust"]):
        action = "adjust"
        logger.info("🔄 用户选择：调整计划")
    
    # 终止执行
    elif any(keyword in user_input_lower for keyword in ["终止", "停止", "取消", "不要", "terminate", "stop", "cancel"]):
        action = "terminate"
        logger.info("🛑 用户选择：终止执行")
    
    else:
        # 默认：继续执行
        action = "continue"
        logger.info("ℹ️ 无法识别用户意图，默认继续执行")
    
    # 更新 Graph 状态
    try:
        graph = get_agent_graph()
        config = {"configurable": {"thread_id": session_id}}
        
        # 获取当前状态
        current_state = await graph.aget_state(config)
        
        if not current_state:
            logger.error("❌ 无法获取当前状态")
            return {
                "action": "error",
                "message": "无法获取当前状态"
            }
        
        # 更新状态：设置 task_review_action
        updated_values = {
            **current_state.values,
            "core": {
                **current_state.values.get("core", {}),
                "task_review_action": action
            }
        }
        
        # 更新状态
        await graph.aupdate_state(config, updated_values)
        
        logger.info(f"✅ 状态已更新: task_review_action={action}")
        
        return {
            "action": action,
            "message": f"已{_get_action_message(action)}"
        }
        
    except Exception as e:
        logger.error(f"❌ 更新状态失败: {e}", exc_info=True)
        return {
            "action": "error",
            "message": f"更新状态失败: {str(e)}"
        }


def _get_action_message(action: str) -> str:
    """获取动作的友好消息"""
    messages = {
        "continue": "继续执行",
        "skip": "跳过此步骤",
        "adjust": "调整计划",
        "terminate": "终止执行"
    }
    return messages.get(action, "处理")


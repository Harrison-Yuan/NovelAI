"""
计划审批处理函数
"""

import asyncio
from typing import Dict, Any
from app.core.logging_config import get_logger
from app.langgraph_agent.intent_classifier import classify_user_intent
from app.langgraph_agent.graph import get_agent_graph

logger = get_logger(__name__)


async def handle_plan_approval(
    user_input: str,
    state: Any,
    session_id: str,
    db: Any
) -> Dict[str, Any]:
    """
    处理用户对计划的审批响应
    
    Args:
        user_input: 用户输入
        state: Graph 当前状态
        session_id: 会话ID
        db: 数据库连接
    
    Returns:
        {
            "action": "approve" | "replan" | "reject",
            "new_plan": [...] // 如果是 replan
        }
    """
    current_plan = state.values.get("core", {}).get("high_level_plan", [])
    current_mode = state.values.get("core", {}).get("mode", "")
    
    logger.info(f"📋 处理计划审批: mode={current_mode}, plan_steps={len(current_plan)}")
    
    # 使用意图分类器
    intent = classify_user_intent(user_input)
    
    logger.info(f"🔍 意图识别结果: {intent}")
    
    # 处理不同意图
    if intent == "approve":
        # 直接批准
        await update_state_approved(session_id)
        return {"action": "approve"}
    
    elif intent == "reject":
        # 拒绝
        await update_state_cancelled(session_id)
        return {"action": "reject"}
    
    elif intent == "modify":
        # 需要修改计划
        new_plan = await regenerate_plan_with_feedback(
            current_plan=current_plan,
            user_feedback=user_input,
            session_id=session_id
        )
        return {"action": "replan", "new_plan": new_plan}
    
    else:
        # 未知意图，默认批准
        logger.warning(f"⚠️ 未知意图，默认批准: {intent}")
        await update_state_approved(session_id)
        return {"action": "approve"}


async def update_state_approved(session_id: str):
    """更新Graph状态为已批准"""
    graph = get_agent_graph()
    config = {"configurable": {"thread_id": session_id}}
    
    state = await graph.aget_state(config)
    if not state:
        logger.error(f"Session not found: {session_id}")
        return
    
    # 🔥 关键修复：更新 review_status 为 approved
    new_core = {
        **state.values["core"],
        "plan_approved": True,
        "mode": "executing",
        "review_status": "approved",  # 🔥 添加这个字段
        "awaiting_confirmation": False  # 🔥 不再等待确认
    }
    
    new_state = {
        **state.values,
        "core": new_core
    }
    
    await graph.aupdate_state(config, new_state)
    logger.info(f"✅ 状态已更新，plan_approved=True, mode=executing, review_status=approved")


async def update_state_cancelled(session_id: str):
    """更新Graph状态为已取消"""
    graph = get_agent_graph()
    config = {"configurable": {"thread_id": session_id}}
    
    state = await graph.aget_state(config)
    if not state:
        logger.error(f"Session not found: {session_id}")
        return
    
    # 🔥 更新状态为已拒绝
    new_core = {
        **state.values["core"],
        "mode": "cancelled",
        "review_status": "rejected",  # 🔥 添加这个字段
        "plan_approved": False,
        "awaiting_confirmation": False
    }
    
    new_state = {
        **state.values,
        "core": new_core
    }
    
    await graph.aupdate_state(config, new_state)
    logger.info(f"✅ 状态已更新，mode=cancelled, review_status=rejected")


async def regenerate_plan_with_feedback(
    current_plan: list,
    user_feedback: str,
    session_id: str
) -> list:
    """
    根据用户反馈重新生成计划
    
    Args:
        current_plan: 当前计划
        user_feedback: 用户反馈
        session_id: 会话ID
    
    Returns:
        新的计划列表
    """
    from app.llm.factory import get_llm_provider
    from app.llm.base import Message
    from app.langgraph_agent.token_budget import get_supervisor_model
    
    # 格式化当前计划
    plan_text = "\n".join([
        f"{i+1}. {step['description']} (类型: {step['type']}, 目标: {step['objective']})"
        for i, step in enumerate(current_plan)
    ])
    
    prompt = f"""你是一个计划生成助手。当前有以下执行计划：

当前计划：
{plan_text}

用户反馈：
"{user_feedback}"

请根据用户反馈修改计划，返回新的计划列表。

要求：
1. 保持 JSON 格式
2. 每个步骤包含：step_id, description, type, objective
3. type 可以是：architect, lore_keeper, ghostwriter, polisher

返回格式（只返回 JSON 数组，不要有其他内容）：
[
    {{
        "step_id": "1",
        "description": "...",
        "type": "...",
        "objective": "..."
    }},
    ...
]
"""
    
    llm_client = get_llm_provider(get_supervisor_model())  # Supervisor 层统一用 V4 Pro
    messages = [Message(role="user", content=prompt)]
    response = await llm_client.chat(messages)
    
    # 解析 JSON
    import json
    import re
    
    content = response.content if hasattr(response, 'content') else str(response)
    content = content.strip()
    
    # 尝试提取 JSON 数组
    json_match = re.search(r'\[.*\]', content, re.DOTALL)
    if json_match:
        json_str = json_match.group(0)
    else:
        json_str = content
    
    new_plan = json.loads(json_str)
    
    logger.info(f"✏️ 重新生成计划，步骤数：{len(new_plan)}")
    return new_plan

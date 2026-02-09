"""
Checkpoint 读档时机判断逻辑
根据当前状态和用户意图，决定是否恢复执行（读档）或创建新对话
"""

from typing import Any, Dict, Tuple, AsyncGenerator
from app.core.logging_config import get_logger
from app.langgraph_agent.intent_classifier import classify_user_intent
from app.langgraph_agent.sse_helper import sse_event

logger = get_logger(__name__)


async def determine_execution_mode(
    state: Any,
    user_input: str,
    session_id: str,
    db: Any
) -> Tuple[bool, bool, AsyncGenerator[str, None] | None]:
    """
    判断执行模式
    
    Args:
        state: LangGraph 状态快照
        user_input: 用户输入
        session_id: 会话ID
        db: 数据库会话
        
    Returns:
        (should_resume, should_create_new, response_generator)
        - should_resume: 是否恢复执行（读档）
        - should_create_new: 是否创建新对话（新建）
        - response_generator: 如果不执行，返回响应生成器；否则为 None
    """
    
    # 情况1：没有 Checkpoint
    if not state or not state.next:
        logger.info("📋 判断：没有 Checkpoint → 创建新对话")
        return (False, True, None)
    
    # 情况2：有 Checkpoint
    logger.info(f"📋 判断：检测到 Checkpoint，next={state.next}")
    
    core = state.values.get("core", {})
    mode = core.get("mode", "")
    current_step_index = core.get("current_step_index", 0)
    plan = core.get("high_level_plan", [])
    
    logger.info(f"   mode={mode}, step={current_step_index}/{len(plan)}")
    
    # 🔥 根据 mode 判断
    
    # 2.1 等待计划审批
    if mode == "awaiting_approval":
        return await handle_plan_approval_mode(
            user_input=user_input,
            state=state,
            session_id=session_id,
            db=db
        )
    
    # 2.2 等待任务审核
    elif mode == "awaiting_task_review":
        return await handle_task_review_mode(
            user_input=user_input,
            state=state,
            session_id=session_id,
            db=db
        )
    
    # 2.3 正在执行中
    elif mode == "executing":
        return await handle_executing_mode(
            user_input=user_input,
            state=state,
            current_step_index=current_step_index,
            plan=plan,
            session_id=session_id
        )
    
    # 2.4 任务已完成
    elif mode == "completed":
        logger.info("📋 判断：任务已完成 → 创建新对话")
        return (False, True, None)
    
    # 2.5 任务已取消
    elif mode == "cancelled":
        logger.info("📋 判断：任务已取消 → 创建新对话")
        return (False, True, None)
    
    # 2.6 未知状态（默认恢复）
    else:
        logger.warning(f"📋 判断：未知状态 {mode} → 默认恢复执行")
        return (True, False, None)


async def handle_plan_approval_mode(
    user_input: str,
    state: Any,
    session_id: str,
    db: Any
) -> Tuple[bool, bool, AsyncGenerator[str, None] | None]:
    """处理计划审批模式"""
    
    logger.info("📋 模式：等待计划审批")
    
    from app.langgraph_agent.plan_approval_handler import handle_plan_approval
    
    result = await handle_plan_approval(
        user_input=user_input,
        state=state,
        session_id=session_id,
        db=db
    )
    
    if result["action"] == "approve":
        # 用户批准 → 读档继续
        logger.info("✅ 用户批准计划 → 读档")
        
        async def response_gen():
            yield sse_event("content", content="✅ 收到，正在按计划执行...\n\n")
        
        # 🔥 返回 None 作为 response_gen，让主流程推送确认消息
        return (True, False, None)
    
    elif result["action"] == "replan":
        # 用户要求修改 → 推送新计划，不执行
        logger.info("✏️ 用户要求修改 → 推送新计划")
        
        async def response_gen():
            yield sse_event("content", content="📝 已根据您的要求调整计划，请查看：\n\n")
            yield sse_event("plan_generated", plan=result["new_plan"], requires_approval=True)
            yield sse_event("session_end", reason="awaiting_approval")
        
        return (False, False, response_gen())
    
    elif result["action"] == "reject":
        # 用户拒绝 → 不执行
        logger.info("❌ 用户拒绝计划 → 不执行")
        
        async def response_gen():
            yield sse_event("content", content="❌ 已取消计划，如需重新开始请告诉我。")
            yield sse_event("session_end", reason="user_rejected")
        
        return (False, False, response_gen())
    
    else:
        # 未知操作，默认不执行
        logger.warning(f"⚠️ 未知操作: {result.get('action')} → 不执行")
        return (False, False, None)


async def handle_task_review_mode(
    user_input: str,
    state: Any,
    session_id: str,
    db: Any
) -> Tuple[bool, bool, AsyncGenerator[str, None] | None]:
    """处理任务审核模式"""
    
    logger.info("📋 模式：等待任务审核")
    
    from app.langgraph_agent.task_review_handler import handle_task_review
    
    result = await handle_task_review(
        user_input=user_input,
        state=state,
        session_id=session_id,
        db=db
    )
    
    if result["action"] in ["continue", "skip", "adjust"]:
        # 用户选择继续/跳过/调整 → 读档继续
        logger.info(f"✅ 用户选择 {result['action']} → 读档")
        
        # 🔥 返回 None，不推送额外消息，直接继续执行
        return (True, False, None)
    
    elif result["action"] == "terminate":
        # 用户终止 → 不执行
        logger.info("🛑 用户终止执行 → 不执行")
        
        async def response_gen():
            yield sse_event("content", content="🛑 已终止执行。")
            yield sse_event("session_end", reason="user_terminated")
        
        return (False, False, response_gen())
    
    else:
        # 错误
        logger.error(f"❌ 处理失败 → 不执行")
        
        async def response_gen():
            yield sse_event("error", error=result.get("message", "处理失败"))
            yield sse_event("session_end", reason="error")
        
        return (False, False, response_gen())


async def handle_executing_mode(
    user_input: str,
    state: Any,
    current_step_index: int,
    plan: list,
    session_id: str
) -> Tuple[bool, bool, AsyncGenerator[str, None] | None]:
    """处理执行中模式"""
    
    logger.info(f"📋 模式：正在执行中 (步骤 {current_step_index}/{len(plan)})")
    
    # 构建上下文信息，传递给意图分类器
    context = {
        "mode": "executing",
        "current_step": current_step_index,
        "total_steps": len(plan),
        "plan_summary": f"{len(plan)} 个步骤的执行计划" if plan else "",
    }
    
    intent = classify_user_intent(user_input, context=context)
    logger.info(f"🎯 用户意图：{intent}")
    
    # 🔥 特殊处理：如果当前步骤是 0，说明刚生成计划
    if current_step_index == 0:
        if intent in ["cancel", "reject"]:
            # 用户明确拒绝 → 取消任务
            logger.info("🛑 用户拒绝计划 → 取消任务")
            
            from app.langgraph_agent.graph import get_agent_graph
            
            graph = get_agent_graph()
            config = {"configurable": {"thread_id": session_id}}
            
            await graph.aupdate_state(config, {
                "core": {
                    **state.values.get("core", {}),
                    "mode": "cancelled"
                }
            })
            
            async def response_gen():
                yield sse_event("content", content="❌ 已取消当前任务。")
                yield sse_event("session_end", reason="user_cancelled")
            
            return (False, False, response_gen())
        
        elif intent == "status":
            # 用户询问进度 → 返回进度
            logger.info("📊 返回进度 → 不执行")
            
            progress_msg = f"📊 **当前进度**\n\n"
            progress_msg += f"- 总步骤：{len(plan)}\n"
            progress_msg += f"- 已完成：{current_step_index}\n"
            progress_msg += f"- 进度：0%\n\n"
            progress_msg += "💡 输入任意消息可开始执行任务"
            
            async def response_gen():
                yield sse_event("content", content=progress_msg)
                yield sse_event("session_end", reason="status_query")
            
            return (False, False, response_gen())
        
        elif intent == "new_task":
            # 🔥 用户提出新任务 → 创建新对话，不继续旧计划
            logger.info(f"🆕 步骤0，检测到新任务 → 创建新对话")
            
            # 取消旧任务
            from app.langgraph_agent.graph import get_agent_graph
            
            graph = get_agent_graph()
            config = {"configurable": {"thread_id": session_id}}
            
            await graph.aupdate_state(config, {
                "core": {
                    **state.values.get("core", {}),
                    "mode": "cancelled"
                }
            })
            
            return (False, True, None)
        
        elif intent in ["continue", "approve"]:
            # 用户明确批准 → 继续执行
            logger.info(f"✅ 步骤0，用户批准 → 继续执行")
            return (True, False, None)
        
        else:
            # 🔥 未知意图，默认视为新任务（避免答非所问）
            logger.info(f"⚠️ 步骤0，未知意图 → 创建新对话")
            
            # 取消旧任务
            from app.langgraph_agent.graph import get_agent_graph
            
            graph = get_agent_graph()
            config = {"configurable": {"thread_id": session_id}}
            
            await graph.aupdate_state(config, {
                "core": {
                    **state.values.get("core", {}),
                    "mode": "cancelled"
                }
            })
            
            return (False, True, None)
    
    # 非步骤0的情况，按原有逻辑处理
    if intent in ["continue", "approve"]:
        # 用户要求继续 → 读档
        logger.info("✅ 继续执行 → 读档")
        
        # 🔥 返回 None，不推送额外消息，直接继续执行
        return (True, False, None)
    
    elif intent == "status":
        # 用户询问进度 → 返回进度，不执行
        logger.info("📊 返回进度 → 不执行")
        
        progress_msg = f"📊 **当前进度**\n\n"
        progress_msg += f"- 总步骤：{len(plan)}\n"
        progress_msg += f"- 已完成：{current_step_index}\n"
        progress_msg += f"- 进度：{int(current_step_index / len(plan) * 100) if len(plan) > 0 else 0}%\n\n"
        
        if current_step_index < len(plan):
            current_step = plan[current_step_index]
            progress_msg += f"**正在执行：**\n{current_step.get('description', '')}\n\n"
        
        progress_msg += "💡 输入 '继续' 可继续执行任务"
        
        async def response_gen():
            yield sse_event("content", content=progress_msg)
            yield sse_event("session_end", reason="status_query")
        
        return (False, False, response_gen())
    
    elif intent == "cancel":
        # 用户取消 → 更新状态为 cancelled，不执行
        logger.info("🛑 取消任务 → 不执行")
        
        from app.langgraph_agent.graph import get_agent_graph
        
        graph = get_agent_graph()
        config = {"configurable": {"thread_id": session_id}}
        
        # 更新状态为 cancelled
        await graph.aupdate_state(config, {
            "core": {
                **state.values.get("core", {}),
                "mode": "cancelled"
            }
        })
        
        async def response_gen():
            yield sse_event("content", content="❌ 已取消当前任务。")
            yield sse_event("session_end", reason="user_cancelled")
        
        return (False, False, response_gen())
    
    elif intent == "new_task":
        # 用户提出新任务 → 询问是否打断，不执行
        logger.info("🆕 新任务 → 询问用户")
        
        async def response_gen():
            yield sse_event("content", content=(
                "⚠️ **当前有任务正在执行中**\n\n"
                f"进度：{current_step_index}/{len(plan)} 步骤\n\n"
                "**请选择：**\n"
                "1. 输入 '继续' 完成当前任务\n"
                "2. 输入 '取消' 放弃当前任务并开始新任务\n\n"
                "💡 提示：取消后当前进度将丢失"
            ))
            yield sse_event("session_end", reason="awaiting_user_choice")
        
        return (False, False, response_gen())
    
    else:
        # 未知意图，默认继续
        logger.warning(f"⚠️ 未知意图 → 默认读档")
        return (True, False, None)


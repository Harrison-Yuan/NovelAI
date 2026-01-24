"""
Executor Node - Subagent 调度器

职责：
1. 从 high_level_plan 中获取当前步骤
2. 根据步骤类型路由到对应 Subagent
3. 准备 Subagent 执行所需的上下文
4. 调用 Subagent 并回填结果
5. 更新循环状态
"""

from typing import Dict, Any
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.subagents import get_subagent_registry

# 🔥 双层 Agent 事件推送
from app.langgraph_agent.sse_helper import (
    push_main_step_start,
    push_main_step_complete,
    push_subagent_start,
    push_subagent_end
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def prepare_subagent_context(
    state: AgentState,
    current_step: Dict[str, Any],
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    准备 Subagent 执行所需的上下文
    
    Args:
        state: 当前状态
        current_step: 当前步骤
        runtime: 运行时上下文
        
    Returns:
        Subagent 上下文字典
    """
    core = state["core"]
    
    # 基础上下文
    context = {
        "work_id": core.get("work_id"),
        "user_id": core.get("user_id"),
        "session_id": core.get("session_id"),
        "novel_context": core.get("novel_context", {}),
        
        # 运行时资源
        "db": runtime.context.db,
        "user": runtime.context.user,
        
        # 步骤要求的上下文
        "required_context": current_step.get("requires_context", []),
        
        # 之前步骤的结果（用于依赖）
        "previous_results": core.get("subagent_results", []),
        
        # 对话历史
        "context_data": core.get("context_data", {}),
    }
    
    logger.info(f"📦 准备 Subagent 上下文: {list(context.keys())}")
    
    return context

async def executor_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Executor Node - 调度 Subagent 执行任务
    
    三流架构支持：
    - 检查 plan_approved 状态（interrupt 机制）
    - 推送 Subagent 启动/完成事件（Thought Stream）
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态
    """
    logger.info("🎯 Executor Node: 开始调度 Subagent...")
    
    core = state["core"]
    runtime_state = state["runtime"]
    session_id = core.get("session_id")
    
    # 🔥 检查计划是否已批准（三流架构 - Plan Stream）
    plan_approved = core.get("plan_approved", False)
    mode = core.get("mode", "")
    
    if mode == "awaiting_approval" and not plan_approved:
        logger.info("⏸️ 计划尚未批准，Graph 将在此暂停（interrupt）")
        # 🔥 关键：这里返回 state 不做任何修改
        # LangGraph 的 interrupt_before 机制会在这里暂停
        # 等待 /api/agent/plan/approve 更新状态后恢复
        return state
    
    # 获取计划和当前索引
    high_level_plan = core.get("high_level_plan", [])
    current_step_index = core.get("current_step_index", 0)
    subagent_results = core.get("subagent_results", [])
    
    # 检查是否所有步骤都已完成
    if current_step_index >= len(high_level_plan):
        logger.info("✅ 所有步骤已完成")
        
        return update_runtime(state,
            plan_completed=True,
            current_subagent=None
        )
    
    # 获取当前步骤
    current_step = high_level_plan[current_step_index]
    step_id = current_step.get("step_id", str(current_step_index))
    step_type = current_step.get("type", "query")
    objective = current_step.get("objective", current_step.get("description", ""))
    
    logger.info(f"📋 执行步骤 {current_step_index + 1}/{len(high_level_plan)}")
    logger.info(f"   类型: {step_type}")
    logger.info(f"   目标: {objective}")
    
    # 🔥 推送主 Agent 战略步骤开始事件
    await push_main_step_start(
        step_index=current_step_index,
        step_name=objective,
        total_steps=len(high_level_plan)
    )
    
    # 🔥 推送 Subagent 启动事件（战术层）
    await push_subagent_start(
        subagent_name=step_type,
        task_description=objective
    )
    
    try:
        # 获取 Subagent 注册表
        registry = get_subagent_registry()
        
        # 路由到对应 Subagent
        subagent = registry.get(step_type)
        
        if subagent is None:
            error_msg = f"未找到处理 '{step_type}' 的 Subagent"
            logger.error(f"❌ {error_msg}")
            
            # 🔥 推送失败事件
            await push_subagent_end(success=False)
            await push_main_step_complete(
                step_index=current_step_index,
                step_name=objective,
                result_summary=error_msg[:100]
            )
            
            # 记录失败结果
            failed_result = {
                "step_id": step_id,
                "step_index": current_step_index,
                "type": step_type,
                "success": False,
                "error": error_msg,
                "result": None,
                "reasoning": f"Subagent 不存在"
            }
            
            subagent_results.append(failed_result)
            
            # 移动到下一步（即使失败也继续）
            return {
                **update_core(state,
                    current_step_index=current_step_index + 1,
                    subagent_results=subagent_results
                ),
                **update_runtime(state,
                    current_subagent=None
                )
            }
        
        # 准备上下文
        subagent_context = prepare_subagent_context(state, current_step, runtime)
        
        # 更新运行时状态
        updated_state = update_runtime(state,
            current_subagent=step_type,
            subagent_context=subagent_context
        )
        
        # 执行 Subagent
        logger.info(f"🚀 调用 {step_type} Subagent...")
        
        result = await subagent.execute(
            objective=objective,
            context=subagent_context
        )
        
        logger.info(f"{'✅' if result.success else '❌'} Subagent 执行{'成功' if result.success else '失败'}")
        
        # 🔥 推送 Subagent 完成事件（战术层）
        await push_subagent_end(
            success=result.success
        )
        
        # 🔥 推送主 Agent 步骤完成事件（战略层）
        result_summary = result.reasoning or ("执行成功" if result.success else result.error or "未知错误")
        await push_main_step_complete(
            step_index=current_step_index,
            step_name=objective,
            result_summary=result_summary[:100]  # 限制长度
        )
        
        # 记录结果
        subagent_result = {
            "step_id": step_id,
            "step_index": current_step_index,
            "type": step_type,
            "success": result.success,
            "result": result.result,
            "reasoning": result.reasoning,
            "metadata": result.metadata,
            "error": result.error
        }
        
        subagent_results.append(subagent_result)
        
        # 移动到下一步
        next_index = current_step_index + 1
        
        logger.info(f"📊 进度: {next_index}/{len(high_level_plan)}")
        
        # 返回更新的状态
        return {
            **update_core(updated_state,
                current_step_index=next_index,
                subagent_results=subagent_results
            ),
            **update_runtime(updated_state,
                current_subagent=None,
                plan_completed=(next_index >= len(high_level_plan))
            )
        }
        
    except Exception as e:
        logger.error(f"❌ Executor 执行失败: {e}", exc_info=True)
        
        # 🔥 推送失败事件
        await push_subagent_end(success=False)
        await push_main_step_complete(
            step_index=current_step_index,
            step_name=objective,
            result_summary=f"执行异常: {str(e)[:80]}"
        )
        
        # 记录失败
        failed_result = {
            "step_id": step_id,
            "step_index": current_step_index,
            "type": step_type,
            "success": False,
            "error": str(e),
            "result": None,
            "reasoning": f"执行异常"
        }
        
        subagent_results.append(failed_result)
        
        # 更新状态（标记错误但继续）
        return {
            **update_core(state,
                current_step_index=current_step_index + 1,
                subagent_results=subagent_results,
                error=str(e)
            ),
            **update_runtime(state,
                current_subagent=None
            )
        }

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
from app.langgraph_agent.sse_helper import push_status, push_execution_block, get_next_block_id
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
    Executor Node - Subagent 调度器
    
    核心流程：
    1. 检查是否还有待执行的步骤
    2. 获取当前步骤
    3. 路由到对应 Subagent
    4. 准备上下文
    5. 执行 Subagent
    6. 回填结果
    7. 更新索引
    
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
    
    # 推送状态
    await push_status("executing", f"执行步骤 {current_step_index + 1}: {objective[:50]}...")
    
    # 创建执行块
    block_id = get_next_block_id(session_id)
    await push_execution_block(
        block_id=block_id,
        block_type="subagent",
        title=f"🤖 {step_type.capitalize()} Subagent",
        status="running",
        content=f"目标: {objective}"
    )
    
    try:
        # 获取 Subagent 注册表
        registry = get_subagent_registry()
        
        # 路由到对应 Subagent
        subagent = registry.get(step_type)
        
        if subagent is None:
            error_msg = f"未找到处理 '{step_type}' 的 Subagent"
            logger.error(f"❌ {error_msg}")
            
            # 推送失败块
            await push_execution_block(
                block_id=block_id,
                block_type="subagent",
                title=f"🤖 {step_type.capitalize()} Subagent",
                status="failed",
                content=error_msg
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
        
        # 推送完成块
        await push_execution_block(
            block_id=block_id,
            block_type="subagent",
            title=f"🤖 {step_type.capitalize()} Subagent",
            status="completed" if result.success else "failed",
            content=result.reasoning if result.success else result.error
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
        
        # 推送失败块
        await push_execution_block(
            block_id=block_id,
            block_type="subagent",
            title=f"🤖 {step_type.capitalize()} Subagent",
            status="failed",
            content=f"执行失败: {str(e)}"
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

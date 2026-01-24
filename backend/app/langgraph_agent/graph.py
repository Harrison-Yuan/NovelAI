"""
LangGraph Agent Main Graph - 11 Node Architecture

架构图匹配：
                    用户输入
                       ↓
                 intent_router
                 ↓    ↓    ↓
              chat query creation
               ↓     ↓      ↓
          chat_bot  sub_  planner
               ↓   lore     ↓
               ↓   keeper  human_review_plan
               ↓     ↓      ↓ approved  ↓ rejected
               ↓     ↓   executor   loop_manager
               ↓     ↓      ↓           ↓
               ↓     ↓   subagents     回到 planner
               ↓     ↓      ↓
               ↓     ↓   human_review_result
               ↓     ↓      ↓ approved  ↓ rejected
               ↓     ↓   applier    loop_manager
               ↓     ↓      ↓
               └─────┴──────┴──→ END
"""

from typing import Dict, Any, Literal
from langgraph.graph import StateGraph, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.memory import MemorySaver

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.nodes import (
    # 管理层
    intent_router_node,
    get_next_node,
    output_node,
    planner_node,
    executor_node,
    human_review_node,
    loop_manager_node,
    applier_node,
)
from app.langgraph_agent.subagents import get_subagent_registry
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 全局状态图实例
_agent_graph = None


# ==================== 路由函数 ====================

def route_after_plan_review(state: AgentState) -> str:
    """计划审核后的路由"""
    core = state["core"]
    review_status = core.get("review_status", "pending")
    
    logger.info(f"📋 计划审核结果: {review_status}")
    
    if review_status in ["approved", "modified"]:
        return "executor"
    else:
        return "loop_manager"


def route_executor_to_subagent(state: AgentState) -> str:
    """根据当前步骤类型路由到对应 Subagent"""
    core = state["core"]
    plan = core.get("high_level_plan", [])
    current_index = core.get("current_step_index", 0)
    runtime_state = state.get("runtime", {})
    intent = runtime_state.get("intent", "")
    
    if current_index >= len(plan):
        logger.info("✅ 所有步骤完成")
        
        # 如果是简单查询，直接输出，跳过审核
        if intent == "query" and len(plan) == 0:
            logger.info("   → 简单查询，跳过审核，直接输出")
            return "output"
        
        # 其他情况需要审核
        logger.info("   → 进入结果审核")
        return "human_review_result"
    
    current_step = plan[current_index]
    step_type = current_step.get("type", "query")
    
    # 路由映射
    route_map = {
        "query": "sub_lore_keeper",
        "generation": "sub_ghostwriter",
        "editing": "sub_architect",
        "consistency": "sub_polisher",
    }
    
    next_node = route_map.get(step_type, "sub_lore_keeper")
    logger.info(f"📌 步骤 {current_index + 1}: {step_type} → {next_node}")
    
    return next_node


def route_after_result_review(state: AgentState) -> str:
    """结果审核后的路由"""
    core = state["core"]
    review_status = core.get("review_status", "pending")
    
    logger.info(f"📝 结果审核: {review_status}")
    
    if review_status in ["approved", "modified"]:
        return "applier"
    else:
        return "loop_manager_result"


def route_loop_manager_plan(state: AgentState) -> str:
    """计划回滚后的路由"""
    metrics = state.get("metrics", {})
    retry_count = metrics.get("retry_count", 0)
    
    if retry_count >= 3:
        return "end"
    return "planner"


def route_loop_manager_result(state: AgentState) -> str:
    """结果回滚后的路由"""
    metrics = state.get("metrics", {})
    retry_count = metrics.get("retry_count", 0)
    
    if retry_count >= 3:
        return "end"
    return "executor"


# ==================== Subagent 节点包装器 ====================

async def sub_lore_keeper_node(state: AgentState, runtime) -> Dict[str, Any]:
    """LoreKeeper 节点 - 设定/知识查询"""
    logger.info("📚 Sub LoreKeeper: 执行查询...")
    
    core = state["core"]
    runtime_state = state.get("runtime", {})
    intent = runtime_state.get("intent", "")
    plan = core.get("high_level_plan", [])
    current_index = core.get("current_step_index", 0)
    
    # 获取当前步骤目标
    objective = ""
    if current_index < len(plan):
        objective = plan[current_index].get("objective", plan[current_index].get("description", ""))
    else:
        objective = core.get("user_input", "")
    
    registry = get_subagent_registry()
    subagent = registry.get("query")
    
    if subagent is None:
        logger.error("❌ LoreKeeper 未注册")
        return update_core(state,
            current_step_index=current_index + 1,
            error="LoreKeeper 未注册"
        )
    
    context = {
        "work_id": core.get("work_id"),
        "user_id": core.get("user_id"),
        "session_id": core.get("session_id"),
        "novel_context": core.get("novel_context", {}),
        "db": runtime.context.db if hasattr(runtime, 'context') else None,
        "user": runtime.context.user if hasattr(runtime, 'context') else None,
    }
    
    result = await subagent.execute(objective=objective, context=context)
    
    # 记录结果
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "step_index": current_index,
        "type": "query",
        "success": result.success,
        "result": result.result,
        "error": result.error
    })
    
    # 如果是简单查询（intent=query 且无计划），标记为完成
    if intent == "query" and len(plan) == 0:
        logger.info("📤 简单查询完成，准备输出")
        return update_core(state,
            current_step_index=current_index + 1,
            subagent_results=subagent_results,
            mode="completed"
        )
    
    return update_core(state,
        current_step_index=current_index + 1,
        subagent_results=subagent_results
    )


async def sub_ghostwriter_node(state: AgentState, runtime) -> Dict[str, Any]:
    """Ghostwriter 节点 - 写作生成"""
    logger.info("✍️ Sub Ghostwriter: 执行写作...")
    
    core = state["core"]
    current_index = core.get("current_step_index", 0)
    
    registry = get_subagent_registry()
    subagent = registry.get("generation")
    
    if subagent is None:
        return update_core(state, current_step_index=current_index + 1, error="Ghostwriter 未注册")
    
    plan = core.get("high_level_plan", [])
    objective = plan[current_index].get("objective", "") if current_index < len(plan) else ""
    
    context = {
        "work_id": core.get("work_id"),
        "user_id": core.get("user_id"),
        "session_id": core.get("session_id"),
        "novel_context": core.get("novel_context", {}),
        "db": runtime.context.db if hasattr(runtime, 'context') else None,
        "user": runtime.context.user if hasattr(runtime, 'context') else None,
    }
    
    result = await subagent.execute(objective=objective, context=context)
    
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "step_index": current_index,
        "type": "generation",
        "success": result.success,
        "result": result.result,
        "error": result.error
    })
    
    return update_core(state,
        current_step_index=current_index + 1,
        subagent_results=subagent_results
    )


async def sub_architect_node(state: AgentState, runtime) -> Dict[str, Any]:
    """Architect 节点 - 大纲设计"""
    logger.info("🏗️ Sub Architect: 执行大纲设计...")
    
    core = state["core"]
    current_index = core.get("current_step_index", 0)
    
    registry = get_subagent_registry()
    subagent = registry.get("editing")
    
    if subagent is None:
        return update_core(state, current_step_index=current_index + 1, error="Architect 未注册")
    
    plan = core.get("high_level_plan", [])
    objective = plan[current_index].get("objective", "") if current_index < len(plan) else ""
    
    context = {
        "work_id": core.get("work_id"),
        "user_id": core.get("user_id"),
        "session_id": core.get("session_id"),
        "novel_context": core.get("novel_context", {}),
        "db": runtime.context.db if hasattr(runtime, 'context') else None,
        "user": runtime.context.user if hasattr(runtime, 'context') else None,
    }
    
    result = await subagent.execute(objective=objective, context=context)
    
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "step_index": current_index,
        "type": "editing",
        "success": result.success,
        "result": result.result,
        "error": result.error
    })
    
    return update_core(state,
        current_step_index=current_index + 1,
        subagent_results=subagent_results
    )


async def sub_polisher_node(state: AgentState, runtime) -> Dict[str, Any]:
    """Polisher 节点 - 润色检查"""
    logger.info("✨ Sub Polisher: 执行润色...")
    
    core = state["core"]
    current_index = core.get("current_step_index", 0)
    
    registry = get_subagent_registry()
    subagent = registry.get("consistency")
    
    if subagent is None:
        return update_core(state, current_step_index=current_index + 1, error="Polisher 未注册")
    
    plan = core.get("high_level_plan", [])
    objective = plan[current_index].get("objective", "") if current_index < len(plan) else ""
    
    context = {
        "work_id": core.get("work_id"),
        "user_id": core.get("user_id"),
        "session_id": core.get("session_id"),
        "novel_context": core.get("novel_context", {}),
        "db": runtime.context.db if hasattr(runtime, 'context') else None,
        "user": runtime.context.user if hasattr(runtime, 'context') else None,
    }
    
    result = await subagent.execute(objective=objective, context=context)
    
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "step_index": current_index,
        "type": "consistency",
        "success": result.success,
        "result": result.result,
        "error": result.error
    })
    
    return update_core(state,
        current_step_index=current_index + 1,
        subagent_results=subagent_results
    )


# ==================== 两个 Human Review 节点 ====================

async def human_review_plan_node(state: AgentState, runtime) -> Dict[str, Any]:
    """计划审核节点 - Planner 后的第一次审核"""
    logger.info("👤 Human Review (Plan): 等待用户审核计划...")
    
    # 使用原有的 human_review_node 逻辑
    return await human_review_node(state, runtime)


async def human_review_result_node(state: AgentState, runtime) -> Dict[str, Any]:
    """结果审核节点 - Subagent 执行后的第二次审核"""
    logger.info("👤 Human Review (Result): 等待用户审核结果...")
    
    # 复用 human_review 逻辑
    return await human_review_node(state, runtime)


# ==================== 两个 Loop Manager 节点 ====================

async def loop_manager_plan_node(state: AgentState, runtime) -> Dict[str, Any]:
    """计划回滚节点"""
    logger.info("🔄 Loop Manager (Plan): 用户拒绝计划，准备重新规划...")
    return await loop_manager_node(state, runtime)


async def loop_manager_result_node(state: AgentState, runtime) -> Dict[str, Any]:
    """结果回滚节点"""
    logger.info("🔄 Loop Manager (Result): 用户拒绝结果，准备重新执行...")
    
    core = state["core"]
    metrics = state.get("metrics", {})
    retry_count = metrics.get("retry_count", 0)
    
    # 重置执行状态，但不重置计划
    return {
        **state,
        "core": {
            **core,
            "current_step_index": 0,
            "subagent_results": [],
            "review_status": "pending",
        },
        "metrics": {
            **metrics,
            "retry_count": retry_count + 1
        }
    }


# ==================== 主图构建 ====================

def create_agent_graph() -> CompiledStateGraph:
    """
    创建 11 节点架构的 Agent Graph
    
    匹配用户架构图
    """
    logger.info("🔧 创建 Agent Graph（11 节点架构 - 匹配用户设计）...")
    
    workflow = StateGraph(
        state_schema=AgentState,
        context_schema=AgentContext
    )
    
    # ==================== 添加 11 个节点 ====================
    
    # A组：管理层
    workflow.add_node("intent_router", intent_router_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("human_review_plan", human_review_plan_node)
    workflow.add_node("executor", executor_node)
    workflow.add_node("human_review_result", human_review_result_node)
    workflow.add_node("loop_manager", loop_manager_plan_node)
    workflow.add_node("loop_manager_result", loop_manager_result_node)
    workflow.add_node("applier", applier_node)
    workflow.add_node("output", output_node)  # 统一输出节点
    
    # B组：专家层 (4个)
    workflow.add_node("sub_lore_keeper", sub_lore_keeper_node)
    workflow.add_node("sub_ghostwriter", sub_ghostwriter_node)
    workflow.add_node("sub_architect", sub_architect_node)
    workflow.add_node("sub_polisher", sub_polisher_node)
    
    # ==================== 设置入口 ====================
    workflow.set_entry_point("intent_router")
    
    # ==================== 添加边 ====================
    
    # 1. Intent Router 分流 (chat 直接到 output，query 到 sub_lore_keeper，creation 到 planner)
    workflow.add_conditional_edges(
        "intent_router",
        get_next_node,
        {
            "output": "output",
            "sub_lore_keeper": "sub_lore_keeper",
            "planner": "planner"
        }
    )
    
    # 2. Planner → Human Review (Plan)
    workflow.add_edge("planner", "human_review_plan")
    
    # 5. Human Review (Plan) → Executor / Loop Manager
    workflow.add_conditional_edges(
        "human_review_plan",
        route_after_plan_review,
        {
            "executor": "executor",
            "loop_manager": "loop_manager"
        }
    )
    
    # 6. Executor → 4 个 Subagent 节点 或 直接输出
    workflow.add_conditional_edges(
        "executor",
        route_executor_to_subagent,
        {
            "sub_lore_keeper": "sub_lore_keeper",
            "sub_ghostwriter": "sub_ghostwriter",
            "sub_architect": "sub_architect",
            "sub_polisher": "sub_polisher",
            "human_review_result": "human_review_result",  # 所有步骤完成（需要审核）
            "output": "output"  # 简单查询直接输出
        }
    )
    
    # 7. 4 个 Subagent → 回到 Executor（循环执行下一步）
    workflow.add_edge("sub_lore_keeper", "executor")
    workflow.add_edge("sub_ghostwriter", "executor")
    workflow.add_edge("sub_architect", "executor")
    workflow.add_edge("sub_polisher", "executor")
    
    # 8. Human Review (Result) → Applier / Loop Manager
    workflow.add_conditional_edges(
        "human_review_result",
        route_after_result_review,
        {
            "applier": "applier",
            "loop_manager_result": "loop_manager_result"
        }
    )
    
    # 9. Loop Manager (Plan) → Planner / END
    workflow.add_conditional_edges(
        "loop_manager",
        route_loop_manager_plan,
        {
            "planner": "planner",
            "end": END
        }
    )
    
    # 10. Loop Manager (Result) → Executor / END
    workflow.add_conditional_edges(
        "loop_manager_result",
        route_loop_manager_result,
        {
            "executor": "executor",
            "end": END
        }
    )
    
    # 11. Applier → Output → END
    workflow.add_edge("applier", "output")
    
    # 12. Output → END (统一出口)
    workflow.add_edge("output", END)
    
    # ==================== 编译 ====================
    compiled_graph = workflow.compile(
        checkpointer=MemorySaver(),
        interrupt_before=["human_review_plan", "human_review_result"],  # 在两个审核点暂停
        debug=True
    )
    
    logger.info("✅ LangGraph Agent 状态图创建完成")
    logger.info("   管理层: intent_router, chat_bot, planner, human_review_plan, executor, human_review_result, loop_manager, applier")
    logger.info("   专家层: sub_lore_keeper, sub_ghostwriter, sub_architect, sub_polisher")
    
    return compiled_graph


def get_agent_graph():
    """获取全局状态图实例"""
    global _agent_graph
    if _agent_graph is None:
        _agent_graph = create_agent_graph()
    return _agent_graph


def reset_agent_graph():
    """重置全局状态图实例"""
    global _agent_graph
    _agent_graph = None
    logger.info("🔄 Agent Graph 已重置")

"""
LangGraph Agent Main Graph - 11 Node Architecture

架构图匹配：
                    用户输入
                       ↓
                 intent_router
                 ↓    ↓    ↓
              chat query creation
               ↓     ↓      ↓
            output  sub_  planner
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
from pathlib import Path, PosixPath, WindowsPath
from langgraph.graph import StateGraph, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.nodes import (
    # 管理层
    intent_router_node,
    get_next_node,
    output_node,
    planner_node,
    supervisor_node,
    route_supervisor,
    human_review_node,
    loop_manager_node,
    applier_node,
)
from app.langgraph_agent.subagents import get_subagent_registry
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 全局状态图实例
_agent_graph = None
# 全局 checkpointer 实例和连接
_checkpointer = None
_checkpointer_conn = None


async def initialize_checkpointer():
    """
    初始化 checkpointer（应用启动时调用）
    
    创建异步数据库连接并初始化 AsyncSqliteSaver
    """
    global _checkpointer, _checkpointer_conn
    
    if _checkpointer is not None:
        logger.warning("Checkpointer 已经初始化")
        return
    
    import aiosqlite
    
    conn_string = get_checkpoint_conn_string()
    
    # 创建异步连接
    _checkpointer_conn = await aiosqlite.connect(conn_string)
    
    # 🔥 使用 JsonPlusSerializer 替代默认的 msgpack
    # JsonPlusSerializer 可以处理 Path、datetime 等常见类型
    serializer = JsonPlusSerializer()
    
    # 创建 checkpointer
    _checkpointer = AsyncSqliteSaver(_checkpointer_conn, serde=serializer)
    
    # 初始化数据库表
    await _checkpointer.setup()
    
    logger.info(f"✅ AsyncSqliteSaver 初始化完成: {conn_string} (使用 JsonPlusSerializer)")


async def cleanup_checkpointer():
    """
    清理 checkpointer（应用关闭时调用）
    
    关闭数据库连接
    """
    global _checkpointer, _checkpointer_conn
    
    if _checkpointer_conn:
        await _checkpointer_conn.close()
        _checkpointer_conn = None
        _checkpointer = None
        logger.info("✅ AsyncSqliteSaver 已清理")


def get_checkpoint_conn_string() -> str:
    """
    获取 checkpoint 数据库连接字符串
    
    使用统一配置获取路径
    """
    from app.services.project.project_context import project_context
    from app.services.summary.storage_config import StorageConfig
    
    # 🔥 使用统一配置获取 checkpoint 数据库路径
    if project_context.is_project_open():
        project_path = project_context.get_project_path()
        checkpoint_db_path = StorageConfig.get_checkpoint_db_path(project_path)
        logger.info(f"🔧 Checkpoint 数据库路径: {checkpoint_db_path}")
    else:
        # 如果项目未打开，使用临时路径（不应该发生，但作为后备）
        from pathlib import Path
        temp_path = Path.home() / ".novelai" / "temp" / "checkpoints"
        temp_path.mkdir(parents=True, exist_ok=True)
        checkpoint_db_path = temp_path / "agent.db"
        logger.warning(f"⚠️ 项目未打开，使用临时 checkpoint 路径: {checkpoint_db_path}")
    
    return str(checkpoint_db_path)


def get_checkpointer_sync():
    """
    获取全局 checkpointer 实例（同步版本）
    
    返回已初始化的 AsyncSqliteSaver 实例
    
    注意：必须先调用 initialize_checkpointer() 初始化
    """
    global _checkpointer
    
    if _checkpointer is None:
        raise RuntimeError(
            "Checkpointer 未初始化。"
            "请确保在应用启动时调用了 initialize_checkpointer()。"
        )
    
    return _checkpointer


async def get_checkpointer() -> AsyncSqliteSaver:
    """
    获取全局 checkpointer 实例（异步版本）
    
    这是一个便捷的异步包装器
    """
    return get_checkpointer_sync()


def reset_checkpointer():
    """重置全局 checkpointer 实例"""
    global _checkpointer
    _checkpointer = None
    logger.info("🔄 Checkpointer 已重置")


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
    """
    根据当前步骤类型路由到对应 Subagent
    
    🔥 三阶段模式：EXECUTION 阶段自动执行所有步骤，不中断
    """
    core = state["core"]
    plan = core.get("high_level_plan", [])
    current_index = core.get("current_step_index", 0)
    runtime_state = state.get("runtime", {})
    intent = runtime_state.get("intent", "")
    
    # 🔥 移除 task_review 分支，三阶段模式下自动执行
    
    if current_index >= len(plan):
        logger.info("✅ 所有步骤完成，进入 REVIEW 阶段")
        
        # 如果是简单查询，直接输出，跳过审核
        if intent == "query" and len(plan) == 0:
            logger.info("   → 简单查询，跳过审核，直接输出")
            return "output"
        
        # 其他情况进入 REVIEW 阶段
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
    logger.info(f"📌 步骤 {current_index + 1}/{len(plan)}: {step_type} → {next_node}")
    
    return next_node


def route_after_result_review(state: AgentState) -> str:
    """结果审核后的路由
    
    🔥 新增：支持新对话处理
    """
    core = state["core"]
    review_status = core.get("review_status", "pending")
    has_new_conversation = core.get("has_new_conversation", False)
    
    logger.info(f"📝 结果审核: {review_status}, 新对话: {has_new_conversation}")
    
    if review_status in ["approved", "modified"]:
        if has_new_conversation:
            # 🔥 有新对话：应用结果后处理新对话
            return "applier_then_output"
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
    return "supervisor"  # 🔥 Supervisor 架构：回到 supervisor 而不是 executor


# 🔥 已废弃：三阶段模式不再需要 task_review
# def route_after_task_review(state: AgentState) -> str:
#     """任务审核后的路由"""
#     core = state["core"]
#     task_review_action = core.get("task_review_action", "continue")
#     mode = core.get("mode", "")
#     
#     logger.info(f"📝 任务审核动作: {task_review_action}, 模式: {mode}")
#     
#     if mode == "adjusting_plan":
#         return "planner"
#     elif mode == "terminated":
#         return "output"
#     else:
#         return "executor"


# ==================== Subagent 节点包装器 ====================

async def sub_lore_keeper_node(state: AgentState, runtime) -> Dict[str, Any]:
    """> LoreKeeper 节点 - 设定/知识查询
    
    🔥 Supervisor 架构：使用 Supervisor 指令，不更新 step_index
    """
    from app.core.log_utils import create_result_summary
    from app.langgraph_agent.sse_helper import push_subagent_start, push_subagent_end
    
    core = state["core"]
    runtime_state = state.get("runtime", {})
    intent = runtime_state.get("intent", "")
    plan = core.get("high_level_plan", [])
    current_index = core.get("current_step_index", 0)
    
    # 🔥 优先使用 Supervisor 的指令
    supervisor_instruction = core.get("current_worker_instruction", "")
    
    # 获取当前步骤目标
    objective = ""
    step_id = str(current_index)
    
    if supervisor_instruction:
        # Supervisor 架构：使用 Supervisor 给的指令
        objective = supervisor_instruction
        logger.info(f"📚 LoreKeeper (Supervisor指令): {objective[:50]}...")
    elif current_index < len(plan):
        # 降级：从计划获取
        step = plan[current_index]
        objective = step.get("objective", step.get("description", ""))
        step_id = step.get("step_id", str(current_index))
        logger.info(f"📚 LoreKeeper (计划步骤): {objective[:50]}...")
    else:
        objective = core.get("user_input", "")
        logger.info(f"📚 LoreKeeper (用户输入): {objective[:50]}...")
    
    # 推送 Subagent 启动事件
    await push_subagent_start(
        subagent_type="query",
        objective=objective,
        step_id=step_id
    )
    
    registry = get_subagent_registry()
    subagent = registry.get("query")
    
    if subagent is None:
        logger.error("❌ LoreKeeper 未注册")
        await push_subagent_end(subagent_type="query", success=False, summary="LoreKeeper 未注册")
        # 🔥 不更新 step_index，让 Supervisor 处理
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
            "step_index": current_index,
            "worker": "LoreKeeper",  # 🔥 添加 worker 标识
            "type": "query",
            "success": False,
            "result": None,
            "error": "LoreKeeper 未注册"
        })
        return update_core(state,
            subagent_results=subagent_results,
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
    
    # 打印简洁的结果摘要
    summary = create_result_summary(result.result, result.success)
    if result.success:
        logger.info(f"   ✅ {summary}")
    else:
        logger.error(f"   ❌ {result.error or '查询失败'}")
    
    logger.debug(f"   详细结果: {result.result}")
    
    # 推送 Subagent 完成事件
    result_summary = result.reasoning or (summary if result.success else result.error or "未知错误")
    await push_subagent_end(
        subagent_type="query",
        success=result.success,
        summary=result_summary[:100]
    )
    
    # 推送步骤结果的 Markdown 详情
    from app.langgraph_agent.sse_helper import push_step_result_content
    await push_step_result_content(
        step_index=current_index,
        step_type="query",
        objective=objective,
        result=result.result,
        success=result.success
    )
    
    # 🔥 记录结果（添加 worker 标识，供 Supervisor 读取）
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "step_index": current_index,
        "worker": "LoreKeeper",  # 🔥 添加 worker 标识
        "type": "query",
        "success": result.success,
        "result": result.result,
        "summary": summary,
        "reasoning": result.reasoning,
        "error": result.error
    })
    
    # 如果是简单查询（intent=query 且无计划），标记为完成
    if intent == "query" and len(plan) == 0:
        logger.info("📤 简单查询完成，准备输出")
        return update_core(state,
            subagent_results=subagent_results,
            mode="completed"
        )
    
    # 🔥 不更新 step_index，让 Supervisor 处理
    return update_core(state,
        subagent_results=subagent_results,
        current_worker_instruction=""  # 🔥 清空指令，避免下次重复使用
    )


async def sub_ghostwriter_node(state: AgentState, runtime) -> Dict[str, Any]:
    """> Ghostwriter 节点 - 写作生成
    
    🔥 Supervisor 架构：使用 Supervisor 指令，不更新 step_index
    """
    from app.core.log_utils import create_result_summary
    from app.langgraph_agent.sse_helper import push_subagent_start, push_subagent_end
    
    core = state["core"]
    current_index = core.get("current_step_index", 0)
    plan = core.get("high_level_plan", [])
    
    # 🔥 优先使用 Supervisor 的指令
    supervisor_instruction = core.get("current_worker_instruction", "")
    
    # 获取当前步骤
    objective = ""
    step_id = str(current_index)
    
    if supervisor_instruction:
        objective = supervisor_instruction
        logger.info(f"✍️ Ghostwriter (Supervisor指令): {objective[:50]}...")
    elif current_index < len(plan):
        step = plan[current_index]
        objective = step.get("objective", step.get("description", ""))
        step_id = step.get("step_id", str(current_index))
        logger.info(f"✍️ Ghostwriter (计划步骤): {objective[:50]}...")
    else:
        objective = core.get("user_input", "")
        logger.info(f"✍️ Ghostwriter (用户输入): {objective[:50]}...")
    
    # 推送 Subagent 启动事件
    await push_subagent_start(
        subagent_type="generation",
        objective=objective,
        step_id=step_id
    )
    
    registry = get_subagent_registry()
    subagent = registry.get("generation")
    
    if subagent is None:
        logger.error("❌ Ghostwriter 未注册")
        await push_subagent_end(subagent_type="generation", success=False, summary="Ghostwriter 未注册")
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
            "step_index": current_index,
            "worker": "Ghostwriter",
            "type": "generation",
            "success": False,
            "result": None,
            "error": "Ghostwriter 未注册"
        })
        return update_core(state, subagent_results=subagent_results, error="Ghostwriter 未注册")
    
    context = {
        "work_id": core.get("work_id"),
        "user_id": core.get("user_id"),
        "session_id": core.get("session_id"),
        "novel_context": core.get("novel_context", {}),
        "db": runtime.context.db if hasattr(runtime, 'context') else None,
        "user": runtime.context.user if hasattr(runtime, 'context') else None,
    }
    
    result = await subagent.execute(objective=objective, context=context)
    
    # 打印简洁的结果摘要
    summary = create_result_summary(result.result, result.success)
    if result.success:
        logger.info(f"   ✅ {summary}")
    else:
        logger.error(f"   ❌ {result.error or '写作失败'}")
    
    logger.debug(f"   详细结果: {result.result}")
    
    # 推送 Subagent 完成事件
    result_summary = result.reasoning or (summary if result.success else result.error or "未知错误")
    await push_subagent_end(
        subagent_type="generation",
        success=result.success,
        summary=result_summary[:100]
    )
    
    # 推送步骤结果
    from app.langgraph_agent.sse_helper import push_step_result_content
    await push_step_result_content(
        step_index=current_index,
        step_type="generation",
        objective=objective,
        result=result.result,
        success=result.success
    )
    
    # 🔥 记录结果（添加 worker 标识）
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "step_index": current_index,
        "worker": "Ghostwriter",
        "type": "generation",
        "success": result.success,
        "result": result.result,
        "summary": summary,
        "reasoning": result.reasoning,
        "error": result.error
    })
    
    # 🔥 不更新 step_index，让 Supervisor 处理
    return update_core(state,
        subagent_results=subagent_results,
        current_worker_instruction=""
    )


async def sub_architect_node(state: AgentState, runtime) -> Dict[str, Any]:
    """> Architect 节点 - 大纲设计
    
    🔥 Supervisor 架构：使用 Supervisor 指令，不更新 step_index
    """
    from app.core.log_utils import create_result_summary
    from app.langgraph_agent.sse_helper import push_subagent_start, push_subagent_end
    
    core = state["core"]
    current_index = core.get("current_step_index", 0)
    plan = core.get("high_level_plan", [])
    
    # 🔥 优先使用 Supervisor 的指令
    supervisor_instruction = core.get("current_worker_instruction", "")
    
    # 获取当前步骤
    objective = ""
    step_id = str(current_index)
    
    if supervisor_instruction:
        objective = supervisor_instruction
        logger.info(f"🏗️ Architect (Supervisor指令): {objective[:50]}...")
    elif current_index < len(plan):
        step = plan[current_index]
        objective = step.get("objective", step.get("description", ""))
        step_id = step.get("step_id", str(current_index))
        logger.info(f"🏗️ Architect (计划步骤): {objective[:50]}...")
    else:
        objective = core.get("user_input", "")
        logger.info(f"🏗️ Architect (用户输入): {objective[:50]}...")
    
    # 推送 Subagent 启动事件
    await push_subagent_start(
        subagent_type="editing",
        objective=objective,
        step_id=step_id
    )
    
    registry = get_subagent_registry()
    subagent = registry.get("editing")
    
    if subagent is None:
        logger.error("❌ Architect 未注册")
        await push_subagent_end(subagent_type="editing", success=False, summary="Architect 未注册")
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
            "step_index": current_index,
            "worker": "Architect",
            "type": "editing",
            "success": False,
            "result": None,
            "error": "Architect 未注册"
        })
        return update_core(state, subagent_results=subagent_results, error="Architect 未注册")
    
    context = {
        "work_id": core.get("work_id"),
        "user_id": core.get("user_id"),
        "session_id": core.get("session_id"),
        "novel_context": core.get("novel_context", {}),
        "db": runtime.context.db if hasattr(runtime, 'context') else None,
        "user": runtime.context.user if hasattr(runtime, 'context') else None,
    }
    
    result = await subagent.execute(objective=objective, context=context)
    
    # 打印简洁的结果摘要
    summary = create_result_summary(result.result, result.success)
    if result.success:
        logger.info(f"   ✅ {summary}")
    else:
        logger.error(f"   ❌ {result.error or '设计失败'}")
    
    logger.debug(f"   详细结果: {result.result}")
    
    # 推送 Subagent 完成事件
    result_summary = result.reasoning or (summary if result.success else result.error or "未知错误")
    await push_subagent_end(
        subagent_type="editing",
        success=result.success,
        summary=result_summary[:100]
    )
    
    # 推送步骤结果
    from app.langgraph_agent.sse_helper import push_step_result_content
    await push_step_result_content(
        step_index=current_index,
        step_type="editing",
        objective=objective,
        result=result.result,
        success=result.success
    )
    
    # 🔥 记录结果（添加 worker 标识）
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "step_index": current_index,
        "worker": "Architect",
        "type": "editing",
        "success": result.success,
        "result": result.result,
        "summary": summary,
        "reasoning": result.reasoning,
        "error": result.error
    })
    
    # 🔥 不更新 step_index，让 Supervisor 处理
    return update_core(state,
        subagent_results=subagent_results,
        current_worker_instruction=""
    )


async def sub_polisher_node(state: AgentState, runtime) -> Dict[str, Any]:
    """> Polisher 节点 - 润色检查
    
    🔥 Supervisor 架构：使用 Supervisor 指令，不更新 step_index
    """
    from app.core.log_utils import create_result_summary
    from app.langgraph_agent.sse_helper import push_subagent_start, push_subagent_end
    
    core = state["core"]
    current_index = core.get("current_step_index", 0)
    plan = core.get("high_level_plan", [])
    
    # 🔥 优先使用 Supervisor 的指令
    supervisor_instruction = core.get("current_worker_instruction", "")
    
    # 获取当前步骤
    objective = ""
    step_id = str(current_index)
    
    if supervisor_instruction:
        objective = supervisor_instruction
        logger.info(f"✨ Polisher (Supervisor指令): {objective[:50]}...")
    elif current_index < len(plan):
        step = plan[current_index]
        objective = step.get("objective", step.get("description", ""))
        step_id = step.get("step_id", str(current_index))
        logger.info(f"✨ Polisher (计划步骤): {objective[:50]}...")
    else:
        objective = core.get("user_input", "")
        logger.info(f"✨ Polisher (用户输入): {objective[:50]}...")
    
    # 推送 Subagent 启动事件
    await push_subagent_start(
        subagent_type="consistency",
        objective=objective,
        step_id=step_id
    )
    
    registry = get_subagent_registry()
    subagent = registry.get("consistency")
    
    if subagent is None:
        logger.error("❌ Polisher 未注册")
        await push_subagent_end(subagent_type="consistency", success=False, summary="Polisher 未注册")
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
            "step_index": current_index,
            "worker": "Polisher",
            "type": "consistency",
            "success": False,
            "result": None,
            "error": "Polisher 未注册"
        })
        return update_core(state, subagent_results=subagent_results, error="Polisher 未注册")
    
    context = {
        "work_id": core.get("work_id"),
        "user_id": core.get("user_id"),
        "session_id": core.get("session_id"),
        "novel_context": core.get("novel_context", {}),
        "db": runtime.context.db if hasattr(runtime, 'context') else None,
        "user": runtime.context.user if hasattr(runtime, 'context') else None,
    }
    
    result = await subagent.execute(objective=objective, context=context)
    
    # 打印简洁的结果摘要
    summary = create_result_summary(result.result, result.success)
    if result.success:
        logger.info(f"   ✅ {summary}")
    else:
        logger.error(f"   ❌ {result.error or '润色失败'}")
    
    logger.debug(f"   详细结果: {result.result}")
    
    # 推送 Subagent 完成事件
    result_summary = result.reasoning or (summary if result.success else result.error or "未知错误")
    await push_subagent_end(
        subagent_type="consistency",
        success=result.success,
        summary=result_summary[:100]
    )
    
    # 推送步骤结果
    from app.langgraph_agent.sse_helper import push_step_result_content
    await push_step_result_content(
        step_index=current_index,
        step_type="consistency",
        objective=objective,
        result=result.result,
        success=result.success
    )
    
    # 🔥 记录结果（添加 worker 标识）
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "step_index": current_index,
        "worker": "Polisher",
        "type": "consistency",
        "success": result.success,
        "result": result.result,
        "summary": summary,
        "reasoning": result.reasoning,
        "error": result.error
    })
    
    # 🔥 不更新 step_index，让 Supervisor 处理
    return update_core(state,
        subagent_results=subagent_results,
        current_worker_instruction=""
    )


# ==================== 两个 Human Review 节点 ====================

async def human_review_plan_node(state: AgentState, runtime) -> Dict[str, Any]:
    """计划审核节点 - Planner 后的第一次审核"""
    logger.info("👤 Human Review (Plan): 等待用户审核计划...")
    
    # 使用原有的 human_review_node 逻辑
    return await human_review_node(state, runtime)


def _detect_review_intent(user_input: str) -> str:
    """检测用户输入是否是审核指令
    
    Returns:
        "approve" | "reject" | "modify" | "new_conversation"
    """
    if not user_input:
        return "new_conversation"
    
    text = user_input.lower().strip()
    
    # 短消息 + 关键词 才算审核指令
    approve_keywords = ["确认", "同意", "批准", "通过", "好的", "可以", "没问题", "approve", "yes", "ok"]
    reject_keywords = ["拒绝", "不要", "取消", "重来", "不行", "reject", "no", "cancel"]
    modify_keywords = ["修改", "调整", "改一下", "modify"]
    
    # 只有短消息才认为是审核指令
    if len(text) < 30:
        for kw in approve_keywords:
            if kw in text:
                return "approve"
        for kw in reject_keywords:
            if kw in text:
                return "reject"
        for kw in modify_keywords:
            if kw in text:
                return "modify"
    
    return "new_conversation"


async def human_review_result_node(state: AgentState, runtime) -> Dict[str, Any]:
    """结果审核节点 - 🔥 智能处理用户输入
    
    检测用户输入是审核指令还是新对话：
    - 审核指令 → 执行审核操作
    - 新对话 → 自动 approve + 保存新对话内容
    """
    logger.info("👤 Human Review (Result): 处理用户输入...")
    
    core = state["core"]
    user_input = core.get("user_input", "")
    review_status = core.get("review_status", "pending")
    
    # 如果已经审核过，直接返回
    if review_status in ["approved", "rejected", "modified"]:
        logger.info(f"✅ 审核已完成: {review_status}")
        return state
    
    # 🔥 检测用户输入意图
    review_intent = _detect_review_intent(user_input)
    logger.info(f"📝 检测到用户意图: {review_intent}")
    
    if review_intent == "approve":
        return update_core(state, review_status="approved")
    
    elif review_intent == "reject":
        return update_core(state, review_status="rejected")
    
    elif review_intent == "modify":
        return update_core(state, 
            review_status="modified",
            review_feedback=user_input
        )
    
    else:
        # 🔥 新对话：自动 approve + 标记新对话
        logger.info("💬 用户发送新对话，自动确认当前任务")
        
        # 生成任务完成摘要
        subagent_results = core.get("subagent_results", [])
        success_count = sum(1 for r in subagent_results if r.get("success"))
        task_summary = f"✨ 已完成 {success_count}/{len(subagent_results)} 个步骤"
        
        return update_core(state,
            review_status="approved",
            has_new_conversation=True,
            new_user_input=user_input,
            task_completion_summary=task_summary
        )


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


async def applier_then_output_node(state: AgentState, runtime) -> Dict[str, Any]:
    """🔥 应用结果后处理新对话
    
    场景：用户在等待审核时发送了新对话
    处理：
    1. 先执行 applier 应用结果
    2. 重置状态为新对话
    3. 路由到 output 处理新对话
    """
    logger.info("🔀 Applier Then Output: 应用结果后处理新对话...")
    
    # 1. 先执行 applier 逻辑
    state = await applier_node(state, runtime)
    
    # 2. 获取新对话信息
    core = state["core"]
    new_user_input = core.get("new_user_input", "")
    task_summary = core.get("task_completion_summary", "")
    
    if new_user_input:
        logger.info(f"💬 准备处理新对话: {new_user_input[:50]}...")
        
        # 重置状态为新对话
        return update_core(state,
            user_input=new_user_input,
            has_new_conversation=False,
            new_user_input="",
            # 保留任务摘要供 output_node 使用
            task_completion_summary=task_summary,
            # 重置模式
            mode="completed",
            # 重置执行状态
            high_level_plan=[],
            current_step_index=0,
            subagent_results=[],
            review_status="pending"
        )
    
    return state


# ==================== 主图构建 ====================

def create_agent_graph() -> CompiledStateGraph:
    """
    创建 Agent Graph - 三阶段模式
    
    🔥 重构：移除 task_review，简化为 2 个中断点
    PLANNING → EXECUTION → REVIEW
    """
    logger.info("🔧 创建 Agent Graph（三阶段模式）...")
    
    workflow = StateGraph(
        state_schema=AgentState,
        context_schema=AgentContext
    )
    
    # ==================== 添加节点 ====================
    
    # A组：管理层（🔥 移除 task_review）
    workflow.add_node("intent_router", intent_router_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("human_review_plan", human_review_plan_node)  # PLANNING → EXECUTION
    workflow.add_node("supervisor", supervisor_node)  # Supervisor 架构：动态决策
    workflow.add_node("human_review_result", human_review_result_node)  # EXECUTION → REVIEW
    workflow.add_node("loop_manager", loop_manager_plan_node)
    workflow.add_node("loop_manager_result", loop_manager_result_node)
    workflow.add_node("applier", applier_node)
    workflow.add_node("applier_then_output", applier_then_output_node)
    workflow.add_node("output", output_node)  # 统一输出节点
    
    # B组：专家层 (4个 Workers)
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
    
    # 5. Human Review (Plan) → Supervisor / Loop Manager
    # 🔥 Supervisor 架构：批准后进入 Supervisor 动态决策
    workflow.add_conditional_edges(
        "human_review_plan",
        route_after_plan_review,
        {
            "executor": "supervisor",  # 🔥 改为 Supervisor
            "loop_manager": "loop_manager"
        }
    )
    
    # 6. Supervisor → 动态路由到 Worker 或结束
    # 🔥 Supervisor 架构核心：LLM 决定下一个 Worker
    workflow.add_conditional_edges(
        "supervisor",
        route_supervisor,
        {
            "sub_lore_keeper": "sub_lore_keeper",
            "sub_ghostwriter": "sub_ghostwriter",
            "sub_architect": "sub_architect",
            "sub_polisher": "sub_polisher",
            "human_review_result": "human_review_result"  # FINISH → 结果审核
        }
    )
    
    # 7. 4 个 Worker → 回到 Supervisor 汇报
    # 🔥 Supervisor 架构：Workers 干完活必须回到 Supervisor
    workflow.add_edge("sub_lore_keeper", "supervisor")
    workflow.add_edge("sub_ghostwriter", "supervisor")
    workflow.add_edge("sub_architect", "supervisor")
    workflow.add_edge("sub_polisher", "supervisor")
    
    # 🔥 8. Task Review - 已移除（三阶段模式不需要逐步审核）
    # workflow.add_conditional_edges(
    #     "task_review",
    #     route_after_task_review,
    #     {
    #         "executor": "executor",
    #         "planner": "planner",
    #         "output": "output"
    #     }
    # )
    
    # 9. Human Review (Result) → Applier / Loop Manager / Applier Then Output
    workflow.add_conditional_edges(
        "human_review_result",
        route_after_result_review,
        {
            "applier": "applier",
            "applier_then_output": "applier_then_output",  # 🔥 新增：新对话处理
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
    
    # 10. Loop Manager (Result) → Supervisor / END
    workflow.add_conditional_edges(
        "loop_manager_result",
        route_loop_manager_result,
        {
            "supervisor": "supervisor",  # 🔥 Supervisor 架构
            "end": END
        }
    )
    
    # 11. Applier → Output → END
    workflow.add_edge("applier", "output")
    workflow.add_edge("applier_then_output", "output")  # 🔥 新增：新对话处理后到输出
    
    # 12. Output → END (统一出口)
    workflow.add_edge("output", END)
    
    # ==================== 编译 ====================
    # 🔥 使用 AsyncSqliteSaver 替代 MemorySaver
    checkpointer = get_checkpointer_sync()
    
    compiled_graph = workflow.compile(
        checkpointer=checkpointer,  # ✅ SQLite 持久化
        interrupt_before=["human_review_plan", "human_review_result"],  # 🔥 只有 2 个中断点
        debug=True
    )
    
    logger.info("✅ LangGraph Agent 状态图创建完成（三阶段模式）")
    logger.info("   管理层: intent_router, output, planner, human_review_plan, executor, human_review_result, loop_manager, applier")
    logger.info("   专家层: sub_lore_keeper, sub_ghostwriter, sub_architect, sub_polisher")
    logger.info(f"   Checkpointer: AsyncSqliteSaver (持久化, JsonPlusSerializer)")
    logger.info(f"   交互点: human_review_plan (PLANNING→EXECUTION), human_review_result (EXECUTION→REVIEW)")
    
    return compiled_graph


def get_agent_graph():
    """获取全局状态图实例"""
    global _agent_graph
    if _agent_graph is None:
        _agent_graph = create_agent_graph()
    return _agent_graph


def reset_agent_graph():
    """重置全局状态图实例和 checkpointer"""
    global _agent_graph
    _agent_graph = None
    reset_checkpointer()
    logger.info("🔄 Agent Graph 和 Checkpointer 已重置")

"""
LangGraph Agent Main Graph - Supervisor 架构（激进改造版）

🔥 架构升级：从流水线到指挥官
- 删除：Planner、Executor、Loop_Manager
- 保留：Supervisor 作为唯一的大脑
- 拓扑：星形结构（Supervisor 居中，Workers 环绕）

架构图：
                    用户输入
                       ↓
                 intent_router
                 ↓    ↓    ↓
              chat query creation
               ↓     ↓      ↓
            output  sub_  supervisor ⭐
               ↓   lore     ↓
               ↓   keeper   ↓ (动态决策)
               ↓     ↓      ↓
               ↓     ↓   4个 Workers
               ↓     ↓   (环绕 Supervisor)
               ↓     ↓      ↓
               ↓     ↓   human_review
               ↓     ↓      ↓ approved  ↓ rejected
               ↓     ↓   applier    supervisor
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
    # 入口层
    intent_router_node,
    get_next_node,
    
    # 核心层（唯一大脑）
    supervisor_node,
    route_supervisor,
    
    # 专家层（4个 Workers）
    lore_keeper_node,
    ghostwriter_node,
    architect_node,
    polisher_node,
    
    # 交互层
    human_review_node,
    applier_node,
    
    # 输出层
    output_node,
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

def route_after_review(state: AgentState) -> str:
    """审核后的路由
    
    🔥 简化：只有 approved 和 rejected 两种情况
    """
    core = state["core"]
    review_status = core.get("review_status", "pending")
    
    logger.info(f"📋 审核结果: {review_status}")
    
    if review_status == "approved":
        return "applier"
    else:
        # 拒绝后回到 Supervisor 重新决策
        return "supervisor"


# ==================== Subagent 节点包装器 ====================

async def sub_lore_keeper_node(state: AgentState, runtime) -> Dict[str, Any]:
    """LoreKeeper 节点 - 设定/知识查询
    
    🔥 激进改造：只使用 Supervisor 指令，不依赖静态计划
    """
    from app.core.log_utils import create_result_summary
    from app.langgraph_agent.sse_helper import push_subagent_start, push_subagent_end
    
    core = state["core"]
    
    # 🔥 只使用 Supervisor 的指令
    instruction = core.get("worker_instruction", "")
    
    if not instruction:
        # 降级：使用用户输入
        instruction = core.get("user_input", "")
        logger.warning(f"⚠️ LoreKeeper 没有收到 Supervisor 指令，使用用户输入")
    
    logger.info(f"📚 LoreKeeper 执行: {instruction[:80]}...")
    
    # 推送 Subagent 启动事件
    await push_subagent_start(
        subagent_type="query",
        objective=instruction,
        step_id="dynamic"
    )
    
    registry = get_subagent_registry()
    subagent = registry.get("query")
    
    if subagent is None:
        logger.error("❌ LoreKeeper 未注册")
        await push_subagent_end(subagent_type="query", success=False, summary="LoreKeeper 未注册")
        
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
            "worker": "LoreKeeper",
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
    
    result = await subagent.execute(objective=instruction, context=context)
    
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
        step_index=len(core.get("subagent_results", [])),
        step_type="query",
        objective=instruction,
        result=result.result,
        success=result.success
    )
    
    # 🔥 记录结果（供 Supervisor 读取）
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "worker": "LoreKeeper",
        "type": "query",
        "success": result.success,
        "result": result.result,
        "summary": summary,
        "reasoning": result.reasoning,
        "error": result.error
    })
    
    # 🔥 清空指令，避免下次重复使用
    return update_core(state,
        subagent_results=subagent_results,
        worker_instruction=""
    )


async def sub_ghostwriter_node(state: AgentState, runtime) -> Dict[str, Any]:
    """Ghostwriter 节点 - 内容生成
    
    🔥 激进改造：只使用 Supervisor 指令
    """
    from app.core.log_utils import create_result_summary
    from app.langgraph_agent.sse_helper import push_subagent_start, push_subagent_end, push_step_result_content
    
    core = state["core"]
    instruction = core.get("worker_instruction", "") or core.get("user_input", "")
    
    logger.info(f"✍️ Ghostwriter 执行: {instruction[:80]}...")
    
    await push_subagent_start(subagent_type="generation", objective=instruction, step_id="dynamic")
    
    registry = get_subagent_registry()
    subagent = registry.get("generation")
    
    if subagent is None:
        logger.error("❌ Ghostwriter 未注册")
        await push_subagent_end(subagent_type="generation", success=False, summary="Ghostwriter 未注册")
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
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
    
    result = await subagent.execute(objective=instruction, context=context)
    
    summary = create_result_summary(result.result, result.success)
    logger.info(f"   {'✅' if result.success else '❌'} {summary}")
    
    result_summary = result.reasoning or (summary if result.success else result.error or "未知错误")
    await push_subagent_end(subagent_type="generation", success=result.success, summary=result_summary[:100])
    
    await push_step_result_content(
        step_index=len(core.get("subagent_results", [])),
        step_type="generation",
        objective=instruction,
        result=result.result,
        success=result.success
    )
    
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "worker": "Ghostwriter",
        "type": "generation",
        "success": result.success,
        "result": result.result,
        "summary": summary,
        "reasoning": result.reasoning,
        "error": result.error
    })
    
    return update_core(state, subagent_results=subagent_results, worker_instruction="")


async def sub_architect_node(state: AgentState, runtime) -> Dict[str, Any]:
    """Architect 节点 - 大纲设计
    
    🔥 激进改造：只使用 Supervisor 指令
    """
    from app.core.log_utils import create_result_summary
    from app.langgraph_agent.sse_helper import push_subagent_start, push_subagent_end, push_step_result_content
    
    core = state["core"]
    instruction = core.get("worker_instruction", "") or core.get("user_input", "")
    
    logger.info(f"🏗️ Architect 执行: {instruction[:80]}...")
    
    await push_subagent_start(subagent_type="editing", objective=instruction, step_id="dynamic")
    
    registry = get_subagent_registry()
    subagent = registry.get("editing")
    
    if subagent is None:
        logger.error("❌ Architect 未注册")
        await push_subagent_end(subagent_type="editing", success=False, summary="Architect 未注册")
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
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
    
    result = await subagent.execute(objective=instruction, context=context)
    
    summary = create_result_summary(result.result, result.success)
    logger.info(f"   {'✅' if result.success else '❌'} {summary}")
    
    result_summary = result.reasoning or (summary if result.success else result.error or "未知错误")
    await push_subagent_end(subagent_type="editing", success=result.success, summary=result_summary[:100])
    
    await push_step_result_content(
        step_index=len(core.get("subagent_results", [])),
        step_type="editing",
        objective=instruction,
        result=result.result,
        success=result.success
    )
    
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "worker": "Architect",
        "type": "editing",
        "success": result.success,
        "result": result.result,
        "summary": summary,
        "reasoning": result.reasoning,
        "error": result.error
    })
    
    return update_core(state, subagent_results=subagent_results, worker_instruction="")


async def sub_polisher_node(state: AgentState, runtime) -> Dict[str, Any]:
    """Polisher 节点 - 润色检查
    
    🔥 激进改造：只使用 Supervisor 指令
    """
    from app.core.log_utils import create_result_summary
    from app.langgraph_agent.sse_helper import push_subagent_start, push_subagent_end, push_step_result_content
    
    core = state["core"]
    instruction = core.get("worker_instruction", "") or core.get("user_input", "")
    
    logger.info(f"✨ Polisher 执行: {instruction[:80]}...")
    
    await push_subagent_start(subagent_type="consistency", objective=instruction, step_id="dynamic")
    
    registry = get_subagent_registry()
    subagent = registry.get("consistency")
    
    if subagent is None:
        logger.error("❌ Polisher 未注册")
        await push_subagent_end(subagent_type="consistency", success=False, summary="Polisher 未注册")
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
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
    
    result = await subagent.execute(objective=instruction, context=context)
    
    summary = create_result_summary(result.result, result.success)
    logger.info(f"   {'✅' if result.success else '❌'} {summary}")
    
    result_summary = result.reasoning or (summary if result.success else result.error or "未知错误")
    await push_subagent_end(subagent_type="consistency", success=result.success, summary=result_summary[:100])
    
    await push_step_result_content(
        step_index=len(core.get("subagent_results", [])),
        step_type="consistency",
        objective=instruction,
        result=result.result,
        success=result.success
    )
    
    subagent_results = core.get("subagent_results", [])
    subagent_results.append({
        "worker": "Polisher",
        "type": "consistency",
        "success": result.success,
        "result": result.result,
        "summary": summary,
        "reasoning": result.reasoning,
        "error": result.error
    })
    
    return update_core(state, subagent_results=subagent_results, worker_instruction="")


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
    创建 Agent Graph - Supervisor 架构（激进改造版）
    
    🔥 架构升级：从流水线到指挥官
    - 删除：Planner、Executor、Loop_Manager
    - 保留：Supervisor 作为唯一的大脑
    - 拓扑：星形结构（Supervisor 居中，Workers 环绕）
    """
    logger.info("🔧 创建 Agent Graph（Supervisor 架构）...")
    
    workflow = StateGraph(
        state_schema=AgentState,
        context_schema=AgentContext
    )
    
    # ==================== 添加节点 ====================
    
    # 入口层
    workflow.add_node("intent_router", intent_router_node)
    
    # 核心层（唯一大脑）
    workflow.add_node("supervisor", supervisor_node)
    
    # 专家层（4个 Workers）
    workflow.add_node("sub_lore_keeper", lore_keeper_node)
    workflow.add_node("sub_ghostwriter", ghostwriter_node)
    workflow.add_node("sub_architect", architect_node)
    workflow.add_node("sub_polisher", polisher_node)
    
    # 交互层
    workflow.add_node("human_review", human_review_node)
    workflow.add_node("applier", applier_node)
    
    # 输出层
    workflow.add_node("output", output_node)
    
    # ==================== 设置入口 ====================
    workflow.set_entry_point("intent_router")
    
    # ==================== 添加边 ====================
    
    # 1. Intent Router 分流
    # - chat: 直接输出
    # - query: 简单查询 → sub_lore_keeper → output
    # - creation: 复杂创作 → supervisor（动态决策）
    workflow.add_conditional_edges(
        "intent_router",
        get_next_node,
        {
            "output": "output",
            "sub_lore_keeper": "sub_lore_keeper",
            "supervisor": "supervisor"
        }
    )
    
    # 2. Supervisor → 动态路由到 Worker 或结束
    # 🔥 Supervisor 架构核心：LLM 决定下一个 Worker
    workflow.add_conditional_edges(
        "supervisor",
        route_supervisor,
        {
            "sub_lore_keeper": "sub_lore_keeper",
            "sub_ghostwriter": "sub_ghostwriter",
            "sub_architect": "sub_architect",
            "sub_polisher": "sub_polisher",
            "output": "output",  # 🔥 FINISH → output 节点
            "human_review": "human_review"
        }
    )
    
    # 3. 4 个 Worker → 回到 Supervisor 汇报
    # 🔥 Supervisor 架构：Workers 干完活必须回到 Supervisor
    workflow.add_edge("sub_lore_keeper", "supervisor")
    workflow.add_edge("sub_ghostwriter", "supervisor")
    workflow.add_edge("sub_architect", "supervisor")
    workflow.add_edge("sub_polisher", "supervisor")
    
    # 4. Human Review → Applier / Supervisor
    # - approved: 应用结果 → output
    # - rejected: 回到 Supervisor 重新决策
    def route_after_human_review(state: AgentState) -> Literal["applier", "supervisor"]:
        """人工审核后的路由"""
        if state.get("human_approved"):
            return "applier"
        else:
            return "supervisor"
    
    workflow.add_conditional_edges(
        "human_review",
        route_after_human_review,
        {
            "applier": "applier",
            "supervisor": "supervisor"
        }
    )
    
    # 5. Applier → Output → END
    workflow.add_edge("applier", "output")
    workflow.add_edge("output", END)
    
    # ==================== 编译 ====================
    checkpointer = get_checkpointer_sync()
    
    compiled_graph = workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=["human_review"],  # 🔥 只有 1 个中断点
        debug=True
    )
    
    logger.info("✅ LangGraph Agent 状态图创建完成（Supervisor 架构）")
    logger.info("   入口层: intent_router")
    logger.info("   核心层: supervisor (唯一大脑)")
    logger.info("   专家层: sub_lore_keeper, sub_ghostwriter, sub_architect, sub_polisher")
    logger.info("   交互层: human_review, applier")
    logger.info("   输出层: output")
    logger.info(f"   Checkpointer: AsyncSqliteSaver (持久化)")
    logger.info(f"   中断点: human_review")
    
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

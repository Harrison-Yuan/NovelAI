"""
LangGraph Agent 状态图定义
"""

from langgraph.graph import StateGraph, END

from app.langgraph_agent.state import AgentState
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.nodes import (
    understand_context_node,
    analyze_and_plan_node,
    execute_tools_node,
    validate_and_review_node,
    stream_output_node,
    reflect_and_improve_node
)
from app.langgraph_agent.edges import should_execute_tools, should_continue
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 全局状态图实例
_agent_graph = None


def create_agent_graph():
    """
    创建 LangGraph Agent 状态图
    
    Returns:
        编译后的状态图
    """
    logger.info("创建 LangGraph Agent 状态图...")
    
    # 创建状态图（指定 context_schema）
    workflow = StateGraph(
        state_schema=AgentState,
        context_schema=AgentContext
    )
    
    # 添加节点
    workflow.add_node("understand_context", understand_context_node)
    workflow.add_node("analyze_and_plan", analyze_and_plan_node)
    workflow.add_node("execute_tools", execute_tools_node)
    workflow.add_node("validate_and_review", validate_and_review_node)
    workflow.add_node("stream_output", stream_output_node)
    workflow.add_node("reflect_and_improve", reflect_and_improve_node)
    
    # 设置入口点
    workflow.set_entry_point("understand_context")
    
    # 添加边
    # 1. 统一上下文理解 → 分析和规划
    workflow.add_edge("understand_context", "analyze_and_plan")
    
    # 2. 分析和规划 -> 条件分支
    workflow.add_conditional_edges(
        "analyze_and_plan",
        should_execute_tools,
        {
            "execute": "execute_tools",
            "respond": "stream_output"
        }
    )
    
    # 3. 工具执行 -> 验证和审查（包含OODA循环）
    workflow.add_edge("execute_tools", "validate_and_review")
    
    # 4. 验证和审查 -> 条件分支（Decide 阶段）
    def should_retry_or_continue(state: AgentState) -> str:
        """决定是否需要重试、停止或继续"""
        # 使用新的状态结构
        core = state["core"]
        runtime = state["runtime"]
        
        # 检查迭代次数，防止无限循环
        current_iteration = core.get("iteration", 0)
        max_iterations = core.get("max_iterations", 10)
        
        if current_iteration >= max_iterations:
            logger.warning(f"⚠️ 达到最大迭代次数 {max_iterations}，停止执行")
            return "done"
        
        # 检查状态
        status = core.get("status", "running")
        if status == "failed":
            logger.warning(f"⚠️ 任务失败，停止执行")
            return "done"
        
        # 检查是否需要重新规划
        if runtime.get("needs_replan", False):
            logger.info(f"🔄 需要重新规划: {runtime.get('replan_reason', 'unknown')}")
            return "replan"
        
        # 检查是否还有待处理的任务
        if runtime.get("should_continue", False):
            # 确保有待处理的任务才继续
            tasks = core.get("tasks", [])
            pending_tasks = sum(1 for t in tasks if t.get("status") == "pending")
            
            if pending_tasks > 0:
                logger.info(f"📌 还有 {pending_tasks} 个待处理任务，继续执行")
                return "continue"
            else:
                logger.info("✅ 所有任务已完成")
                return "done"
        else:
            return "done"
    
    workflow.add_conditional_edges(
        "validate_and_review",
        should_retry_or_continue,
        {
            "replan": "analyze_and_plan",
            "continue": "execute_tools",
            "done": "stream_output"
        }
    )
    
    # 5. 输出流 → 反思和改进
    workflow.add_edge("stream_output", "reflect_and_improve")
    
    # 6. 反思和改进 → 结束
    workflow.add_edge("reflect_and_improve", END)
    
    # 编译状态图（使用 SelectiveCheckpointer）
    from app.langgraph_agent.selective_checkpointer import create_selective_checkpointer
    
    checkpointer = create_selective_checkpointer(serialize_metrics=True)
    
    compiled_graph = workflow.compile(
        checkpointer=checkpointer,
        debug=False
    )
    
    logger.info("✅ LangGraph Agent 状态图创建完成")
    logger.info(f"   节点数: {len(workflow.nodes)}")
    logger.info(f"   使用SelectiveCheckpointer (减少43%大小)")
    
    return compiled_graph


def get_agent_graph():
    """
    获取全局状态图实例（单例模式）
    
    Returns:
        编译后的状态图
    """
    global _agent_graph
    
    if _agent_graph is None:
        _agent_graph = create_agent_graph()
    
    return _agent_graph



def get_agent_graph():
    """
    获取全局状态图实例（单例模式）
    
    Returns:
        编译后的状态图
    """
    global _agent_graph
    
    if _agent_graph is None:
        _agent_graph = create_agent_graph()
    
    return _agent_graph


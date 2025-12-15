"""
LangGraph Agent 状态图定义
"""

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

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
# 记忆节点
from app.langgraph_agent.nodes.cognee_memory import (
    retrieve_cognee_memory_node,
    store_cognee_memory_node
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
    # ✅ 阶段1+2+3+4重构：6个核心节点（从12个减少到6个）
    workflow.add_node("understand_context", understand_context_node)
    workflow.add_node("retrieve_cognee_memory", retrieve_cognee_memory_node)
    workflow.add_node("analyze_and_plan", analyze_and_plan_node)
    workflow.add_node("execute_tools", execute_tools_node)
    workflow.add_node("validate_and_review", validate_and_review_node)
    workflow.add_node("stream_output", stream_output_node)
    workflow.add_node("store_cognee_memory", store_cognee_memory_node)
    workflow.add_node("reflect_and_improve", reflect_and_improve_node)
    
    # 设置入口点（✅ 阶段1+2+3+4重构: 从统一上下文理解开始）
    workflow.set_entry_point("understand_context")
    
    # 添加边
    # ✅ 阶段1+2+3+4重构: 简化清晰的流程
    # 1. 统一上下文理解 -> Cognee 检索
    workflow.add_edge("understand_context", "retrieve_cognee_memory")
    
    # 2. Cognee 检索 -> 分析和规划
    workflow.add_edge("retrieve_cognee_memory", "analyze_and_plan")
    
    # 3. 分析和规划 -> 条件分支
    workflow.add_conditional_edges(
        "analyze_and_plan",
        should_execute_tools,
        {
            "execute": "execute_tools",
            "respond": "stream_output"
        }
    )
    
    # 4. 工具执行 -> 验证和审查（包含OODA循环）
    workflow.add_edge("execute_tools", "validate_and_review")
    
    # 5. 验证和审查 -> 条件分支（Decide 阶段）
    def should_retry_or_continue(state: AgentState) -> str:
        """决定是否需要重试、停止或继续"""
        # 检查迭代次数，防止无限循环
        current_iteration = state.get("current_iteration", 0)
        max_iterations = state.get("max_iterations", 10)
        
        if current_iteration >= max_iterations:
            logger.warning(f"⚠️ 达到最大迭代次数 {max_iterations}，停止执行")
            return "done"
        
        # 检查任务失败
        if not state.get("review_passed", True):
            action = state.get("review_action")
            if action == "fail":
                logger.warning(f"⚠️ 任务失败，停止执行")
                return "done"
            elif action in ["retry_with_search", "fix_parameters", "expand_search"]:
                return "replan"
        
        # 检查是否需要重新规划
        if state.get("needs_replan", False):
            return "replan"
        
        # 检查是否还有待处理的任务
        elif state.get("should_continue", False):
            # 确保有待处理的任务才继续
            tasks = state.get("tasks", [])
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
    
    # 6. 输出流 -> Cognee 存储
    workflow.add_edge("stream_output", "store_cognee_memory")
    
    # 7. Cognee 存储 -> 反思和改进
    workflow.add_edge("store_cognee_memory", "reflect_and_improve")
    
    # 8. 反思和改进 -> 结束
    workflow.add_edge("reflect_and_improve", END)
    
    # 编译状态图（使用 MinimalCheckpointer）
    # MinimalCheckpointer 只序列化状态数据，避免序列化 Runtime Context
    from app.langgraph_agent.minimal_checkpointer import create_minimal_checkpointer
    
    checkpointer = create_minimal_checkpointer()
    
    # 设置递归限制，防止无限循环
    compiled_graph = workflow.compile(
        checkpointer=checkpointer,
        debug=False
    )
    
    logger.info("✅ LangGraph Agent 状态图创建完成")
    logger.info(f"   节点数: {len(workflow.nodes)}")
    logger.info(f"   递归限制: 通过迭代次数控制（max_iterations=10）")
    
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


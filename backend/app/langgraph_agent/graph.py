"""
LangGraph Agent 状态图定义
"""

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from app.langgraph_agent.state import AgentState
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.nodes import (
    analyze_intent_node,
    plan_tasks_node,
    execute_tools_node,
    review_results_node,
    dynamic_plan_node,
    stream_output_node,
    reflect_node
)
# 认知架构新增节点
from app.langgraph_agent.nodes.check_context import check_context_node
from app.langgraph_agent.nodes.fill_slots import fill_slots_node
from app.langgraph_agent.nodes.resolve_dependencies import resolve_dependencies_node
from app.langgraph_agent.nodes.resolve_reference import resolve_reference_node
from app.langgraph_agent.nodes.cognee_memory import (
    retrieve_cognee_memory_node,
    store_cognee_memory_node
)
from app.langgraph_agent.nodes.review_tool_result import review_tool_result_node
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
    # 认知架构新增节点
    workflow.add_node("check_context", check_context_node)
    workflow.add_node("retrieve_cognee_memory", retrieve_cognee_memory_node)
    workflow.add_node("fill_slots", fill_slots_node)
    workflow.add_node("resolve_dependencies", resolve_dependencies_node)
    workflow.add_node("resolve_reference", resolve_reference_node)
    
    # 原有节点
    workflow.add_node("analyze_intent", analyze_intent_node)
    workflow.add_node("plan_tasks", plan_tasks_node)
    workflow.add_node("execute_tools", execute_tools_node)
    workflow.add_node("review_tool_result", review_tool_result_node)  # 🔥 OODA 循环
    workflow.add_node("review_results", review_results_node)
    workflow.add_node("dynamic_plan", dynamic_plan_node)
    workflow.add_node("stream_output", stream_output_node)
    workflow.add_node("store_cognee_memory", store_cognee_memory_node)
    workflow.add_node("reflect", reflect_node)
    
    # 设置入口点（认知架构：从上下文检查开始）
    workflow.set_entry_point("check_context")
    
    # 添加边
    # 认知架构新增流程
    # 1. 上下文检查 -> Cognee 检索
    workflow.add_edge("check_context", "retrieve_cognee_memory")
    
    # 2. Cognee 检索 -> 槽位填充
    workflow.add_edge("retrieve_cognee_memory", "fill_slots")
    
    # 3. 槽位填充 -> 依赖解析
    workflow.add_edge("fill_slots", "resolve_dependencies")
    
    # 4. 依赖解析 -> 指代消解
    workflow.add_edge("resolve_dependencies", "resolve_reference")
    
    # 5. 指代消解 -> 意图分析
    workflow.add_edge("resolve_reference", "analyze_intent")
    
    # 原有流程
    # 4. 意图分析 -> 任务规划
    workflow.add_edge("analyze_intent", "plan_tasks")
    
    # 2. 任务规划 -> 条件分支
    workflow.add_conditional_edges(
        "plan_tasks",
        should_execute_tools,
        {
            "execute": "execute_tools",
            "respond": "stream_output"
        }
    )
    
    # 3. 工具执行 -> Review 节点（🔥 OODA 循环）
    workflow.add_edge("execute_tools", "review_tool_result")
    
    # 3.5. Review 节点 -> 条件分支（Decide 阶段）
    def should_retry_or_continue(state: AgentState) -> str:
        """决定是否需要重试、停止或继续（OODA 的 Decide 阶段）"""
        if not state.get("review_passed", True):
            action = state.get("review_action")
            
            # 🔥 关键修复：前置任务失败应该停止执行
            if action == "fail":
                logger.warning(f"⚠️ 前置任务失败，停止执行后续任务")
                # 不直接跳转，而是通过 review_results 设置停止标志
                return "continue"
            elif action in ["retry_with_search", "fix_parameters", "expand_search"]:
                return "replan"  # 重新规划
        
        return "continue"  # 继续执行
    
    workflow.add_conditional_edges(
        "review_tool_result",
        should_retry_or_continue,
        {
            "replan": "dynamic_plan",
            "continue": "review_results"
        }
    )
    
    # 4. 结果审查 -> 条件分支
    def should_replan_or_continue(state: AgentState) -> str:
        """决定是否需要动态规划或继续执行"""
        if state.get("needs_replan", False):
            return "replan"
        elif state.get("should_continue", False):
            return "continue"
        else:
            return "done"
    
    workflow.add_conditional_edges(
        "review_results",
        should_replan_or_continue,
        {
            "replan": "dynamic_plan",
            "continue": "execute_tools",
            "done": "stream_output"
        }
    )
    
    # 4.5. 动态规划 -> 执行工具
    workflow.add_edge("dynamic_plan", "execute_tools")
    
    # 5. 输出流 -> Cognee 存储
    workflow.add_edge("stream_output", "store_cognee_memory")
    
    # 6. Cognee 存储 -> 反思
    workflow.add_edge("store_cognee_memory", "reflect")
    
    # 6. 反思 -> 结束
    workflow.add_edge("reflect", END)
    
    # 编译状态图（使用 MinimalCheckpointer）
    # MinimalCheckpointer 只序列化状态数据，避免序列化 Runtime Context
    from app.langgraph_agent.minimal_checkpointer import create_minimal_checkpointer
    
    checkpointer = create_minimal_checkpointer()
    compiled_graph = workflow.compile(checkpointer=checkpointer)
    
    logger.info("✅ LangGraph Agent 状态图创建完成")
    logger.info(f"   节点数: {len(workflow.nodes)}")
    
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


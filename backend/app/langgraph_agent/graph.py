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
    workflow.add_node("analyze_intent", analyze_intent_node)
    workflow.add_node("plan_tasks", plan_tasks_node)
    workflow.add_node("execute_tools", execute_tools_node)
    workflow.add_node("review_results", review_results_node)
    workflow.add_node("dynamic_plan", dynamic_plan_node)
    workflow.add_node("stream_output", stream_output_node)
    workflow.add_node("reflect", reflect_node)
    
    # 设置入口点
    workflow.set_entry_point("analyze_intent")
    
    # 添加边
    # 1. 意图分析 -> 任务规划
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
    
    # 3. 工具执行 -> 结果审查
    workflow.add_edge("execute_tools", "review_results")
    
    # 4. 结果审查 -> 条件分支（检查是否需要动态规划）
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
    
    # 5. 输出流 -> 反思
    workflow.add_edge("stream_output", "reflect")
    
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


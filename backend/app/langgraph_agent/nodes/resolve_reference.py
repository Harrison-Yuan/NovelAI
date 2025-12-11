"""
指代消解节点

执行依赖任务，获取缺失参数
"""

from typing import Dict, Any
from app.core.logging_config import get_logger
from app.langgraph_agent.state import AgentState
from app.novel_tools.reference_tools import (
    get_chapter_id_by_order,
    get_entity_id_by_name,
    get_current_work_context
)

logger = get_logger(__name__)


async def resolve_reference_node(state: AgentState) -> Dict[str, Any]:
    """
    指代消解节点
    
    执行依赖任务链，获取缺失参数
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🔍 开始执行依赖任务")
    
    dependency_tasks = state.get("dependency_tasks", [])
    thoughts = state.get("thoughts", [])
    resolved_params = state.get("resolved_params", {})
    
    if not dependency_tasks:
        logger.info("✅ 无依赖任务，跳过")
        return {"thoughts": thoughts}
    
    # 执行每个依赖任务
    for task in dependency_tasks:
        tool_name = task.get("tool_name")
        tool_args = task.get("tool_args", {})
        resolves = task.get("resolves")
        
        logger.info(f"执行依赖任务: {tool_name}({tool_args})")
        
        try:
            # 根据工具名称调用对应的工具
            if tool_name == "get_chapter_id_by_order":
                result = await get_chapter_id_by_order.ainvoke(tool_args)
                if result:
                    resolved_params[resolves] = result
                    thoughts.append(f"✅ 解析 {resolves}: {result}")
                else:
                    thoughts.append(f"❌ 无法解析 {resolves}")
                    
            elif tool_name == "get_entity_id_by_name":
                result = await get_entity_id_by_name.ainvoke(tool_args)
                if result:
                    resolved_params[resolves] = result
                    thoughts.append(f"✅ 解析 {resolves}: {result}")
                else:
                    thoughts.append(f"❌ 无法解析 {resolves}")
                    
            elif tool_name == "get_current_work_context":
                result = await get_current_work_context.ainvoke(tool_args)
                if result:
                    resolved_params["work_id"] = result.get("work_id")
                    resolved_params["work_name"] = result.get("work_name")
                    thoughts.append(f"✅ 解析作品上下文: {result.get('work_name')}")
                else:
                    thoughts.append("❌ 无法解析作品上下文")
                    
        except Exception as e:
            logger.error(f"执行依赖任务失败: {e}")
            thoughts.append(f"❌ 执行 {tool_name} 失败: {str(e)}")
    
    logger.info(f"✅ 依赖任务执行完成，解析参数: {resolved_params}")
    
    return {
        "resolved_params": resolved_params,
        "thoughts": thoughts
    }

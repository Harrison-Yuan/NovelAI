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
    
    # 从 runtime context 获取 db
    from langgraph.types import StreamWriter
    runtime: StreamWriter = state["__pregel_context__"]
    db = runtime.context.db if runtime and runtime.context else None
    
    if not db:
        logger.error("无法获取数据库连接，跳过依赖任务执行。")
        thoughts.append("❌ 无法获取数据库连接，依赖任务未执行。")
        return {
            "resolved_params": resolved_params,
            "thoughts": thoughts
        }
        
    # 执行每个依赖任务
    for task in dependency_tasks:
        task_name = task.get("tool_name")
        task_args = task.get("tool_args", {})
        resolves = task.get("resolves") # This is the output key for some tasks
        
        logger.info(f"执行依赖任务: {task_name}({task_args})")
        
        try:
            result = None
            # 根据工具名称调用对应的工具
            if task_name == "get_chapter_id_by_order":
                # from app.novel_tools.reference_tools import get_chapter_id_by_order # Already imported
                result = get_chapter_id_by_order(db=db, **task_args)
                if result:
                    resolved_params[resolves] = result
                    thoughts.append(f"✅ 解析 {resolves}: {result}")
                else:
                    thoughts.append(f"❌ 无法解析 {resolves}")
                    
            elif task_name == "get_entity_id_by_name":
                # from app.novel_tools.reference_tools import get_entity_id_by_name # Already imported
                result = get_entity_id_by_name(db=db, **task_args)
                if result:
                    resolved_params[resolves] = result
                    thoughts.append(f"✅ 解析 {resolves}: {result}")
                else:
                    thoughts.append(f"❌ 无法解析 {resolves}")
                    
            elif task_name == "get_current_work_context":
                # from app.novel_tools.reference_tools import get_current_work_context # Already imported
                result = get_current_work_context(db=db, **task_args)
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

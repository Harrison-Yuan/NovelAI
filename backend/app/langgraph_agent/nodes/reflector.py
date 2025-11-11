"""
反思节点
反思整个执行过程，总结经验教训
"""

from typing import Dict, Any
from app.langgraph_agent.state import AgentState
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def reflect_node(state: AgentState) -> Dict[str, Any]:
    """
    反思节点
    
    反思整个执行过程：
    - 分析成功和失败的原因
    - 识别可以改进的地方
    - 记录经验教训
    
    Args:
        state: 当前状态
        
    Returns:
        更新后的状态
    """
    logger.info("🤔 开始反思...")
    
    intent = state.get("intent", "chat")
    tasks = state.get("tasks", [])
    tool_results = state.get("tool_results", [])
    current_iteration = state.get("current_iteration", 0)
    error = state.get("error")
    
    try:
        # 收集反思信息
        reflections = []
        improvements = []
        
        # 分析任务执行情况
        if tasks:
            total = len(tasks)
            completed = sum(1 for t in tasks if t.get("status") == "completed")
            failed = sum(1 for t in tasks if t.get("status") == "failed")
            
            success_rate = completed / total if total > 0 else 0
            
            reflections.append(f"执行了 {total} 个任务，成功率 {success_rate:.1%}")
            
            # 如果有失败的任务，分析原因
            if failed > 0:
                failed_tasks = [t for t in tasks if t.get("status") == "failed"]
                for task in failed_tasks:
                    error_msg = task.get("error", "未知错误")
                    reflections.append(f"任务失败: {task.get('description')} - {error_msg}")
                    improvements.append(f"需要改进处理: {error_msg}")
        
        # 分析迭代情况
        if current_iteration > 5:
            reflections.append(f"使用了 {current_iteration} 次迭代，可能需要优化任务规划")
            improvements.append("考虑优化任务分解逻辑")
        
        # 分析工具使用情况
        if tool_results:
            used_tools = set(r.get("tool_name") for r in tool_results)
            reflections.append(f"使用了 {len(used_tools)} 个不同的工具")
            
            # 检查工具执行时间（如果有）
            for result in tool_results:
                if not result.get("success"):
                    tool_name = result.get("tool_name")
                    improvements.append(f"工具 {tool_name} 执行失败，需要检查")
        
        # 如果有全局错误
        if error:
            reflections.append(f"遇到错误: {error}")
            improvements.append("需要增强错误处理机制")
        
        reflection_text = "\n".join(reflections) if reflections else "执行顺利，没有特别需要反思的地方"
        
        logger.info(f"✅ 反思完成")
        logger.info(f"   反思: {reflection_text[:100]}...")
        
        return {
            "reflection": reflection_text,
            "improvements": improvements
        }
        
    except Exception as e:
        logger.error(f"❌ 反思失败: {e}")
        return {
            "reflection": f"反思过程出错: {str(e)}",
            "improvements": []
        }


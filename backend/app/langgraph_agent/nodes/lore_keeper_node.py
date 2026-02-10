"""
Lore Keeper Worker Node - 知识管理专家节点

包装 LoreKeeperSubagent 类，作为 LangGraph 节点使用
"""

from typing import Dict, Any
from app.langgraph_agent.state import AgentState
from app.langgraph_agent.subagents.lore_keeper_subagent import LoreKeeperSubagent
from app.langgraph_agent.sse import push_stream, push_status
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def lore_keeper_node(state: AgentState) -> Dict[str, Any]:
    """
    Lore Keeper 节点 - 知识查询专家
    
    从 state.core.worker_instruction 获取任务指令，执行后返回结果
    """
    logger.info("🔍 Lore Keeper 节点开始执行")
    
    # 🔥 推送状态给用户
    await push_status("working", "🔍 LoreKeeper 正在查询...")
    
    # 获取任务指令（从 core 中获取）
    core = state.get("core", {})
    instruction = core.get("worker_instruction", "")
    if not instruction:
        logger.warning("⚠️ 未找到 worker_instruction，使用 user_input")
        instruction = core.get("user_input", "")
    
    logger.info(f"📋 任务指令: {instruction[:100]}...")
    
    # 创建 Subagent 实例
    subagent = LoreKeeperSubagent()
    
    # 准备执行上下文
    context = {
        "work_id": core.get("work_id", ""),
        "user_id": core.get("user_id", ""),
        "session_id": core.get("session_id", ""),
        "novel_context": core.get("novel_context", {}),
        "state": state,  # 传递完整状态以便访问其他信息
    }
    
    # 执行任务
    try:
        result = await subagent.execute(instruction, context)
        
        logger.info(f"✅ Lore Keeper 执行完成")
        logger.info(f"   - 成功: {result.success}")
        logger.info(f"   - 结果: {str(result.result)[:100]}...")
        
        # 🔥 推送结果给用户
        if result.success:
            await push_stream("Supervisor", f"\n✅ **LoreKeeper 查询完成**\n")
            # 显示结果摘要
            summary = result.reasoning if hasattr(result, 'reasoning') else str(result.result)[:300]
            await push_stream("Supervisor", f"📊 {summary}\n")
        else:
            await push_stream("Supervisor", f"\n❌ **LoreKeeper 查询失败**\n")
            await push_stream("Supervisor", f"⚠️ 错误: {result.error}\n")
        
        # 🔥 记录结果到 subagent_results
        from datetime import datetime
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
            "worker": "LoreKeeper",
            "success": result.success,
            "result": result.result if result.success else None,
            "error": result.error,
            "summary": result.reasoning if hasattr(result, 'reasoning') else str(result.result)[:200],
            "timestamp": datetime.now().isoformat()
        })
        
        # 更新状态
        return {
            "subagent_results": subagent_results,
            "worker_output": result.result if result.success else "",
            "worker_success": result.success,
            "worker_error": result.error,
        }
        
    except Exception as e:
        logger.error(f"❌ Lore Keeper 执行失败: {e}")
        import traceback
        traceback.print_exc()
        
        # 🔥 推送错误给用户
        await push_stream("Supervisor", f"\n❌ **LoreKeeper 执行异常**\n")
        await push_stream("Supervisor", f"⚠️ 错误: {str(e)}\n")
        
        # 🔥 记录失败结果
        from datetime import datetime
        subagent_results = core.get("subagent_results", [])
        subagent_results.append({
            "worker": "LoreKeeper",
            "success": False,
            "result": None,
            "error": str(e),
            "summary": f"执行失败: {str(e)[:200]}",
            "timestamp": datetime.now().isoformat()
        })
        
        return {
            "subagent_results": subagent_results,
            "worker_output": "",
            "worker_success": False,
            "worker_error": str(e),
        }


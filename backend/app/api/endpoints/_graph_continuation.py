"""
Graph执行恢复辅助函数
"""

import asyncio
from app.core.logging_config import get_logger
from app.langgraph_agent.graph import get_agent_graph
from app.langgraph_agent.sse_helper import (
    push_subagent_start,
    push_subagent_end,
    push_internal_thought,
    set_sse_queue
)

logger = get_logger(__name__)


async def _continue_graph_execution(session_id: str):
    """
    继续执行被interrupt的Graph
    
    在批准计划后调用，恢复Graph执行并推送SSE事件
    """
    try:
        logger.info(f"🔄 [Continue] 为session {session_id} 恢复Graph执行")
        
        graph = get_agent_graph()
        config = {"configurable": {"thread_id": session_id}}
        
        # 创建SSE队列（用于推送事件）
        sse_queue = asyncio.Queue()
        set_sse_queue(sse_queue)
        
        # 🔥 恢复执行：调用 ainvoke(None, config)
        # None 表示不提供新输入，从当前状态继续
        logger.info(f"🚀 [Continue] 调用 graph.ainvoke...")
        
        async for event in graph.astream(None, config, stream_mode="values"):
            # 处理每个节点的输出
            logger.debug(f"📊 [Continue] Graph event: {list(event.keys())}")
            
            # 事件已经通过sse_queue推送，这里只记录
            pass
        
        logger.info(f"✅ [Continue] Graph执行完成: session={session_id}")
        
        # 推送完成事件
        await sse_queue.put(
            f"event: session_end\ndata: {{\"type\": \"session_end\", \"session_id\": \"{session_id}\"}}\n\n"
        )
        
    except Exception as e:
        logger.error(f"❌ [Continue] Graph执行失败: {e}", exc_info=True)

"""
SSE 系统使用示例

展示如何在不同场景下使用新的 SSE 推送系统。
"""

import asyncio
from typing import Dict, Any
from app.langgraph_agent.sse import (
    create_sse_stream,
    push_status,
    push_thought,
    push_stream,
    push_artifact,
    push_interrupt,
    push_error,
    push_complete,
)


# ==================== 示例 1: FastAPI 路由集成 ====================

async def example_fastapi_route():
    """
    FastAPI 路由中使用 SSE
    
    这是最简单的使用方式，只需一行代码。
    """
    from fastapi import APIRouter
    from fastapi.responses import StreamingResponse
    
    router = APIRouter()
    
    @router.post("/agent/stream")
    async def agent_stream(request: dict):
        # 准备参数
        graph = get_agent_graph()
        initial_state = {"user_input": request["message"]}
        context = get_agent_context()
        config = {"configurable": {"thread_id": request["session_id"]}}
        
        # 🔥 一行代码创建 SSE 流
        return StreamingResponse(
            create_sse_stream(graph, initial_state, context, config),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            }
        )
    
    return router


# ==================== 示例 2: Supervisor 节点 ====================

async def example_supervisor_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Supervisor 节点中推送状态和思考
    """
    core = state["core"]
    user_input = core.get("user_input", "")
    
    # 🚦 推送状态：正在分析
    await push_status(
        agent="Supervisor",
        content="正在分析您的请求...",
        progress=10,
        phase="analyzing"
    )
    
    # 🧠 推送思考：分析意图
    await push_thought(
        agent="Supervisor",
        content=f"用户请求：{user_input}",
        step_name="意图分析"
    )
    
    # 模拟分析过程
    await asyncio.sleep(0.5)
    
    # 🧠 推送思考：决策结果
    await push_thought(
        agent="Supervisor",
        content="决定调用 Ghostwriter 生成内容",
        step_name="任务调度"
    )
    
    # 🚦 推送状态：调度完成
    await push_status(
        agent="Supervisor",
        content="任务调度完成",
        progress=30,
        phase="dispatched"
    )
    
    return {
        "supervisor_decision": "Ghostwriter",
        "worker_instruction": "生成第201章内容"
    }


# ==================== 示例 3: Ghostwriter 节点 ====================

async def example_ghostwriter_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Ghostwriter 节点中推送流式内容
    """
    instruction = state.get("instruction", "")
    
    # 🚦 推送状态：开始创作
    await push_status(
        agent="Ghostwriter",
        content="正在创作内容...",
        progress=40,
        phase="writing"
    )
    
    # 🧠 推送思考：Draft 阶段
    await push_thought(
        agent="Ghostwriter",
        content="正在生成初稿...",
        step_name="Draft"
    )
    
    # 🌊 推送流式内容
    content_chunks = [
        "第201章 转折\n\n",
        "夜幕降临，",
        "城市的灯火逐渐亮起。",
        "李明站在窗前，",
        "思绪万千...",
    ]
    
    full_content = ""
    for i, chunk in enumerate(content_chunks):
        await push_stream(
            agent="Ghostwriter",
            content=chunk,
            chunk_id=f"chunk_{i}",
            is_final=(i == len(content_chunks) - 1),
            word_count=len(full_content) + len(chunk)
        )
        full_content += chunk
        await asyncio.sleep(0.1)  # 模拟生成延迟
    
    # 🧠 推送思考：Critic 阶段
    await push_thought(
        agent="Ghostwriter",
        content="正在审视初稿质量...",
        step_name="Critic"
    )
    
    await asyncio.sleep(0.5)
    
    # 🧠 推送思考：评分结果
    await push_thought(
        agent="Ghostwriter",
        content="评分：88/100，质量良好",
        step_name="评分"
    )
    
    # ✅ 推送完成
    await push_complete(
        agent="Ghostwriter",
        content="内容创作完成",
        success=True,
        summary=f"生成了 {len(full_content)} 字内容"
    )
    
    return {
        "draft": full_content,
        "critic_score": 88
    }


# ==================== 示例 4: Architect 节点（产物推送）====================

async def example_architect_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Architect 节点中推送大纲产物
    """
    # 🚦 推送状态
    await push_status(
        agent="Architect",
        content="正在设计章节大纲...",
        progress=50,
        phase="designing"
    )
    
    # 🧠 推送思考
    await push_thought(
        agent="Architect",
        content="分析章节结构...",
        step_name="结构分析"
    )
    
    # 生成大纲
    outline = """
# 第201章大纲

## 场景1：夜幕降临
- 李明站在窗前思考
- 回忆白天发生的事情

## 场景2：意外来访
- 张华突然来访
- 带来重要消息

## 场景3：决定
- 李明做出关键决定
- 为下一章埋下伏笔
"""
    
    # 📄 推送产物
    await push_artifact(
        agent="Architect",
        content=outline,
        artifact_type="outline",
        artifact_id="chapter_201_outline",
        format="markdown"
    )
    
    # ✅ 推送完成
    await push_complete(
        agent="Architect",
        content="大纲设计完成",
        success=True
    )
    
    return {"outline": outline}


# ==================== 示例 5: LoreKeeper 节点（工具调用）====================

async def example_lorekeeper_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    LoreKeeper 节点中推送工具调用过程
    
    注意：工具调用会被 astream_events 自动捕获，
    这里展示如何手动推送额外的思考信息。
    """
    query = state.get("query", "")
    
    # 🚦 推送状态
    await push_status(
        agent="LoreKeeper",
        content="正在查询知识库...",
        progress=60,
        phase="querying"
    )
    
    # 🧠 推送思考：解析查询
    await push_thought(
        agent="LoreKeeper",
        content=f"解析查询：{query}",
        step_name="查询解析"
    )
    
    # 工具调用（会被 astream_events 自动推送）
    # 这里只需要执行，不需要手动推送
    result = await query_entities(entity_name="李明")
    
    # 🧠 推送思考：结果摘要
    if result:
        await push_thought(
            agent="LoreKeeper",
            content=f"找到 {len(result)} 个相关实体",
            step_name="查询结果"
        )
    else:
        await push_thought(
            agent="LoreKeeper",
            content="未找到相关信息",
            step_name="查询结果"
        )
    
    # ✅ 推送完成
    await push_complete(
        agent="LoreKeeper",
        content="查询完成",
        success=bool(result)
    )
    
    return {"query_result": result}


# ==================== 示例 6: Human Review 节点（中断）====================

async def example_human_review_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Human Review 节点中推送中断事件
    """
    results = state.get("subagent_results", [])
    
    # 🚦 推送状态
    await push_status(
        agent="Supervisor",
        content="等待用户审核...",
        progress=90,
        phase="reviewing"
    )
    
    # ⏸️ 推送中断
    await push_interrupt(
        agent="Supervisor",
        content="请审核执行结果",
        reason="需要用户确认后才能应用变更",
        requires_input=True,
        options=[
            {"id": "approve", "label": "✅ 批准", "description": "应用所有变更"},
            {"id": "reject", "label": "❌ 拒绝", "description": "取消所有变更"},
            {"id": "modify", "label": "✏️ 修改", "description": "调整后应用"}
        ]
    )
    
    # 注意：这里会暂停执行，等待用户输入
    # 用户通过 API 提交审核结果后，流程会继续
    
    return {
        "review_status": "pending",
        "awaiting_confirmation": True
    }


# ==================== 示例 7: 错误处理 ====================

async def example_error_handling(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    错误处理示例
    """
    try:
        # 尝试执行某个操作
        result = await risky_operation()
        return {"result": result}
    
    except ValueError as e:
        # ❌ 推送错误事件
        await push_error(
            agent="Supervisor",
            content=f"参数错误：{str(e)}",
            error_type="ValueError"
        )
        return {"error": str(e)}
    
    except Exception as e:
        # ❌ 推送通用错误
        await push_error(
            agent="Supervisor",
            content=f"执行失败：{str(e)}",
            error_type=type(e).__name__,
            traceback=get_traceback()
        )
        return {"error": str(e)}


# ==================== 示例 8: 进度追踪 ====================

async def example_progress_tracking(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    多步骤任务的进度追踪
    """
    steps = [
        ("分析需求", 20),
        ("查询资料", 40),
        ("生成内容", 60),
        ("质量检查", 80),
        ("应用变更", 100),
    ]
    
    for step_name, progress in steps:
        # 🚦 推送进度
        await push_status(
            agent="Supervisor",
            content=f"正在{step_name}...",
            progress=progress,
            phase=step_name
        )
        
        # 模拟执行
        await asyncio.sleep(1)
        
        # 🧠 推送完成
        await push_thought(
            agent="Supervisor",
            content=f"{step_name}完成",
            step_name=step_name
        )
    
    # ✅ 推送最终完成
    await push_complete(
        agent="Supervisor",
        content="所有步骤执行完成",
        success=True,
        summary="共执行 5 个步骤"
    )
    
    return {"status": "completed"}


# ==================== 辅助函数（示例用）====================

def get_agent_graph():
    """获取 Agent 图实例"""
    from app.langgraph_agent.graph import get_agent_graph
    return get_agent_graph()


def get_agent_context():
    """获取 Agent 上下文"""
    from app.langgraph_agent.context import AgentContext
    return AgentContext()


async def query_entities(entity_name: str):
    """模拟实体查询"""
    await asyncio.sleep(0.5)
    return [{"name": entity_name, "type": "character"}]


async def risky_operation():
    """模拟可能失败的操作"""
    import random
    if random.random() < 0.5:
        raise ValueError("随机错误")
    return "success"


def get_traceback():
    """获取错误堆栈"""
    import traceback
    return traceback.format_exc()


# ==================== 运行示例 ====================

if __name__ == "__main__":
    # 运行单个示例
    asyncio.run(example_supervisor_node({"core": {"user_input": "重写201章"}}))


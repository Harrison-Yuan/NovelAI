"""
WebSocket Agent API 端点
实现类似 Cursor 的实时交互
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
import json
import asyncio
from typing import Dict, Any, AsyncGenerator
from datetime import datetime

from app.streaming.websocket_manager import connection_manager
from app.langgraph_agent.graph import get_agent_graph
from app.langgraph_agent.state import create_initial_state, NovelContext
from app.langgraph_agent.context_store import context_store
from app.services.project.project_context import project_context

from app.api.deps import get_db, get_current_user, TokenUser
from app.novel_tools.tools_center import register_all_tools
from app.core.logging_config import get_logger
from app.services.preview_manager import preview_manager
from app.tools.registry import get_tool_registry
from app.core.timezone import isoformat
from app.langgraph_agent.sse_helper import sse_event
from app.langgraph_agent.plan_approval_handler import handle_plan_approval

logger = get_logger(__name__)


# 🔥 会话锁管理器：防止同一会话的并发请求导致消息顺序错乱
class SessionLockManager:
    """管理会话锁，确保同一会话的消息按顺序处理"""
    
    def __init__(self):
        self._locks: Dict[str, asyncio.Lock] = {}
        self._lock_for_locks = asyncio.Lock()  # 保护 _locks 字典的锁
    
    async def get_lock(self, session_id: str) -> asyncio.Lock:
        """获取指定会话的锁"""
        async with self._lock_for_locks:
            if session_id not in self._locks:
                self._locks[session_id] = asyncio.Lock()
            return self._locks[session_id]
    
    async def cleanup_lock(self, session_id: str):
        """清理不再使用的锁"""
        async with self._lock_for_locks:
            if session_id in self._locks:
                # 只有在锁未被持有时才删除
                lock = self._locks[session_id]
                if not lock.locked():
                    del self._locks[session_id]


# 全局会话锁管理器
session_lock_manager = SessionLockManager()

router = APIRouter()


@router.get("/chat/history")
async def get_chat_history(
    work_id: str = Query(..., description="作品ID"),
    session_id: str = Query(None, description="会话ID（可选）"),
    limit: int = Query(20, description="返回消息数量"),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取对话历史（使用项目本地存储）
    
    Args:
        work_id: 作品ID
        session_id: 会话ID（可选）
        limit: 返回的消息数量（默认20条）
        
    Returns:
        历史消息列表
    """
    try:
        user_id = str(current_user.id)
        logger.info(
            f"📜 获取对话历史: user_id={user_id}, work_id={work_id}, "
            f"session_id={session_id}, limit={limit}"
        )
        
        # ✅ 使用项目本地存储
        if not session_id:
            # 如果没有指定session_id,返回所有会话
            sessions = project_context.list_chat_sessions()
            all_messages = []
            for sess in sessions[:5]:  # 最多返回5个会话
                history_data = project_context.get_chat_history(sess["session_id"])
                all_messages.extend(history_data.get("messages", []))
            
            # 🔥 过滤掉压缩摘要（summary类型消息是给LLM看的，不展示给用户）
            all_messages = [msg for msg in all_messages if msg.get("role") != "summary"]
            
            # 限制数量
            if limit and len(all_messages) > limit:
                all_messages = all_messages[-limit:]
            
            return {
                "success": True,
                "data": {
                    "messages": all_messages,
                    "total": len(all_messages),
                    "session_id": None
                }
            }
        else:
            # 获取指定会话的历史
            history_data = project_context.get_chat_history(session_id)
            messages = history_data.get("messages", [])
            
            # 🔥 过滤掉压缩摘要（summary类型消息是给LLM看的，不展示给用户）
            messages = [msg for msg in messages if msg.get("role") != "summary"]
            
            # 限制数量
            if limit and len(messages) > limit:
                messages = messages[-limit:]
            
            logger.info(f"✅ 获取到 {len(messages)} 条历史消息")
            
            return {
                "success": True,
                "data": {
                    "messages": messages,
                    "total": len(messages),
                    "session_id": session_id
                }
            }
    except Exception as e:
        logger.error(f"获取对话历史失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chat/sessions")
async def get_chat_sessions(
    work_id: str = Query(..., description="作品ID"),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品的所有对话会话列表（使用项目本地存储）
    
    Args:
        work_id: 作品ID
        
    Returns:
        会话列表，包含每个会话的元数据
    """
    try:
        user_id = str(current_user.id)
        logger.info(f"📋 获取会话列表: user_id={user_id}, work_id={work_id}")
        
        # ✅ 使用项目本地存储
        sessions = project_context.list_chat_sessions()
        logger.info(f"✅ 获取到 {len(sessions)} 个会话")
        
        return {
            "success": True,
            "data": {
                "sessions": sessions,
                "total": len(sessions)
            }
        }
    except Exception as e:
        logger.error(f"获取会话列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


def sanitize_for_json(data: Any) -> Any:
    """
    清理数据以便 JSON 序列化
    移除不可序列化的对象（如 Session, User 等）
    """
    if data is None:
        return None
    
    # 基本类型直接返回
    if isinstance(data, (str, int, float, bool)):
        return data
    
    # 字典类型：递归清理
    if isinstance(data, dict):
        result = {}
        for k, v in data.items():
            # 跳过不可序列化的键
            if k in ['db', 'user', 'session', 'context_store']:
                continue
            # 跳过以 _ 开头的私有属性
            if isinstance(k, str) and k.startswith('_'):
                continue
            try:
                result[k] = sanitize_for_json(v)
            except Exception:
                # 如果清理失败，转为字符串
                result[k] = str(v)
        return result
    
    # 列表/元组类型：递归清理
    if isinstance(data, (list, tuple)):
        result = []
        for item in data:
            try:
                result.append(sanitize_for_json(item))
            except Exception:
                result.append(str(item))
        return result
    
    # 其他类型：尝试序列化，失败则转字符串
    try:
        json.dumps(data)
        return data
    except (TypeError, ValueError):
        # 检查是否是数据库对象
        type_name = type(data).__name__
        if 'Session' in type_name or 'User' in type_name or 'Model' in type_name:
            return f"<{type_name}>"
        return str(data)


def get_phase_from_node(node_name: str) -> str:
    """根据节点名称获取阶段"""
    phase_mapping = {
        "analyze_intent": "analyzing",
        "plan_tasks": "planning",
        "execute_tools": "executing",
        "review_results": "reviewing",
        "dynamic_plan": "replanning",
        "stream_output": "summarizing"
    }
    return phase_mapping.get(node_name, "executing")


def get_phase_display(phase: str) -> str:
    """获取阶段的显示名称"""
    display_mapping = {
        "analyzing": "🤔 分析您的请求",
        "planning": "📋 规划任务",
        "executing": "🔧 执行工具",
        "reviewing": "👀 审查结果",
        "replanning": "🔄 重新规划",
        "summarizing": "📝 生成总结",
        "reflecting": "💭 反思"
    }
    return display_mapping.get(phase, phase)



# 注册小说工具
_tools_registered = False

def ensure_tools_registered():
    """确保工具已注册"""
    global _tools_registered
    if not _tools_registered:
        register_all_tools()
        _tools_registered = True
        logger.info("Novel tools registered")


async def verify_websocket_token(token: str, db: Session) -> TokenUser:
    """
    验证 WebSocket 连接的 token（使用新的 auth-service 认证系统）
    
    Args:
        token: JWT token
        db: 数据库会话（保留参数以兼容现有代码，但不使用）
        
    Returns:
        TokenUser: 从 token 中解析的用户信息（用户ID为6位UUID字符串）
        
    Raises:
        Exception: 验证失败
    """
    try:
        # 使用新的 auth_validator 验证 token
        from app.core.auth_validator import auth_validator
        return auth_validator.verify_token(token)
    except Exception as e:
        logger.error(f"Token verification failed: {e}")
        raise


async def process_graph_event(
    session_id: str,
    event: Dict[str, Any]
):
    """
    处理图事件并发送给客户端
    
    Args:
        session_id: 会话 ID
        event: 图节点输出事件
    """
    # 获取节点名称和输出
    node_name = list(event.keys())[0]
    node_output = event[node_name]
    
    logger.debug(f"Processing event from node: {node_name}")
    
    # 确保 node_output 是字典类型
    if not isinstance(node_output, dict):
        logger.warning(f"Node output is not a dict: {type(node_output)}, skipping")
        return
    
    # 🔍 调试：记录节点输出的完整结构
    logger.info(f"🔍 节点 {node_name} 输出结构:")
    logger.info(f"   - 顶层keys: {list(node_output.keys())}")
    
    # 🔥 正确提取AgentState的core和runtime
    core = node_output.get("core", {})
    runtime = node_output.get("runtime", {})
    
    logger.info(f"   - core存在: {bool(core)}")
    logger.info(f"   - runtime存在: {bool(runtime)}")
    
    # 根据节点输出发送不同类型的消息
    
    # 0. 思考过程（从runtime中获取）
    current_thought = runtime.get("current_thought")
    if current_thought:
        await connection_manager.send_status(
            session_id,
            "thinking",
            current_thought,
            {"node": node_name}
        )
    
    # 1. 流式输出文本块（从 runtime.output_buffer 中提取）
    output_buffer = runtime.get("output_buffer", [])
    
    logger.info(f"   - output_buffer长度: {len(output_buffer)}")
    
    if output_buffer:
        logger.info(f"📤 发送流式输出: {len(output_buffer)} 个chunks")
        for chunk in output_buffer:
            if chunk:  # 跳过空chunk
                await connection_manager.stream_chunk(session_id, chunk)
                # 添加小延迟以模拟打字效果
                await asyncio.sleep(0.05)
    else:
        # 🔥 如果没有chunks，检查是否有final_output
        final_output = core.get("final_output")
        if final_output:
            logger.info(f"📤 从final_output发送完整回复: {len(final_output)} 字符 (节点: {node_name})")
            # 分块发送final_output
            chunk_size = 50
            for i in range(0, len(final_output), chunk_size):
                chunk = final_output[i:i+chunk_size]
                await connection_manager.stream_chunk(session_id, chunk)
                await asyncio.sleep(0.05)
    
    # 2. 工具调用信息（从core中获取）
    tasks = core.get("tasks", [])
    if tasks:
        for task in tasks:
            if isinstance(task, dict) and task.get("status") in ["completed", "failed"]:
                # 只发送已完成或失败的任务
                await connection_manager.send_tool_call(
                    session_id,
                    task.get("tool_name", "unknown"),
                    task.get("parameters", {}),
                    status=task.get("status"),
                    result={"message": task.get("result", "")}
                )
    
    # 3. 工具执行结果（从core.task_results中获取）
    task_results = core.get("task_results", {})
    if task_results and isinstance(task_results, dict):
        for task_id, result in task_results.items():
            if isinstance(result, dict):
                # 发送工具结果
                await connection_manager.send_json(session_id, {
                    "type": "tool_result",
                    "content": {
                        "tool": result.get("tool_name"),
                        "success": result.get("success"),
                        "data": result.get("data"),
                        "error": result.get("error"),
                        "message": result.get("message", "")
                    },
                    "timestamp": datetime.now().isoformat()
                })
                
                logger.info(f"Sent tool_result: {result.get('tool_name')}, success={result.get('success')}")
    
    # 4. 状态更新（从runtime中获取）
    intent = runtime.get("intent")
    if intent:
        await connection_manager.send_status(
            session_id,
            "analyzing",
            f"意图类型: {intent.get('type', 'unknown')}",
            {"intent": intent}
        )
    
    plan = core.get("tasks")
    if plan and node_name == "plan_tasks":
        await connection_manager.send_status(
            session_id,
            "planning",
            f"已规划 {len(plan)} 个任务",
            {"tasks": len(plan)}
        )


# ==================== SSE Chat 端点 ====================

async def async_sse_event_generator(
    user_input: str,
    user_id: str,  # 6位UUID字符串
    session_id: str,
    context_data: Dict[str, Any],
    db: Session
) -> AsyncGenerator[str, None]:
    """
    异步 SSE 事件生成器（新架构）
    
    🔥 核心改进：
    1. 立即订阅事件总线
    2. 提交后台任务执行 Agent
    3. 从事件总线实时接收并推送事件
    4. 不阻塞 API 线程
    
    Args:
        user_input: 用户输入
        user_id: 用户 ID
        session_id: 会话 ID
        context_data: 上下文数据
        db: 数据库会话
        
    Yields:
        SSE 格式的事件字符串
    """
    from app.services.background_task_manager import get_task_manager
    from app.services.agent_executor import get_agent_executor
    
    task_manager = get_task_manager()
    agent_executor = get_agent_executor()
    
    # 🔥 立即订阅事件总线
    event_queue = await task_manager.event_bus.subscribe(session_id)
    
    try:
        logger.info(f"📡 SSE 连接已建立: session={session_id}, user={user_id}")
        
        # 🔥 用户消息的保存由 agent_executor.py 统一处理，避免重复保存
        
        # 🔥 定义事件回调函数
        async def event_callback(event_type: str, event_data: dict):
            """将事件推送到事件总线"""
            await task_manager.event_bus.publish(session_id, {
                "type": event_type,
                "data": event_data,
                "timestamp": datetime.now().isoformat()
            })
        
        # 🔥 提交后台任务（立即返回，不等待）
        # submit_task 会将 args/kwargs 传递给 task_func
        # 注意：session_id 和 user_id 作为位置参数传给 submit_task，
        # 然后 submit_task 会将剩余的参数传递给 agent_executor.execute
        task_id = await task_manager.submit_task(
            session_id,  # 给 submit_task 的 session_id
            user_id,     # 给 submit_task 的 user_id
            agent_executor.execute,  # task_func
            # 以下是传递给 agent_executor.execute 的参数
            user_input,  # 位置参数
            user_id,     # 位置参数
            session_id,  # 位置参数
            context_data,  # 位置参数
            db,  # 位置参数
            event_callback  # 位置参数
        )
        
        logger.info(f"🚀 后台任务已提交: task_id={task_id}, 开始监听事件...")
        
        # 🔥 从事件队列实时接收并推送事件
        task_completed = False
        
        while not task_completed:
            try:
                # 等待事件（带超时）
                event = await asyncio.wait_for(event_queue.get(), timeout=30.0)
                
                event_type = event.get("type")
                event_data = event.get("data", {})
                
                # 检查是否是任务完成事件
                if event_type in ["task_completed", "task_failed", "task_cancelled"]:
                    task_completed = True
                
                # 🔥 转换为 SSE 格式并推送
                if event_type == "task_submitted":
                    yield sse_event("task_submitted", task_id=task_id, session_id=session_id)
                
                elif event_type == "task_started":
                    yield sse_event("task_started", task_id=task_id, session_id=session_id)
                
                elif event_type == "task_completed":
                    yield sse_event("task_completed", task_id=task_id, session_id=session_id)
                
                elif event_type == "task_failed":
                    yield sse_event("error", error=event_data.get("error", "Unknown error"))
                
                elif event_type == "task_cancelled":
                    yield sse_event("cancelled", reason="任务已取消")
                
                else:
                    # 其他事件直接转发
                    yield sse_event(event_type, **event_data)
                
            except asyncio.TimeoutError:
                # 发送心跳
                yield sse_event("heartbeat", timestamp=datetime.now().isoformat())
                
                # 检查任务状态
                task = await task_manager.get_task(task_id)
                if task and task.status.value in ["completed", "failed", "cancelled"]:
                    logger.info(f"✅ 任务已完成: {task_id}, status={task.status.value}")
                    task_completed = True
                    break
        
        logger.info(f"✅ SSE 流结束: session={session_id}")
        
    except Exception as e:
        logger.error(f"❌ SSE stream error: {e}", exc_info=True)
        yield sse_event("error", error=str(e))
    
    finally:
        # 取消订阅
        await task_manager.event_bus.unsubscribe(session_id, event_queue)
        logger.info(f"📡 SSE 连接已关闭: session={session_id}")


async def sse_event_generator(
    user_input: str,
    user_id: str,
    session_id: str,
    context_data: Dict[str, Any],
    db: Session
) -> AsyncGenerator[str, None]:
    """
    SSE 事件生成器（旧版本 - 已弃用）
    
    ⚠️ 此函数已被 async_sse_event_generator 替代
    保留用于向后兼容
    """
    logger.warning("⚠️ 使用了旧版 sse_event_generator，建议迁移到 async_sse_event_generator")
    
    # 转发到新版本
    async for event in async_sse_event_generator(user_input, user_id, session_id, context_data, db):
        yield event


# ==================== SSE Chat 端点 ====================

@router.post("/chat")
async def chat_with_agent(
    request: Request,
    current_user: TokenUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Chat with Agent (SSE 流式响应 - 完全异步版本)
    
    🔥 新架构：
    1. 立即返回 SSE 连接（不阻塞）
    2. Agent 在后台任务中执行
    3. 通过事件总线实时推送结果
    
    Request Body:
    {
        "message": "用户输入",
        "session_id": "session_123",
        "context": {
            "work_id": "work_123",
            "current_chapter": 1,
            "selected_text": "...",
            ...
        }
    }
    
    Response: SSE stream
    """
    try:
        body = await request.json()
        
        user_input = body.get("message", "")
        session_id = body.get("session_id", f"session_{current_user.id}_{datetime.utcnow().timestamp()}")
        context_data = body.get("context", {})
        
        if not user_input:
            raise HTTPException(status_code=400, detail="Message is required")
        
        logger.info(f"💬 Chat request: user={current_user.id}, session={session_id}")
        
        # 🔥 使用新的异步架构
        return StreamingResponse(
            async_sse_event_generator(
                user_input=user_input,
                user_id=current_user.id,
                session_id=session_id,
                context_data=context_data,
                db=db
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"  # 禁用 nginx 缓冲
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 会话管理端点 ====================

@router.post("/sessions")
async def create_chat_session(
    current_user: TokenUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    创建新的聊天会话
    
    Response:
    {
        "session_id": "session_123",
        "user_id": 1,
        "created_at": "2024-01-01T12:00:00"
    }
    """
    try:
        session_id = f"session_{current_user.id}_{datetime.utcnow().timestamp()}"
        
        logger.info(f"Created session: {session_id} for user: {current_user.id}")
        
        return {
            "session_id": session_id,
            "user_id": current_user.id,
            "created_at": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Create session error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}/history")
async def get_session_history(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    获取会话历史记录
    
    Response:
    {
        "session_id": "session_123",
        "messages": [
            {
                "role": "user",
                "content": "...",
                "timestamp": "2024-01-01T12:00:00"
            },
            {
                "role": "assistant",
                "content": "...",
                "timestamp": "2024-01-01T12:00:01"
            }
        ]
    }
    """
    try:
        # TODO: 从数据库或缓存中获取历史记录
        # 目前返回空列表
        logger.info(f"Get history for session: {session_id}, user: {current_user.id}")
        
        return {
            "session_id": session_id,
            "messages": []
        }
        
    except Exception as e:
        logger.error(f"Get history error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/sessions/{session_id}")
async def delete_chat_session(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    删除聊天会话
    
    Response:
    {
        "session_id": "session_123",
        "deleted": true
    }
    """
    try:
        # TODO: 从数据库或缓存中删除会话
        logger.info(f"Delete session: {session_id}, user: {current_user.id}")
        
        return {
            "session_id": session_id,
            "deleted": True
        }
        
    except Exception as e:
        logger.error(f"Delete session error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sessions/{session_id}/cancel")
async def cancel_session(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    取消正在执行的会话
    
    Response:
    {
        "session_id": "session_123",
        "cancelled": true,
        "reason": "用户取消"
    }
    """
    try:
        from app.langgraph_agent.cancellation_manager import get_cancellation_manager
        
        cancel_mgr = get_cancellation_manager()
        cancel_mgr.cancel(session_id, "用户取消")
        
        logger.info(f"✅ 会话已取消: {session_id}, user: {current_user.id}")
        
        return {
            "session_id": session_id,
            "cancelled": True,
            "reason": "用户取消"
        }
        
    except Exception as e:
        logger.error(f"Cancel session error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 状态版本管理端点 ====================

@router.get("/sessions/{session_id}/versions")
async def list_session_versions(
    session_id: str,
    limit: int = Query(10, description="返回的最大版本数"),
    savepoints_only: bool = Query(False, description="是否只返回保存点"),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    列出会话的状态版本历史
    
    Response:
    {
        "session_id": "session_123",
        "versions": [
            {
                "checkpoint_id": "abc123",
                "created_at": "2024-01-01T12:00:00",
                "metadata": {...},
                "is_savepoint": false
            }
        ],
        "total": 10
    }
    """
    try:
        from app.langgraph_agent.state_version_manager import get_state_version_manager
        
        version_mgr = get_state_version_manager()
        versions = await version_mgr.list_versions(
            thread_id=session_id,
            limit=limit,
            include_savepoints_only=savepoints_only
        )
        
        # 格式化版本信息
        versions_data = []
        for v in versions:
            versions_data.append({
                "checkpoint_id": v.checkpoint_id,
                "parent_checkpoint_id": v.parent_checkpoint_id,
                "created_at": v.created_at.isoformat(),
                "metadata": v.metadata,
                "is_savepoint": "savepoint" in v.metadata,
                "next_nodes": v.next_nodes
            })
        
        logger.info(f"📋 列出版本历史: {session_id}, 共 {len(versions)} 个版本")
        
        return {
            "session_id": session_id,
            "versions": versions_data,
            "total": len(versions_data)
        }
        
    except Exception as e:
        logger.error(f"List versions error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sessions/{session_id}/versions/{checkpoint_id}/rollback")
async def rollback_to_version(
    session_id: str,
    checkpoint_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    回滚到指定版本
    
    Response:
    {
        "session_id": "session_123",
        "checkpoint_id": "abc123",
        "rolled_back": true
    }
    """
    try:
        from app.langgraph_agent.state_version_manager import get_state_version_manager
        
        version_mgr = get_state_version_manager()
        snapshot = await version_mgr.rollback_to_version(session_id, checkpoint_id)
        
        if not snapshot:
            raise HTTPException(status_code=404, detail="版本不存在")
        
        logger.info(f"🔄 回滚到版本: {session_id} -> {checkpoint_id}")
        
        return {
            "session_id": session_id,
            "checkpoint_id": checkpoint_id,
            "rolled_back": True,
            "created_at": snapshot.created_at.isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Rollback error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sessions/{session_id}/savepoints")
async def create_savepoint(
    session_id: str,
    request: Request,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    创建保存点
    
    Request Body:
    {
        "name": "重要节点",
        "description": "完成第一章生成"
    }
    
    Response:
    {
        "session_id": "session_123",
        "checkpoint_id": "abc123",
        "name": "重要节点",
        "created": true
    }
    """
    try:
        body = await request.json()
        name = body.get("name", "")
        description = body.get("description")
        
        if not name:
            raise HTTPException(status_code=400, detail="保存点名称不能为空")
        
        from app.langgraph_agent.state_version_manager import get_state_version_manager
        
        version_mgr = get_state_version_manager()
        checkpoint_id = await version_mgr.create_savepoint(
            thread_id=session_id,
            name=name,
            description=description
        )
        
        if not checkpoint_id:
            raise HTTPException(status_code=404, detail="当前状态不存在")
        
        logger.info(f"💾 创建保存点: {session_id} -> {name}")
        
        return {
            "session_id": session_id,
            "checkpoint_id": checkpoint_id,
            "name": name,
            "created": True
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Create savepoint error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}/savepoints")
async def list_savepoints(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    列出所有保存点
    
    Response:
    {
        "session_id": "session_123",
        "savepoints": [
            {
                "checkpoint_id": "abc123",
                "name": "重要节点",
                "description": "完成第一章生成",
                "created_at": "2024-01-01T12:00:00"
            }
        ],
        "total": 5
    }
    """
    try:
        from app.langgraph_agent.state_version_manager import get_state_version_manager
        
        version_mgr = get_state_version_manager()
        savepoints = await version_mgr.list_savepoints(thread_id=session_id)
        
        # 格式化保存点信息
        savepoints_data = []
        for sp in savepoints:
            savepoints_data.append({
                "checkpoint_id": sp.checkpoint_id,
                "name": sp.metadata.get("savepoint", ""),
                "description": sp.metadata.get("savepoint_description"),
                "created_at": sp.metadata.get("savepoint_created_at")
            })
        
        logger.info(f"📋 列出保存点: {session_id}, 共 {len(savepoints)} 个")
        
        return {
            "session_id": session_id,
            "savepoints": savepoints_data,
            "total": len(savepoints_data)
        }
        
    except Exception as e:
        logger.error(f"List savepoints error: {e}")
        raise HTTPException(status_code=500, detail=str(e))



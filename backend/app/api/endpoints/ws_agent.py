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


@router.websocket("/ws/agent/{session_id}")
async def agent_websocket(
    websocket: WebSocket,
    session_id: str,
    token: str = Query(...),
    db: Session = Depends(get_db)
):
    """
    Agent WebSocket 端点
    
    ⚠️ **已弃用**: 请使用 SSE 端点 `/api/agent/chat` 代替
    
    客户端连接: ws://localhost:8000/api/ws/agent/{session_id}?token={jwt_token}
    
    客户端消息格式:
    {
        "type": "message",
        "content": "用户输入",
        "context": {
            "work_id": "work_123",
            "current_chapter": 1,
            "selected_text": "...",
            ...
        }
    }
    
    服务端消息格式:
    {
        "type": "chunk|status|tool_call|edit|error|complete",
        "content": "...",
        "timestamp": "2024-01-01T12:00:00"
    }
    """
    
    # 🔥 WebSocket 已弃用，建议使用 SSE
    logger.warning("⚠️ WebSocket 端点已弃用，请使用 SSE 端点 /api/agent/chat")
    
    # 确保工具已注册
    ensure_tools_registered()
    
    # 验证 token
    try:
        user = await verify_websocket_token(token, db)
        user_id = user.id
        logger.info(f"WebSocket auth successful: user_id={user_id}, session={session_id}")
    except Exception as e:
        logger.error(f"WebSocket auth failed: {e}")
        await websocket.close(code=1008, reason="Authentication failed")
        return
    
    # 建立连接
    await connection_manager.connect(websocket, session_id, user_id)
    
    try:
        # 主循环：接收和处理消息
        while True:
            # 接收客户端消息
            data = await websocket.receive_text()
            
            try:
                message = json.loads(data)
                message_type = message.get('type')
                
                if message_type == 'message':
                    # 处理用户消息
                    await handle_agent_message(
                        session_id,
                        user_id,
                        message.get('content', ''),
                        message.get('context', {}),
                        db
                    )
                    
                elif message_type == 'ping':
                    # 心跳响应
                    await websocket.send_json({"type": "pong"})
                    
                elif message_type == 'confirm_preview':
                    # 确认预览
                    await handle_confirm_preview(
                        session_id,
                        user_id,
                        message.get('preview_id'),
                        db
                    )
                    
                elif message_type == 'reject_preview':
                    # 拒绝预览
                    await handle_reject_preview(
                        session_id,
                        user_id,
                        message.get('preview_id')
                    )
                    
                else:
                    logger.warning(f"Unknown message type: {message_type}")
                    
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON: {e}")
                await connection_manager.send_error(
                    session_id,
                    "Invalid message format"
                )
            except Exception as e:
                logger.error(f"Message handling error: {e}")
                await connection_manager.send_error(
                    session_id,
                    f"处理消息时出错: {str(e)}"
                )
                
    except WebSocketDisconnect:
        connection_manager.disconnect(session_id, user_id)
        logger.info(f"Client disconnected: session={session_id}")
        
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await connection_manager.send_error(session_id, str(e))
        connection_manager.disconnect(session_id, user_id)


async def handle_agent_message(
    session_id: str,
    user_id: str,  # 6位UUID字符串
    user_input: str,
    context_data: Dict[str, Any],
    db: Session
):
    """
    处理用户消息并执行 Agent
    
    Args:
        session_id: 会话 ID
        user_id: 用户 ID
        user_input: 用户输入
        context_data: 上下文数据
        db: 数据库会话
    """
    # 🔥 获取会话锁，确保同一会话的消息按顺序处理
    session_lock = await session_lock_manager.get_lock(session_id)
    
    async with session_lock:
        try:
            logger.info(f"Handling message: session={session_id}, input={user_input[:50]}...")
            
            # ✅ 验证 work_id（必须）
            work_id = context_data.get('work_id', '')
            if not work_id:
                error_msg = (
                    "❌ **缺少作品上下文**\n\n"
                    "请在作品编辑页中使用 Agent。\n\n"
                    "**如何使用：**\n"
                    "1. 打开一个作品\n"
                    "2. 在作品编辑页中打开 Agent 对话\n"
                    "3. 开始对话\n\n"
                    "💡 提示：每个作品都有独立的 Agent 对话，互不干扰。"
                )
                await connection_manager.send_error(session_id, error_msg)
                logger.warning(f"No work_id in context for session: {session_id}, user: {user_id}")
                return  # ✅ 提前返回，不执行 Agent
        
            logger.info(f"Agent working on work_id: {work_id}, session: {session_id}")
        
            # ✅ 保存用户消息到项目本地文件
            logger.info(f"💾 准备保存用户消息: user_id={user_id}, work_id={work_id}, session_id={session_id}")
            try:
                project_context.save_chat_message(
                    session_id=session_id,
                    message={
                        "role": "user",
                        "content": user_input
                    }
                )
                logger.info(f"✅ 用户消息已保存到项目本地")
            except Exception as save_error:
                logger.error(f"❌ 保存用户消息失败: {save_error}", exc_info=True)


        
            # 发送处理中状态
            await connection_manager.send_status(
                session_id,
                "processing",
                "正在思考..."
            )
        


            # 构建小说上下文
            novel_context = NovelContext(
                work_id=context_data.get('work_id', ''),
                user_id=user_id,
                current_chapter=context_data.get('current_chapter'),
                current_position=context_data.get('current_position'),
                selected_text=context_data.get('selected_text'),
                characters=context_data.get('characters', []),
                outline=context_data.get('outline'),
                worldbuilding=context_data.get('worldbuilding'),
                writing_style=context_data.get('writing_style'),
                novel_genre=context_data.get('novel_genre'),
                model=context_data.get('model'),  # 传递模型选择
            )
        
            # 注意：不再查询数据库获取用户对象
            # 用户数据现在在独立的 auth-service 数据库中
            # 创建一个轻量级用户对象用于 context_store
            from dataclasses import dataclass
            user = TokenUser(id=user_id)  # dataclass只需要id参数
        
            # 存储 db 和 user 到全局存储
            context_store.set(session_id, db, user)
        
            # ✅ 使用统一的上下文加载器（历史 + 摘要）
            from app.langgraph_agent.context_loader import load_session_context
            context_data = await load_session_context(session_id, max_messages=10)
        
            # 创建初始状态（不包含 db 和 user）
            initial_state = create_initial_state(
                user_input=user_input,
                user_id=user_id,
                session_id=session_id,
                context=novel_context,
                max_iterations=10
            )
        
            # 🔥 统一放入 context_data（新架构，不做兼容）
            initial_state["core"]["context_data"] = context_data.to_dict()
        
            # 获取 Agent 图
            graph = get_agent_graph()
        
            # 流式执行图
            final_output = None
            async for event in graph.astream(
                initial_state,
                config={"configurable": {"thread_id": session_id}}
            ):
                # 处理每个节点的输出
                await process_graph_event(session_id, event)
            
                # 保存最终输出
                for node_output in event.values():
                    if isinstance(node_output, dict) and "final_output" in node_output:
                        final_output = node_output["final_output"]
        
            # ✅ 保存 AI 回复到项目本地文件
            if final_output:
                try:
                    project_context.save_chat_message(
                        session_id=session_id,
                        message={
                            "role": "assistant",
                            "content": final_output
                        }
                    )
                    logger.info(f"✅ AI回复已保存到项目本地")
                except Exception as save_error:
                    logger.error(f"❌ 保存AI回复失败: {save_error}", exc_info=True)

        
            # 发送完成消息
            await connection_manager.send_complete(
                session_id,
                summary={
                    "message": "任务完成",
                    "session_id": session_id
                }
                    )
        
            logger.info(f"Message handled successfully: session={session_id}")
            
        except Exception as e:
            # 忽略序列化错误（这是 LangGraph 内部的问题）
            if "not msgpack serializable" in str(e) or "not JSON serializable" in str(e):
                logger.warning(f"Ignoring serialization error: {e}")
                # 仍然发送完成消息
                await connection_manager.send_complete(
                    session_id,
                    summary={"message": "任务完成", "session_id": session_id}
                )
            else:
                logger.error(f"Agent execution error: {e}", exc_info=True)
                await connection_manager.send_error(
                    session_id,
                    f"执行出错: {str(e)}"
                )
        
        finally:
            # 清理 context store
            context_store.remove(session_id)
            # 清理上下文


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

async def sse_event_generator(
    user_input: str,
    user_id: str,  # 6位UUID字符串
    session_id: str,
    context_data: Dict[str, Any],
    db: Session
) -> AsyncGenerator[str, None]:
    """
    SSE 事件生成器
    
    Args:
        user_input: 用户输入
        user_id: 用户 ID
        session_id: 会话 ID
        context_data: 上下文数据
        db: 数据库会话
        
    Yields:
        SSE 格式的事件字符串
    """
    # 🔥 集成取消机制
    from app.langgraph_agent.cancellation_manager import get_cancellation_manager
    cancel_mgr = get_cancellation_manager()
    
    # 创建取消令牌
    cancel_token = cancel_mgr.create_token(session_id)
    
    try:
        logger.info(f"Starting SSE stream: session={session_id}, user={user_id}")
        logger.info(f"🔥 取消令牌已创建: {session_id}")
        
        # 🔥 设置当前session用于token统计
        from app.llm.token_tracker import get_token_tracker, set_current_session, clear_current_session
        set_current_session(session_id)
        get_token_tracker().start_session(session_id)
        
        # 确保工具已注册
        ensure_tools_registered()
        
        # 构建小说上下文
        novel_context = NovelContext(
            work_id=context_data.get('work_id', ''),
            user_id=user_id,
            current_chapter=context_data.get('current_chapter'),
            current_position=context_data.get('current_position'),
            selected_text=context_data.get('selected_text'),
            characters=context_data.get('characters', []),
            outline=context_data.get('outline'),
            worldbuilding=context_data.get('worldbuilding'),
            writing_style=context_data.get('writing_style'),
            novel_genre=context_data.get('novel_genre'),
            model=context_data.get('model')  # 传递模型选择
        )
        
        # 注意：不再查询数据库获取用户对象
        # 用户数据现在在独立的 auth-service 数据库中
        # 创建一个轻量级用户对象用于 AgentContext
        user = TokenUser(id=user_id, email=None, name=None)
        
        # ✅ 保存用户消息到项目本地文件
        # 从当前打开的项目获取work_id(不依赖前端传递)
        work_id = project_context.get_work_id()
        if work_id:
            try:
                logger.info(f"💾 保存用户消息: user_id={user_id}, work_id={work_id}, session_id={session_id}")
                project_context.save_chat_message(
                    session_id=session_id,
                    message={
                        "role": "user",
                        "content": user_input
                    }
                )
                logger.info(f"✅ 用户消息已保存到项目本地")
            except Exception as save_error:
                logger.error(f"❌ 保存用户消息失败: {save_error}", exc_info=True)
        else:
            logger.warning(f"⚠️  项目未打开，跳过保存消息")
        
        # 🔥 加载会话上下文（历史消息 + 压缩摘要）
        from app.langgraph_agent.context_loader import load_session_context
        session_context_data = await load_session_context(session_id, max_messages=10)
        logger.info(f"📚 已加载会话上下文: {len(session_context_data.recent_messages)} 条消息")
        
        # 获取 Agent 图
        graph = get_agent_graph()
        config = {"configurable": {"thread_id": session_id}, "recursion_limit": 100}
        
        # 🔥 关键：检查是否有未完成的状态
        state = await graph.aget_state(config)
        
        # 🔥 检测意图变化（在任务执行过程中，用户输入无关内容）
        from app.langgraph_agent.intent_change_detector import get_intent_change_detector
        
        intent_detector = get_intent_change_detector()
        intent_change_result = await intent_detector.detect_intent_change(
            state, 
            user_input,
            novel_context=context_data  # 传递上下文
        )
        
        # 🔥 如果检测到意图变化，强制创建新对话
        force_new_conversation = intent_change_result["should_interrupt"]
        
        if force_new_conversation:
            logger.info(f"⚠️ 检测到意图变化，将中断当前任务并创建新对话")
            logger.info(f"   原因: {intent_change_result['reason']}")
            
            # 推送中断通知
            yield sse_event(
                "task_interrupted",
                reason=intent_change_result["reason"],
                message="已中断当前任务，开始处理新请求"
            )
            
            # 强制设置为创建新对话
            should_resume = False
            should_create_new = True
            response_gen = None
        else:
            # 🔥 使用统一的 checkpoint 决策逻辑
            from app.langgraph_agent.checkpoint_decision import determine_execution_mode
            
            should_resume, should_create_new, response_gen = await determine_execution_mode(
                state=state,
                user_input=user_input,
                session_id=session_id,
                db=db
            )
        
        # 🔥 根据决策结果执行
        initial_state = None
        existing_plan = None
        
        if should_resume:
            # 读档：恢复执行
            logger.info("🔄 读档：从 Checkpoint 恢复执行")
            
            # 🔥 如果有响应生成器，先推送确认消息
            if response_gen:
                async for event_str in response_gen:
                    yield event_str
            
            # 🔥 保存现有计划数据（如果存在）
            if state and state.values:
                existing_plan = state.values.get("core", {}).get("high_level_plan", [])
                if existing_plan:
                    logger.info(f"📋 使用已有计划数据: {len(existing_plan)} 步骤")
                    logger.info(f"   计划内容: {existing_plan}")
                    
                    # 🔥 不再推送 plan_generated 事件，避免重复显示计划卡片
                    # 计划已经在第一次生成时推送过了，用户批准后不需要再次推送
                    logger.info(f"✅ 已有计划数据将用于执行（不重复推送）")
            
            # initial_state 保持为 None，表示从 checkpoint 恢复
        
        elif should_create_new:
            # 新建：创建新对话
            logger.info("🆕 新建：创建新对话")
            
            # 创建初始状态（不包含 db 和 user）
            initial_state = create_initial_state(
                user_input=user_input,
                user_id=user_id,
                session_id=session_id,
                context=novel_context,
                max_iterations=10
            )
            
            # 🔥 将会话上下文放入 state（关键修复！）
            initial_state["core"]["context_data"] = session_context_data.to_dict()
        
        else:
            # 不执行（已推送响应）
            logger.info("⏸️ 不执行：已推送响应给用户")
            
            # 🔥 推送响应生成器的内容
            if response_gen:
                async for event_str in response_gen:
                    yield event_str
            
            # 🔥 提前返回，不执行 Graph
            return
                
        # 🔥 三流架构：不推送 session_start（不做兼容）
        # 前端通过第一个实际事件（plan_generated/content）判断开始
        
        
        # 跟踪当前阶段
        current_phase = None
        phase_start_time = None
        
        # ✅ 收集最终输出和结构化数据用于保存
        final_output = ""
        # 🔥 收集所有结构化数据
        structured_data = {
            "plan": existing_plan if existing_plan else None,  # 🔥 如果是从批准继续，使用已有计划
            "subagent_logs": [],  # 子代理执行日志
            "tool_calls": [],  # 工具调用记录
            "internal_thoughts": []  # 内部思考
        }
        
        # 🔥 如果有已存在的计划，记录日志
        if existing_plan:
            logger.info(f"📋 使用已有计划数据: {len(existing_plan)} 步骤")
            logger.info(f"   计划内容: {existing_plan}")
        
        # 导入 AgentContext
        from app.langgraph_agent.context import AgentContext
        
        # 创建内容流队列
        from app.novel_tools.agent.generation_tools import set_content_stream_queue
        content_queue = asyncio.Queue()
        set_content_stream_queue(content_queue)
        
        # 创建 SSE 事件队列
        from app.langgraph_agent.sse_helper import set_sse_queue
        sse_queue = asyncio.Queue()
        set_sse_queue(sse_queue)
        
        # 🔥 使用 SSEStreamManager 实现实时推送
        from app.langgraph_agent.sse_stream import SSEStreamManager
        stream_manager = SSEStreamManager()
        
        # 启动后台任务
        await stream_manager.start(
            graph=graph,
            initial_state=initial_state,
            context=AgentContext(db=db, user=user, session_id=session_id),
            config={
                "configurable": {"thread_id": session_id},
                "recursion_limit": 100
            },
            sse_queue=sse_queue,
            content_queue=content_queue
        )
        
        try:
            # 🔥 从流管理器实时获取 SSE 事件
            logger.debug("从stream_manager获取事件")  # 🔥 改为 debug 级别
            async for event_str in stream_manager.stream():
                # 🔥 检查取消状态
                if cancel_mgr.is_cancelled(session_id):
                    reason = cancel_mgr.get_cancel_reason(session_id)
                    logger.info(f"⚠️  请求已取消: {session_id}, 原因: {reason}")
                    yield sse_event("cancelled", reason=reason or "用户取消")
                    break
                
                # 🔥 移除详细日志，只在 debug 级别记录
                logger.debug(f"Yielding SSE event: {event_str[:50]}...")
                
                # 🔥 解析事件并收集结构化数据
                try:
                    # 提取事件类型和数据
                    if event_str.startswith("event: "):
                        lines = event_str.split("\n")
                        event_type = lines[0].replace("event: ", "").strip()
                        data_line = next((l for l in lines if l.startswith("data: ")), None)
                        
                        if data_line:
                            import json
                            event_data = json.loads(data_line.replace("data: ", ""))
                            
                            # 收集不同类型的结构化数据
                            if event_type == "plan_generated":
                                structured_data["plan"] = event_data.get("plan", [])
                                logger.info(f"📋 收集计划数据: {len(structured_data['plan'])} 步骤")
                            
                            elif event_type == "subagent_start":
                                structured_data["subagent_logs"].append({
                                    "type": "start",
                                    "subagent_type": event_data.get("subagent_type"),
                                    "subagent_display": event_data.get("subagent_display"),
                                    "objective": event_data.get("objective"),
                                    "step_id": event_data.get("step_id"),
                                    "timestamp": event_data.get("timestamp")
                                })
                            
                            elif event_type == "subagent_end":
                                structured_data["subagent_logs"].append({
                                    "type": "end",
                                    "subagent_type": event_data.get("subagent_type"),
                                    "success": event_data.get("success"),
                                    "summary": event_data.get("summary"),
                                    "timestamp": event_data.get("timestamp")
                                })
                            
                            elif event_type == "sub:tool_start":
                                structured_data["tool_calls"].append({
                                    "type": "start",
                                    "tool_name": event_data.get("tool_name"),
                                    "tool_display_name": event_data.get("tool_display_name"),
                                    "args": event_data.get("args"),
                                    "timestamp": event_data.get("timestamp")
                                })
                            
                            elif event_type == "sub:tool_result":
                                structured_data["tool_calls"].append({
                                    "type": "result",
                                    "tool_name": event_data.get("tool_name"),
                                    "success": event_data.get("success"),
                                    "result_summary": event_data.get("result_summary"),
                                    "duration_ms": event_data.get("duration_ms"),
                                    "timestamp": event_data.get("timestamp")
                                })
                            
                            elif event_type == "internal_thought":
                                structured_data["internal_thoughts"].append({
                                    "subagent": event_data.get("subagent"),
                                    "thought_type": event_data.get("thought_type"),
                                    "content": event_data.get("content") or event_data.get("delta"),
                                    "timestamp": event_data.get("timestamp")
                                })
                
                except Exception as parse_error:
                    logger.warning(f"解析事件数据失败: {parse_error}")
                
                yield event_str
        finally:
            await stream_manager.cleanup()
        
        # 获取最终输出
        final_output = stream_manager.get_final_output()
        
        # 🔥 获取token统计
        token_stats = get_token_tracker().get_stats(session_id)
        
        # ✅ 保存AI回复到项目本地文件（包含结构化数据）
        work_id = project_context.get_work_id()
        saved_message_id = None  # 🔥 记录保存的消息ID
        
        if work_id:  # 🔥 移除 `and final_output` 条件，只要有结构化数据就保存
            try:
                # 🔥 构建完整的消息数据（包含结构化数据）
                message_data = {
                    "role": "assistant",
                    "content": final_output or "",  # 🔥 允许空内容
                    "tokens_used": token_stats.total_tokens,
                    "prompt_tokens": token_stats.prompt_tokens,
                    "completion_tokens": token_stats.completion_tokens,
                    "cache_hit_tokens": token_stats.cache_hit_tokens,
                    "cache_miss_tokens": token_stats.cache_miss_tokens,
                    "cache_hit_rate": round(token_stats.cache_hit_rate, 1),
                    "tokens_saved": token_stats.tokens_saved
                }
                
                # 🔥 添加结构化数据（如果存在）
                has_structured_data = False
                
                if structured_data["plan"]:
                    message_data["plan"] = structured_data["plan"]
                    logger.info(f"   - 保存计划: {len(structured_data['plan'])} 步骤")
                    has_structured_data = True
                
                if structured_data["subagent_logs"]:
                    message_data["subagent_logs"] = structured_data["subagent_logs"]
                    logger.info(f"   - 保存子代理日志: {len(structured_data['subagent_logs'])} 条")
                    has_structured_data = True
                
                if structured_data["tool_calls"]:
                    message_data["tool_calls"] = structured_data["tool_calls"]
                    logger.info(f"   - 保存工具调用: {len(structured_data['tool_calls'])} 条")
                    has_structured_data = True
                
                if structured_data["internal_thoughts"]:
                    message_data["internal_thoughts"] = structured_data["internal_thoughts"]
                    logger.info(f"   - 保存内部思考: {len(structured_data['internal_thoughts'])} 条")
                    has_structured_data = True
                
                # 🔥 只有当有内容或有结构化数据时才保存
                if final_output or has_structured_data:
                    logger.info(f"💾 保存AI回复: session_id={session_id}, 内容长度={len(final_output)}, 有结构化数据={has_structured_data}")
                    
                    # 保存到文件
                    project_context.save_chat_message(
                        session_id=session_id,
                        message=message_data
                    )
                    logger.info(f"✅ AI回复已保存（包含结构化数据）")
                    
                    # 🔥 生成消息ID（使用timestamp）
                    saved_message_id = message_data.get("timestamp", isoformat(datetime.now()))
                    
                    # 🔥 推送 message_saved 事件，通知前端重新加载该消息
                    yield sse_event(
                        "message_saved",
                        message_id=saved_message_id,
                        session_id=session_id,
                        has_plan=bool(structured_data["plan"]),
                        has_subagent_logs=bool(structured_data["subagent_logs"]),
                        has_tool_calls=bool(structured_data["tool_calls"])
                    )
                else:
                    logger.info(f"⚠️  跳过保存：无内容且无结构化数据")
            except Exception as save_error:
                logger.error(f"❌ 保存AI回复失败: {save_error}", exc_info=True)
        
        # 发送 session_end 事件
        yield sse_event(
            "session_end", 
            tokens_used=token_stats.total_tokens,
            prompt_tokens=token_stats.prompt_tokens,
            completion_tokens=token_stats.completion_tokens,
            cache_hit_tokens=token_stats.cache_hit_tokens,
            cache_miss_tokens=token_stats.cache_miss_tokens,
            cache_hit_rate=round(token_stats.cache_hit_rate, 1),
            tokens_saved=token_stats.tokens_saved
        )
        
        
        logger.info(f"SSE stream completed: session={session_id}")
    
    except Exception as e:
        logger.error(f"SSE stream error: {e}", exc_info=True)  # 添加exc_info=True输出完整堆栈
        import traceback
        logger.error(f"Full traceback: {traceback.format_exc()}")  # 额外输出完整traceback
        yield sse_event("error", error=str(e))

    
    finally:
        # 清理 context store
        context_store.remove(session_id)
        # 🔥 清理token追踪
        try:
            get_token_tracker().end_session(session_id)
            clear_current_session()
        except Exception as cleanup_error:
            logger.warning(f"Token tracker cleanup error: {cleanup_error}")
        # 🔥 清理取消令牌
        cancel_mgr.cleanup(session_id)
        logger.debug(f"Cleaned up context for session: {session_id}")


@router.post("/chat")
async def chat_with_agent(
    request: Request,
    current_user: TokenUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Chat with Agent (SSE 流式响应)
    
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
        
        logger.info(f"Chat request: user={current_user.id}, session={session_id}")
        
        return StreamingResponse(
            sse_event_generator(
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



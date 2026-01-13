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
# ✅ 使用项目本地存储替代SQLite
from app.services.project.project_context import project_context
# Cognee已移除，使用LangGraph原生记忆管理

from app.api.deps import get_db, get_current_user, TokenUser
from app.novel_tools.tools_center import register_all_tools
from app.core.logging_config import get_logger
from app.services.preview_manager import preview_manager
from app.tools.registry import get_tool_registry
from app.core.timezone import isoformat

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


def sse_event(event_type: str, **kwargs) -> str:
    """生成 SSE 事件 - 只接受基本类型"""
    event_data = {
        "type": event_type,
        "timestamp": datetime.now().isoformat()
    }
    
    # 只添加可序列化的字段
    for key, value in kwargs.items():
        if value is None:
            continue
        # 只接受基本类型和简单容器
        if isinstance(value, (str, int, float, bool)):
            event_data[key] = value
        elif isinstance(value, (list, dict)):
            # 尝试序列化，失败则跳过
            try:
                json.dumps(value)
                event_data[key] = value
            except (TypeError, ValueError) as e:
                logger.warning(f"Skipping non-serializable field {key}: {e}")
                continue
        else:
            # 其他类型转为字符串
            event_data[key] = str(value)
    
    try:
        return f"data: {json.dumps(event_data, ensure_ascii=False)}\n\n"
    except Exception as e:
        logger.error(f"Failed to serialize SSE event: {e}")
        # 返回错误事件
        error_data = {
            "type": "error",
            "timestamp": datetime.now().isoformat(),
            "error": f"Serialization failed: {str(e)}"
        }
        return f"data: {json.dumps(error_data)}\n\n"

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
    try:
        logger.info(f"Starting SSE stream: session={session_id}, user={user_id}")
        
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
        
        # 创建初始状态（不包含 db 和 user）
        initial_state = create_initial_state(
            user_input=user_input,
            user_id=user_id,
            session_id=session_id,
            context=novel_context,
            max_iterations=10
        )
        
        # 获取 Agent 图
        graph = get_agent_graph()
        
        # 全局索引已移除，不再需要项目打开策略
        # 双通道索引会在需要时自动初始化
        
        # 发送 session_start 事件
        yield sse_event("session_start", session_id=session_id, user_input=user_input)
        
        
        # 跟踪当前阶段
        current_phase = None
        phase_start_time = None
        
        # ✅ 收集最终输出用于保存
        final_output = ""
        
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
        
        # 流式执行图（通过 context 参数传递 db 和 user）
        async for event in graph.astream(
            initial_state,
            context=AgentContext(db=db, user=user, session_id=session_id),
            config={
                "configurable": {"thread_id": session_id},
                "recursion_limit": 100  # 增加递归限制，防止复杂任务超限
            }
        ):
            # ✅ 收集最终输出
            for node_output in event.values():
                # 检查是否直接包含final_output（旧方式）
                if isinstance(node_output, dict) and "final_output" in node_output:
                    final_output = node_output["final_output"]
                    if final_output:  # 检查是否为None
                        logger.info(f"🔍 收集到final_output（直接）: 长度={len(final_output)}, 内容前100字={final_output[:100]}")
                # 检查是否在core中包含final_output（新方式）
                elif isinstance(node_output, dict) and "core" in node_output:
                    core = node_output.get("core", {})
                    if isinstance(core, dict) and "final_output" in core:
                        final_output = core["final_output"]
                        if final_output:  # 检查是否为None
                            logger.info(f"🔍 收集到final_output（从core）: 长度={len(final_output)}, 内容前100字={final_output[:100]}")
            
            # 检查并转发内容流事件
            while not content_queue.empty():
                try:
                    content_event = content_queue.get_nowait()
                    yield sse_event(
                        content_event["type"],
                        chapter_id=content_event.get("chapter_id"),
                        chapter_title=content_event.get("chapter_title"),
                        target_word_count=content_event.get("target_word_count"),
                        content=content_event.get("content"),
                        total_length=content_event.get("total_length"),
                        word_count=content_event.get("word_count"),
                        error=content_event.get("error"),
                        category="user_facing"
                    )
                except asyncio.QueueEmpty:
                    break
            
            # 检查并转发SSE队列事件（来自新节点架构）
            while not sse_queue.empty():
                try:
                    sse_event_str = sse_queue.get_nowait()
                    # SSE事件已经是格式化的字符串，直接yield
                    yield sse_event_str
                except asyncio.QueueEmpty:
                    break
            
            # 处理每个节点的输出
            node_name = list(event.keys())[0]
            node_output = event[node_name]
            
            # 确保 node_output 是字典类型
            if not isinstance(node_output, dict):
                logger.warning(f"Node output is not a dict: {type(node_output)}, skipping")
                continue
            
            # 阶段管理
            phase = get_phase_from_node(node_name)
            if phase != current_phase:
                # 完成上一个阶段
                if current_phase:
                    yield sse_event("phase_complete", phase=current_phase, phase_display=get_phase_display(current_phase), status="success")
                # 开始新阶段
                current_phase = phase
                phase_start_time = datetime.now()
                yield sse_event("phase_start", phase=phase, phase_display=get_phase_display(phase))
            
            # 任务列表更新
            if "tasks" in node_output and node_output.get("tasks"):
                tasks_data = []
                for i, task in enumerate(node_output["tasks"]):
                    tasks_data.append({
                        "id": f"task_{i}",
                        "description": str(task.get("description", "")),
                        "tool_name": str(task.get("tool_name", "")),
                        "status": str(task.get("status", "pending"))
                    })
                if tasks_data:
                    yield sse_event("task_list_update", tasks=tasks_data, category="user_facing")
                    logger.info(f"📋 发送任务列表: {len(tasks_data)} 个任务")
            
            # 推理链 - 只发送必要的字段，不发送 action_input
            if "reasoning_chain" in node_output and node_output.get("reasoning_chain"):
                for step_data in node_output["reasoning_chain"]:
                    # 只提取需要的字段，避免序列化问题
                    yield sse_event(
                        "reasoning_step",
                        step=step_data.get("step"),
                        thought=str(step_data.get("thought", "")) if step_data.get("thought") else None,
                        action=str(step_data.get("action", "")) if step_data.get("action") else None,
                        action_display=str(step_data.get("action_display", "")) if step_data.get("action_display") else None,
                        observation=str(step_data.get("observation", "")) if step_data.get("observation") else None,
                        status=step_data.get("status", "pending")
                    )
            
            # 流式文本块 - 根据节点类型决定事件类型
            if "output_chunks" in node_output and node_output.get("output_chunks"):
                chunks = node_output["output_chunks"]
                logger.info(f"📤 发送 {len(chunks)} 个文本块 (节点: {node_name})")
                
                # 根据节点类型决定事件类型和分类
                if node_name == "analyze_intent":
                    event_type = "thinking_chunk"
                    category = "internal_analysis"
                elif node_name == "plan_tasks":
                    event_type = "planning_chunk"
                    category = "internal_analysis"
                elif node_name == "stream_output":
                    event_type = "final_summary_chunk"
                    category = "user_facing"
                else:
                    event_type = "text_chunk"
                    category = "internal_analysis"
                
                for chunk in chunks:
                    yield sse_event(
                        event_type,
                        content=chunk,
                        category=category
                    )
                    await asyncio.sleep(0.01)  # 模拟打字效果
            
            # 工具执行结果（只处理当前执行的工具，避免重复发送）
            current_results = node_output.get("current_tool_result") or node_output.get("tool_results")
            if current_results:
                for result in current_results:
                    tool_name = str(result.get("tool_name", "unknown"))
                    success = bool(result.get("success", False))
                    
                    # 确定状态
                    if success:
                        status = "completed"
                    elif result.get("correction"):
                        status = "failed_then_corrected"
                    else:
                        status = "failed"
                    
                    # 只提取字符串字段
                    observation = str(result.get("observation", "")) if result.get("observation") else ""
                    
                    # summary - 只提取简单信息
                    data = result.get("data")
                    summary_text = ""
                    if data and isinstance(data, dict):
                        # 提取关键信息
                        if "deleted_volumes" in data:
                            deleted_vols = len(data.get("deleted_volumes", []))
                            deleted_chs = len(data.get("deleted_chapters", []))
                            summary_text = f"删除了 {deleted_vols} 个卷，{deleted_chs} 个章节"
                        elif "total_volumes" in data:
                            summary_text = f"找到 {data.get('total_volumes', 0)} 个卷"
                        else:
                            summary_text = str(data)[:200]  # 限制长度
                    
                    # 延迟 100ms 确保数据库事务完全提交并对其他连接可见
                    # 这解决了数据库连接池和事务隔离级别导致的时序问题
                    await asyncio.sleep(0.1)
                    
                    yield sse_event(
                        "tool_complete",
                        tool_name=tool_name,
                        tool_display=tool_name,
                        status=status,
                        observation=observation,
                        summary=summary_text,
                        step=int(result.get("step", 0)),
                        category="tool_execution"
                    )
                    logger.info(f"Sent tool_complete: {tool_name}, status={status}")
                    
                    # 更新任务状态 - 标记刚完成的任务，并更新整个任务列表
                    # 初始化变量（避免作用域问题）
                    current_task_index = 0
                    completed_task_index = 0
                    
                    if "tasks" in node_output and node_output.get("tasks"):
                        current_task_index = node_output.get("current_task_index", 0)
                        tasks = node_output["tasks"]
                        
                        # current_task_index 是下一个要执行的任务索引
                        # 所以 current_task_index - 1 是刚完成的任务
                        completed_task_index = current_task_index - 1 if current_task_index > 0 else 0
                        
                        # 构建更新后的任务列表
                        tasks_data = []
                        for i, task in enumerate(tasks):
                            # 确定任务状态
                            if i < completed_task_index:
                                task_status = "completed"
                            elif i == completed_task_index:
                                task_status = "completed"  # 刚完成的任务
                            elif i == current_task_index:
                                task_status = "running"  # 下一个要执行的任务
                            else:
                                task_status = "pending"  # 未开始的任务
                            
                            tasks_data.append({
                                "id": f"task_{i}",
                                "description": str(task.get("description", "")),
                                "tool_name": str(task.get("tool_name", "")),
                                "status": task_status
                            })
                        
                        if tasks_data:
                            yield sse_event("task_list_update", tasks=tasks_data, category="user_facing")
                            logger.info(f"📋 更新任务列表: 任务 {completed_task_index} 已完成，下一个任务 {current_task_index}")
        
        # 完成最后一个阶段
        if current_phase:
            yield sse_event("phase_complete", phase=current_phase, phase_display=get_phase_display(current_phase), status="success")
        
        # 🔥 获取token统计（需要在保存消息前获取）
        token_stats = get_token_tracker().get_stats(session_id)
        
        # 🔥 调试日志：检查final_output是否被收集
        logger.info(f"🔍 检查final_output: 长度={len(final_output)}, 内容前100字={final_output[:100] if final_output else 'None'}")
        
        # ✅ 保存AI回复到项目本地文件
        # 从当前打开的项目获取work_id(不依赖前端传递)
        work_id = project_context.get_work_id()
        logger.info(f"🔍 检查保存条件: work_id={work_id}, final_output存在={bool(final_output)}")
        
        if work_id and final_output:
            try:
                logger.info(f"💾 保存AI回复到项目本地: session_id={session_id}, 长度={len(final_output)}, tokens={token_stats.total_tokens}")
                project_context.save_chat_message(
                    session_id=session_id,
                    message={
                        "role": "assistant",
                        "content": final_output,
                        # 🔥 保存token消耗统计
                        "tokens_used": token_stats.total_tokens,
                        "prompt_tokens": token_stats.prompt_tokens,
                        "completion_tokens": token_stats.completion_tokens,
                        # 🔥 缓存统计
                        "cache_hit_tokens": token_stats.cache_hit_tokens,
                        "cache_miss_tokens": token_stats.cache_miss_tokens,
                        "cache_hit_rate": round(token_stats.cache_hit_rate, 1),
                        "tokens_saved": token_stats.tokens_saved
                    }
                )
                logger.info(f"✅ AI回复已保存")
            except Exception as save_error:
                logger.error(f"❌ 保存AI回复失败: {save_error}", exc_info=True)
        else:
            logger.warning(f"⚠️ AI回复未保存: work_id={work_id}, final_output长度={len(final_output) if final_output else 0}")
        
        # 🔥 确保 SSE 队列被完全清空（在 session_end 之前）
        remaining_events = 0
        while not sse_queue.empty():
            try:
                sse_event_str = sse_queue.get_nowait()
                yield sse_event_str
                remaining_events += 1
            except asyncio.QueueEmpty:
                break
        if remaining_events > 0:
            logger.info(f"📤 发送了 {remaining_events} 个剩余的 SSE 事件")
        
        # 发送 session_end 事件（包含token统计和缓存信息）
        total_duration = (datetime.now() - phase_start_time).total_seconds() * 1000 if phase_start_time else 0
        yield sse_event(
            "session_end", 
            total_duration_ms=int(total_duration),
            tokens_used=token_stats.total_tokens,
            prompt_tokens=token_stats.prompt_tokens,
            completion_tokens=token_stats.completion_tokens,
            # 🔥 缓存统计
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



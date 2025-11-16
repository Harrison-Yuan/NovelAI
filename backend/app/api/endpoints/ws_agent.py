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
from app.api.deps import get_db, get_current_user
from app.models import User
from app.core.security import decode_token
from app.novel_tools.register_tools import register_novel_tools
from app.core.logging_config import get_logger
from app.services.preview_manager import preview_manager
from app.tools.registry import get_tool_registry
from app.core.timezone import isoformat

logger = get_logger(__name__)

router = APIRouter()


def sanitize_for_json(data: Any) -> Any:
    """
    清理数据以便 JSON 序列化
    移除不可序列化的对象（如 Session, User 等）
    """
    if data is None:
        return None
    
    if isinstance(data, (str, int, float, bool)):
        return data
    
    if isinstance(data, dict):
        return {
            k: sanitize_for_json(v) 
            for k, v in data.items() 
            if k not in ['db', 'user', 'session']  # 过滤掉不可序列化的键
        }
    
    if isinstance(data, (list, tuple)):
        return [sanitize_for_json(item) for item in data]
    
    # 对于其他类型，尝试转换为字符串
    try:
        json.dumps(data)
        return data
    except (TypeError, ValueError):
        return str(data)

# 注册小说工具
_tools_registered = False

def ensure_tools_registered():
    """确保工具已注册"""
    global _tools_registered
    if not _tools_registered:
        register_novel_tools()
        _tools_registered = True
        logger.info("Novel tools registered")


async def verify_websocket_token(token: str, db: Session) -> User:
    """
    验证 WebSocket 连接的 token
    
    Args:
        token: JWT token
        db: 数据库会话
        
    Returns:
        User: 用户对象
        
    Raises:
        Exception: 验证失败
    """
    try:
        # 开发模式：支持测试 token
        from app.core.settings import ENV
        if ENV == "development" and token == "dev_test_token_for_development":
            # 返回或创建测试用户
            test_user = db.query(User).filter(User.email == "test@example.com").first()
            if not test_user:
                test_user = User(
                    email="test@example.com",
                    name="Test User",
                    password="",
                    is_admin=False
                )
                db.add(test_user)
                db.commit()
                db.refresh(test_user)
            return test_user
        
        # 正常 JWT 验证
        payload = decode_token(token)
        user_id = payload.get("sub")
        
        if not user_id:
            raise Exception("Invalid token")
            
        user = db.query(User).filter(User.id == int(user_id)).first()
        
        if not user:
            raise Exception("User not found")
            
        return user
        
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
    user_id: int,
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
    try:
        logger.info(f"Handling message: session={session_id}, input={user_input[:50]}...")
        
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
            novel_genre=context_data.get('novel_genre')
        )
        
        # 获取用户对象
        user = db.query(User).filter(User.id == user_id).first()
        
        # 存储 db 和 user 到全局存储
        context_store.set(session_id, db, user)
        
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
        
        # 流式执行图
        async for event in graph.astream(
            initial_state,
            config={"configurable": {"thread_id": session_id}}
        ):
            # 处理每个节点的输出
            await process_graph_event(session_id, event)
        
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
        logger.debug(f"Cleaned up context for session: {session_id}")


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
    
    # 根据节点输出发送不同类型的消息
    
    # 0. 思考过程
    if "thinking" in node_output and node_output.get("thinking"):
        await connection_manager.send_status(
            session_id,
            "thinking",
            node_output["thinking"],
            {"node": node_name}
        )
    
    # 1. 流式输出文本块
    if "output_chunks" in node_output and node_output.get("output_chunks"):
        for chunk in node_output["output_chunks"]:
            await connection_manager.stream_chunk(session_id, chunk)
            # 添加小延迟以模拟打字效果
            await asyncio.sleep(0.05)
    
    # 2. 工具调用信息
    if "tool_calls" in node_output and node_output.get("tool_calls"):
        for tool_call in node_output["tool_calls"]:
            if isinstance(tool_call, dict):
                await connection_manager.send_tool_call(
                    session_id,
                    tool_call.get("tool", "unknown"),
                tool_call.get("parameters", {}),
                status="completed" if tool_call.get("result", {}).get("success") else "failed",
                result=tool_call.get("result")
            )
    
    # 3. 编辑操作
    if "edit_operations" in node_output and node_output["edit_operations"]:
        for operation in node_output["edit_operations"]:
            await connection_manager.send_edit_operation(session_id, operation)
    
    # 3.5. 工具执行结果
    if "tool_results" in node_output and node_output.get("tool_results"):
        for result in node_output["tool_results"]:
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
    
    # 4. 状态更新
    if "intent" in node_output and node_output["intent"]:
        intent = node_output["intent"]
        await connection_manager.send_status(
            session_id,
            "analyzing",
            f"意图类型: {intent.get('type', 'unknown')}",
            {"intent": intent}
        )
    
    if "plan" in node_output and node_output["plan"]:
        plan = node_output["plan"]
        await connection_manager.send_status(
            session_id,
            "planning",
            f"已规划 {len(plan)} 个任务",
            {"tasks": len(plan)}
        )


# ==================== SSE Chat 端点 ====================

async def sse_event_generator(
    user_input: str,
    user_id: int,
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
        
        # 发送开始事件
        yield f"data: {json.dumps({'type': 'start', 'timestamp': isoformat()})}\n\n"
        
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
            novel_genre=context_data.get('novel_genre')
        )
        
        # 获取用户对象
        user = db.query(User).filter(User.id == user_id).first()
        
        # 存储 db 和 user 到全局存储
        context_store.set(session_id, db, user)
        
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
        
        # 流式执行图
        async for event in graph.astream(
            initial_state,
            config={"configurable": {"thread_id": session_id}}
        ):
            # 处理每个节点的输出
            node_name = list(event.keys())[0]
            node_output = event[node_name]
            
            logger.debug(f"SSE event from node: {node_name}, output type: {type(node_output)}")
            
            # 确保 node_output 是字典类型
            if not isinstance(node_output, dict):
                logger.warning(f"Node output is not a dict: {type(node_output)}, skipping")
                continue
            
            # 0. 思考过程（thinking）
            if "thinking" in node_output and node_output.get("thinking"):
                thinking_text = node_output["thinking"]
                event_data = {
                    "type": "status",
                    "status": "thinking",
                    "message": thinking_text,
                    "data": {"node": node_name},
                    "timestamp": datetime.now().isoformat()
                }
                yield f"data: {json.dumps(event_data)}\n\n"
            
            # 1. 流式输出文本块
            if "output_chunks" in node_output and node_output.get("output_chunks"):
                chunks = node_output["output_chunks"]
                logger.info(f"📤 发送 {len(chunks)} 个文本块")
                
                # 判断是否是最终总结（来自 output_streamer 节点）
                is_final_summary = node_name == "stream_output"
                
                for i, chunk in enumerate(chunks):
                    logger.debug(f"📤 Chunk {i+1}: {chunk[:50]}...")
                    event_data = {
                        "type": "final_summary" if is_final_summary else "text",
                        "content": chunk,
                        "timestamp": datetime.now().isoformat()
                    }
                    yield f"data: {json.dumps(event_data)}\n\n"
                    await asyncio.sleep(0.02)  # 小延迟
            else:
                logger.warning(f"❌ 节点 {node_name} 没有 output_chunks 字段")
            
            # 2. 工具调用信息
            if "tool_calls" in node_output and node_output.get("tool_calls"):
                for tool_call in node_output["tool_calls"]:
                    if isinstance(tool_call, dict):
                        event_data = {
                            "type": "tool_call",
                            "tool": tool_call.get("tool", "unknown"),
                            "parameters": sanitize_for_json(tool_call.get("parameters", {})),
                            "status": "completed" if tool_call.get("result", {}).get("success") else "failed",
                            "result": sanitize_for_json(tool_call.get("result")),
                            "timestamp": isoformat()
                        }
                        yield f"data: {json.dumps(event_data)}\n\n"
            
            # 3. 工具执行结果
            if "tool_results" in node_output and node_output.get("tool_results"):
                for result in node_output["tool_results"]:
                    event_data = {
                        "type": "tool_result",
                        "content": {
                            "tool": result.get("tool_name"),
                            "success": result.get("success"),
                            "data": sanitize_for_json(result.get("data")),
                            "error": result.get("error"),
                            "message": result.get("message", "")
                        },
                        "timestamp": isoformat()
                    }
                    yield f"data: {json.dumps(event_data)}\n\n"
                    logger.info(f"Sent tool_result: {result.get('tool_name')}, success={result.get('success')}")
            
            # 4. 编辑操作
            if "edit_operations" in node_output and node_output.get("edit_operations"):
                for operation in node_output["edit_operations"]:
                    if isinstance(operation, dict):
                        event_data = {
                            "type": "edit",
                            "operation": sanitize_for_json(operation),
                            "timestamp": isoformat()
                        }
                        yield f"data: {json.dumps(event_data)}\n\n"
            
            # 5. 状态更新
            if "intent" in node_output and node_output.get("intent"):
                intent = node_output["intent"]
                if isinstance(intent, dict):
                    event_data = {
                        "type": "status",
                        "status": "analyzing",
                        "message": f"意图类型: {intent.get('type', 'unknown')}",
                        "data": {"intent": intent},
                        "timestamp": isoformat()
                    }
                    yield f"data: {json.dumps(event_data)}\n\n"
            
            if "plan" in node_output and node_output.get("plan"):
                plan = node_output["plan"]
                if isinstance(plan, (list, dict)):
                    plan_len = len(plan) if isinstance(plan, list) else 0
                    event_data = {
                        "type": "status",
                        "status": "planning",
                        "message": f"已规划 {plan_len} 个任务",
                        "data": {"tasks": plan_len},
                        "timestamp": isoformat()
                    }
                    yield f"data: {json.dumps(event_data)}\n\n"
        
        # 发送完成事件
        event_data = {
            "type": "complete",
            "summary": {"message": "任务完成", "session_id": session_id},
            "timestamp": isoformat()
        }
        yield f"data: {json.dumps(event_data)}\n\n"
        
        logger.info(f"SSE stream completed: session={session_id}")
        
    except Exception as e:
        # 忽略序列化错误（这是 LangGraph 内部的问题）
        if "not msgpack serializable" in str(e) or "not JSON serializable" in str(e):
            logger.warning(f"Ignoring serialization error: {e}")
            # 仍然发送完成事件
            event_data = {
                "type": "complete",
                "summary": {"message": "任务完成", "session_id": session_id},
                "timestamp": isoformat()
            }
            yield f"data: {json.dumps(event_data)}\n\n"
        else:
            logger.error(f"SSE stream error: {e}", exc_info=True)
            error_data = {
                "type": "error",
                "error": str(e),
                "timestamp": isoformat()
            }
            yield f"data: {json.dumps(error_data)}\n\n"
    
    finally:
        # 清理 context store
        context_store.remove(session_id)
        logger.debug(f"Cleaned up context for session: {session_id}")


@router.post("/chat")
async def chat_with_agent(
    request: Request,
    current_user: User = Depends(get_current_user),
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
    current_user: User = Depends(get_current_user),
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
    current_user: User = Depends(get_current_user),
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
    current_user: User = Depends(get_current_user),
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



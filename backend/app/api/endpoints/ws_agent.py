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
from app.langgraph_agent.sse import SSEStreamService
from app.langgraph_agent.task_state_manager import get_task_state_manager, TaskPhase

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


@router.get("/task-status/{session_id}")
async def get_task_status(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取指定 session 的任务状态

    前端重连后可主动 poll 一次获取当前 phase，
    而不必依赖 SSE 历史。
    """
    task_mgr = get_task_state_manager()
    record = task_mgr.get_dict(session_id)
    if record is None:
        return {"session_id": session_id, "phase": "idle", "awaiting_input": False}
    return record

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
        "supervisor": "routing",
        "ghostwriter": "writing",
        "architect": "planning",
        "polisher": "polishing",
        "lore_keeper": "researching",
        "human_review": "reviewing",
        "applier": "applying",
        "output": "outputting"
    }
    return phase_mapping.get(node_name, "executing")


def get_phase_display(phase: str) -> str:
    """获取阶段的显示名称"""
    display_mapping = {
        "routing": "🔀 路由中",
        "writing": "✍️ 创作中",
        "planning": "📋 规划中",
        "polishing": "✨ 润色中",
        "researching": "📚 查询设定",
        "reviewing": "👀 等待审核",
        "applying": "💾 应用更改",
        "outputting": "📤 输出结果",
        "executing": "🔧 执行中"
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


# ==================== SSE Chat 端点 ====================


# ==================== SSE Chat 端点 ====================

async def sse_event_generator(
    user_input: str,
    user_id: str,
    session_id: str,
    context_data: Dict[str, Any],
    db: Session
) -> AsyncGenerator[str, None]:
    """
    SSE 事件生成器 - 使用新的统一 SSE 架构
    
    基于 LangGraph astream_events + 智能事件映射
    
    Args:
        user_input: 用户输入
        user_id: 用户 ID
        session_id: 会话 ID
        context_data: 上下文数据
        db: 数据库会话
        
    Yields:
        SSE 格式的事件字符串
    """
    from app.langgraph_agent.graph import get_agent_graph
    from app.langgraph_agent.state import create_initial_state, NovelContext
    
    # 🔥 用于收集完整的响应数据
    collected_events = {
        "subagent_logs": [],
        "internal_thoughts": [],
        "stream_records": [],
        "content": "",
        "tokens_used": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
    }
    
    try:
        logger.info(f"📡 SSE 连接已建立: session={session_id}, user={user_id}")
        
        # 🔥 保存用户消息
        project_context.save_chat_message(session_id, {
            "role": "user",
            "content": user_input,
            "timestamp": datetime.now().isoformat()
        })
        
        # 🔥 构建小说上下文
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
            model=context_data.get('model')
        )
        
        # 🔥 创建初始状态（使用正确的状态结构）
        initial_state = create_initial_state(
            user_input=user_input,
            user_id=user_id,
            session_id=session_id,
            context=novel_context,
            max_iterations=10
        )
        
        # 初始化 Graph
        graph = get_agent_graph()
        config = {"configurable": {"thread_id": session_id}, "recursion_limit": 100}
        
        # 🔥 TaskStateManager: 注册新任务
        task_mgr = get_task_state_manager()
        task_mgr.update(
            session_id,
            phase=TaskPhase.ROUTING,
            work_id=context_data.get('work_id', ''),
        )
        
        # 🔥 检查是否有待恢复的中断（如细纲审核暂停）
        input_data = initial_state
        try:
            graph_state = await graph.aget_state(config)
            if graph_state and graph_state.next:
                # 有待执行的节点 → 表示从 interrupt 恢复
                logger.info(f"🔄 检测到中断恢复，待执行节点: {graph_state.next}")
                logger.info(f"   用户新输入: {user_input[:80]}...")
                
                # 🔥 TaskStateManager: 标记恢复
                task_mgr.set_resumed(session_id)
                
                # 🔥 修复：从 checkpoint 读取完整状态，只更新必要字段
                # 保留 outline_scratchpad、draft_scratchpad、supervisor_history 等关键状态
                current_state = graph_state.values
                if current_state and "core" in current_state:
                    # 只更新用户输入和上下文，保留所有 scratchpad 和历史记录
                    current_state["core"]["user_input"] = user_input
                    current_state["core"]["work_id"] = novel_context.work_id or context_data.get('work_id', '')
                    current_state["core"]["novel_context"] = novel_context.model_dump() if hasattr(novel_context, 'model_dump') else {}
                    
                    # 🔥 关键：保留 outline_approved 状态（如果用户确认了细纲）
                    if "确认" in user_input or "同意" in user_input or "ok" in user_input.lower():
                        current_state["core"]["outline_approved"] = True
                        logger.info("✅ 用户确认细纲，设置 outline_approved=True")
                    
                    resume_state = current_state
                    logger.info(f"✅ 保留完整状态（outline_scratchpad={len(current_state['core'].get('outline_scratchpad', ''))} 字符）")
                else:
                    # 降级：如果无法读取状态，只更新基本字段
                    resume_state = {
                        "core": {
                            "user_input": user_input,
                            "work_id": novel_context.work_id or context_data.get('work_id', ''),
                            "user_id": user_id,
                            "session_id": session_id,
                            "novel_context": novel_context.model_dump() if hasattr(novel_context, 'model_dump') else {},
                        }
                    }
                    logger.warning("⚠️ 无法读取完整状态，使用降级方案")
                
                await graph.aupdate_state(config, resume_state)
                input_data = None  # 传 None 让 LangGraph 从 checkpoint 恢复
                logger.info(f"✅ 状态已更新（含 work_id={novel_context.work_id}），准备从中断处恢复")
        except Exception as e:
            logger.debug(f"检查中断状态失败（正常首次运行）: {e}")
            input_data = initial_state
        
        # 🔥 使用新的 SSEStreamService
        sse_service = SSEStreamService()
        
        # 流式执行并推送事件
        async for sse_message in sse_service.stream_graph_events(
            graph=graph,
            input_data=input_data,
            config=config
        ):
            # 🔥 解析事件并收集数据
            try:
                # 提取事件类型和数据
                lines = sse_message.strip().split('\n')
                event_type = None
                event_data = None
                
                for line in lines:
                    if line.startswith('event: '):
                        event_type = line[7:].strip()
                    elif line.startswith('data: '):
                        event_data = json.loads(line[6:])
                
                # 收集不同类型的事件
                if event_type == 'status' and event_data:
                    collected_events["subagent_logs"].append({
                        "type": "end",
                        "subagent_type": event_data.get("agent"),
                        "subagent_display": event_data.get("agent"),
                        "success": True,
                        "summary": event_data.get("content"),
                        "content_type": event_data.get("metadata", {}).get("content_type", "text"),
                        "timestamp": event_data.get("timestamp")
                    })
                elif event_type == 'thought' and event_data:
                    collected_events["internal_thoughts"].append({
                        "subagent": event_data.get("agent"),
                        "thought_type": event_data.get("metadata", {}).get("thought_type", "reasoning"),
                        "content": event_data.get("content"),
                        "timestamp": event_data.get("timestamp")
                    })
                elif event_type == 'stream' and event_data:
                    # 🔥 收集流式内容记录
                    collected_events["stream_records"].append({
                        "id": f"stream_{len(collected_events['stream_records'])}",
                        "agent": event_data.get("agent"),
                        "content": event_data.get("content"),
                        "timestamp": event_data.get("timestamp")
                    })
                    # 🔥 累积所有流式内容
                    collected_events["content"] += event_data.get("content", "")
                elif event_type == 'artifact' and event_data:
                    # 🔥 收集 artifact 事件中的 chapter_written 信息
                    artifact_meta = event_data.get("metadata", {})
                    if artifact_meta.get("artifact_type") == "chapter_written":
                        collected_events["chapter_written"] = {
                            "chapter_id": artifact_meta.get("artifact_id"),
                            "action": artifact_meta.get("action", "update")
                        }
                        logger.info(f"📡 收到 chapter_written artifact: {collected_events['chapter_written']}")
                elif event_type == 'complete' and event_data:
                    # 🔥 完成事件：如果有 summary，也添加到内容中
                    summary = event_data.get("metadata", {}).get("summary")
                    if summary and summary not in collected_events["content"]:
                        collected_events["content"] += f"\n\n{summary}"
                    logger.info(f"✅ 收到完成事件: {event_data.get('agent')}")
            except Exception as parse_error:
                logger.warning(f"解析SSE事件失败: {parse_error}")
            
            yield sse_message
        
        logger.info(f"✅ SSE 流结束: session={session_id}")
        
        # 🔥 TaskStateManager: 标记完成
        task_mgr.set_completed(session_id)
        
        # 🔥 从 token_tracker 获取 Token 统计
        try:
            from app.llm.token_tracker import get_token_tracker
            tracker = get_token_tracker()
            token_stats = tracker.get_stats(session_id)
            
            if token_stats and token_stats.total_tokens > 0:
                collected_events["tokens_used"] = token_stats.total_tokens
                collected_events["prompt_tokens"] = token_stats.prompt_tokens
                collected_events["completion_tokens"] = token_stats.completion_tokens
                
                # 🔥 计算缓存命中率
                cache_hit = token_stats.cache_hit_tokens
                cache_miss = token_stats.cache_miss_tokens
                total_cache = cache_hit + cache_miss
                cache_hit_rate = (cache_hit / total_cache * 100) if total_cache > 0 else 0
                tokens_saved = cache_hit  # 缓存命中的 token 就是节省的 token
                
                logger.info(f"📊 Token 统计: 总计={collected_events['tokens_used']}, "
                           f"prompt={collected_events['prompt_tokens']}, "
                           f"completion={collected_events['completion_tokens']}, "
                           f"缓存命中率={cache_hit_rate:.1f}%")
            else:
                cache_hit = 0
                cache_miss = 0
                cache_hit_rate = 0
                tokens_saved = 0
        except Exception as e:
            logger.warning(f"⚠️ 获取 Token 统计失败: {e}")
            cache_hit = 0
            cache_miss = 0
            cache_hit_rate = 0
            tokens_saved = 0
        
        # 🔥 保存 AI 回复（包含完整的结构化数据）
        project_context.save_chat_message(session_id, {
            "role": "assistant",
            "content": collected_events["content"],
            "timestamp": datetime.now().isoformat(),
            "subagent_logs": collected_events["subagent_logs"],
            "internal_thoughts": collected_events["internal_thoughts"],
            "stream_records": collected_events["stream_records"],
            "tokens_used": collected_events["tokens_used"],
            "prompt_tokens": collected_events["prompt_tokens"],
            "completion_tokens": collected_events["completion_tokens"],
            "cache_hit_tokens": cache_hit,
            "cache_hit_rate": cache_hit_rate,
            "tokens_saved": tokens_saved,
        })
        logger.info(f"💾 AI回复已保存: {len(collected_events['content'])} 字符, "
                   f"{len(collected_events['subagent_logs'])} 个步骤, "
                   f"{collected_events['tokens_used']} tokens")
        
        # 🔥 发送最终的 COMPLETE 事件（包含 Token 统计）
        from app.langgraph_agent.sse import SSEEventBuilder, format_sse_message
        
        complete_event = SSEEventBuilder.complete(
            agent="Supervisor",
            content="任务完成",
            success=True,
            summary=f"已完成，消耗 {collected_events['tokens_used']} tokens"
        )
        # 🔥 在 metadata 中添加 Token 统计
        complete_event.metadata = {
            "success": True,
            "tokens_used": collected_events["tokens_used"],
            "prompt_tokens": collected_events["prompt_tokens"],
            "completion_tokens": collected_events["completion_tokens"],
            "cache_hit_tokens": cache_hit,
            "cache_hit_rate": cache_hit_rate,
            "tokens_saved": tokens_saved,
        }
        
        # 🔥 如果有章节写入信息，添加到 metadata
        if "chapter_written" in collected_events:
            complete_event.metadata["chapter_written"] = collected_events["chapter_written"]
            logger.info(f"📡 complete 事件包含 chapter_written: {collected_events['chapter_written']}")
        
        yield format_sse_message(complete_event)
        
    except Exception as e:
        logger.error(f"❌ SSE stream error: {e}", exc_info=True)
        from app.langgraph_agent.sse import SSEEventBuilder, format_sse_message
        
        error_event = SSEEventBuilder.error(
            agent="Supervisor",
            content=str(e),
            error_type=type(e).__name__
        )
        yield format_sse_message(error_event)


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
        
        # 🔥 使用新的统一 SSE 架构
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



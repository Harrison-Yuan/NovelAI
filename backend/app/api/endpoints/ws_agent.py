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

from app.langgraph_agent.context_store import context_store
from app.services.project.project_context import project_context

from app.api.deps import get_db, get_current_user, TokenUser
from app.tools.loader import auto_load_tools as register_all_tools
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
    SSE 事件生成器 — 基于 AgentRuntime

    架构：
    1. 初始化 AgentRuntime + Checkpointer
    2. Runtime 内部创建/恢复状态，执行 agent_node 循环
    3. 所有事件通过 SSE 队列透传（agent_node 手动推送）
    4. AgentRuntime.run() 返回 AsyncGenerator[SSE messages]
    """
    from app.langgraph_agent.runtime import get_runtime

    collected_events = {
        "content": "",
        "logs": [],
        "metadata": {},
        "reasoning_steps": {},  # round → {round, thought, actions}
        "content_by_round": {},  # round → 该轮正文（阶段回复）拼接
        "tokens_used": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
    }

    try:
        logger.info(f"📡 SSE 连接已建立: session={session_id}, user={user_id}")

        # 🔥 初始化 Token 统计
        from app.llm.token_tracker import set_current_session, get_token_tracker
        set_current_session(session_id)
        tracker = get_token_tracker()
        tracker.start_session(session_id)

        # 🔥 取消接线：创建取消令牌 + 注册当前 Task
        #    取消端点 set Event（应用层） + task.cancel()（传输层，终止 LLM 生成）
        from app.langgraph_agent.cancellation_manager import get_cancellation_manager
        cancel_mgr = get_cancellation_manager()
        cancel_mgr.create_token(session_id)
        cancel_mgr.register_task(session_id, asyncio.current_task())
        logger.info(f"🛠️ 取消令牌已创建: {session_id}")

        # 🔥 通过 AgentRuntime 执行（完整生命周期：状态创建 → 上下文恢复 → agent_node → SSE）
        runtime = get_runtime()
        async for sse_message in runtime.run(
            user_input=user_input,
            session_id=session_id,
            context_data=context_data,
            user_id=user_id,
        ):
            # 应用层取消检查：快速响应（不等 task.cancel 传播）
            if cancel_mgr.is_cancelled(session_id):
                logger.info(f"⏹️ SSE 已取消，提前结束: {session_id}")
                break

            # 解析事件收集数据（用于后续 Token 统计等）
            try:
                lines = sse_message.strip().split('\n')
                event_type = None
                event_data = None
                for line in lines:
                    if line.startswith('event: '):
                        event_type = line[7:].strip()
                    elif line.startswith('data: '):
                        event_data = json.loads(line[6:])

                if event_type == 'content' and event_data:
                    content_chunk = event_data.get("content", "")
                    if content_chunk:
                        # 🔥 按轮次收集正文：阶段回复归属到产生它的思考轮次，
                        # 最终回复由保存时从最后一个有正文的轮次提取
                        step_round = event_data.get("round") or 1
                        collected_events["content_by_round"][step_round] = (
                            collected_events["content_by_round"].get(step_round, "") + content_chunk
                        )

                    # 🔥 收集该轮工具调用（阶段性结论：思考后做了什么动作）
                    called_tools = event_data.get("called_tools")
                    if called_tools:
                        step_round = event_data.get("round") or 1
                        step = collected_events["reasoning_steps"].setdefault(
                            step_round, {"round": step_round, "thought": "", "actions": []}
                        )
                        step["actions"].extend(
                            {"name": ct.get("name"), "summary": ct.get("summary")}
                            for ct in called_tools if ct.get("name")
                        )
                elif event_type == 'thought' and event_data:
                    # 🔥 推理过程独立通道：收集进 logs（不混入 content 历史，避免污染下一轮上下文）
                    thought_text = event_data.get("content", "")
                    if thought_text:
                        step_round = event_data.get("round") or 1
                        step = collected_events["reasoning_steps"].setdefault(
                            step_round, {"round": step_round, "thought": "", "actions": []}
                        )
                        step["thought"] += thought_text
                        collected_events["logs"].append({
                            "id": f"thought_{len(collected_events['logs'])}",
                            "log_type": "thought",
                            "content": thought_text,
                            "round": step_round,
                            "timestamp": event_data.get("timestamp", datetime.now().isoformat()),
                        })
                elif event_type == 'log' and event_data:
                    log_meta = event_data.get("metadata", {})
                    collected_events["logs"].append({
                        "id": f"log_{len(collected_events['logs'])}",
                        "log_type": log_meta.get("log_type", "thought"),
                        "content": event_data.get("content", ""),
                        "internal_agent": log_meta.get("internal_agent"),
                        "tool_name": log_meta.get("tool_name"),
                        "phase": log_meta.get("phase"),
                        "timestamp": event_data.get("timestamp", datetime.now().isoformat()),
                    })
                elif event_type == 'metadata' and event_data:
                    metadata = event_data.get("metadata", {})
                    if "chapter_id" in metadata:
                        collected_events["metadata"]["chapter_id"] = metadata.get("chapter_id")
                        collected_events["metadata"]["action"] = metadata.get("action", "update")
            except Exception:
                pass

            yield sse_message

        logger.info(f"✅ SSE 流结束: session={session_id}")
        
        # 🔥 从 token_tracker 获取 Token 统计
        try:
            from app.llm.token_tracker import get_token_tracker
            tracker = get_token_tracker()
            token_stats = tracker.get_stats(session_id)
            
            logger.info(f"📊 Token 统计查询: session_id={session_id}, token_stats={token_stats}")
            
            if token_stats and token_stats.total_tokens > 0:
                collected_events["tokens_used"] = token_stats.total_tokens
                collected_events["prompt_tokens"] = token_stats.prompt_tokens
                collected_events["completion_tokens"] = token_stats.completion_tokens
                # 🔥 上下文估算（混合记账结果，最后估算的消息链 token 数）
                collected_events["context_estimated"] = token_stats.context_estimated
                
                # 🔥 计算缓存命中率
                cache_hit = token_stats.cache_hit_tokens
                cache_miss = token_stats.cache_miss_tokens
                total_cache = cache_hit + cache_miss
                cache_hit_rate = (cache_hit / total_cache * 100) if total_cache > 0 else 0
                tokens_saved = cache_hit  # 缓存命中的 token 就是节省的 token

                # 🔥 实际用量 RMB 成本换算（官方定价，缓存命中按折扣价计费）
                # 未命中输入 = max(API 报告的 cache_miss, prompt - cache_hit)，
                # 兜底 cache_miss 未上报的场景（如非缓存模式）。
                from app.core.llm_config import llm_config
                unhit_input = max(cache_miss, collected_events["prompt_tokens"] - cache_hit)
                collected_events["cost_rmb"] = llm_config.estimate_cost_rmb(
                    cache_hit_tokens=cache_hit,
                    cache_miss_tokens=unhit_input,
                    output_tokens=collected_events["completion_tokens"],
                )
                
                logger.info(f"📊 Token 统计: 总计={collected_events['tokens_used']}, "
                           f"prompt={collected_events['prompt_tokens']}, "
                           f"completion={collected_events['completion_tokens']}, "
                           f"缓存命中率={cache_hit_rate:.1f}%, "
                           f"成本=¥{collected_events['cost_rmb']:.4f}")
            else:
                logger.warning(f"⚠️ Token 统计为空或为 0: token_stats={token_stats}")
                cache_hit = 0
                cache_miss = 0
                cache_hit_rate = 0
                tokens_saved = 0
                collected_events["cost_rmb"] = 0.0
        except Exception as e:
            logger.warning(f"⚠️ 获取 Token 统计失败: {e}", exc_info=True)
            cache_hit = 0
            cache_miss = 0
            cache_hit_rate = 0
            tokens_saved = 0
            collected_events["cost_rmb"] = 0.0
        
        # 🔥 保存 AI 回复（使用新版数据结构 - 2026 最佳实践）
        # 构建完整的 metadata
        metadata = {
            "tokens": collected_events["tokens_used"],
            "prompt_tokens": collected_events["prompt_tokens"],
            "completion_tokens": collected_events["completion_tokens"],
            "cache_hit_rate": cache_hit_rate,
            "context_estimated": collected_events.get("context_estimated", 0),
            "cost_rmb": collected_events.get("cost_rmb", 0),
        }
        
        # 合并已收集的 metadata（如 chapter_id）
        metadata.update(collected_events["metadata"])
        
        # 🔥 合并正文到思考步骤：每轮 reply = 该轮阶段回复（思考后的过渡文本）
        steps_map = collected_events["reasoning_steps"]
        for r, text in collected_events["content_by_round"].items():
            step = steps_map.setdefault(r, {"round": r, "thought": "", "actions": []})
            step["reply"] = text
        for step in steps_map.values():
            step.setdefault("reply", "")
        reasoning_steps = sorted(steps_map.values(), key=lambda s: s["round"])

        # 🔥 最终回复 = 最后一个有正文的轮次（阶段回复不混入 content，
        # 避免呈现为「思考1、思考2、一段混合回复」；阶段回复随 reasoning_steps.reply 展示）
        final_reply = ""
        for step in reasoning_steps:
            if step["reply"]:
                final_reply = step["reply"]
        collected_events["content"] = final_reply

        project_context.save_chat_message(session_id, {
            "role": "assistant",
            "content": collected_events["content"],
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata,
            "logs": collected_events["logs"],
            # 🔥 按轮次组织的思考步骤（每轮：思考 + 阶段回复 + 动作决策=阶段性结论）
            "reasoning_steps": reasoning_steps,
        })
        logger.info(f"💾 AI回复已保存: {len(collected_events['content'])} 字符, "
                   f"{len(collected_events['logs'])} 条日志, "
                   f"{collected_events['tokens_used']} tokens")
        
        # 🔥 发送 content 事件（含 Token 统计，通过语义化 stats 字段承载）
        from app.langgraph_agent.sse import SSEEventBuilder, format_sse_message

        stats_data = {
            "tokens": collected_events["tokens_used"],
            "prompt_tokens": collected_events["prompt_tokens"],
            "completion_tokens": collected_events["completion_tokens"],
            "cache_hit_rate": cache_hit_rate,
            "tokens_saved": tokens_saved,
            "context_estimated": collected_events.get("context_estimated", 0),
            "cost_rmb": collected_events.get("cost_rmb", 0),
        }
        if "chapter_written" in collected_events:
            stats_data["chapter_written"] = collected_events["chapter_written"]
            logger.info(f"📡 包含章节写入: {collected_events['chapter_written']}")

        final_event = SSEEventBuilder.content(
            content="",
            is_streaming=False,
            is_final=True,
            stats=stats_data,
            session_id=session_id,
        )
        yield format_sse_message(final_event)
        
        # 🔥 发送 done 事件
        done_event = SSEEventBuilder.done(session_id=session_id)
        yield format_sse_message(done_event)
        logger.info(f"📡 已发送会话结束信号: session={session_id}")
        
    except Exception as e:
        logger.error(f"❌ SSE stream error: {e}", exc_info=True)
        from app.langgraph_agent.sse import SSEEventBuilder, format_sse_message
        
        error_event = SSEEventBuilder.content(
            content=f"\n\n❌ {str(e)}\n\n",
            is_streaming=False,
            is_final=True,
            session_id=session_id,
        )
        yield format_sse_message(error_event)
    
    finally:
        # 🔥 清理取消令牌（正常结束/取消/异常统一清理）
        try:
            from app.langgraph_agent.cancellation_manager import get_cancellation_manager
            get_cancellation_manager().cleanup(session_id)
        except Exception:
            pass

        # 🔥 清理 session_id ContextVar
        from app.llm.token_tracker import clear_current_session
        clear_current_session()
        logger.debug(f"🧹 已清理 session ContextVar: session={session_id}")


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

        # 🔥 保存用户消息（确保刷新后历史可恢复）
        project_context.save_chat_message(session_id, {
            "role": "user",
            "content": user_input,
            "timestamp": datetime.now().isoformat(),
        })

        # 🔥 使用新的统一 SSE 架构
        return StreamingResponse(
            sse_event_generator(
                user_input=user_input,
                user_id=str(current_user.id),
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
        # state_version_manager 已废弃（LangGraph checkpoint 版本历史已移除）
        logger.warning("checkpoint-versions 端点已废弃（版本历史已移除）")
        return {"versions": [], "total": 0, "message": "版本历史功能已移除"}
        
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
        # 版本回滚功能已移除（checkpoint 已整体退役，历史由聊天文件承载）
        raise HTTPException(status_code=410, detail="版本回滚功能已移除")

        logger.info(f"🔄 回滚到版本: {session_id} -> {checkpoint_id}")

        return {
            "session_id": session_id,
            "checkpoint_id": checkpoint_id,
            "rolled_back": True,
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

        # 保存点功能已移除（checkpoint 已整体退役）
        raise HTTPException(status_code=410, detail="保存点功能已移除")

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
        # 保存点功能已移除
        logger.warning("list-savepoints 端点已废弃")
        return {"session_id": session_id, "savepoints": [], "total": 0}
        
        return {
            "session_id": session_id,
            "savepoints": savepoints_data,
            "total": len(savepoints_data)
        }
        
    except Exception as e:
        logger.error(f"List savepoints error: {e}")
        raise HTTPException(status_code=500, detail=str(e))



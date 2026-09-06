"""
WebSocket Agent API 端点
实现类似 Cursor 的实时交互
"""

from fastapi import APIRouter, Query, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
import json
import asyncio
from typing import Dict, Any, AsyncGenerator, Optional
from datetime import datetime

from app.services.project.project_context import project_context

from app.api.deps import get_db, get_current_user, get_optional_current_user, TokenUser
from app.tools.loader import auto_load_tools as register_all_tools
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# 🔥 会话锁已迁移到 app.api.locks（ws_agent_sessions fork 端点共用）

router = APIRouter()


@router.get("/chat/history")
async def get_chat_history(
    work_id: str = Query(None, description="作品ID（可选，当前实现未使用）"),
    session_id: str = Query(None, description="会话ID（可选）"),
    limit: int = Query(20, description="返回消息数量"),
    current_user: Optional[TokenUser] = Depends(get_optional_current_user)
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
        user_id = str(current_user.id) if current_user else "anonymous"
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
            if k in ['db', 'user', 'session']:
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


# 注册小说工具
_tools_registered = False

def ensure_tools_registered():
    """确保工具已注册"""
    global _tools_registered
    if not _tools_registered:
        register_all_tools()
        _tools_registered = True
        logger.info("Novel tools registered")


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
    from app.api.locks import session_lock_manager

    # 这里曾经有一个 `collected_events`：把流出去的 SSE 帧再折一遍，拼出
    # 每轮思考、每轮正文、工具动作，最后拼成 assistant/message + reasoning_steps + logs
    # 落盘。它是全仓第四份过程折叠，也是唯一一份"传输层替业务层记账"的 ——
    # 过程在事件流里本来就有一份（tool/* / notice / assistant/attempt / assistant/message），
    # 折第二次必然对不上。删除的理由与替代方案见 docs/transcript-projection.md §2.1 / §9.1。
    # 本层现在只做三件事：写 user 消息、透传 SSE、收尾通知。

    # 🔥 会话级串行：一次对话轮 = 「写 user 消息 → 跑 agent → 写 assistant 消息」
    # 一整段，必须是一个临界区。事件流是 append-only 的，只存在一个"先后"；
    # 两个并发请求各自往里追加，交错出来的顺序就是错的，而且没人能事后修正
    # （要修正得改写已落盘的事件，那违反 R1）。
    # 此前这把锁只管着 DELETE 与 fork，最该串行化的写入路径反而裸奔。
    # 注意"写 assistant 消息"如今发生在 agent_node 内部（它是产生答案的人），
    # 但仍在本锁的临界区内：锁是按 session_id 取的，谁拿到谁独占这条事件流。
    session_lock = await session_lock_manager.get_lock(session_id)
    await session_lock.acquire()

    try:
        logger.info(f"📡 SSE 连接已建立: session={session_id}, user={user_id}")

        # 🔥 用户消息在本请求真正开跑时才落库（而不是端点收到请求时）：
        # 排在锁后面的请求若提前写入，事件流里会出现"用户先说了第二句、
        # 助手才回答第一句"这种从未发生的顺序。
        project_context.save_chat_message(session_id, {
            "role": "user",
            "content": user_input,
            "timestamp": datetime.now().isoformat(),
        })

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

            # 🔥 这里过去逐帧解析 SSE 再折一遍过程 —— 见函数开头那段说明。
            yield sse_message

        logger.info(f"✅ SSE 流结束: session={session_id}")
        
        # 🔥 Token / 成本记账：换算只有一处（token_tracker.build_turn_metadata），
        # 这里读的是与 agent_node 写进 assistant/message 的**同一份换算**。
        # 以前本层自己手算 cache_hit_rate / tokens_saved / cost_rmb 再落盘，
        # 于是同一件事有两本账 —— 数字对不上时没人能判断哪本是真的。
        from app.llm.token_tracker import build_turn_metadata, get_token_tracker

        try:
            stats_data = build_turn_metadata(
                get_token_tracker().get_stats(session_id),
                context_data.get("model"),
            )
        except Exception as e:
            # 统计取不到不影响收尾：DONE 必须发出去，否则界面永远停在"正在生成"
            logger.warning(f"⚠️ Token 统计获取失败: {e}")
            stats_data = {}

        logger.info(f"📊 本轮记账: {stats_data}")

        # 🔥 AI 回复不在这里保存了：写它的人是 agent_node —— 它手上就攥着
        # final_output，传输层再从 SSE 帧里反推一遍等于把过程折第二次。
        # （原先这里还会顺手落 logs / reasoning_steps 两份过程副本，一并删除。）

        # 🔥 发送 content 事件（含 Token 统计，通过语义化 stats 字段承载）
        from app.langgraph_agent.sse import SSEEventBuilder, format_sse_message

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

        # 🔥 释放会话锁：放在最后，确保"写入 → 执行 → 写入"整段都在锁内
        if session_lock.locked():
            session_lock.release()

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

        # 用户消息由 sse_event_generator 在拿到会话锁之后写入 —— 写在这里的
        # 话，排队的请求会先于上一轮的回复落库，事件流顺序就成了假的。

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


# ==================== 会话管理 / 分叉 / Skill 配置端点已迁移 ====================
# 2026 重构：以下端点拆分到独立模块，保持 /ws-agent 前缀与前端路径不变：
#   - app/api/endpoints/ws_agent_sessions.py（会话 CRUD + 事件时间线 + fork）
#   - app/api/endpoints/ws_agent_skills.py（能力包配置）
# 挂载见 app/api/router.py。



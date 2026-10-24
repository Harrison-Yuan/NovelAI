"""
WebSocket Agent API 端点
实现类似 Cursor 的实时交互
"""

from fastapi import APIRouter, Query, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.requests import ClientDisconnect
import json
import asyncio
from typing import Dict, Any, AsyncGenerator, Optional
from datetime import datetime

from app.services.project.project_context import project_context

from app.api.deps import get_db, get_current_user, get_optional_current_user, TokenUser
from app.core.entitlements import require_feature
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# 🔥 会话锁已迁移到 app.api.locks（ws_agent_sessions fork 端点共用）

router = APIRouter()


@router.get("/chat/history")
async def get_chat_history(
    work_id: str = Query(None, description="作品ID（可选，当前实现未使用）"),
    session_id: str = Query(None, description="会话ID（可选）"),
    limit: int = Query(20, description="返回消息数量"),
    current_user: Optional[TokenUser] = Depends(get_optional_current_user),
    _: None = Depends(require_feature("AI 写作助手")),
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
        # 没有消息的异常（如 ClientDisconnect）不能让 detail 空着 ——
        # 空 detail 会被 http_exception_handler 判假并换成"服务器内部错误"，日志里就查不到任何身份。
        raise HTTPException(status_code=500, detail=str(e) or type(e).__name__)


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


# （这里曾有一个 ensure_tools_registered()：自带一次性旗标去调 auto_load_tools。
#   全仓没有任何调用方 —— 注册的**唯一**产地是 app/main.py 的 startup_event。
#   留着它的害处不是占地：它看起来像"端点会自己确保工具就绪"，而实际上绕过
#   FastAPI 生命周期直接调 agent_node 时注册表是空的，这句话并不能兑现。）


# ==================== SSE Chat 端点 ====================


# ==================== SSE Chat 端点 ====================

async def sse_event_generator(
    user_input: str,
    user_id: str,
    session_id: str,
    context_data: Dict[str, Any],
    db: Session,
    approve_land_pending: bool = False,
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
        #
        # 同一刻快照 §E5 的落地授权（作者按下发送时他这一章悬着哪些改动）。
        # 快照必须由**传输层**写：`user/message` 是模型没有任何写入工具的那条通道，
        # 所以这份记录它造不出来 —— 授权若由模型转述（哪怕只是引用作者原话），
        # "这句话作者说过"为真而"这句话在批准这一批"为假，存在性核对挡不住（§E5 T2）。
        # 放在锁内而不是端点入口：等锁的那几秒里上一轮可能刚提出新改动，
        # 在锁外快照会把作者**没看见过**的那一批算进他的点头里。
        user_metadata = None
        if approve_land_pending:
            from app.services.chapter.pending_approval import APPROVAL_KEY, mint

            book_path = project_context.get_project_path()
            chapter_id = str((context_data or {}).get("current_chapter") or "")
            record = mint(book_path, chapter_id) if book_path else {}
            if record:
                user_metadata = {APPROVAL_KEY: record}
            else:
                # 勾了开关但没章可锚（没开书 / 没定位到章节）：不铸凭据，也**要说出来** ——
                # 作者以为他批过了，而界面上再没有第二个地方会告诉他这次没批成。
                logger.warning(
                    f"⚠️ 作者勾选了「保留本章待审改动」但无法锚定当前章节"
                    f"（book={bool(book_path)}, chapter={chapter_id!r}）：本次不铸授权凭据"
                )

        project_context.save_chat_message(session_id, {
            "role": "user",
            "content": user_input,
            "timestamp": datetime.now().isoformat(),
            **({"metadata": user_metadata} if user_metadata else {}),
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

        # 🔥 AI 回复与本轮记账都不在这里产生：写它们的人是 agent_node
        # （它是答案的产生者，记账跟着答案走）。传输层再从 SSE 帧里反推一遍
        # 等于把过程折第二次 —— collected_events / reasoning_steps / logs 三份副本已删。
        #
        # 这里曾收尾发过一帧"正文为空、只带 stats 的 content 事件"。删掉不是省一次推送：
        # 那本账（token / 命中率 / 成本）本来就长在 assistant/message 那条消息上，
        # 现在它跟着消息一起进事件流，由投影带出（TurnPatch.metadata）。
        # 空正文的正文事件是一个反类型，而反类型会被前端当成"最终回复"再存一遍。

        from app.langgraph_agent.sse import SSEEventBuilder, format_sse_message

        done_event = SSEEventBuilder.done(session_id=session_id)
        yield format_sse_message(done_event)
        logger.info(f"📡 已发送会话结束信号: session={session_id}")

    except Exception as e:
        logger.error(f"❌ SSE stream error: {e}", exc_info=True)
        from app.langgraph_agent.sse import SSEEventBuilder, format_sse_message
        from app.langgraph_agent.transcript import TurnPatch, patch_to_dict

        # 传输层自己出的错，说的是"这条流断了"，不是"Agent 回答了什么"。
        # 旧实现把它包成 content(is_final=True)：作者看见的是助手"说"了一句 ❌…，
        # 而 DONE 之后它还会被当作最终回复存进历史（P8 的同一副样子，换个 caller）。
        # diagnostic 不属于任何一轮，前端画在过程区外面。
        abort = TurnPatch(
            turn=None,
            seq=0,
            diagnostics=({"kind": "stream_aborted", "seq": 0, "detail": str(e)},),
        )
        yield format_sse_message(SSEEventBuilder.process(
            patch_to_dict(abort), session_id=session_id,
        ))
        yield format_sse_message(SSEEventBuilder.done(session_id=session_id))
    
    finally:
        # 🔥 回收本轮的 token 账：`start_session` 在这里往进程级单例的 dict 里
        # 放了一个条目，此前全仓没有任何一处调用 `end_session`（子运行有
        # `settle_child_session` 会 pop 自己那条，父会话没人管）——
        # 于是每聊一轮，字典里就多一条永不分手的记录。
        try:
            from app.llm.token_tracker import get_token_tracker
            get_token_tracker().end_session(session_id)
        except Exception:
            pass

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
    db: Session = Depends(get_db),
    _: None = Depends(require_feature("AI 写作助手")),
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
        from app.langgraph_agent.event_log import is_valid_session_id, new_session_id
        # 省略 / 空 = 开一条新会话，**由这里发号**（全仓唯一的产地）。
        # 前端曾自己造号：两个窗口同毫秒就会撞进同一个文件，而两条对话的过程
        # 会交错成一谈；它还会在号刚造出来时就去读投影，而后端此刻没有这个文件。
        session_id = str(body.get("session_id") or "").strip()
        if not session_id:
            session_id = new_session_id(current_user.id)
        elif not is_valid_session_id(session_id):
            raise HTTPException(status_code=400, detail="非法的 session_id")
        context_data = body.get("context", {})
        # §E5 第二半：作者勾那枚「同时保留本章 N 处待审改动」的显式动作（**默认关闭**）。
        # 这里只接一个布尔 —— 授权的**内容**（哪些提案、几处改动）由后端在锁内快照，
        # 不经请求体、更不经模型的手。
        approve_land_pending = bool(body.get("approve_land_pending"))
        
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
                db=db,
                approve_land_pending=approve_land_pending,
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
    except ClientDisconnect:
        # 客户端在请求体送达之前就挂断了：热重载杀掉在途请求、用户切页、fetch abort
        # 都是这个形状。它不是服务器故障 —— 这个异常的 str() 还是空的（args=()），
        # 落到下面的兜底分支只会留下一条 "Chat endpoint error: " 加一句"服务器内部错误"。
        # 响应其实已经没人收了，给 499（nginx 的 Client Closed Request）只为让日志可读。
        logger.info("客户端在请求体送达前断开连接，chat 请求未开始处理")
        raise HTTPException(status_code=499, detail="Client Closed Request")
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}", exc_info=True)
        # 见 get_chat_history 里的同款说明：空 detail 会被换成"服务器内部错误"，身份全丢。
        raise HTTPException(status_code=500, detail=str(e) or type(e).__name__)


# ==================== 会话管理 / 事件时间线 / 分叉端点已迁移 ====================
# 2026 重构：这些端点拆分到 app/api/endpoints/ws_agent_sessions.py
# （会话 CRUD + 事件时间线 + fork），保持 /ws-agent 前缀与前端路径不变；
# 挂载见 app/api/router.py。
# （注释里曾还列着一个 `ws_agent_skills.py`「能力包配置」—— 那个模块从来没有存在过。）



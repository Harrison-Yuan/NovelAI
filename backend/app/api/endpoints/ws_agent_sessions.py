"""会话管理端点（2026 重构从 ws_agent.py 拆分）

职责：
- 会话 CRUD：创建 / 删除 / 取消 / 历史
- 事件溯源分叉：events 时间线 + fork（对齐 harness SessionStore.fork）
"""
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Query, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, TokenUser
from app.api.locks import session_lock_manager
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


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
    获取会话历史记录（事件流派生视图）

    Response:
    {
        "session_id": "session_123",
        "messages": [...]
    }
    """
    try:
        # 由事件流承载（project_context.get_chat_history），此端点保留历史空实现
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


# ==================== 会话分叉端点（事件溯源） ====================
# 对齐 harness SessionStore.fork：事件流 append-only，
# 回滚/分支 = 在指定边界 seq 分叉出新会话（血缘继承），不原地改写。

_EVENT_SUMMARY_MAX = 120


def _clip_text(text: Any, limit: int) -> str:
    """裁剪文本（保留头尾 + 中间省略标记），非 str 先转字符串"""
    s = str(text)
    if len(s) <= limit:
        return s
    half = limit // 2
    return f"{s[:half]}…{s[-half:]}"


def _event_summary(event: Dict[str, Any]) -> Dict[str, Any]:
    """事件时间线摘要（供前端分叉点选择）

    只输出轻量展示信息：seq / ts / type / summary。
    """
    from app.langgraph_agent.event_log import EventType

    t = event.get("type", "")
    d = event.get("data", {})
    summary = ""
    if t == EventType.USER_MESSAGE:
        summary = f"👤 {_clip_text(d.get('content', ''), _EVENT_SUMMARY_MAX)}"
    elif t == EventType.ASSISTANT_MESSAGE:
        summary = f"🤖 {_clip_text(d.get('content', ''), _EVENT_SUMMARY_MAX)}"
    elif t == EventType.TOOL_CALL:
        args = _clip_text(d.get("arguments", {}), 80)
        summary = f"🔧 {d.get('name', '')}({args})"
    elif t == EventType.TOOL_RESULT:
        mark = "✅" if d.get("success") else "❌"
        summary = f"{mark} {d.get('name', '')}"
    elif t == EventType.TURN_START:
        summary = "▶️ 轮次开始"
    elif t == EventType.TURN_END:
        summary = f"⏹ 轮次结束（{d.get('status', '')}）"
    elif t == EventType.GOAL_CHANGE:
        summary = f"🎯 {d.get('op', '')}: {d.get('title') or d.get('goal_id', '')}"
    elif t == EventType.SESSION_TITLE:
        summary = f"📝 标题: {d.get('title', '')}"
    elif t == EventType.SESSION_CREATED:
        summary = "🌱 会话创建"
    elif t == EventType.SESSION_END_SEED:
        summary = "🧬 种子结束（父历史边界）"
    elif t == EventType.LLM_REQUEST:
        summary = f"🧠 LLM 请求（{d.get('model', '')}）"
    elif t == EventType.LLM_RESPONSE:
        summary = f"🧠 LLM 响应（{d.get('finish_reason', '')}）"
    elif t in (EventType.STEP_START, EventType.STEP_END):
        summary = f"📐 步骤 {t.split('/')[1]}"
    return {
        "seq": event.get("seq"),
        "ts": event.get("ts"),
        "type": t,
        "summary": summary,
    }


@router.get("/sessions/{session_id}/events")
async def get_session_events(
    session_id: str,
    limit: int = Query(200, description="返回的最大事件数", ge=1, le=1000),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    会话事件时间线（供分叉点选择，事件溯源视图）

    Response:
    {
        "session_id": "session_123",
        "events": [
            {"seq": 1, "ts": "...", "type": "user/message", "summary": "👤 ..."}
        ],
        "total": 42,
        "seed_info": {"session_id": "...", "parent_session": null, "boundary_seq": null, "seed_length": 0, "forked": false}
    }
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开任何作品项目")
        pp = project_context.get_project_path()

        from app.langgraph_agent.event_log import open_session_event_log
        event_log = open_session_event_log(pp, session_id)
        if not event_log.path.exists():
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")

        events = [_event_summary(e) for e in event_log.iter_events()]
        total = len(events)
        return {
            "session_id": session_id,
            "events": events[-limit:],
            "total": total,
            "seed_info": event_log.seed_info(),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get session events error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sessions/{session_id}/fork")
async def fork_session(
    session_id: str,
    request: Request,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    从指定边界分叉新会话（事件溯源，对齐 harness SessionStore.fork）

    Request Body:
    {
        "boundary_seq": 42,     # 可选：分叉边界（复制到该 seq 为止）；缺省 = 全部分叉
        "title": "改写第2章"     # 可选：新会话标题
    }

    Response:
    {
        "session_id": "session_1_123.456_fork",
        "parent_session": "session_1_123",
        "boundary_seq": 42,
        "seed_length": 42,
        "title": "改写第2章",
        "forked": true
    }
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开任何作品项目")
        pp = project_context.get_project_path()

        body = await request.json()
        boundary_seq = body.get("boundary_seq")
        title = body.get("title")
        if title is not None and not isinstance(title, str):
            raise HTTPException(status_code=400, detail="title 必须为字符串")

        from app.langgraph_agent.event_log import open_session_event_log
        src_log = open_session_event_log(pp, session_id)
        if not src_log.path.exists():
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")

        # 🔥 会话锁：防止分叉读取与正在运行的 agent 写入竞争（读到半截事件）
        lock = await session_lock_manager.get_lock(session_id)
        async with lock:
            max_seq = max((e.get("seq", 0) for e in src_log.iter_events()), default=0)
            if boundary_seq is None:
                boundary_seq = max_seq
            elif not isinstance(boundary_seq, int) or boundary_seq < 1 or boundary_seq > max_seq:
                raise HTTPException(status_code=400, detail=f"boundary_seq 需在 1..{max_seq} 之间")

            # 生成分叉会话 ID（与既有风格一致，冲突时递增重试）
            from app.services.summary.storage_config import StorageConfig
            events_dir = StorageConfig.get_project_storage_dir(pp) / "agent" / "events"
            import time as _time
            new_session_id = None
            for i in range(5):
                candidate = f"session_{current_user.id}_{_time.time()}{'_fork' if i == 0 else f'_fork{i}'}"
                if not (events_dir / f"{candidate}.jsonl").exists():
                    new_session_id = candidate
                    break
            if not new_session_id:
                raise HTTPException(status_code=409, detail="分叉会话 ID 生成冲突，请重试")

            new_log = src_log.fork(new_session_id, boundary_seq)

        if title:
            new_log.record_session_title(title)
            logger.info(f"🌿 分叉会话标题: {title}")

        info = new_log.seed_info()
        logger.info(f"🌿 会话分叉: {session_id} → {new_session_id} (boundary_seq={boundary_seq})")
        return {
            "session_id": new_session_id,
            "parent_session": session_id,
            "boundary_seq": info["boundary_seq"],
            "seed_length": info["seed_length"],
            "title": title or "",
            "forked": True,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fork session error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

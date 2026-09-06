"""会话管理端点（2026 重构从 ws_agent.py 拆分）

职责：
- 会话读取 / 删除 / 取消 / 历史
- 事件溯源分叉：events 时间线 + fork（对齐 harness SessionStore.fork）

会话在事件流模型下由首次消息写入自动产生，因此不提供「创建空会话」端点。
"""
from pathlib import Path
from typing import Any, Dict
import re

from fastapi import APIRouter, Query, Depends, HTTPException, Request

from app.api.deps import get_current_user, TokenUser
from app.api.locks import session_lock_manager
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== 会话管理端点 ====================

# 会话 ID 白名单：仅允许字母、数字、下划线、点、短横线（防止越出 events 目录）
_SESSION_ID_RE = re.compile(r"^[\w.\-]{1,128}$")


def _validate_session_id(session_id: str) -> None:
    """校验会话 ID 合法性（防止越出 events 目录）"""
    if not _SESSION_ID_RE.match(session_id):
        raise HTTPException(status_code=400, detail="非法的 session_id")


def _session_events_file(session_id: str):
    """会话事件流文件路径（校验 session_id，不产生任何磁盘副作用）"""
    _validate_session_id(session_id)
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="未打开任何作品项目")

    from app.services.summary.storage_config import StorageConfig
    from pathlib import Path
    return (
        StorageConfig.get_project_storage_dir(Path(project_context.get_project_path()))
        / "agent" / "events" / f"{session_id}.jsonl"
    )


@router.get("/sessions/{session_id}/history")
async def get_session_history(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取会话历史记录（事件流派生视图）

    Response:
    {
        "session_id": "session_123",
        "created_at": "2024-01-01T12:00:00",
        "updated_at": "2024-01-01T12:05:00",
        "title": "改写第2章",
        "messages": [...]
    }
    """
    try:
        events_file = _session_events_file(session_id)
        if not events_file.exists():
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")

        history = project_context.get_chat_history(session_id)
        logger.info(
            f"📜 会话历史: session={session_id}, "
            f"messages={len(history.get('messages', []))}, user={current_user.id}"
        )
        return history

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get history error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}/transcript")
async def get_session_transcript(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user),
):
    """会话过程投影 —— 作者看得见的一切，都从这里出去。

    与 `/history` 的分工要说清，否则迟早会长出第二套呈现口径：
    - `/history` = **对话事实源**（user/assistant 的 message），给跨轮上下文与"聊了什么"用；
    - `/transcript` = **过程投影**（做了什么 / 正在做什么 / 下一步 / 结论），给 UI 用。
    两者都从同一份事件流派生，但读的不是同一批事件，所以不会互相抄。

    刻意**不提供 since_seq 增量参数**：投影是纯函数，回放永远给全量。
    加一个"从某条开始折"的入口，就是给"部分正确"留一个合法形态 ——
    而增量真正的来源是 SSE，它推的是同一个投影产出的节点。
    """
    from dataclasses import asdict

    from app.langgraph_agent.event_log import open_session_event_log
    from app.langgraph_agent.transcript import fold_session

    try:
        events_file = _session_events_file(session_id)
        if not events_file.exists():
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")

        log = open_session_event_log(
            Path(project_context.get_project_path()), session_id
        )
        transcript = fold_session(log)
        return {
            "session_id": session_id,
            "last_seq": transcript.last_seq,
            "turns": [asdict(t) for t in transcript.turns],
            # 坏行 / 未配对 / 未知事件类型：随输出一等返回，前端要能画出"这里少一条"
            "diagnostics": list(transcript.diagnostics),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get transcript error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/sessions/{session_id}")
async def delete_chat_session(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    删除聊天会话（删除事件流文件，不可恢复）

    Response:
    {
        "session_id": "session_123",
        "deleted": true
    }
    """
    try:
        events_file = _session_events_file(session_id)
        if not events_file.exists():
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")

        # 运行中的会话不可删除（取消令牌在 SSE 结束时统一 cleanup）
        from app.langgraph_agent.cancellation_manager import get_cancellation_manager
        if session_id in get_cancellation_manager().get_active_sessions():
            raise HTTPException(status_code=409, detail="会话正在执行中，请先取消后再删除")

        lock = await session_lock_manager.get_lock(session_id)
        async with lock:
            events_file.unlink()
        await session_lock_manager.cleanup_lock(session_id)

        logger.info(f"🗑 会话已删除: session={session_id}, user={current_user.id}")
        return {"session_id": session_id, "deleted": True}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Delete session error: {e}", exc_info=True)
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
        _validate_session_id(session_id)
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
        _validate_session_id(session_id)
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

"""会话管理端点（2026 重构从 ws_agent.py 拆分）

职责：
- 会话读取 / 删除 / 取消 / 历史 / 过程投影
- 事件溯源分叉：从某一轮之后另开会话（对齐 harness SessionStore.fork）

会话在事件流模型下由首次消息写入自动产生，因此不提供「创建空会话」端点。
"""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import get_current_user, TokenUser
from app.api.locks import session_lock_manager
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== 会话管理端点 ====================

# 会话 id 的判据不住在这里：它由 `event_log` 把关（谁把 id 变成路径，谁负责校验），
# 这里只把它翻译成 HTTP 400。此前本模块自己抄了一份正则，而 `/chat` 那条同样
# 拿客户端给的 id 拼路径的入口并没有调用它 —— 抄一份判据不等于判据只有一份。


def _validate_session_id(session_id: str) -> None:
    """校验会话 ID 合法性（防止越出 events 目录）"""
    from app.langgraph_agent.event_log import is_valid_session_id
    if not is_valid_session_id(session_id):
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

    序列化走 `transcript_to_dict`（与 SSE 的 patch 同一套字段清单）：
    两份清单就意味着"刷新看见的节点比实时看见的多一个字段"这类查不清的毛病。
    """
    from app.langgraph_agent.event_log import open_session_event_log
    from app.langgraph_agent.transcript import fold_session, transcript_to_dict

    try:
        events_file = _session_events_file(session_id)
        if not events_file.exists():
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")

        log = open_session_event_log(
            Path(project_context.get_project_path()), session_id
        )
        body = transcript_to_dict(fold_session(log))
        return {"session_id": session_id, **body}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get transcript error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


def _session_and_descendants(session_id: str):
    """这条会话 + 它派生出来的全部子会话（fork 的与委派的都算）。

    为什么删除要连子：子会话是**独立的事件流文件**，删父只删一个文件，列表里就会
    留下一串指向不存在父级的 `↳`；委派的子甚至不进清单，成了谁也看不见的孤儿。
    血缘头（`session_created_header`）是唯一的判据，这里不靠 id 命名约定。
    """
    from app.services.summary.storage_config import StorageConfig

    events_dir = (
        StorageConfig.get_project_storage_dir(Path(project_context.get_project_path()))
        / "agent" / "events"
    )
    wanted = [session_id]
    seen = {session_id}
    frontier = [session_id]
    while frontier:
        parent = frontier.pop()
        for item in project_context.list_chat_sessions(parent_session=parent):
            child = item["session_id"]
            if child in seen:
                continue
            seen.add(child)
            wanted.append(child)
            frontier.append(child)
    return [(sid, events_dir / f"{sid}.jsonl") for sid in wanted]


@router.delete("/sessions/{session_id}")
async def delete_chat_session(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    删除聊天会话（连带它的子会话；删除事件流文件，不可恢复）

    Response:
    {
        "session_id": "session_123",
        "deleted": true,
        "deleted_ids": ["session_123", "session_124"]
    }
    """
    try:
        _validate_session_id(session_id)
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开任何作品项目")

        targets = _session_and_descendants(session_id)
        if not targets[0][1].exists():
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")

        # 运行中的会话不可删除（取消令牌在 SSE 结束时统一 cleanup）；子会话在跑也一样 ——
        # 删了父却留下一条还在往盘上写的子，下一次读清单就会看见一个没有父级的孤儿。
        from app.langgraph_agent.cancellation_manager import get_cancellation_manager
        active = get_cancellation_manager().get_active_sessions()
        running = [sid for sid, _ in targets if sid in active]
        if running:
            raise HTTPException(
                status_code=409,
                detail=f"会话正在执行中，请先取消后再删除：{'、'.join(running)}",
            )

        deleted = []
        for sid, path in targets:
            if not path.exists():
                continue
            lock = await session_lock_manager.get_lock(sid)
            async with lock:
                path.unlink()
            await session_lock_manager.cleanup_lock(sid)
            deleted.append(sid)

        logger.info(
            f"🗑 会话已删除: session={session_id}, 连带={len(deleted) - 1}, user={current_user.id}"
        )
        return {"session_id": session_id, "deleted": True, "deleted_ids": deleted}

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
# 分支 = 在某一轮收尾处复制出新会话（血缘继承），不原地改写。
#
# 边界**按轮号说话**（`from_turn`），不再暴露 seq：能挑 seq 就等于允许调用方
# 自己决定复制到哪里 —— 而前端看不见事件流的内部编号，它只能猜。
# 翻译住在 `SessionEventLog.turn_boundary()`，那里才知道某一轮的 `turn/end` 在哪。


@router.post("/sessions/{session_id}/fork")
async def fork_session(
    session_id: str,
    request: Request,
    current_user: TokenUser = Depends(get_current_user)
):
    """从某一轮之后另开一条会话（界面上的「从这里继续」，事件溯源）。

    Request Body:
    {
        "from_turn": 2,         # 必填：复制到第 N 轮**收尾时**为止
        "title": "改写第2章"     # 可选：缺省则沿用父会话的标题（同一件事的延续）
    }

    Response:
    {
        "session_id": "session_1_123.456_fork",
        "parent_session": "session_1_123",
        "from_turn": 2,
        "seed_length": 42,
        "title": "改写第2章",
        "forked": true
    }

    拒绝的情形只有一种真的会说出口：那一轮还没结束（或不存在）—— 那时候
    "从那里继续"这件事本身没有定义。原会话不受影响（append-only，不原地改写）。
    """
    try:
        _validate_session_id(session_id)
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开任何作品项目")
        pp = project_context.get_project_path()

        body = await request.json()
        from_turn = body.get("from_turn")
        title = body.get("title")
        if title is not None and not isinstance(title, str):
            raise HTTPException(status_code=400, detail="title 必须为字符串")
        # `bool` 是 `int` 的子类，得单独挡掉：`from_turn=true` 不是第 1 轮
        if not isinstance(from_turn, int) or isinstance(from_turn, bool) or from_turn < 1:
            raise HTTPException(status_code=400, detail="from_turn 必须是从 1 起的轮次序号")

        from app.langgraph_agent.event_log import open_session_event_log
        src_log = open_session_event_log(pp, session_id)
        if not src_log.path.exists():
            raise HTTPException(status_code=404, detail=f"会话不存在: {session_id}")

        # 🔥 会话锁：防止分叉读取与正在运行的 agent 写入竞争（读到半截事件）
        lock = await session_lock_manager.get_lock(session_id)
        async with lock:
            boundary_seq = src_log.turn_boundary(from_turn)
            if boundary_seq is None:
                raise HTTPException(
                    status_code=400, detail=f"第 {from_turn} 轮还没结束，无法从那里继续"
                )
            parent_title = src_log.session_meta().get("title") or ""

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
            # 标题沿用父的：作者从那句话开出去的另一条路，还是那件事。
            # 这里刻意不"重新生成一个标题" —— 命名规则住在消息写入口，不该有两处。
            title = title or parent_title

        if title:
            new_log.record_session_title(title)
            logger.info(f"🌿 分叉会话标题: {title}")

        info = new_log.seed_info()
        logger.info(
            f"🌿 会话分叉: {session_id} → {new_session_id} "
            f"(from_turn={from_turn}, boundary_seq={boundary_seq})"
        )
        return {
            "session_id": new_session_id,
            "parent_session": session_id,
            "from_turn": from_turn,
            "seed_length": info["seed_length"],
            "title": title,
            "forked": True,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Fork session error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

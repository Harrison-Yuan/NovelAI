from typing import List, Dict, Any
from datetime import datetime
from threading import RLock

# 简易内存消息存储，按 session_id 维护历史
_store: Dict[str, List[Dict[str, Any]]] = {}
_lock = RLock()

def append_message(session_id: str, role: str, content: str, user_id: int | None = None, timestamp: str | None = None) -> None:
    if not session_id or not role:
        return
    ts = timestamp or datetime.utcnow().isoformat()
    with _lock:
        if session_id not in _store:
            _store[session_id] = []
        _store[session_id].append({
            "role": role,
            "content": content,
            "timestamp": ts,
            **({"user_id": user_id} if user_id is not None else {})
        })

def get_history(session_id: str, limit: int | None = None) -> List[Dict[str, Any]]:
    with _lock:
        messages = list(_store.get(session_id, []))
    if limit is not None and limit > 0:
        return messages[-limit:]
    return messages

def clear_session(session_id: str) -> None:
    with _lock:
        if session_id in _store:
            del _store[session_id]
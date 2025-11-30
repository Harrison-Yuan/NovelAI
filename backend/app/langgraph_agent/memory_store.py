from typing import List, Dict, Any
from datetime import datetime
from threading import RLock

# 内存消息存储，按 user_id -> work_id 维护历史
# 结构: {user_id: {work_id: [messages]}}
_store: Dict[int, Dict[str, List[Dict[str, Any]]]] = {}
_lock = RLock()

# 每个作品最多保留的消息数（内存中）
MAX_MESSAGES_PER_WORK = 100

def append_message(
    user_id: str,  # 6位UUID字符串
    work_id: str, 
    role: str, 
    content: str, 
    timestamp: str | None = None
) -> None:
    """
    添加消息到对话历史
    
    Args:
        user_id: 用户ID
        work_id: 作品ID
        role: 角色 (user/assistant)
        content: 消息内容
        timestamp: 时间戳（可选）
    """
    if not user_id or not work_id or not role:
        return
    
    ts = timestamp or datetime.utcnow().isoformat()
    
    with _lock:
        # 初始化用户存储
        if user_id not in _store:
            _store[user_id] = {}
        
        # 初始化作品存储
        if work_id not in _store[user_id]:
            _store[user_id][work_id] = []
        
        # 添加消息
        _store[user_id][work_id].append({
            "role": role,
            "content": content,
            "timestamp": ts
        })
        
        # 自动清理：只保留最近 MAX_MESSAGES_PER_WORK 条
        if len(_store[user_id][work_id]) > MAX_MESSAGES_PER_WORK:
            _store[user_id][work_id] = _store[user_id][work_id][-MAX_MESSAGES_PER_WORK:]

def get_history(
    user_id: str,  # 6位UUID字符串 
    work_id: str, 
    limit: int | None = None
) -> List[Dict[str, Any]]:
    """
    获取对话历史
    
    Args:
        user_id: 用户ID
        work_id: 作品ID
        limit: 限制返回的消息数量
        
    Returns:
        消息列表
    """
    with _lock:
        if user_id not in _store or work_id not in _store[user_id]:
            return []
        
        messages = list(_store[user_id][work_id])
    
    if limit is not None and limit > 0:
        return messages[-limit:]
    return messages

def clear_work_history(user_id: str, work_id: str) -> None:
    """
    清空指定作品的对话历史
    
    Args:
        user_id: 用户ID
        work_id: 作品ID
    """
    with _lock:
        if user_id in _store and work_id in _store[user_id]:
            del _store[user_id][work_id]

def clear_user_history(user_id: str) -> None:
    """
    清空指定用户的所有对话历史
    
    Args:
        user_id: 用户ID
    """
    with _lock:
        if user_id in _store:
            del _store[user_id]

# 保留旧的 API 兼容性（已废弃）
def clear_session(session_id: str) -> None:
    """已废弃：使用 clear_work_history 代替"""
    pass
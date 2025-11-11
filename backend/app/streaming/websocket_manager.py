"""
WebSocket 连接管理器
管理所有活跃的 WebSocket 连接
"""

from typing import Dict, Set
from fastapi import WebSocket
from app.streaming.protocols import StreamMessage
from app.core.logging_config import get_logger
import json

logger = get_logger(__name__)


class ConnectionManager:
    """WebSocket 连接管理器"""
    
    def __init__(self):
        # session_id -> WebSocket
        self.active_connections: Dict[str, WebSocket] = {}
        # user_id -> Set[session_id]
        self.user_sessions: Dict[int, Set[str]] = {}
        
    async def connect(self, websocket: WebSocket, session_id: str, user_id: int):
        """建立连接"""
        await websocket.accept()
        self.active_connections[session_id] = websocket
        
        if user_id not in self.user_sessions:
            self.user_sessions[user_id] = set()
        self.user_sessions[user_id].add(session_id)
        
        logger.info(f"WebSocket connected: session={session_id}, user={user_id}")
        
    def disconnect(self, session_id: str, user_id: int):
        """断开连接"""
        if session_id in self.active_connections:
            del self.active_connections[session_id]
            
        if user_id in self.user_sessions:
            self.user_sessions[user_id].discard(session_id)
            if not self.user_sessions[user_id]:
                del self.user_sessions[user_id]
                
        logger.info(f"WebSocket disconnected: session={session_id}, user={user_id}")
        
    async def send_message(self, session_id: str, message: StreamMessage):
        """发送消息到指定会话"""
        if session_id in self.active_connections:
            websocket = self.active_connections[session_id]
            try:
                await websocket.send_json(message.dict())
            except Exception as e:
                logger.error(f"Failed to send message to {session_id}: {e}")
                
    async def send_to_user(self, user_id: int, message: StreamMessage):
        """发送消息到用户的所有会话"""
        if user_id in self.user_sessions:
            for session_id in self.user_sessions[user_id]:
                await self.send_message(session_id, message)
                
    async def broadcast(self, message: StreamMessage):
        """广播消息到所有连接"""
        for session_id in self.active_connections:
            await self.send_message(session_id, message)


# 全局连接管理器实例
connection_manager = ConnectionManager()


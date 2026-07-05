"""
SqliteCheckpointer — 替代 LangGraph AsyncSqliteSaver

零外部依赖，仅使用 aiosqlite。
职责：将 AgentState 序列化为 JSON，按 session_id 存入 SQLite。
支持暂停/恢复标记，供 AgentRuntime 消费。
"""

from __future__ import annotations

import json
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class SqliteCheckpointer:
    """轻量 SQLite Checkpointer

    结构：
    - thread_id: str       (PK, 即 session_id)
    - status: str          ('running' | 'paused' | 'completed' | 'failed')
    - checkpoint: text     (JSON 序列化的状态)
    - parent_checkpoint: text (用于版本链)
    - created_at: text
    - updated_at: text
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._lock = asyncio.Lock()
        self._conn: Optional[Any] = None

    async def _get_conn(self):
        import aiosqlite
        if self._conn is None:
            self._conn = await aiosqlite.connect(str(self.db_path))
            self._conn.row_factory = aiosqlite.Row
            await self._setup()
        return self._conn

    async def _setup(self):
        conn = await self._get_conn()
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS agent_checkpoints (
                thread_id TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'running',
                checkpoint TEXT NOT NULL,
                parent_checkpoint TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        await conn.commit()

    async def save(self, thread_id: str, state: Dict[str, Any],
                   status: str = "running", parent_id: Optional[str] = None) -> None:
        """保存 checkpoint

        Args:
            thread_id: session_id
            state: AgentState 字典
            status: running / paused / completed / failed
            parent_id: 父 checkpoint thread_id（用于版本链）
        """
        async with self._lock:
            conn = await self._get_conn()
            now = datetime.now().isoformat()
            blob = json.dumps(state, ensure_ascii=False, default=str)
            parent_blob = None
            if parent_id:
                cursor = await conn.execute(
                    "SELECT checkpoint FROM agent_checkpoints WHERE thread_id = ?", (parent_id,)
                )
                row = await cursor.fetchone()
                if row:
                    parent_blob = row["checkpoint"]

            await conn.execute("""
                INSERT OR REPLACE INTO agent_checkpoints
                (thread_id, status, checkpoint, parent_checkpoint, created_at, updated_at)
                VALUES (?, ?, ?, ?,
                    COALESCE((SELECT created_at FROM agent_checkpoints WHERE thread_id = ?), ?),
                    ?)
            """, (thread_id, status, blob, parent_blob, thread_id, now, now))
            await conn.commit()

    async def load(self, thread_id: str) -> Optional[Dict[str, Any]]:
        """加载 checkpoint"""
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT checkpoint, status FROM agent_checkpoints WHERE thread_id = ?",
            (thread_id,)
        )
        row = await cursor.fetchone()
        if not row:
            return None
        state = json.loads(row["checkpoint"])
        state["_status"] = row["status"]
        return state

    async def get_status(self, thread_id: str) -> Optional[str]:
        """获取会话状态"""
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT status FROM agent_checkpoints WHERE thread_id = ?", (thread_id,)
        )
        row = await cursor.fetchone()
        return row["status"] if row else None

    async def mark_paused(self, thread_id: str, state: Dict[str, Any]) -> None:
        """标记为暂停（ask_user 后）"""
        await self.save(thread_id, state, status="paused")

    async def mark_completed(self, thread_id: str, state: Dict[str, Any]) -> None:
        """标记为完成"""
        await self.save(thread_id, state, status="completed")

    async def mark_failed(self, thread_id: str, state: Dict[str, Any]) -> None:
        """标记为失败"""
        await self.save(thread_id, state, status="failed")

    async def delete(self, thread_id: str) -> None:
        """删除 checkpoint"""
        conn = await self._get_conn()
        await conn.execute("DELETE FROM agent_checkpoints WHERE thread_id = ?", (thread_id,))
        await conn.commit()

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

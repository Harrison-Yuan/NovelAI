"""
滑动窗口管理器
管理对话历史的滑动窗口和语义压缩
"""

from typing import List, Dict, Tuple
from app.services.project.project_context import project_context
from app.langgraph_agent.context_compressor import get_context_compressor
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class SlidingWindowManager:
    """滑动窗口管理器（基于 JSON 文件存储）"""
    
    def __init__(
        self,
        max_window_size: int = 8,              # 🔥 恢复到8条（4轮对话）
        compression_threshold_messages: int = 12,  # 🔥 提高阈值避免频繁压缩
        compression_threshold_tokens: int = 20000,  # 🔥 提高阈值
        max_context_tokens: int = 100000
    ):
        """
        Args:
            max_window_size: 最大窗口大小（保留最近N条消息）
            compression_threshold_messages: 消息数阈值（超过则压缩）
            compression_threshold_tokens: Token 阈值
            max_context_tokens: 最大上下文 tokens
        """
        self.max_window_size = max_window_size
        self.compression_threshold_messages = compression_threshold_messages
        self.compression_threshold_tokens = compression_threshold_tokens
        self.max_context_tokens = max_context_tokens
        self.compressor = get_context_compressor()
        # 🔥 压缩锁：防止同一会话重复压缩
        self._compressing_sessions: set = set()
    
    async def should_compress(
        self,
        messages: List[Dict]
    ) -> Tuple[bool, str]:
        """判断是否需要压缩
        
        Returns:
            (是否压缩, 触发原因)
        """
        # 1. 消息数量触发
        if len(messages) > self.compression_threshold_messages:
            return True, f"消息数量超限 ({len(messages)} > {self.compression_threshold_messages})"
        
        # 2. Token 总量触发
        total_tokens = sum(self._estimate_tokens(msg.get("content", "")) for msg in messages)
        if total_tokens > self.compression_threshold_tokens:
            return True, f"Token 总量超限 ({total_tokens} > {self.compression_threshold_tokens})"
        
        # 3. 容量比例触发
        token_ratio = total_tokens / self.max_context_tokens if self.max_context_tokens > 0 else 0
        if token_ratio > 0.6:
            return True, f"容量比例超限 ({token_ratio:.1%} > 60%)"
        
        return False, ""
    
    def _estimate_tokens(self, text: str) -> int:
        """估算 token 数"""
        return len(text) // 2
    
    async def get_context_messages(
        self,
        session_id: str
    ) -> List[Dict]:
        """获取上下文消息（包含压缩摘要）
        
        Returns:
            [
                {"role": "summary", "content": "早期对话摘要"},
                {"role": "user", "content": "..."},
                {"role": "assistant", "content": "..."},
                ...
            ]
        """
        # 从 JSON 文件读取历史
        session_data = project_context.get_chat_history(session_id)
        all_messages = session_data.get("messages", [])
        
        # 分离摘要和普通消息
        summaries = [msg for msg in all_messages if msg.get("role") == "summary"]
        regular_messages = [msg for msg in all_messages if msg.get("role") != "summary"]
        
        # 检查是否需要压缩
        should_compress, reason = await self.should_compress(regular_messages)
        
        # 🔥 检查是否已在压缩中（防止重复触发）
        if should_compress and session_id not in self._compressing_sessions:
            import asyncio
            logger.info(f"🗜️  触发后台压缩: {reason}")
            asyncio.create_task(self._background_compress(session_id))
        elif session_id in self._compressing_sessions:
            logger.debug(f"⏳ 会话 {session_id} 正在压缩中，跳过")
        
        # 应用滑动窗口
        recent_messages = regular_messages[-self.max_window_size:]
        
        # 合并摘要和最近消息
        result = []
        if summaries:
            # 只使用最新的摘要
            result.append(summaries[-1])
        
        result.extend(recent_messages)
        
        return result
    
    async def compress_session(self, session_id: str):
        """增量压缩会话：合并旧摘要 + 新消息 → 单一摘要"""
        # 1. 读取完整历史
        session_data = project_context.get_chat_history(session_id)
        all_messages = session_data.get("messages", [])
        
        # 2. 分离摘要和普通消息
        summaries = [msg for msg in all_messages if msg.get("role") == "summary"]
        regular_messages = [msg for msg in all_messages if msg.get("role") != "summary"]
        
        # 3. 计算需要压缩的消息数
        to_compress_count = len(regular_messages) - self.max_window_size
        
        if to_compress_count <= 0:
            logger.info("⏭️  无需压缩，消息数未超限")
            return
        
        # 4. 获取已有摘要（用于增量压缩）
        existing_summary = summaries[-1].get("content", "") if summaries else ""
        
        # 5. 获取需要压缩的消息
        old_messages = regular_messages[:to_compress_count]
        
        logger.info(f"🗜️  开始增量压缩: {to_compress_count} 条旧消息 + 已有摘要 {len(existing_summary)} 字符")
        
        # 6. 增量压缩（合并旧摘要 + 新消息）
        new_summary = await self.compressor.compress_messages(old_messages, existing_summary)
        
        # 7. 更新摘要（替换最后一条，而非追加）
        if summaries:
            # 替换逻辑：删除旧摘要标记，添加新摘要
            # 由于 JSON 存储不支持原地修改，我们在读取时过滤旧摘要
            logger.info(f"🔄 替换旧摘要为新摘要")
        
        project_context.save_chat_message(session_id, {
            "role": "summary",
            "content": new_summary,
            "compressed_from": [0, to_compress_count - 1],
            "original_count": to_compress_count,
            "is_incremental": True,  # 标记为增量摘要
            "replaces_previous": len(summaries) > 0  # 标记是否替换了旧摘要
        })
        
        logger.info(f"✅ 增量压缩完成: {to_compress_count} 条消息合并为 {len(new_summary)} 字符摘要")
    
    async def _background_compress(self, session_id: str):
        """后台压缩会话（异步执行，不阻塞主请求）"""
        # 🔥 获取压缩锁
        if session_id in self._compressing_sessions:
            logger.debug(f"⏳ 会话 {session_id} 已在压缩中，跳过重复任务")
            return
        
        self._compressing_sessions.add(session_id)
        
        try:
            await self.compress_session(session_id)
            logger.info(f"✅ 后台压缩完成: {session_id}")
        except Exception as e:
            # 后台任务失败不影响主流程，只记录日志
            logger.warning(f"⚠️ 后台压缩失败: {e}", exc_info=True)
        finally:
            # 🔥 释放压缩锁
            self._compressing_sessions.discard(session_id)


# 全局单例
_window_manager = None

def get_sliding_window_manager() -> SlidingWindowManager:
    """获取滑动窗口管理器单例"""
    global _window_manager
    if _window_manager is None:
        _window_manager = SlidingWindowManager()
    return _window_manager


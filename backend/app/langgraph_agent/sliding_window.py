"""
滑动窗口管理器 - 改进版

基于 Cursor/Anthropic/LangChain 最佳实践:
1. Token 阈值触发（而非消息数）
2. 增量压缩（只压缩新消息）
3. 冷却期机制（5 分钟）
4. 单一滚动摘要
5. 🔥 精确 Token 计数（使用 tiktoken）
"""

import time
from typing import List, Dict, Tuple, Optional
from app.services.project.project_context import project_context
from app.langgraph_agent.context_compressor import get_context_compressor
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 🔥 tiktoken 编码器缓存（避免重复加载）
_tiktoken_encoding = None


def _get_tiktoken_encoding():
    """获取 tiktoken 编码器（带缓存）"""
    global _tiktoken_encoding
    if _tiktoken_encoding is None:
        try:
            import tiktoken
            # 使用 cl100k_base 编码（GPT-4/Claude 通用）
            _tiktoken_encoding = tiktoken.get_encoding("cl100k_base")
            logger.info("✅ tiktoken 编码器初始化成功 (cl100k_base)")
        except ImportError:
            logger.warning("⚠️ tiktoken 未安装，将使用估算方法")
            _tiktoken_encoding = False  # 标记为不可用
        except Exception as e:
            logger.warning(f"⚠️ tiktoken 初始化失败: {e}，将使用估算方法")
            _tiktoken_encoding = False
    return _tiktoken_encoding if _tiktoken_encoding else None


class SlidingWindowManager:
    """滑动窗口管理器（改进版）
    
    策略：
    - Buffer + Summary 混合（参考 LangChain ConversationSummaryBufferMemory）
    - 最近 K 条消息保持原文
    - 更早的消息压缩为单一滚动摘要
    """
    
    def __init__(
        self,
        max_window_size: int = 8,                    # 保留最近 8 条消息
        compression_threshold_ratio: float = 0.7,   # 70% 窗口使用率触发
        max_context_tokens: int = 100000,            # 100K 上下文窗口
        cooldown_seconds: int = 300,                 # 5 分钟冷却期
        min_messages_to_compress: int = 6           # 最少压缩 6 条消息
    ):
        """
        Args:
            max_window_size: 最大窗口大小（保留最近 N 条消息原文）
            compression_threshold_ratio: 触发压缩的窗口使用率（0.7 = 70%）
            max_context_tokens: 最大上下文 tokens
            cooldown_seconds: 两次压缩的最小间隔（秒）
            min_messages_to_compress: 触发压缩的最少消息数
        """
        self.max_window_size = max_window_size
        self.compression_threshold_ratio = compression_threshold_ratio
        self.max_context_tokens = max_context_tokens
        self.cooldown_seconds = cooldown_seconds
        self.min_messages_to_compress = min_messages_to_compress
        
        self.compressor = get_context_compressor()
        
        # 压缩状态追踪
        self._compressing_sessions: set = set()
        self._last_compress_time: Dict[str, float] = {}
    
    def _count_tokens(self, text: str) -> int:
        """🔥 精确计算 token 数（使用 tiktoken）
        
        Args:
            text: 输入文本
            
        Returns:
            token 数量
        """
        if not text:
            return 0
        
        encoding = _get_tiktoken_encoding()
        
        if encoding is not None:
            try:
                return len(encoding.encode(text))
            except Exception as e:
                logger.debug(f"tiktoken 编码失败: {e}，使用估算")
        
        # 回退：中英文混合估算（约 2 字符/token）
        return len(text) // 2
    
    def _estimate_tokens(self, text: str) -> int:
        """估算 token 数（🔥 兼容旧接口，内部调用 _count_tokens）"""
        return self._count_tokens(text)
    
    async def should_compress(
        self,
        session_id: str,
        messages: List[Dict]
    ) -> Tuple[bool, str]:
        """判断是否需要压缩
        
        触发条件（全部满足）：
        1. Token 使用率 > 70%
        2. 冷却期已过（5 分钟）
        3. 未压缩消息数 >= 6 条
        
        Returns:
            (是否压缩, 触发原因)
        """
        # 条件 1：冷却期检查
        last_time = self._last_compress_time.get(session_id, 0)
        time_since_last = time.time() - last_time
        if time_since_last < self.cooldown_seconds:
            remaining = int(self.cooldown_seconds - time_since_last)
            return False, f"冷却期内（剩余 {remaining} 秒）"
        
        # 条件 2：消息数检查
        # 只计算非摘要消息
        regular_messages = [m for m in messages if m.get("role") != "summary"]
        if len(regular_messages) < self.min_messages_to_compress + self.max_window_size:
            return False, f"消息数不足（{len(regular_messages)} < {self.min_messages_to_compress + self.max_window_size}）"
        
        # 条件 3：Token 使用率检查
        total_tokens = sum(
            self._estimate_tokens(msg.get("content", "")) 
            for msg in messages
        )
        usage_ratio = total_tokens / self.max_context_tokens if self.max_context_tokens > 0 else 0
        
        if usage_ratio < self.compression_threshold_ratio:
            return False, f"Token 使用率 {usage_ratio:.1%} < {self.compression_threshold_ratio:.0%}"
        
        return True, f"Token 使用率 {usage_ratio:.1%} 超过阈值"
    
    async def get_context_messages(
        self,
        session_id: str
    ) -> List[Dict]:
        """获取上下文消息（包含压缩摘要 + 最近消息）
        
        返回格式:
        [
            {"role": "summary", "content": "历史对话摘要..."},
            {"role": "user", "content": "..."},
            {"role": "assistant", "content": "..."},
            ...
        ]
        """
        # 从 JSON 文件读取完整历史
        session_data = project_context.get_chat_history(session_id)
        all_messages = session_data.get("messages", [])
        
        # 分离摘要和普通消息
        summary_msg = None
        regular_messages = []
        
        for msg in all_messages:
            if msg.get("role") == "summary":
                summary_msg = msg  # 只保留最新的摘要
            else:
                regular_messages.append(msg)
        
        # 检查是否需要压缩
        should_compress, reason = await self.should_compress(session_id, all_messages)
        
        if should_compress and session_id not in self._compressing_sessions:
            import asyncio
            logger.info(f"🗜️  触发后台压缩: {reason}")
            asyncio.create_task(self._background_compress(session_id))
        elif session_id in self._compressing_sessions:
            logger.debug(f"⏳ 会话 {session_id} 正在压缩中")
        
        # 应用滑动窗口：只保留最近 N 条
        recent_messages = regular_messages[-self.max_window_size:]
        
        # 合并：摘要 + 最近消息
        result = []
        if summary_msg:
            result.append(summary_msg)
        result.extend(recent_messages)
        
        logger.debug(
            f"📊 上下文消息: 摘要={bool(summary_msg)}, "
            f"最近消息={len(recent_messages)}, "
            f"总计={len(result)}"
        )
        
        return result
    
    async def compress_session(self, session_id: str) -> bool:
        """增量压缩会话
        
        策略：
        1. 获取已有摘要
        2. 只压缩「摘要之后 且 窗口之外」的消息
        3. 生成新的单一滚动摘要
        4. 重写会话文件（摘要 + 最近消息）
        
        Returns:
            是否执行了压缩
        """
        # 1. 读取完整历史
        session_data = project_context.get_chat_history(session_id)
        all_messages = session_data.get("messages", [])
        
        # 2. 分离摘要和普通消息
        existing_summary = ""
        regular_messages = []
        
        for msg in all_messages:
            if msg.get("role") == "summary":
                existing_summary = msg.get("content", "")  # 覆盖为最新
            else:
                regular_messages.append(msg)
        
        # 3. 计算需要压缩的消息
        # 需要压缩的 = 总消息数 - 窗口大小
        to_compress_count = len(regular_messages) - self.max_window_size
        
        if to_compress_count < self.min_messages_to_compress:
            logger.info(f"⏭️  无需压缩，待压缩消息数 {to_compress_count} < {self.min_messages_to_compress}")
            return False
        
        # 4. 分割消息：待压缩 + 保留
        messages_to_compress = regular_messages[:to_compress_count]
        messages_to_keep = regular_messages[to_compress_count:]
        
        logger.info(
            f"🗜️  增量压缩: "
            f"{to_compress_count} 条待压缩, "
            f"{len(messages_to_keep)} 条保留, "
            f"已有摘要 {len(existing_summary)} 字符"
        )
        
        # 5. 调用 LLM 增量压缩
        new_summary = await self.compressor.compress_messages(
            messages_to_compress, 
            existing_summary
        )
        
        # 6. 重写会话文件：单一摘要 + 保留的消息
        new_messages = []
        
        # 添加单一摘要
        if new_summary:
            new_messages.append({
                "role": "summary",
                "content": new_summary,
                "compressed_at": time.time(),
                "compressed_count": to_compress_count,
                "is_incremental": bool(existing_summary)
            })
        
        # 添加保留的消息
        new_messages.extend(messages_to_keep)
        
        # 7. 保存
        project_context.save_chat_history_full(session_id, new_messages)
        
        # 8. 更新压缩时间
        self._last_compress_time[session_id] = time.time()
        
        logger.info(
            f"✅ 压缩完成: "
            f"{to_compress_count} 条 → {len(new_summary)} 字符摘要, "
            f"保留 {len(messages_to_keep)} 条最近消息"
        )
        
        return True
    
    async def _background_compress(self, session_id: str):
        """后台异步压缩（不阻塞主请求）"""
        # 获取压缩锁
        if session_id in self._compressing_sessions:
            logger.debug(f"⏳ 会话 {session_id} 已在压缩中，跳过")
            return
        
        self._compressing_sessions.add(session_id)
        
        try:
            await self.compress_session(session_id)
        except Exception as e:
            logger.warning(f"⚠️ 后台压缩失败: {e}", exc_info=True)
        finally:
            self._compressing_sessions.discard(session_id)
    
    def get_compression_stats(self, session_id: str) -> Dict:
        """获取压缩状态"""
        last_time = self._last_compress_time.get(session_id)
        is_compressing = session_id in self._compressing_sessions
        
        return {
            "is_compressing": is_compressing,
            "last_compress_time": last_time,
            "cooldown_remaining": max(0, self.cooldown_seconds - (time.time() - (last_time or 0)))
        }


# 全局单例
_window_manager = None

def get_sliding_window_manager() -> SlidingWindowManager:
    """获取滑动窗口管理器单例"""
    global _window_manager
    if _window_manager is None:
        _window_manager = SlidingWindowManager()
    return _window_manager

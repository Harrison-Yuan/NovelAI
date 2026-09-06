"""
Token 使用统计追踪器

用于在Agent执行期间累积token消耗，并在session_end事件中返回给前端
"""

from typing import Any, Dict, Optional
from threading import Lock
from dataclasses import dataclass, field
from contextvars import ContextVar
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 使用ContextVar来支持并发的session_id追踪
_current_session_id: ContextVar[Optional[str]] = ContextVar('current_session_id', default=None)


def set_current_session(session_id: Optional[str]):
    """设置当前会话ID（用于token统计）；传 None 表示解绑"""
    _current_session_id.set(session_id)


def get_current_session() -> Optional[str]:
    """获取当前会话ID"""
    return _current_session_id.get()


def clear_current_session():
    """清除当前会话ID"""
    _current_session_id.set(None)


@dataclass
class SessionTokenStats:
    """单个会话的token统计"""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # 🔥 细分 completion：reasoning vs content
    reasoning_tokens: int = 0
    content_tokens: int = 0
    # 🔥 DeepSeek 缓存统计
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0
    # 🔥 混合记账基线：最后一次 API 响应的 prompt_tokens（服务端权威值，
    # 模型实际看到的上下文总量）。压缩/交接后必须重置，防止被 L2 压缩等
    # 小请求污染（对齐 Codex history.rs get_total_token_usage 的 last_tokens）。
    last_prompt_tokens: int = 0
    # 🔥 上下文估算：当前消息链的估算 token 数（混合记账结果，供前端展示）
    context_estimated: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens
    
    @property
    def reasoning_ratio(self) -> float:
        """思考 token 占 completion 的比例 (0-100)"""
        if self.completion_tokens <= 0:
            return 0.0
        return self.reasoning_tokens / self.completion_tokens * 100
    
    @property
    def cache_hit_rate(self) -> float:
        """缓存命中率 (0-100)"""
        total = self.cache_hit_tokens + self.cache_miss_tokens
        if total <= 0:
            return 0.0
        return self.cache_hit_tokens / total * 100
    
    @property
    def tokens_saved(self) -> int:
        """节省的 tokens（缓存命中的按0.1倍计费，所以省了90%）"""
        return int(self.cache_hit_tokens * 0.9)

    @property
    def unhit_input_tokens(self) -> int:
        """真正按未命中价计费的那段输入。

        为什么不直接用 API 报的 `cache_miss_tokens`：它有不上报的场景（非缓存模式、
        旧响应体缺字段），那时按 0 计等于**把最贵的一档记成免费**。
        `prompt - cache_hit` 是同一件事的本地推算，取两者较大才是保守的那本账。
        正常上报时二者相等，这个 max 不改变任何数字，只在漏报时兜住。
        """
        return max(self.cache_miss_tokens, self.prompt_tokens - self.cache_hit_tokens)

    def cost_rmb(self, model: str | None = None) -> float:
        """本次会话已花费的人民币 —— 按三档真实单价换算，不是 token 计数。

        为什么成本闸必须用它而不是 total_tokens：`prompt_tokens` 里绝大多数是**缓存
        命中**，DeepSeek 命中 0.02 元/M、未命中 1.0 元/M，差 50 倍。拿
        `prompt + completion` 当预算，等于按最贵的那档给最便宜的部分记账 —— 长任务每轮
        重发同一段前缀，于是真正该被拦的"读得多但都命中缓存"最先被封，而反复重打未命中
        前缀的失控循环反倒还有额度。

        未配置定价的模型（estimate_cost_rmb 返回 0）会让成本闸形同不存在，调用方需自己
        决定那种情况下要不要退回到按 token 判。
        """
        from app.core.llm_config import llm_config

        return llm_config.estimate_cost_rmb(
            cache_hit_tokens=self.cache_hit_tokens,
            cache_miss_tokens=self.unhit_input_tokens,
            output_tokens=self.completion_tokens,
            model=model,
        )
    
    def add(self, prompt_tokens: int = 0, completion_tokens: int = 0, 
            cache_hit: int = 0, cache_miss: int = 0,
            reasoning_tokens: int = 0):
        """累加tokens"""
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens
        self.cache_hit_tokens += cache_hit
        self.cache_miss_tokens += cache_miss
        self.reasoning_tokens += reasoning_tokens
        self.content_tokens += (completion_tokens - reasoning_tokens)
        # 🔥 每次 API 响应更新权威基线（覆盖为最新一次）
        if prompt_tokens > 0:
            self.last_prompt_tokens = prompt_tokens
    
    def reset(self):
        """重置统计"""
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.reasoning_tokens = 0
        self.content_tokens = 0
        self.cache_hit_tokens = 0
        self.cache_miss_tokens = 0
        self.last_prompt_tokens = 0
        self.context_estimated = 0

    def reset_last_prompt(self):
        """重置混合记账基线（压缩/交接后调用，防小请求污染）"""
        self.last_prompt_tokens = 0


class TokenTracker:
    """
    Token使用统计追踪器
    
    按session_id隔离统计，支持并发安全
    """
    
    _instance: Optional['TokenTracker'] = None
    _lock = Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._sessions: Dict[str, SessionTokenStats] = {}
                    cls._instance._session_lock = Lock()
        return cls._instance
    
    def start_session(self, session_id: str):
        """开始新会话的统计"""
        with self._session_lock:
            self._sessions[session_id] = SessionTokenStats()
            logger.debug(f"🎯 Token统计开始: session={session_id}")
    
    def add_tokens(self, session_id: str = None, prompt_tokens: int = 0, completion_tokens: int = 0,
                   cache_hit: int = 0, cache_miss: int = 0, reasoning_tokens: int = 0):
        """
        为指定会话累加tokens
        
        Args:
            session_id: 会话ID（如果为None，使用当前上下文的session_id）
            prompt_tokens: 输入tokens
            completion_tokens: 输出tokens
            cache_hit: 缓存命中 tokens
            cache_miss: 缓存未命中 tokens
            reasoning_tokens: 思考 tokens（由 deepseek.py 用 tiktoken 估算）
        """
        # 如果没有传session_id，使用ContextVar中的当前session
        if session_id is None:
            session_id = get_current_session()
        
        if session_id is None:
            return  # 没有session_id则跳过统计
        
        with self._session_lock:
            if session_id not in self._sessions:
                self._sessions[session_id] = SessionTokenStats()
            
            self._sessions[session_id].add(prompt_tokens, completion_tokens, cache_hit, cache_miss, reasoning_tokens)
            stats = self._sessions[session_id]
            logger.debug(f"💰 Token累加: session={session_id}, +{prompt_tokens}/{completion_tokens}, reasoning={reasoning_tokens}, 缓存命中率={stats.cache_hit_rate:.1f}%")
    
    def get_stats(self, session_id: str) -> SessionTokenStats:
        """获取会话的token统计"""
        with self._session_lock:
            return self._sessions.get(session_id, SessionTokenStats())
    
    def set_context_estimated(self, session_id: str, tokens: int):
        """记录当前上下文估算值（混合记账结果，供前端展示）"""
        with self._session_lock:
            if session_id not in self._sessions:
                self._sessions[session_id] = SessionTokenStats()
            self._sessions[session_id].context_estimated = tokens
    
    def reset_last_prompt(self, session_id: str):
        """重置混合记账基线（压缩/交接后调用，防 L2 小请求污染）"""
        with self._session_lock:
            stats = self._sessions.get(session_id)
            if stats:
                stats.reset_last_prompt()
    
    def end_session(self, session_id: str) -> SessionTokenStats:
        """
        结束会话统计并返回最终数据
        
        同时清理会话数据以释放内存
        """
        with self._session_lock:
            stats = self._sessions.pop(session_id, SessionTokenStats())
            logger.info(f"📊 Token统计结束: session={session_id}, total={stats.total_tokens} (prompt={stats.prompt_tokens}, completion={stats.completion_tokens})")
            return stats


# 全局实例
_token_tracker: Optional[TokenTracker] = None


def get_token_tracker() -> TokenTracker:
    """获取全局TokenTracker实例"""
    global _token_tracker
    if _token_tracker is None:
        _token_tracker = TokenTracker()
    return _token_tracker


def build_turn_metadata(stats: SessionTokenStats, model: Optional[str] = None) -> Dict[str, Any]:
    """一次运行的 token / 成本记账 —— 全仓**只有这一处**换算。

    以前这段换算写在 `ws_agent.sse_event_generator` 里，把 `SessionTokenStats`
    的字段一个个手算成 dict。那意味着：谁想把这份账落到别处（事件流、导出、
    账单页）就得再抄一遍，而抄的人手上没有 `unhit_input_tokens` 那段兜底注释，
    数字就会静默分叉。归属也一样重要 —— 记账的是"这次运行"，写它的应该是运行本身，
    不是碰巧还负责传 SSE 的那一层。
    """
    return {
        "tokens": stats.total_tokens,
        "prompt_tokens": stats.prompt_tokens,
        "completion_tokens": stats.completion_tokens,
        "cache_hit_rate": stats.cache_hit_rate,
        "tokens_saved": stats.tokens_saved,
        "context_estimated": stats.context_estimated,
        "cost_rmb": stats.cost_rmb(model),
    }


"""
自适应并发控制器
根据API错误动态调整并发数，自动恢复
"""
import asyncio
from datetime import datetime, timedelta
from typing import Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class AdaptiveConcurrencyController:
    """
    自适应并发控制器
    
    策略：
    - 默认并发数为 max_concurrency (50)
    - 遇到连接错误时，降低到 current / 2
    - 1分钟后自动恢复到 max_concurrency
    - 如果恢复后再次遇到错误，继续降低
    - 最低不低于 min_concurrency (5)
    """
    
    def __init__(
        self, 
        max_concurrency: int = 50, 
        min_concurrency: int = 5,
        recovery_delay_seconds: int = 60
    ):
        self.max_concurrency = max_concurrency
        self.min_concurrency = min_concurrency
        self.recovery_delay_seconds = recovery_delay_seconds
        
        # 当前并发数
        self._current_concurrency = max_concurrency
        self._semaphore = asyncio.Semaphore(max_concurrency)
        
        # 恢复计时器
        self._recovery_task: Optional[asyncio.Task] = None
        self._last_error_time: Optional[datetime] = None
        self._error_count = 0
        
        # 锁，保护并发数调整
        self._lock = asyncio.Lock()
    
    @property
    def current_concurrency(self) -> int:
        return self._current_concurrency
    
    @property
    def semaphore(self) -> asyncio.Semaphore:
        return self._semaphore
    
    async def on_error(self, error: Exception) -> None:
        """
        遇到连接错误时调用，降低并发数
        """
        error_msg = str(error).lower()
        
        # 只对连接相关错误做出反应
        connection_errors = [
            "incomplete", "peer closed", "connection", 
            "timeout", "network", "remote"
        ]
        
        if not any(keyword in error_msg for keyword in connection_errors):
            return
        
        async with self._lock:
            self._error_count += 1
            self._last_error_time = datetime.now()
            
            # 降低并发数（减半，但不低于最小值）
            old_concurrency = self._current_concurrency
            self._current_concurrency = max(
                self.min_concurrency,
                self._current_concurrency // 2
            )
            
            if self._current_concurrency != old_concurrency:
                # 重新创建信号量
                self._semaphore = asyncio.Semaphore(self._current_concurrency)
                
                logger.warning(
                    f"🔻 检测到连接错误，降低并发数: {old_concurrency} → {self._current_concurrency} "
                    f"(错误计数: {self._error_count})"
                )
            
            # 取消现有的恢复任务
            if self._recovery_task and not self._recovery_task.done():
                self._recovery_task.cancel()
            
            # 启动新的恢复任务
            self._recovery_task = asyncio.create_task(self._schedule_recovery())
    
    async def _schedule_recovery(self) -> None:
        """
        延迟后尝试恢复并发数
        """
        try:
            await asyncio.sleep(self.recovery_delay_seconds)
            
            async with self._lock:
                if self._current_concurrency < self.max_concurrency:
                    old_concurrency = self._current_concurrency
                    self._current_concurrency = self.max_concurrency
                    self._semaphore = asyncio.Semaphore(self._current_concurrency)
                    self._error_count = 0
                    
                    logger.info(
                        f"🔺 {self.recovery_delay_seconds}秒无错误，恢复并发数: "
                        f"{old_concurrency} → {self._current_concurrency}"
                    )
        except asyncio.CancelledError:
            # 恢复任务被取消（因为又遇到了错误）
            pass
    
    def on_success(self) -> None:
        """
        成功完成请求时调用（可选，用于统计）
        """
        pass
    
    def get_stats(self) -> dict:
        """获取统计信息"""
        return {
            "current_concurrency": self._current_concurrency,
            "max_concurrency": self.max_concurrency,
            "min_concurrency": self.min_concurrency,
            "error_count": self._error_count,
            "last_error_time": self._last_error_time.isoformat() if self._last_error_time else None
        }


# 全局实例（单例）
_controller: Optional[AdaptiveConcurrencyController] = None


def get_concurrency_controller(
    max_concurrency: int = 50,
    min_concurrency: int = 5,
    recovery_delay_seconds: int = 60
) -> AdaptiveConcurrencyController:
    """获取全局自适应并发控制器"""
    global _controller
    if _controller is None:
        _controller = AdaptiveConcurrencyController(
            max_concurrency=max_concurrency,
            min_concurrency=min_concurrency,
            recovery_delay_seconds=recovery_delay_seconds
        )
        logger.info(
            f"📊 创建自适应并发控制器: "
            f"max={max_concurrency}, min={min_concurrency}, recovery={recovery_delay_seconds}s"
        )
    return _controller

"""EventBus — 轻量事件总线（对齐 DeepSeek Harness / Cordis Events 分发模型）

为什么需要事件总线：
- Harness 的插拔能力建立在「任何能力都能挂在任何事件上」——模型/工具/技能/
  会话/存储/循环全部通过事件扩展，互不直接 import。
- 第一阶段引入 EventBus 作为统一扩展点：
  - tools/pre-execute, tools/post-execute → 工具横切逻辑（审批/审计/限流）
  - tools/executed                      → 工具执行完成广播（为 watch/notice 预留）
  - goal/change                        → 目标系统变更广播

5 种分发模式（对齐 Cordis Events）：
| 模式      | 语义                                                        |
|-----------|-------------------------------------------------------------|
| emit      | 顺序广播，逐个执行，内部容错（不依赖返回值）                    |
| parallel  | 并发执行全部监听器，await 全部完成                            |
| serial    | 顺序执行，任一监听器返回非 None → 短路，返回该值               |
| bail      | 顺序执行，第一个返回 truthy → 返回并停止                      |
| waterfall | 链式处理 target：监听器(target,*args)->new_target 或 None |

监听器生命周期：on() 返回 disposer；会话级注册可配合 RunContext 释放。
"""
from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)


# 分发模式常量
MODE_EMIT = "emit"
MODE_PARALLEL = "parallel"
MODE_SERIAL = "serial"
MODE_BAIL = "bail"
MODE_WATERFALL = "waterfall"

# waterfall 终止哨兵（监听器返回它 → 终止链路，保持当前 target）
WATERFALL_STOP = object()


@dataclass
class _ListenerEntry:
    """已注册监听器（带分发模式与顺序）"""

    fn: Callable
    mode: str
    order: int


class EventBus:
    """轻量事件总线 — 统一扩展点

    用法：
        bus = get_event_bus()
        dispose = bus.on("goal/change", my_listener, mode="emit", order=10)
        ...
        dispose()   # 注销
    """

    def __init__(self) -> None:
        self._listeners: Dict[str, List[_ListenerEntry]] = {}

    # ══════════════════════════════════════ 注册 ══════════════════════════════════════

    def on(
        self,
        event: str,
        listener: Callable,
        mode: str = MODE_EMIT,
        order: int = 0,
    ) -> Callable[[], None]:
        """注册事件监听器，返回 disposer（调用即注销）

        Args:
            event:    事件名（如 "tools/pre-execute"、"goal/change"）
            listener: 监听器（async 或 sync 均可）
            mode:     默认分发模式（emit/parallel/serial/bail/waterfall）
            order:    执行顺序（小 → 大）

        Returns:
            注销函数
        """
        entries = self._listeners.setdefault(event, [])
        entry = _ListenerEntry(fn=listener, mode=mode, order=order)
        entries.append(entry)
        entries.sort(key=lambda e: e.order)

        def dispose() -> None:
            cur = self._listeners.get(event)
            if cur and entry in cur:
                cur.remove(entry)

        return dispose

    def off(self, event: str, listener: Callable) -> None:
        """移除指定监听器（按函数身份）"""
        entries = self._listeners.get(event)
        if not entries:
            return
        self._listeners[event] = [e for e in entries if e.fn is not listener]

    def listeners(self, event: str) -> List[_ListenerEntry]:
        """获取某事件的监听器列表（已按 order 排序）"""
        return list(self._listeners.get(event, []))

    # ══════════════════════════════════════ 分发 ══════════════════════════════════════

    async def _invoke(self, entry: _ListenerEntry, args: tuple, kwargs: dict) -> Any:
        """调用单个监听器（async/sync 兼容 + 容错）"""
        try:
            result = entry.fn(*args, **kwargs)
            if inspect.isawaitable(result):
                result = await result
            return result
        except Exception as e:
            name = getattr(entry.fn, "__name__", str(entry.fn))
            logger.error(f"事件监听器异常 [{name}]: {e}")
            return None

    async def emit(self, event: str, *args, **kwargs) -> None:
        """顺序广播（逐个执行，内部容错，不依赖返回值）"""
        for entry in list(self._listeners.get(event, [])):
            await self._invoke(entry, args, kwargs)

    async def parallel(self, event: str, *args, **kwargs) -> List[Any]:
        """并发执行全部监听器，返回结果列表（按注册顺序）"""
        entries = list(self._listeners.get(event, []))
        if not entries:
            return []
        return await asyncio.gather(*[self._invoke(e, args, kwargs) for e in entries])

    async def serial(self, event: str, *args, **kwargs) -> Optional[Any]:
        """顺序执行，任一监听器返回非 None → 短路，返回该值"""
        for entry in list(self._listeners.get(event, [])):
            result = await self._invoke(entry, args, kwargs)
            if result is not None:
                return result
        return None

    async def bail(self, event: str, *args, **kwargs) -> Optional[Any]:
        """顺序执行，第一个返回 truthy → 返回并停止"""
        for entry in list(self._listeners.get(event, [])):
            result = await self._invoke(entry, args, kwargs)
            if result:
                return result
        return None

    async def waterfall(self, event: str, target: Any, *args, **kwargs) -> Any:
        """链式处理 target：监听器(target, *args) -> new_target | None

        - 返回 None → 保持当前 target
        - 返回 WATERFALL_STOP → 终止链路，返回当前 target
        - 否则 → 替换 target 传给下一个监听器
        """
        current = target
        for entry in list(self._listeners.get(event, [])):
            result = await self._invoke(entry, (current,) + args, kwargs)
            if result is WATERFALL_STOP:
                break
            if result is not None:
                current = result
        return current


# ══════════════════════════════════════════════════════════════════════════════════════
# 全局单例
# ══════════════════════════════════════════════════════════════════════════════════════

_bus: Optional[EventBus] = None


def get_event_bus() -> EventBus:
    """获取全局 EventBus 单例"""
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus


def reset_event_bus() -> None:
    """重置单例（测试用）"""
    global _bus
    _bus = None

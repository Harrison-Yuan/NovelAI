"""事件总线包 — 统一扩展点（对齐 DeepSeek Harness / Cordis Events）"""
from app.events.bus import (
    EventBus,
    get_event_bus,
    reset_event_bus,
    MODE_EMIT,
    MODE_PARALLEL,
    MODE_SERIAL,
    MODE_BAIL,
    MODE_WATERFALL,
    WATERFALL_STOP,
)

__all__ = [
    "EventBus",
    "get_event_bus",
    "reset_event_bus",
    "MODE_EMIT",
    "MODE_PARALLEL",
    "MODE_SERIAL",
    "MODE_BAIL",
    "MODE_WATERFALL",
    "WATERFALL_STOP",
]

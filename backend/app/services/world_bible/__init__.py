"""
World Bible 服务模块

WB 层：仅提供 outline（创作大纲）和 style（文风）的读写支持。
"""

from app.services.world_bible.models import (
    Outline,
    ChapterOutline,
    VolumeOutline,
    Style,
    StyleFeatures,
    DataSource,
)
from app.services.world_bible.world_bible_store import WorldBibleStore
from app.services.world_bible.sync_service import WorldBibleSyncService

__all__ = [
    "Outline",
    "ChapterOutline",
    "VolumeOutline",
    "Style",
    "StyleFeatures",
    "DataSource",
    "WorldBibleStore",
    "WorldBibleSyncService",
]

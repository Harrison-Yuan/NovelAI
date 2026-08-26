"""
世界圣经服务模块

提供世界圣经的数据模型、存储和同步功能
"""

from .models import (
    WorldBibleMeta,
    Outline,
    Characters,
    Conflicts,
    ForeshadowingCollection,
    Worldbuilding,
    DataSource,
    Character,
    CharacterCategory,
    Conflict,
    Foreshadowing,
)
from .storage import WorldBibleStorage
from .manager import WorldBible, WorldBibleManager

__all__ = [
    "WorldBibleMeta",
    "Outline",
    "Characters",
    "Conflicts",
    "ForeshadowingCollection",
    "Worldbuilding",
    "DataSource",
    "Character",
    "CharacterCategory",
    "Conflict",
    "Foreshadowing",
    "WorldBibleStorage",
    "WorldBible",
    "WorldBibleManager",
]

"""
NST (Narrative Structure Tree) 模块

独立的叙事结构树编译/反编译系统
不依赖项目其他模块，可独立使用

核心功能：
1. 编译：章节内容 → NST 结构
2. 反编译：NST 结构 → 可读描述
3. 验证：NST 结构完整性检查
4. 转换：NST ↔ 其他格式（JSON/XML/Markdown）
"""

from .compiler import NSTCompiler
from .decompiler import NSTDecompiler
from .validator import NSTValidator
from .schema import (
    NSTStructure,
    NarrativeLayer,
    StoryLayer,
    TextLayer,
    KeyElements,
    Entity,
    Relation,
    Event,
    EntityType,
    RelationType
)
from .adapters import (
    ProjectIndexAdapter,
    FaissIndexAdapter,
    adapt_nst_to_index,
    adapt_nst_to_search
)

__version__ = "1.0.0"

__all__ = [
    "NSTCompiler",
    "NSTDecompiler",
    "NSTValidator",
    "NSTStructure",
    "NarrativeLayer",
    "StoryLayer",
    "TextLayer",
    "KeyElements",
    "Entity",
    "Relation",
    "Event",
    "EntityType",
    "RelationType",
    "ProjectIndexAdapter",
    "FaissIndexAdapter",
    "adapt_nst_to_index",
    "adapt_nst_to_search",
]

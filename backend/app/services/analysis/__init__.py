"""
智能内容分析服务

提供分层次的内容分析能力：
- 章节级分析
- 卷级聚合
- 作品级理解
- 关系网络构建
"""

from .layered_content_analyzer import (
    LayeredContentAnalyzer,
    get_layered_analyzer,
    ChapterAnalysis,
    VolumeAnalysis,
    WorkAnalysis,
    AnalysisLevel
)

__all__ = [
    "LayeredContentAnalyzer",
    "get_layered_analyzer",
    "ChapterAnalysis",
    "VolumeAnalysis",
    "WorkAnalysis",
    "AnalysisLevel"
]

"""
世界观规则设定模块

数据源已收敛到世界圣经（world_bible/worldbuilding.json）的 concepts，
SQLite 版 WorldbuildingDB 已退役。
"""

from .aggregator import ConceptAggregator
from .md_generator import generate_worldbuilding_markdown

__all__ = [
    'ConceptAggregator',
    'generate_worldbuilding_markdown'
]

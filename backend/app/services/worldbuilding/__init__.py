"""
世界观设定视图生成

数据源在世界圣经（world_bible/worldbuilding.json 的 concepts），
这里只负责把它渲染成 worldbuilding.md。

原先的 ConceptAggregator / llm_integrator（从 L1 聚合后自动写入设定库）
已删除：派生数据改走"候选 → 用户采纳"（app/services/world_bible/candidates.py）。
"""

from .md_generator import generate_worldbuilding_markdown

__all__ = ['generate_worldbuilding_markdown']

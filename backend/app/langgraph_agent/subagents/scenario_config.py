"""
场景配置 - 统一管理所有场景类型、默认上下文需求、上下文查询映射

设计原则：
- 所有场景相关的常量集中在此文件
- Supervisor、context_prefiller、subagent 节点都从这里读取配置
- 新增场景只需在此文件添加配置，无需修改其他模块
"""

from enum import Enum
from typing import List, Dict, Any


# ==================== 场景类型枚举 ====================

class Scenario(str, Enum):
    """网文创作场景枚举"""
    # 创作类
    REWRITE = "rewrite"                    # 重写指定章节
    CONTINUATION = "continuation"          # 续写下一章/段
    NEW_NOVEL = "new_novel"                # 从零开始创建小说
    INSPIRATION = "inspiration"            # 提供创意灵感/脑洞
    
    # 结构类
    OUTLINE_DESIGN = "outline_design"      # 设计/调整大纲
    
    # 查询类
    ENTITY_QUERY = "entity_query"          # 查角色/地点/物品
    RELATION_QUERY = "relation_query"      # 查人物关系网
    PLOT_QUERY = "plot_query"              # 查事件/伏笔/冲突
    
    # 优化类
    POLISH = "polish"                      # 风格优化/修正
    CONSISTENCY_CHECK = "consistency_check" # 查设定矛盾/漏洞
    
    # 通用
    GENERAL = "general"                    # 其他未分类


# ==================== 场景默认上下文需求 ====================

SCENARIO_DEFAULT_NEEDS: Dict[str, List[str]] = {
    # 创作类 - 需要丰富上下文
    "rewrite": [
        "novel_outline",            # 🔥 全局大纲架构（重写时必须了解全文走向），首位
        "current_chapter_l1",       # 当前章节的 L1 摘要
        "prev_chapters_l1",         # 前一章的 L1 摘要
        "character_states",         # 活跃角色最新状态
        "world_settings",           # 世界设定
        "active_conflicts",         # 🔥 当前活跃矛盾冲突线
        "plot_events",              # 🔥 伏笔与情节线索
    ],
    "continuation": [
        "novel_outline",            # 🔥 全局大纲架构（LN→L2→L1）续写导航核心，首位
        "latest_chapter_tail",      # 最新章节尾部内容（用于衔接）
        "continuation_context",     # 续写专用上下文（前5章摘要+语义检索）
        "character_states",         # 活跃角色最新状态
        "world_settings",           # 🔥 世界设定（续写必须遵守设定规则）
        "active_conflicts",         # 🔥 当前活跃矛盾冲突线
        "plot_events",              # 🔥 伏笔与情节线索
    ],
    "new_novel": [
        "world_settings",           # 世界设定（如果已有）
    ],
    "inspiration": [
        "world_settings",           # 世界设定
        "character_states",         # 已有角色（避免重复创意）
    ],
    
    # 结构类
    "outline_design": [
        "world_settings",           # 世界设定
        "character_states",         # 角色状态
        "plot_summary",             # 主线情节进展
        "active_conflicts",         # 🔥 当前活跃矛盾（大纲需基于冲突推进）
    ],
    
    # 优化类
    "polish": [
        "current_chapter_content",  # 当前章节内容
    ],
    "consistency_check": [
        "character_states",         # 角色状态
        "world_settings",           # 世界设定
        "plot_events",              # 伏笔与冲突线索
        "active_conflicts",         # 🔥 活跃矛盾线
        "prev_chapters_l1",         # 🔥 前文摘要（used for timeline check）
    ],
    
    # 查询类 - 由 LoreKeeper 自行处理，不需要预填充
    "entity_query": [],
    "relation_query": [],
    "plot_query": [],
    
    # 通用
    "general": [],
}


# ==================== 上下文需求 → 工具调用映射 ====================

CONTEXT_NEED_TOOL_MAP: Dict[str, Dict[str, Any]] = {
    "current_chapter_l1": {
        "tool": "query_graph",
        "params_template": {"query_type": "l1", "chapter_id": "{chapter_id}"},
        "requires_chapter": True,
        "description": "查询当前章节的 L1 层摘要数据",
    },
    "prev_chapters_l1": {
        "tool": "get_chapter",
        "params_template": {"chapter_order": "{prev_chapter_order}", "mode": "summary"},
        "requires_chapter": True,
        "description": "获取前一章节的摘要",
    },
    "latest_chapter_tail": {
        "tool": "get_chapter",
        "params_template": {"chapter_order": "{prev_chapter_order}", "mode": "tail"},
        "requires_chapter": True,
        "description": "获取前一章尾部内容（续写衔接用）",
    },
    "current_chapter_content": {
        "tool": "get_chapter",
        "params_template": {"chapter_order": "{chapter_order}", "mode": "summary"},
        "requires_chapter": True,
        "description": "获取当前章节完整内容",
    },
    "character_states": {
        "tool": "query_graph",
        "params_template": {"query_type": "entities", "query": "当前活跃角色最新状态"},
        "requires_chapter": False,
        "description": "查询所有活跃角色的最新状态",
    },
    "world_settings": {
        "tool": "get_writing_context",
        "params_template": {"mode": "worldbible"},
        "requires_chapter": False,
        "description": "获取 World Bible 世界设定信息",
    },
    "continuation_context": {
        "tool": "get_writing_context",
        "params_template": {"mode": "continuation"},
        "requires_chapter": False,
        "description": "获取续写专用上下文",
    },
    "plot_summary": {
        "tool": "query_graph",
        "params_template": {"query_type": "events", "query": "主线情节进展摘要"},
        "requires_chapter": False,
        "description": "查询主线情节进展",
    },
    "plot_events": {
        "tool": "query_graph",
        "params_template": {"query_type": "events", "query": "伏笔与冲突线索"},
        "requires_chapter": False,
        "description": "查询伏笔和冲突线索",
    },
    # 🔥 新增
    "active_conflicts": {
        "tool": "query_graph",
        "params_template": {"query_type": "conflicts", "limit": 10},
        "requires_chapter": False,
        "description": "查询当前所有活跃矛盾冲突线",
    },
    "character_relationships": {
        "tool": "query_graph",
        "params_template": {"query_type": "relationships", "limit": 15},
        "requires_chapter": False,
        "description": "查询主要角色关系网",
    },
    # 🔥 全局大纲架构：不走工具注册表，直接调用 NovelContextService
    "novel_outline": {
        "tool": "_direct_service",   # 标记为直连服务，context_prefiller 特殊处理
        "params_template": {},
        "requires_chapter": False,
        "description": "获取小说全局大纲架构（outline.json + L2弧摘要 + 最近L1），续写/重写必备",
    },
}


# ==================== 上下文类别中文标签 ====================

CONTEXT_CATEGORY_LABELS: Dict[str, str] = {
    "novel_outline": "📐 全局大纲架构",
    "current_chapter_l1": "📖 当前章节摘要",
    "prev_chapters_l1": "📚 前文摘要",
    "latest_chapter_tail": "📝 最新章节尾部（续写衔接）",
    "current_chapter_content": "📄 当前章节内容",
    "character_states": "👤 角色状态",
    "world_settings": "🌍 世界设定",
    "continuation_context": "🔗 续写上下文",
    "plot_summary": "📊 情节进展",
    "plot_events": "🧩 伏笔与情节",
    "active_conflicts": "⚔️ 活跃矛盾冲突",
    "character_relationships": "🔗 角色关系网",
}


# ==================== 场景中文标签 ====================

SCENARIO_LABELS: Dict[str, str] = {
    "rewrite": "📝 重写",
    "continuation": "📖 续写",
    "new_novel": "🆕 新建小说",
    "inspiration": "💡 灵感生成",
    "outline_design": "🏗️ 大纲设计",
    "entity_query": "🔍 实体查询",
    "relation_query": "🔗 关系查询",
    "plot_query": "📊 情节查询",
    "polish": "✨ 润色",
    "consistency_check": "🔎 一致性检查",
    "general": "💬 通用",
}


def get_default_context_needs(scenario: str) -> List[str]:
    """获取指定场景的默认上下文需求"""
    return SCENARIO_DEFAULT_NEEDS.get(scenario, [])


def get_tool_config(context_need: str) -> Dict[str, Any]:
    """获取指定上下文需求的工具调用配置"""
    return CONTEXT_NEED_TOOL_MAP.get(context_need, {})


def get_context_label(context_need: str) -> str:
    """获取上下文类别的中文标签"""
    return CONTEXT_CATEGORY_LABELS.get(context_need, context_need)


def get_scenario_label(scenario: str) -> str:
    """获取场景的中文标签"""
    return SCENARIO_LABELS.get(scenario, scenario)

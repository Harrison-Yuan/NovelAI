"""
场景配置 - 基于 MECE 原则的 12 场景模型

设计原则：
- MECE（Mutually Exclusive, Collectively Exhaustive）：互斥且完备
- 覆盖创作全生命周期：写前/写中/写后/全程
- 理性生产 + 感性陪伴：文本生成 + 情绪支持
- 所有场景相关的常量集中在此文件
"""

from enum import Enum
from typing import List, Dict, Any


# ==================== 一级场景（4个） ====================

class PrimaryScenario(str, Enum):
    """4大一级场景（创作生命周期）"""
    PREPARE = "prepare"    # 🏗️ 筹备：写前基建
    CREATE = "create"      # ✍️ 创作：写中生产
    REFINE = "refine"      # 🔍 精修：写后品控
    SUPPORT = "support"    # 💝 支撑：全程外围


# ==================== 二级场景（12个） ====================

class Scenario(str, Enum):
    """12个二级场景（MECE 拆分）"""
    # 筹备期（3个）
    WORLDBUILDING = "worldbuilding"    # 世界观演算
    CHARACTER = "character"            # 角色图谱
    OUTLINE = "outline"                # 大纲沙盘
    
    # 创作期（3个 + 2个新增）
    UNBLOCK = "unblock"                # 卡文破局
    EXPAND = "expand"                  # 细节扩写
    KNOWLEDGE = "knowledge"            # 知识外脑
    # 🔥 [改造三] 新增最高频的两个创作场景
    REWRITE = "rewrite"                # 重写已有章节
    CONTINUATION = "continuation"      # 续写新章节
    
    # 精修期（3个）
    DEBUG = "debug"                    # 逻辑排查
    POLISH = "polish"                  # 文风润色
    PROOFREAD = "proofread"            # 校对排版
    
    # 支撑期（3个）
    COMPANION = "companion"            # 情绪陪伴
    READER = "reader"                  # 读者视角
    MARKETING = "marketing"            # 运营物料


# ==================== 场景映射关系 ====================

SCENARIO_HIERARCHY = {
    "prepare": ["worldbuilding", "character", "outline"],
    "create": ["unblock", "expand", "knowledge", "rewrite", "continuation"],  # 🔥 新增
    "refine": ["debug", "polish", "proofread"],
    "support": ["companion", "reader", "marketing"]
}


# ==================== 场景默认上下文需求 ====================

SCENARIO_DEFAULT_NEEDS: Dict[str, List[str]] = {
    # ========== 筹备期 ==========
    "worldbuilding": [
        "author_preferences",          # 作者偏好
        "reference_styles",            # 参考风格
        "existing_worldview",          # 已有世界观（如果有）
        "world_bible_worldbuilding",   # 🔥 World Bible 设定（力量体系/地点/组织）
    ],
    "character": [
        "novel_outline",               # 全局大纲
        "world_settings",              # 世界设定
        "world_bible_characters",      # 🔥 World Bible 角色档案（替代 existing_characters）
        "world_bible_worldbuilding",   # 🔥 World Bible 设定
    ],
    "outline": [
        "novel_concept",               # 小说概念
        "world_settings",              # 世界设定
        "world_bible_characters",      # 🔥 World Bible 角色档案（替代 character_profiles）
        "world_bible_worldbuilding",   # 🔥 World Bible 设定
    ],
    
    # ========== 创作期 ==========
    "unblock": [
        "novel_outline",               # 全局大纲
        "latest_chapter_tail",         # 最新章节尾部
        "world_bible_characters",      # 🔥 World Bible 角色档案（主要来源）
        "active_conflicts",            # 活跃矛盾
        "plot_events",                 # 伏笔线索
    ],
    "expand": [
        "current_draft",               # 当前草稿
        "scene_context",               # 场景上下文
        "world_bible_characters",      # 🔥 World Bible 角色档案
        "world_settings",              # 世界设定（文风/伏笔/冲突）
        "world_bible_worldbuilding",   # 🔥 World Bible 设定
    ],
    "knowledge": [],               # 按需查询，不预填充

    # 🔥 [改造三] 重写已有章节（最高频任务）
    "rewrite": [
        "novel_outline",              # 全局大纲（了解宏观走向）
        "current_chapter_full",       # 被重写章节的原文（核心）
        "prev_chapters_l1",           # 前一章摘要（防止衔接断裂）
        "latest_chapter_tail",        # 前一章尾部（精确衔接）
        "world_bible_characters",     # 🔥 World Bible 角色档案（替代 character_states）
        "world_settings",             # 世界设定（文风/伏笔/冲突）
    ],
    # 🔥 [改造三] 续写新章节（第二高频任务）
    "continuation": [
        "novel_outline",              # 全局大纲（必须知道全文走向）
        "latest_chapter_tail",        # 上章尾部（续写第一需求）
        "prev_chapters_l1",           # 前文摘要
        "active_conflicts",           # 活跃矛盾（续写要推进）
        "world_bible_characters",     # 🔥 World Bible 角色档案（替代 character_states）
    ],
    
    # ========== 精修期 ==========
    "debug": [
        "novel_outline",              # 全局大纲
        "all_chapters_summary",       # 全章节摘要
        "character_timeline",         # 角色时间线
        "world_bible_characters",     # 🔥 World Bible 角色档案
        "world_settings",             # 世界设定
    ],
    "polish": [
        "current_chapter_full",    # 当前章节全文
        "author_style_guide",      # 作者风格指南
        "prev_chapters_style",     # 前文风格参考
    ],
    "proofread": [
        "current_chapter_full",    # 当前章节全文
        "platform_rules",          # 平台规则
    ],
    
    # ========== 支撑期 ==========
    "companion": [],               # 情绪陪伴不需要上下文
    "reader": [
        "current_chapter_full",    # 当前章节全文
        "reader_profiles",         # 读者画像
    ],
    "marketing": [
        "novel_outline",           # 全局大纲
        "character_profiles",      # 角色档案
        "key_highlights",          # 核心亮点
    ]
}


# ==================== 上下文需求 → 工具调用映射 ====================

CONTEXT_NEED_TOOL_MAP: Dict[str, Dict[str, Any]] = {
    # ========== 章节相关 ==========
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
    "current_chapter_full": {
        "tool": "get_chapter",
        "params_template": {"chapter_order": "{chapter_order}", "mode": "full"},
        "requires_chapter": True,
        "description": "获取当前章节完整内容",
    },
    "current_chapter_content": {
        "tool": "get_chapter",
        "params_template": {"chapter_order": "{chapter_order}", "mode": "summary"},
        "requires_chapter": True,
        "description": "获取当前章节内容",
    },
    "all_chapters_summary": {
        "tool": "get_writing_context",
        "params_template": {"mode": "all_chapters_summary"},
        "requires_chapter": False,
        "description": "获取所有章节摘要",
    },
    
    # ========== 角色相关 ==========
    "character_states": {
        "tool": "query_graph",
        "params_template": {"query_type": "entities", "query": "当前活跃角色最新状态"},
        "requires_chapter": False,
        "description": "查询所有活跃角色的最新状态",
    },
    "character_profiles": {
        "tool": "query_graph",
        "params_template": {"query_type": "entities", "query": "主要角色档案"},
        "requires_chapter": False,
        "description": "查询主要角色档案",
    },
    "character_timeline": {
        "tool": "query_graph",
        "params_template": {"query_type": "timeline", "entity_type": "character"},
        "requires_chapter": False,
        "description": "查询角色时间线",
    },
    "character_relationships": {
        "tool": "query_graph",
        "params_template": {"query_type": "relationships", "limit": 15},
        "requires_chapter": False,
        "description": "查询主要角色关系网",
    },
    "existing_characters": {
        "tool": "query_graph",
        "params_template": {"query_type": "entities", "query": "已有角色列表"},
        "requires_chapter": False,
        "description": "查询已有角色列表（L1图，仅含已写章节中提取的角色状态）",
    },
    # 🔥 直读 World Bible 角色档案（用户手动维护的设定）
    "world_bible_characters": {
        "tool": "get_writing_context",
        "params_template": {"mode": "characters"},
        "requires_chapter": False,
        "description": "获取 World Bible 中用户设定的角色档案（姓名/性格/背景/外貌/关系）",
    },
    
    # ========== 世界观相关 ==========
    "world_settings": {
        "tool": "get_writing_context",
        "params_template": {"mode": "worldbible"},
        "requires_chapter": False,
        "description": "获取 World Bible 文风特征、活跃伏笔、冲突等信息",
    },
    "existing_worldview": {
        "tool": "get_writing_context",
        "params_template": {"mode": "worldbible"},
        "requires_chapter": False,
        "description": "获取已有世界观设定（文风/伏笔/冲突）",
    },
    # 🔥 直读 World Bible 世界设定（力量体系/地点/组织/概念）
    "world_bible_worldbuilding": {
        "tool": "get_writing_context",
        "params_template": {"mode": "worldbuilding"},
        "requires_chapter": False,
        "description": "获取 World Bible 中用户设定的世界设定（力量体系/地点/组织/概念）",
    },
    
    # ========== 剧情相关 ==========
    "plot_events": {
        "tool": "query_graph",
        "params_template": {"query_type": "events", "query": "伏笔与冲突线索"},
        "requires_chapter": False,
        "description": "查询伏笔和冲突线索",
    },
    "plot_summary": {
        "tool": "query_graph",
        "params_template": {"query_type": "events", "query": "主线情节进展摘要"},
        "requires_chapter": False,
        "description": "查询主线情节进展",
    },
    "active_conflicts": {
        "tool": "query_graph",
        "params_template": {"query_type": "conflicts", "limit": 10},
        "requires_chapter": False,
        "description": "查询当前所有活跃矛盾冲突线",
    },
    
    # ========== 创作相关 ==========
    "continuation_context": {
        "tool": "get_writing_context",
        "params_template": {"mode": "continuation"},
        "requires_chapter": False,
        "description": "获取续写专用上下文",
    },
    "current_draft": {
        "tool": "get_writing_context",
        "params_template": {"mode": "current_draft"},
        "requires_chapter": True,
        "description": "获取当前草稿",
    },
    "scene_context": {
        "tool": "get_writing_context",
        "params_template": {"mode": "scene_context"},
        "requires_chapter": True,
        "description": "获取场景上下文",
    },
    
    # ========== 风格相关 ==========
    "author_style_guide": {
        "tool": "get_writing_context",
        "params_template": {"mode": "style_guide"},
        "requires_chapter": False,
        "description": "获取作者风格指南",
    },
    "prev_chapters_style": {
        "tool": "get_writing_context",
        "params_template": {"mode": "prev_style"},
        "requires_chapter": True,
        "description": "获取前文风格参考",
    },
    "author_preferences": {
        "tool": "get_writing_context",
        "params_template": {"mode": "preferences"},
        "requires_chapter": False,
        "description": "获取作者创作偏好",
    },
    "reference_styles": {
        "tool": "get_writing_context",
        "params_template": {"mode": "reference_styles"},
        "requires_chapter": False,
        "description": "获取参考作品风格",
    },
    
    # ========== 其他 ==========
    "novel_concept": {
        "tool": "get_writing_context",
        "params_template": {"mode": "concept"},
        "requires_chapter": False,
        "description": "获取小说核心概念",
    },
    "platform_rules": {
        "tool": "get_writing_context",
        "params_template": {"mode": "platform_rules"},
        "requires_chapter": False,
        "description": "获取平台规则和违禁词",
    },
    "reader_profiles": {
        "tool": "get_writing_context",
        "params_template": {"mode": "reader_profiles"},
        "requires_chapter": False,
        "description": "获取读者画像",
    },
    "key_highlights": {
        "tool": "get_writing_context",
        "params_template": {"mode": "highlights"},
        "requires_chapter": False,
        "description": "获取作品核心亮点",
    },
    
    # ========== 全局大纲（特殊处理） ==========
    "novel_outline": {
        "tool": "_direct_service",   # 标记为直连服务，context_prefiller 特殊处理
        "params_template": {},
        "requires_chapter": False,
        "description": "获取小说全局大纲架构（outline.json + L2弧摘要 + 最近L1）",
    },
}


# ==================== 场景中文标签 ====================

SCENARIO_LABELS: Dict[str, str] = {
    # 筹备期
    "worldbuilding": "🌍 世界观演算",
    "character": "👤 角色图谱",
    "outline": "📐 大纲沙盘",
    
    # 创作期
    "unblock": "🔓 卡文破局",
    "expand": "📝 细节扩写",
    "knowledge": "🧠 知识外脑",
    "rewrite": "✍️ 重写章节",          # 🔥 新增
    "continuation": "📜 续写新章",       # 🔥 新增
    
    # 精修期
    "debug": "🐛 逻辑排查",
    "polish": "✨ 文风润色",
    "proofread": "📋 校对排版",
    
    # 支撑期
    "companion": "💝 情绪陪伴",
    "reader": "👁️ 读者视角",
    "marketing": "📢 运营物料",
}


# ==================== 上下文类别中文标签 ====================

CONTEXT_CATEGORY_LABELS: Dict[str, str] = {
    # 章节
    "novel_outline": "📐 全局大纲架构",
    "current_chapter_l1": "📖 当前章节摘要",
    "prev_chapters_l1": "📚 前文摘要",
    "latest_chapter_tail": "📝 最新章节尾部",
    "current_chapter_full": "📄 当前章节全文",
    "current_chapter_content": "📄 当前章节内容",
    "all_chapters_summary": "📚 全章节摘要",
    
    # 角色
    "character_states": "👤 角色状态（L1图）",
    "character_profiles": "👤 角色档案",
    "character_timeline": "⏱️ 角色时间线",
    "character_relationships": "🔗 角色关系网",
    "existing_characters": "👥 已有角色（L1图）",
    "world_bible_characters": "👤 World Bible 角色档案",    # 🔥 新增
    
    # 世界观
    "world_settings": "🌍 世界设定（文风/伏笔/冲突）",
    "existing_worldview": "🌍 已有世界观",
    "world_bible_worldbuilding": "🏔️ World Bible 世界设定",  # 🔥 新增
    
    # 剧情
    "plot_events": "🧩 伏笔与情节",
    "plot_summary": "📊 情节进展",
    "active_conflicts": "⚔️ 活跃矛盾冲突",
    
    # 创作
    "continuation_context": "🔗 续写上下文",
    "current_draft": "📝 当前草稿",
    "scene_context": "🎬 场景上下文",
    
    # 风格
    "author_style_guide": "🎨 作者风格指南",
    "prev_chapters_style": "🎨 前文风格",
    "author_preferences": "⚙️ 作者偏好",
    "reference_styles": "📚 参考风格",
    
    # 其他
    "novel_concept": "💡 小说概念",
    "platform_rules": "📋 平台规则",
    "reader_profiles": "👥 读者画像",
    "key_highlights": "⭐ 核心亮点",
}


# ==================== 辅助函数 ====================

def get_primary_scenario(secondary: str) -> str:
    """根据二级场景获取一级场景"""
    for primary, secondaries in SCENARIO_HIERARCHY.items():
        if secondary in secondaries:
            return primary
    return "support"  # 默认归为支撑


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

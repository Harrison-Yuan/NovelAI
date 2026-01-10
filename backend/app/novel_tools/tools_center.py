"""
工具注册中心 - 统一管理所有工具的注册和元数据

职责：
1. 定义工具元数据（描述、分类、示例）
2. 注册工具到全局 registry
3. 确保元数据和实际工具一致
"""

from typing import Dict, List, Optional
from dataclasses import dataclass, field

from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 工具元数据定义 ====================

@dataclass
class ToolMetadata:
    """工具元数据"""
    name: str
    display_name: str
    description: str
    category: str
    examples: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


# 定义所有工具的元数据（不包含函数引用，避免循环导入）
TOOL_METADATA_REGISTRY: Dict[str, ToolMetadata] = {
    # === 本地化章节层（7个）===
    "get_chapter_tree_tool": ToolMetadata(
        name="get_chapter_tree",
        display_name="获取章节树",
        description="获取章节树形结构（本地文件）",
        category="本地化章节层",
        examples=["获取当前项目的章节列表"]
    ),
    "get_chapter_content_tool": ToolMetadata(
        name="get_chapter_content",
        display_name="获取章节内容",
        description="获取指定章节的完整内容（本地文件）",
        category="本地化章节层",
        examples=["读取第一章的内容"]
    ),
    "create_chapter_tool": ToolMetadata(
        name="create_chapter",
        display_name="创建章节",
        description="创建新章节（本地文件）",
        category="本地化章节层",
        examples=["创建新的章节"]
    ),
    "update_chapter_content_tool": ToolMetadata(
        name="update_chapter_content",
        display_name="更新章节内容",
        description="更新章节内容（本地文件）",
        category="本地化章节层",
        examples=["修改第一章的内容"]
    ),
    "delete_chapter_tool": ToolMetadata(
        name="delete_chapter",
        display_name="删除章节",
        description="删除章节（本地文件）",
        category="本地化章节层",
        examples=["删除指定章节"],
        warnings=["⚠️ 删除操作不可恢复"]
    ),
    "move_chapter_tool": ToolMetadata(
        name="move_chapter",
        display_name="移动章节",
        description="移动章节位置（本地文件）",
        category="本地化章节层",
        examples=["将章节移动到新位置"]
    ),
    "generate_chapter_content_tool": ToolMetadata(
        name="generate_chapter_content",
        display_name="生成章节内容",
        description="AI生成章节内容（本地文件）",
        category="本地化章节层",
        examples=["生成新章节的内容"]
    ),
    
    # === 章节查询层（1个）===
    "get_chapter_detail": ToolMetadata(
        name="get_chapter_detail",
        display_name="获取章节详情",
        description="一站式获取章节的详细信息（摘要、事件、人物、矛盾）",
        category="章节查询层",
        examples=["查询第一章的详细信息"]
    ),
    
    # === 图查询层（4个）===
    "query_entities": ToolMetadata(
        name="query_entities",
        display_name="查询实体",
        description="查询实体（人物、地点、物品等）从知识图谱中查询结构化的实体信息",
        category="图查询层",
        examples=["查询所有人物", "查询地点信息"]
    ),
    "query_relationships": ToolMetadata(
        name="query_relationships",
        display_name="查询人物关系",
        description="查询人物之间的关系网络（KuzuDB）",
        category="图查询层",
        examples=["查询主角的人物关系"]
    ),
    "query_events": ToolMetadata(
        name="query_events",
        display_name="查询事件",
        description="查询事件信息，从知识图谱中查询事件记录",
        category="图查询层",
        examples=["查询某人参与的事件"]
    ),
    "query_graph_conflicts": ToolMetadata(
        name="query_graph_conflicts",
        display_name="查询矛盾冲突",
        description="查询矛盾/冲突信息，从知识图谱中查询矛盾记录",
        category="图查询层",
        examples=["查询主要矛盾"]
    ),
    "query_chapter_l1_data": ToolMetadata(
        name="query_chapter_l1_data",
        display_name="查询章节 L1 数据",
        description="查询章节级的 L1 图数据（实体、事件、关系、因果、冲突、状态）",
        category="图查询层",
        examples=[
            "查询第5章的所有实体",
            "查询第5章中坐山客相关的事件",
            "查询第10章的因果关系"
        ]
    ),
    
    # === 辅助层（2个）===
    "web_search_tool": ToolMetadata(
        name="web_search",
        display_name="网络搜索",
        description="搜索网络获取最新信息",
        category="辅助层",
        examples=["搜索最新的AI技术"]
    ),
    "code_interpreter_tool": ToolMetadata(
        name="code_interpreter",
        display_name="代码解释器",
        description="执行Python代码进行复杂计算",
        category="辅助层",
        examples=["执行数据分析代码"]
    ),
    
    # === 编辑器 API 层（1个）===
    "editor_api_tool": ToolMetadata(
        name="editor_api",
        display_name="编辑器 API 调用",
        description="调用编辑器 API 执行操作（创建、删除、修改章节/卷等）",
        category="编辑器 API 层",
        examples=[
            "创建第50章",
            "删除章节",
            "保存章节内容",
            "创建新卷"
        ],
        warnings=["⚠️ 直接调用后端 API，与前端使用相同逻辑"]
    ),
    
    # === 语义搜索层（1个）===
    "search_chapters_semantic": ToolMetadata(
        name="search_chapters_semantic",
        display_name="语义搜索章节",
        description="根据内容语义搜索相关章节，支持模糊查询和跨章节搜索",
        category="语义搜索层",
        examples=[
            "哪些章节涉及武者修炼",
            "罗峰突破的章节",
            "与魏文相关的章节",
            "战斗场景的章节"
        ]
    ),
    
    # === 世界观设定层（1个）===
    "query_worldbuilding_local": ToolMetadata(
        name="query_worldbuilding_local",
        display_name="查询世界观设定",
        description="查询世界观规则设定（本地），包括等级体系、势力、规则等",
        category="世界观设定层",
        examples=[
            "查询武者等级体系",
            "查询势力组织",
            "查询世界观规则"
        ]
    ),
    
    # === World Bible 上下文层（1个）===
    "get_world_bible_context": ToolMetadata(
        name="get_world_bible_context",
        display_name="获取 World Bible 上下文",
        description="获取 World Bible 续写上下文（文风、人物、伏笔、冲突）",
        category="World Bible 层",
        examples=[
            "获取续写上下文",
            "获取 World Bible 信息",
            "获取文风和人物信息"
        ]
    ),
    "generate_chapter_content_local": ToolMetadata(
        name="generate_chapter_content_local",
        display_name="生成章节内容（本地化）",
        description="流式生成章节内容，集成 World Bible 上下文",
        category="World Bible 层",
        examples=[
            "续写第10章",
            "生成新章节内容",
            "帮我写下一章"
        ]
    ),
}


# ==================== 工具注册 ====================

def register_all_tools():
    """注册所有工具到全局 registry"""
    # 延迟导入，避免循环依赖
    from app.tools.registry import get_tool_registry
    from app.tools.decorators import get_tool_from_function
    
    # 导入所有工具函数（在函数内部，避免模块级别循环导入）
    from app.novel_tools.code_interpreter_tool import code_interpreter_tool
    from app.novel_tools.web_search_tool import web_search_tool
    from app.novel_tools.agent.chapter_tools import (  # 🔥 新架构
        get_chapter_detail,
        get_chapter_tree,
        get_chapter_content,
        create_chapter,
        update_chapter_content,
        delete_chapter,
        move_chapter
    )
    from app.novel_tools.agent.graph_tools import (  # 🔥 新架构
        query_entities,
        query_relationships,
        query_events,
        query_conflicts
    )
    from app.novel_tools.agent.l1_tools import query_chapter_l1_data  # 🔥 L1 查询工具
    from app.novel_tools.agent.worldbuilding_tools import (  # 🔥 新架构
        search_worldbuilding,
        get_worldbuilding_summary
    )
    from app.novel_tools.agent.outline_tools import (  # 🔥 新架构
        get_work_outlines,
        get_all_outlines,
        get_outline_detail,
        search_outline_chapters,
        get_outline_templates,
        get_outline_template_detail
    )
    from app.novel_tools.editor_api_tool import editor_api_tool
    from app.novel_tools.agent.search_tools import search_chapters_semantic  # 🔥 新架构
    from app.tools.worldbuilding.query_tool import query_worldbuilding_local  # 🔥 本地世界观查询
    from app.novel_tools.agent.worldbible_tools import get_world_bible_context_tool  # 🔥 World Bible 上下文
    from app.novel_tools.agent.generation_tools import generate_chapter_content_local_tool  # 🔥 本地化续写
    
    registry = get_tool_registry()
    
    # 工具函数列表
    tool_functions = [
        get_chapter_tree,
        get_chapter_content,
        create_chapter,
        update_chapter_content,
        delete_chapter,
        move_chapter,
        get_chapter_detail,
        query_entities,
        query_relationships,
        query_events,
        query_conflicts,
        query_chapter_l1_data,
        search_worldbuilding,
        get_worldbuilding_summary,
        get_work_outlines,
        get_all_outlines,
        get_outline_detail,
        search_outline_chapters,
        get_outline_templates,
        get_outline_template_detail,
        web_search_tool,
        code_interpreter_tool,
        editor_api_tool,  # 🔥 新增：通用 API 调用工具
        search_chapters_semantic,  # 🔥 新增：语义搜索工具
        query_worldbuilding_local,  # 🔥 新增：本地世界观查询
        get_world_bible_context_tool,  # 🔥 新增：World Bible 上下文
        generate_chapter_content_local_tool,  # 🔥 新增：本地化续写
    ]
    
    registered_count = 0
    for func in tool_functions:
        try:
            tool = get_tool_from_function(func)
            if tool:
                registry.register(tool)
                registered_count += 1
            else:
                logger.warning(f"⚠️  工具函数 {func.__name__} 没有 @tool 装饰器，跳过")
        except Exception as e:
            logger.error(f"❌ 注册工具 {func.__name__} 失败: {e}")
    
    # 生成日志
    tool_list = get_tools_by_category()
    
    logger.info(f"🎉 已注册 {registered_count} 个核心工具")
    
    for category, tools in tool_list.items():
        logger.info(f"📋 {category}: {', '.join(tools)}")
    
    logger.info("")
    
    return registered_count


# ==================== 工具查询 ====================

def get_tool_metadata(tool_name: str) -> Optional[ToolMetadata]:
    """获取工具元数据"""
    return TOOL_METADATA_REGISTRY.get(tool_name)


def get_tools_by_category() -> Dict[str, List[str]]:
    """按类别获取工具列表"""
    result = {}
    
    for tool_name, metadata in TOOL_METADATA_REGISTRY.items():
        if metadata.category not in result:
            result[metadata.category] = []
        result[metadata.category].append(tool_name)
    
    return result


def get_all_tool_names() -> List[str]:
    """获取所有工具名称"""
    return list(TOOL_METADATA_REGISTRY.keys())

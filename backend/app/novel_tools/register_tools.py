"""
注册所有小说工具到工具注册表
遵循 Cursor 设计理念：资源无关、参数驱动、工具最小化
"""

from app.tools.registry import get_tool_registry
from app.tools.decorators import get_tool_from_function

# === 通用工具（3个核心）===
from app.novel_tools.universal_tools import (
    get_resource_list,      # 获取资源列表
    modify_resource_tool,   # 修改资源
    generate_resource_tool  # 生成资源
)

# === 兜底工具（1个）===
from app.novel_tools.code_interpreter_tool import (
    code_interpreter_tool
)

# === Cursor辅助工具（2个）- 任务管理和网络搜索 ===
from app.novel_tools.manage_tasks_tool import (
    manage_tasks_tool
)
from app.novel_tools.web_search_tool import (
    web_search_tool
)

# === 章节查询工具（1个）- 一站式章节详情 ===
from app.novel_tools.chapter_detail_tool import (
    get_chapter_detail  # 一站式章节详情
)

# === 图查询工具（1个）- KuzuDB 关系查询 ===
from app.novel_tools.graph_query_tool import (
    query_relationships  # 人物关系网络（跨章节）
)

# === 参数解析工具（3个）- 内部使用 ===
from app.novel_tools.reference_tools import (
    get_chapter_id_by_order,
    get_entity_id_by_name,
    get_current_work_context
)

from app.core.logging_config import get_logger

logger = get_logger(__name__)


def register_novel_tools():
    """注册所有小说专用工具 - 精简为核心工具"""
    registry = get_tool_registry()
    
    # === 核心工具（7个）===
    tool_functions = [
        # 通用层（3个）- 资源管理
        get_resource_list,              # 📋 获取资源列表（章节/角色/素材/大纲/世界观）
        modify_resource_tool,           # ✏️ 修改任何资源（创建/更新/删除/移动）
        generate_resource_tool,         # 🎨 生成任何内容（章节/角色/大纲/情节）
        
        # 章节查询层（1个）- 一站式章节查询
        get_chapter_detail,             # 📖 获取章节详细信息（一站式）⭐
        
        # 图查询层（1个）- 人物关系网络
        query_relationships,            # 🔗 查询关系（人物关系网）
        
        # 辅助层（2个）- 网络搜索和代码执行
        web_search_tool,                # 🔍 网络搜索（获取最新信息）
        code_interpreter_tool,          # 🔧 代码解释器
        
        # 参数解析层（3个）- 内部使用，不暴露给 LLM
        get_chapter_id_by_order,        # 🔢 解析章节引用 → chapter_id
        get_entity_id_by_name,          # 👤 解析人物名称 → entity_id
        get_current_work_context,       # 📖 获取当前作品上下文
    ]
    
    # 注册所有工具
    registered_count = 0
    for func in tool_functions:
        tool = get_tool_from_function(func)
        if tool:
            registry.register(tool)
            registered_count += 1
            logger.debug(f"✅ Registered: {tool.name}")
    
    # ✅ 使用 tool_registry 动态生成日志
    from app.novel_tools.tool_registry import generate_tool_list_for_logging
    
    tool_list = generate_tool_list_for_logging()
    
    logger.info(f"🎉 已注册 {registered_count} 个核心工具（精简优化）")
    
    for category, tools in tool_list.items():
        logger.info(f"📋 {category}: {', '.join(tools)}")
    
    logger.info(f"")
    logger.info(f"✨ 工具数量：{registered_count} 个（从16个精简到10个）")
    logger.info(f"✨ 核心理念：一个工具解决一类问题")
    logger.info(f"✨ 章节查询：统一使用 get_chapter_detail")
    logger.info(f"✨ 已移除：5个冗余工具（query_chapter_content, query_entities, query_events, query_conflicts, query_graph_conflicts）")
    return registered_count

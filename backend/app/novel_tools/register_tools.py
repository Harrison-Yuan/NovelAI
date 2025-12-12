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

# === 章节查询工具（3个）- 章节内容、矛盾查询、详细信息 ===
from app.novel_tools.chapter_query_tool import (
    query_chapter_content,
    query_conflicts
)
from app.novel_tools.chapter_detail_tool import (
    get_chapter_detail  # 新增：一站式章节详情
)

# === 图查询工具（4个）- KuzuDB 实体和关系查询 ===
from app.novel_tools.graph_query_tool import (
    query_entities,
    query_relationships,
    query_events,
    query_conflicts as query_graph_conflicts
)

# === 参数解析工具（3个）- 认知架构新增 ===
from app.novel_tools.reference_tools import (
    get_chapter_id_by_order,
    get_entity_id_by_name,
    get_current_work_context
)

from app.core.logging_config import get_logger

logger = get_logger(__name__)


def register_novel_tools():
    """注册所有小说专用工具 - 完全采用 Cursor 通用工具设计"""
    registry = get_tool_registry()
    
    # === 核心工具（16个）===
    tool_functions = [
        # 通用层（3个）- Cursor 风格的资源无关工具
        get_resource_list,              # 📋 获取资源列表（章节/角色/素材/大纲/世界观）
        modify_resource_tool,             # ✏️ 修改任何资源（创建/更新/删除/移动）
        generate_resource_tool,           # 🎨 生成任何内容（章节/角色/大纲/情节）
        
        # Cursor辅助层（2个）- 任务管理和网络搜索
        # manage_tasks_tool,               # 📋 任务管理（Cursor的todo_write）
        web_search_tool,                 # 🔍 网络搜索（获取最新信息）
        
        # 章节查询层（3个）- 章节内容、矛盾查询、详细信息
        query_chapter_content,           # 📚 查询章节内容（语义搜索）
        query_conflicts,                 # ⚔️ 查询矛盾信息（语义搜索）
        get_chapter_detail,              # 📖 获取章节详细信息（一站式）
        
        # 图查询层（4个）- KuzuDB 实体和关系查询
        query_entities,                  # 👥 查询实体（人物/地点/物品）
        query_relationships,             # 🔗 查询关系（人物关系网）
        query_events,                    # 📅 查询事件（情节事件）
        query_graph_conflicts,           # ⚔️ 查询矛盾（图数据库）
        
        # 参数解析层（3个）- 认知架构新增
        get_chapter_id_by_order,         # 🔢 解析章节引用 → chapter_id
        get_entity_id_by_name,           # 👤 解析人物名称 → entity_id
        get_current_work_context,        # 📖 获取当前作品上下文
        
        # 兜底工具（1个）- 复杂数据处理
        code_interpreter_tool,           # 🔧 代码解释器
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
    
    logger.info(f"🎉 已注册 {registered_count} 个核心工具（精简优化后）")
    
    for category, tools in tool_list.items():
        logger.info(f"📋 {category}: {', '.join(tools)}")
    
    logger.info(f"")
    logger.info(f"✨ 工具数量：{registered_count} 个精简工具")
    logger.info(f"✨ 核心理念：资源无关、参数驱动、高度灵活")
    logger.info(f"✨ 数据来源：KuzuDB（结构化）+ FAISS（语义）")
    logger.info(f"✨ 已删除：6个无意义工具（分析层3个、理解层2个、访问层1个）")
    return registered_count

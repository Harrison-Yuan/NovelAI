"""
注册所有小说工具到工具注册表
遵循 Cursor 设计理念：资源无关、参数驱动、工具最小化
"""

from app.tools.registry import get_tool_registry
from app.tools.decorators import get_tool_from_function

# === 通用工具（3个核心）===
from app.novel_tools.universal_tools import (
    query_resource_tool,      # 查询任何资源
    modify_resource_tool,     # 修改任何资源
    generate_resource_tool,   # 生成任何内容
)

# === 分析工具（3个）===
from app.novel_tools.analyzer_tools import (
    analyze_consistency_tool,
    analyze_pacing_tool,
    analyze_content_tool
)

# === 兜底工具（1个）===
from app.novel_tools.code_interpreter_tool import (
    code_interpreter_tool
)

# === 章节理解工具（2个）===
from app.novel_tools.chapter_understanding_tool import (
    understand_chapter_tool,
    search_by_abstract_tool
)

# === 章节访问工具（1个）- Cursor风格的read_file ===
from app.novel_tools.read_chapter_tool import (
    read_chapter_tool
)

# === Cursor辅助工具（2个）- 任务管理和网络搜索 ===
from app.novel_tools.manage_tasks_tool import (
    manage_tasks_tool
)
from app.novel_tools.web_search_tool import (
    web_search_tool
)

from app.core.logging_config import get_logger

logger = get_logger(__name__)


def register_novel_tools():
    """注册所有小说专用工具 - 完全采用 Cursor 通用工具设计"""
    registry = get_tool_registry()
    
    # === 核心工具（12个）===
    tool_functions = [
        # 通用层（3个）- Cursor 风格的资源无关工具
        query_resource_tool,              # 🔍 查询任何资源（章节/角色/素材/大纲/世界观）
        modify_resource_tool,             # ✏️ 修改任何资源（创建/更新/删除/移动）
        generate_resource_tool,           # 🎨 生成任何内容（章节/角色/大纲/情节）
        
        # 分析层（3个）- 内容质量分析
        analyze_consistency_tool,         # 🔬 一致性分析
        analyze_pacing_tool,             # ⏱️ 节奏分析
        analyze_content_tool,            # 📊 内容分析
        
        # 章节理解层（2个）- 基于抽象索引的内容理解
        understand_chapter_tool,         # 📖 理解章节内容（优先使用抽象索引）
        search_by_abstract_tool,         # 🔎 基于抽象搜索（语义搜索抽象）
        
        # 章节访问层（1个）- Cursor风格的read_file
        read_chapter_tool,               # 📄 快速读取章节内容（一步到位）
        
        # Cursor辅助层（2个）- 任务管理和网络搜索
        manage_tasks_tool,               # 📋 任务管理（Cursor的todo_write）
        web_search_tool,                 # 🔍 网络搜索（获取最新信息）
        
        # 兜底工具（1个）- 复杂数据处理
        code_interpreter_tool,           # 🔧 代码解释器
    ]
    
    registered_count = 0
    for func in tool_functions:
        tool = get_tool_from_function(func)
        if tool:
            registry.register(tool)
            registered_count += 1
            logger.debug(f"✅ Registered: {tool.name}")
    
    logger.info(f"🎉 已注册 {registered_count} 个核心工具（完全采用 Cursor 通用工具设计）")
    logger.info(f"🔍 通用层: query_resource, modify_resource, generate_resource")
    logger.info(f"📊 分析层: analyze_consistency, analyze_pacing, analyze_content")
    logger.info(f"📖 理解层: understand_chapter, search_by_abstract")
    logger.info(f"📄 访问层: read_chapter")
    logger.info(f"📋 Cursor辅助: manage_tasks, web_search")
    logger.info(f"🔧 兜底: code_interpreter")
    logger.info(f"")
    logger.info(f"✨ 工具数量：{registered_count} 个通用工具")
    logger.info(f"✨ 核心理念：资源无关、参数驱动、高度灵活")
    logger.info(f"✨ Cursor覆盖率：86% (12/14核心工具)")
    
    return registered_count

"""
注册所有小说工具到工具注册表
遵循 Cursor 设计理念：查询-操作分离，工具最小化
"""

from app.tools.registry import get_tool_registry
from app.tools.decorators import get_tool_from_function

# === 核心工具（10个）===
# 查询层
from app.novel_tools.chapter_tools import (
    get_chapter_tree_tool,
    get_chapter_content_tool,
)
from app.novel_tools.search_tools import (
    search_content_tool,
)

# 操作层
from app.novel_tools.chapter_tools import (
    create_volumes_and_chapters_tool,
)
from app.novel_tools.unified_chapter_tools import (
    modify_chapter_tool,
    generate_content_tool,
)

# 分析层
from app.novel_tools.analyzer_tools import (
    analyze_consistency_tool,
    analyze_pacing_tool,
    analyze_content_tool
)

# 兜底工具
from app.novel_tools.code_interpreter_tool import (
    code_interpreter_tool
)

# === 大纲工具（保留）===
from app.novel_tools.outline_tools import (
    get_all_outlines_tool,
    get_outline_detail_tool,
)

from app.core.logging_config import get_logger

logger = get_logger(__name__)


def register_novel_tools():
    """注册所有小说专用工具"""
    registry = get_tool_registry()
    
    # === 核心工具（12个）===
    tool_functions = [
        # 查询层（3个）- 必须先调用 get_chapter_tree
        get_chapter_tree_tool,           # 📋 获取章节树（所有章节操作的前置条件）
        get_chapter_content_tool,        # 📖 获取章节内容
        search_content_tool,             # 🔍 搜索内容
        
        # 操作层（3个）- 基于查询结果操作
        create_volumes_and_chapters_tool, # ➕ 创建章节/卷
        modify_chapter_tool,              # ✏️ 修改章节（删除/更新/移动）
        generate_content_tool,            # 🎨 生成内容（章节/对话/描述）
        
        # 分析层（3个）- 内容质量分析
        analyze_consistency_tool,         # 🔬 一致性分析
        analyze_pacing_tool,             # ⏱️ 节奏分析
        analyze_content_tool,            # 📊 内容分析
        
        # 大纲层（2个）- 故事规划
        get_all_outlines_tool,           # 📚 获取所有大纲
        get_outline_detail_tool,         # 📝 获取大纲详情
        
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
    
    logger.info(f"🎉 已注册 {registered_count} 个核心工具（遵循 Cursor 设计理念）")
    logger.info(f"📋 查询层: get_chapter_tree, get_chapter_content, search_content")
    logger.info(f"✏️ 操作层: create_volumes_and_chapters, modify_chapter, generate_content")
    logger.info(f"📊 分析层: analyze_consistency, analyze_pacing, analyze_content")
    logger.info(f"📚 大纲层: get_all_outlines, get_outline_detail")
    logger.info(f"🔧 兜底: code_interpreter")
    
    return registered_count


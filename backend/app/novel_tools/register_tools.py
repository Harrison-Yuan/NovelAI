"""
注册所有小说工具到工具注册表
"""

from app.tools.registry import get_tool_registry
from app.tools.decorators import get_tool_from_function
from app.novel_tools.editor_tools import (
    edit_text_tool,
    insert_text_tool,
    replace_text_tool,
    delete_text_tool
)
from app.novel_tools.generator_tools import (
    generate_dialogue_tool,
    generate_chapter_tool,
    generate_description_tool,
    generate_content_tool
)
from app.novel_tools.analyzer_tools import (
    analyze_consistency_tool,
    analyze_pacing_tool,
    analyze_content_tool
)
from app.novel_tools.chapter_tools import (
    get_chapter_tree_tool,
    get_chapter_content_tool,
    create_volume_tool,
    create_chapter_tool,
    create_volumes_and_chapters_tool,
    delete_volumes_and_chapters_tool,
    delete_chapter_tool,
    update_chapter_content_tool
)
from app.novel_tools.content_generator import (
    generate_chapter_content_tool
)
from app.novel_tools.code_interpreter_tool import (
    code_interpreter_tool
)
from app.novel_tools.search_tools import (
    search_content_tool,
    search_chapters_by_keyword_tool
)
from app.novel_tools.reindex_tools import (
    reindex_all_chapters_tool
)
from app.novel_tools.faiss_migration_tool import (
    migrate_to_faiss_tool
)
from app.novel_tools.outline_tools import (
    get_all_outlines_tool,
    get_work_outlines_tool,
    get_outline_detail_tool,
    search_outline_chapters_tool,
    get_outline_templates_tool
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def register_novel_tools():
    """注册所有小说专用工具"""
    registry = get_tool_registry()
    
    # 所有工具函数
    tool_functions = [
        # 编辑工具
        edit_text_tool,
        insert_text_tool,
        replace_text_tool,
        delete_text_tool,
        # 生成工具
        generate_dialogue_tool,
        generate_chapter_tool,
        generate_description_tool,
        generate_content_tool,
        # 分析工具
        analyze_consistency_tool,
        analyze_pacing_tool,
        analyze_content_tool,
        # 章节管理工具
        get_chapter_tree_tool,
        get_chapter_content_tool,
        create_volume_tool,
        create_chapter_tool,
        create_volumes_and_chapters_tool,
        delete_volumes_and_chapters_tool,
        delete_chapter_tool,
        update_chapter_content_tool,
        # 内容生成工具
        generate_chapter_content_tool,
        # 系统工具
        code_interpreter_tool,
        # 搜索工具
        search_content_tool,
        search_chapters_by_keyword_tool,
        # 维护工具
        reindex_all_chapters_tool,
        migrate_to_faiss_tool,
        # 大纲工具
        get_all_outlines_tool,
        get_work_outlines_tool,
        get_outline_detail_tool,
        search_outline_chapters_tool,
        get_outline_templates_tool,
    ]
    
    registered_count = 0
    for func in tool_functions:
        tool = get_tool_from_function(func)
        if tool:
            registry.register(tool)
            registered_count += 1
            logger.debug(f"Registered tool: {tool.name}")
    
    logger.info(f"Registered {registered_count} novel tools")
    return registered_count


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
    # === 本地化章节层（6个）===
    "get_chapter_tree": ToolMetadata(
        name="get_chapter_tree",
        display_name="获取章节树",
        description="获取章节树形结构（本地文件）",
        category="本地化章节层",
        examples=["获取当前项目的章节列表"]
    ),
    "get_chapter_content": ToolMetadata(
        name="get_chapter_content",
        display_name="获取章节内容",
        description="获取指定章节的完整内容（本地文件）",
        category="本地化章节层",
        examples=["读取第一章的内容"]
    ),
    "create_chapter": ToolMetadata(
        name="create_chapter",
        display_name="创建章节",
        description="创建新章节（本地文件）",
        category="本地化章节层",
        examples=["创建新的章节"]
    ),
    "update_chapter_content": ToolMetadata(
        name="update_chapter_content",
        display_name="更新章节内容",
        description="更新章节内容（本地文件）",
        category="本地化章节层",
        examples=["修改第一章的内容"]
    ),
    "delete_chapter": ToolMetadata(
        name="delete_chapter",
        display_name="删除章节",
        description="删除章节（本地文件）",
        category="本地化章节层",
        examples=["删除指定章节"],
        warnings=["⚠️ 删除操作不可恢复"]
    ),
    "move_chapter": ToolMetadata(
        name="move_chapter",
        display_name="移动章节",
        description="移动章节位置（本地文件）",
        category="本地化章节层",
        examples=["将章节移动到新位置"]
    ),
    
    # === 章节查询层（1个）===
    "get_chapter_summary": ToolMetadata(
        name="get_chapter_summary",
        display_name="获取章节摘要",
        description="获取章节摘要信息",
        category="章节查询层",
        examples=["查询第一章的摘要"]
    ),
    
    # === 图查询层（5个）===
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
    "query_conflicts": ToolMetadata(
        name="query_conflicts",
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
    
    # === 统一工具层（3个）===
    "query_graph": ToolMetadata(
        name="query_graph",
        display_name="统一图查询",
        description="统一图查询入口：查询实体、事件、关系、冲突。通过 query_type 参数选择查询类型",
        category="统一工具层",
        examples=[
            "query_graph(query_type='entities', name='罗峰')",
            "query_graph(query_type='events', name='罗峰')",
            "query_graph(query_type='relationships', name='罗峰')"
        ]
    ),
    "get_chapter": ToolMetadata(
        name="get_chapter",
        display_name="统一章节获取",
        description="统一章节获取工具：获取章节内容、详情或尾部。通过 mode 参数选择获取方式",
        category="统一工具层",
        examples=[
            "get_chapter(chapter_order=1, mode='detail')",
            "get_chapter(chapter_order=10, mode='tail')"
        ]
    ),
    "edit_chapter": ToolMetadata(
        name="edit_chapter",
        display_name="统一章节编辑",
        description="统一章节编辑工具：创建、更新、删除或移动章节。通过 action 参数选择操作",
        category="统一工具层",
        examples=[
            "edit_chapter(action='create', title='新章节')",
            "edit_chapter(action='update', chapter_id='chapter_001', content='...')"
        ]
    ),
    
    # === 辅助层（2个）===
    "web_search": ToolMetadata(
        name="web_search",
        display_name="网络搜索",
        description="搜索网络获取最新信息",
        category="辅助层",
        examples=["搜索最新的AI技术"]
    ),
    "code_interpreter": ToolMetadata(
        name="code_interpreter",
        display_name="代码解释器",
        description="执行Python代码进行复杂计算",
        category="辅助层",
        examples=["执行数据分析代码"]
    ),
    
    # === 编辑器 API 层（1个）===
    "editor_api": ToolMetadata(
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
    
    # === World Bible 层（2个）===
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
    
    # === Dynamic Context Discovery 层（2个）===
    "search_chat_history": ToolMetadata(
        name="search_chat_history",
        display_name="搜索对话历史",
        description="搜索对话历史文件，恢复压缩时丢失的细节",
        category="Context Discovery 层",
        examples=[
            "搜索用户之前提到的要求",
            "查找上次讨论的方案",
            "回忆之前的对话内容"
        ]
    ),
    "read_chat_history": ToolMetadata(
        name="read_chat_history",
        display_name="读取对话历史",
        description="读取对话历史文件的指定部分",
        category="Context Discovery 层",
        examples=[
            "查看完整对话上下文",
            "读取历史文件"
        ]
    ),
    "get_tool_description": ToolMetadata(
        name="get_tool_description",
        display_name="获取工具描述",
        description="按需获取工具的详细描述和示例",
        category="Context Discovery 层",
        examples=[
            "了解 query_entities 的用法",
            "查看工具说明"
        ]
    ),
    "list_tools_by_category": ToolMetadata(
        name="list_tools_by_category",
        display_name="按类别列出工具",
        description="列出指定类别的所有工具",
        category="Context Discovery 层",
        examples=[
            "查看 World Bible 层有哪些工具",
            "列出所有工具类别"
        ]
    ),
    "search_memory_bank": ToolMetadata(
        name="search_memory_bank",
        display_name="搜索 Memory-bank",
        description="搜索 memory-bank 规则库",
        category="Context Discovery 层",
        examples=[
            "搜索项目规则",
            "查找工作流程"
        ]
    ),
    "read_memory_bank": ToolMetadata(
        name="read_memory_bank",
        display_name="读取 Memory-bank",
        description="读取 memory-bank 规则文件",
        category="Context Discovery 层",
        examples=[
            "读取 @agent-rules.md",
            "查看工作流详情"
        ]
    ),
    "list_memory_bank_files": ToolMetadata(
        name="list_memory_bank_files",
        display_name="列出 Memory-bank 文件",
        description="列出 memory-bank 中的所有文件",
        category="Context Discovery 层",
        examples=[
            "查看所有规则文件",
            "列出工作流文件"
        ]
    ),
    "read_tool_output": ToolMetadata(
        name="read_tool_output",
        display_name="读取工具输出",
        description="读取工具输出文件，用于获取大响应的完整内容",
        category="Context Discovery 层",
        examples=[
            "读取 query_entities 的完整结果",
            "查看工具输出文件"
        ]
    ),
    "list_tool_outputs": ToolMetadata(
        name="list_tool_outputs",
        display_name="列出工具输出",
        description="列出最近的工具输出文件",
        category="Context Discovery 层",
        examples=[
            "查看有哪些工具输出"
        ]
    ),
    
    # === Validation 层（1个）===
    "check_consistency": ToolMetadata(
        name="check_consistency",
        display_name="检查一致性",
        description="检查内容与已有设定的一致性（角色、物品、能力、时间线）",
        category="Validation 层",
        examples=[
            "检查这段内容是否有设定冲突",
            "验证角色描写的一致性",
            "检查第20章的时间线"
        ]
    ),
    
    # === 章节版本层（2个）===
    "write_chapter": ToolMetadata(
        name="write_chapter",
        display_name="写入章节",
        description="写入章节内容到文件，自动备份旧版本。文件不存在时自动创建",
        category="章节版本层",
        examples=["写入第202章", "保存生成的章节内容"]
    ),
    "rollback_chapter": ToolMetadata(
        name="rollback_chapter",
        display_name="回滚章节",
        description="将章节回滚到历史版本",
        category="章节版本层",
        examples=["撤销上次修改", "回滚到第3个版本"]
    ),
    
    # === 续写上下文层（2个）===
    "get_continuation_context": ToolMetadata(
        name="get_continuation_context",
        display_name="获取续写上下文",
        description="一站式获取续写所需上下文（L1摘要 + 前文衔接）",
        category="续写上下文层",
        examples=[
            "获取续写第201章的上下文"
        ]
    ),
    "get_chapter_tail": ToolMetadata(
        name="get_chapter_tail",
        display_name="获取章节尾部",
        description="获取指定章节最后N字符用于文字衔接",
        category="续写上下文层",
        examples=[
            "获取第200章最后500字"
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
    from app.novel_tools.agent.chapter_tools import (
        get_chapter_summary,
        get_chapter_tree,
        get_chapter_content,
        create_chapter,
        update_chapter_content,
        delete_chapter,
        move_chapter,
        get_chapter,        # 统一工具
        edit_chapter        # 统一工具
    )
    from app.novel_tools.agent.graph_tools import (
        query_entities,
        query_relationships,
        query_events,
        query_conflicts,
        query_graph         # 统一工具
    )
    from app.novel_tools.agent.l1_tools import query_chapter_l1_data
    from app.novel_tools.editor_api_tool import editor_api_tool
    from app.novel_tools.agent.search_tools import search_chapters_semantic
    from app.novel_tools.agent.worldbible_tools import get_world_bible_context_tool
    from app.novel_tools.agent.generation_tools import generate_chapter_content_local_tool
    # 旧工具保留导入（供统一工具内部调用），但不注册
    from app.novel_tools.agent.history_tools import search_chat_history_tool, read_chat_history_tool
    from app.novel_tools.agent.discovery_tools import get_tool_description_tool, list_tools_by_category_tool, discover_tools_tool
    from app.novel_tools.agent.memorybank_tools import search_memory_bank_tool, read_memory_bank_tool, list_memory_bank_files_tool, search_context_tool
    from app.novel_tools.agent.output_tools import read_tool_output_tool, list_tool_outputs_tool
    from app.novel_tools.agent.consistency_tools import check_consistency_tool
    from app.novel_tools.agent.context_tools import get_continuation_context_tool, get_chapter_tail_tool, get_writing_context_tool
    from app.tools.chapter.chapter_tools import register_chapter_tools
    
    registry = get_tool_registry()
    
    # 🔥 注册章节版本写入工具（独立注册，非 @tool 装饰器）
    register_chapter_tools()
    
    # 🔥 最终精简工具列表（9个）
    # 原则：统一工具优先，独立核心功能保留
    tool_functions = [
        # === 统一工具层（6个统一入口）===
        query_graph,                # 统一查询: entities/events/relationships/conflicts/l1/semantic/auto
        get_chapter,                # 统一章节: detail/content/tail/tree
        edit_chapter,               # 统一编辑: create/update/delete/move/generate
        search_context_tool,        # 统一上下文搜索: memory_bank/history/tool_output
        discover_tools_tool,        # 统一工具发现: describe/list
        get_writing_context_tool,   # 统一写作上下文: all/continuation/worldbible
        
        # === 独立核心功能（3个不可合并）===
        web_search_tool,            # 网络搜索
        code_interpreter_tool,      # 代码执行
        check_consistency_tool,     # 一致性检查
        
        # 以下工具已被合并到统一工具：
        # - get_chapter_tree → get_chapter(mode='tree')
        # - get_continuation_context → get_writing_context(mode='continuation')
        # - get_world_bible_context → get_writing_context(mode='worldbible')
        # - generate_chapter_content_local → edit_chapter(action='generate')
        # - smart_search → query_graph(query_type='auto') ← Phase 3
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

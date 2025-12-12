"""
工具元数据注册中心
所有工具的名称、描述、参数在此集中定义
"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field


@dataclass
class ToolMetadata:
    """工具元数据"""
    name: str
    display_name: str
    description: str
    category: str  # "通用层", "图查询层", "章节查询层", "辅助层"
    examples: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


# ==================== 通用层 ====================

GET_RESOURCE_LIST = ToolMetadata(
    name="get_resource_list",
    display_name="获取资源列表",
    description="""获取资源列表 - 查询章节列表、角色列表、大纲等基础信息。

**重要**：此工具只返回列表和基本信息，不返回详细内容！

**支持的资源类型**：
- chapters: 章节和卷的树形结构（列表）
- characters: 角色列表
- outlines: 大纲模板列表
- materials: 素材列表
- worldbuilding: 世界观设定""",
    category="通用层",
    examples=[
        "get_resource_list(resource_type='chapters', work_id='abc123')",
        "get_resource_list(resource_type='characters', work_id='abc123')"
    ],
    warnings=[
        "❌ 不返回章节详细内容 → 使用 query_chapter_content",
        "❌ 不返回关系、事件、矛盾 → 使用 KuzuDB 工具"
    ]
)

MODIFY_RESOURCE = ToolMetadata(
    name="modify_resource",
    display_name="修改资源",
    description="""创建/更新/删除资源

**支持的操作**：
- create: 创建新资源
- update: 更新现有资源
- delete: 删除资源
- move: 移动资源""",
    category="通用层",
    examples=[
        "modify_resource(action='create', resource_type='chapter', ...)",
        "modify_resource(action='update', resource_type='character', ...)"
    ]
)

GENERATE_RESOURCE = ToolMetadata(
    name="generate_resource",
    display_name="生成内容",
    description="""AI生成内容

**支持的内容类型**：
- chapter: 章节内容
- character: 角色设定
- outline: 大纲
- dialogue: 对话""",
    category="通用层",
    examples=[
        "generate_resource(content_type='chapter', ...)",
        "generate_resource(content_type='dialogue', ...)"
    ]
)


# ==================== 图查询层 (KuzuDB) ====================

QUERY_ENTITIES = ToolMetadata(
    name="query_entities",
    display_name="查询实体",
    description="""查询实体（人物/地点/物品）

从 KuzuDB 图数据库查询结构化的实体信息""",
    category="图查询层",
    examples=[
        "query_entities(work_id='abc', entity_type='Person')",
        "query_entities(work_id='abc', entity_name='罗峰')"
    ]
)

QUERY_RELATIONSHIPS = ToolMetadata(
    name="query_relationships",
    display_name="查询关系",
    description="""查询人物关系

从 KuzuDB 图数据库查询人物之间的关系网络""",
    category="图查询层",
    examples=[
        "query_relationships(work_id='abc', person_name='罗峰')"
    ],
    warnings=[
        "⚠️ 不要使用 get_resource_list 查询关系"
    ]
)

QUERY_EVENTS = ToolMetadata(
    name="query_events",
    display_name="查询事件",
    description="""查询事件

从 KuzuDB 图数据库查询情节事件""",
    category="图查询层",
    examples=[
        "query_events(work_id='abc', chapter_id='ch1')",
        "query_events(work_id='abc', participant='罗峰')"
    ]
)

QUERY_GRAPH_CONFLICTS = ToolMetadata(
    name="query_graph_conflicts",
    display_name="查询矛盾（图数据库）",
    description="""查询矛盾（图数据库）

从 KuzuDB 图数据库查询矛盾信息""",
    category="图查询层",
    examples=[
        "query_graph_conflicts(work_id='abc')",
        "query_graph_conflicts(work_id='abc', conflict_type='人物冲突')"
    ]
)


# ==================== 章节查询层 (FAISS) ====================

QUERY_CHAPTER_CONTENT = ToolMetadata(
    name="query_chapter_content",
    display_name="查询章节内容",
    description="""查询章节摘要（FAISS语义搜索）

使用语义搜索查询章节的摘要信息，包括事件、人物、矛盾等""",
    category="章节查询层",
    examples=[
        "query_chapter_content(query='第一章的主要内容', work_id='abc', top_k=1)",
        "query_chapter_content(query='主角的成长', work_id='abc', top_k=5)"
    ],
    warnings=[
        "✅ 用于'第X章讲了什么'这类问题",
        "✅ 返回章节摘要，不是完整原文"
    ]
)

QUERY_CONFLICTS = ToolMetadata(
    name="query_conflicts",
    display_name="查询矛盾（语义搜索）",
    description="""查询矛盾（FAISS语义搜索）

使用语义搜索查询矛盾信息""",
    category="章节查询层",
    examples=[
        "query_conflicts(query='有哪些矛盾', work_id='abc')",
        "query_conflicts(query='人物冲突', work_id='abc')"
    ]
)


# ==================== 辅助层 ====================

MANAGE_TASKS = ToolMetadata(
    name="manage_tasks",
    display_name="任务管理",
    description="""任务管理工具

类似 Cursor 的 todo_write，用于管理待办任务""",
    category="辅助层",
    examples=[
        "manage_tasks(action='add', task='完成第一章')",
        "manage_tasks(action='list')"
    ]
)

WEB_SEARCH = ToolMetadata(
    name="web_search",
    display_name="网络搜索",
    description="""网络搜索工具

获取最新信息""",
    category="辅助层",
    examples=[
        "web_search(query='最新的AI技术')"
    ]
)

CODE_INTERPRETER = ToolMetadata(
    name="code_interpreter",
    display_name="代码解释器",
    description="""代码解释器

执行 Python 代码，用于复杂计算和数据处理""",
    category="辅助层",
    examples=[
        "code_interpreter(code='print(1+1)')"
    ]
)


# ==================== 工具注册表 ====================
# 工具注册表（元数据）
TOOL_REGISTRY: Dict[str, ToolMetadata] = {
    # 通用层
    "get_resource_list": GET_RESOURCE_LIST,
    "modify_resource": MODIFY_RESOURCE,
    "generate_resource": GENERATE_RESOURCE,
    
    # 图查询层
    "query_entities": QUERY_ENTITIES,
    "query_relationships": QUERY_RELATIONSHIPS,
    "query_events": QUERY_EVENTS,
    "query_graph_conflicts": QUERY_GRAPH_CONFLICTS,
    
    # 章节查询层
    "query_chapter_content": QUERY_CHAPTER_CONTENT,
    "query_conflicts": QUERY_CONFLICTS,
    
    # 参数解析层（🔥 新增）
    "get_chapter_id_by_order": ToolMetadata(
        name="get_chapter_id_by_order",
        display_name="解析章节引用",
        description="根据章节引用（如'第一章'）获取 chapter_id",
        category="参数解析层",
        examples=["get_chapter_id_by_order(chapter_reference='第一章', work_id='abc123')"]
    ),
    "get_entity_id_by_name": ToolMetadata(
        name="get_entity_id_by_name",
        display_name="解析实体名称",
        description="根据实体名称获取 entity_id",
        category="参数解析层",
        examples=["get_entity_id_by_name(entity_name='张三', work_id='abc123')"]
    ),
    "get_current_work_context": ToolMetadata(
        name="get_current_work_context",
        display_name="获取当前作品上下文",
        description="获取当前作品的 work_id 和基本信息",
        category="参数解析层",
        examples=["get_current_work_context()"]
    ),
    
    # 辅助层
    # "manage_tasks": MANAGE_TASKS,  # 🔥 已禁用
    "web_search": WEB_SEARCH,
    "code_interpreter": CODE_INTERPRETER,
}


def get_tool_metadata(tool_name: str) -> Optional[ToolMetadata]:
    """获取工具元数据"""
    return TOOL_REGISTRY.get(tool_name)


def get_tools_by_category(category: str) -> List[ToolMetadata]:
    """按类别获取工具"""
    return [tool for tool in TOOL_REGISTRY.values() if tool.category == category]


def get_all_tool_names() -> List[str]:
    """获取所有工具名称"""
    return list(TOOL_REGISTRY.keys())


def generate_tool_description_for_prompt() -> str:
    """为 System Prompt 生成工具说明"""
    lines = []
    
    categories = ["通用层", "图查询层", "章节查询层", "参数解析层", "辅助层"]
    
    for category in categories:
        tools = get_tools_by_category(category)
        if not tools:
            continue
        
        lines.append(f"\n## {category}\n")
        
        for tool in tools:
            lines.append(f"**{tool.name}**: {tool.display_name}")
            lines.append("```")
            lines.append(tool.description)
            
            if tool.examples:
                lines.append("\n**示例**:")
                for example in tool.examples:
                    lines.append(f"- {example}")
            
            if tool.warnings:
                lines.append("\n**注意**:")
                for warning in tool.warnings:
                    lines.append(f"- {warning}")
            
            lines.append("```\n")
    
    return "\n".join(lines)


def generate_tool_list_for_logging() -> Dict[str, List[str]]:
    """为日志生成工具列表（按类别分组）"""
    result = {}
    
    for category in ["通用层", "图查询层", "章节查询层", "辅助层"]:
        tools = get_tools_by_category(category)
        result[category] = [tool.name for tool in tools]
    
    return result

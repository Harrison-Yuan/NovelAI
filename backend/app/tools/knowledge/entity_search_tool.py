"""实体/事件语义搜索工具 - 基于 L1 结构化数据的细粒度检索

与 search_chapters_semantic（整章粗粒度）互补：
- 本工具搜索 events、entities、relations 级别
- 适合 "张三的实力变化"、"某某事件的起因" 等精确查询
"""

from app.services.project.project_context import project_context
from app.tools.base import Tool, ToolParameter, ToolResult, ToolCategory, ParameterType
from app.core.logging_config import get_logger
from app.services.search.search_common import SearchError

logger = get_logger(__name__)


async def search_entities_events(
    query: str,
    search_type: str = "all",
    limit: int = 10,
    **kwargs
) -> ToolResult:
    """搜索实体/事件（Agent工具接口）

    从 L1 提取的结构化数据中搜索：
    - event: 章节事件摘要
    - entity: 角色/物品/地点
    - relation: 人物关系

    Args:
        query: 搜索内容
        search_type: 类型过滤 ('event'|'entity'|'relation'|'all')
        limit: 返回数量

    Returns:
        ToolResult
    """
    try:
        if not query:
            return ToolResult(success=False, error="搜索查询不能为空")

        if not project_context.is_project_open():
            return ToolResult(success=False, error="当前没有打开任何项目")

        project_path = project_context.get_project_path()

        from app.services.search.l1_entity_vector_store import get_l1_entity_store

        store = await get_l1_entity_store(project_path)
        if not store:
            return ToolResult(
                success=False,
                error="L1 实体索引未初始化，请先生成 L1 索引。"
            )

        results = await store.search(
            query=query,
            search_type=search_type,
            limit=limit,
            score_threshold=0.3,
        )

        if not results:
            return ToolResult(
                success=True,
                data={"results": [], "total": 0},
                message=f"未找到与「{query}」相关的实体/事件"
            )

        message = _format_entity_results(query, results, project_path)

        return ToolResult(
            success=True,
            data={
                "results": results,
                "total": len(results),
            },
            message=message,
        )

    except SearchError as e:
        # 环境失败（嵌入服务不可用/查询非法）明确返回，不伪装成"无结果"
        logger.error(f"实体搜索环境失败 [{e.code.value}]: {e}")
        return ToolResult(
            success=False,
            error=f"实体搜索暂不可用 [{e.code.value}]，请检查嵌入服务配置",
        )
    except Exception as e:
        logger.error(f"❌ 实体搜索失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"实体搜索失败: {str(e)}")


def _format_entity_results(query: str, results: list, project_path) -> str:
    """格式化搜索结果为 Markdown

    章节标签从章节索引现算：索引里存的是不可变的 chapter_no，
    而"第几章"是读取顺序（chapters.json 数组位置）——那是派生值，
    烘进索引就等着漂移。
    """
    lines = [f"## 实体/事件搜索: {query}", ""]

    type_label = {
        "event": "📖 事件",
        "entity": "👤 实体",
        "relation": "🔗 关系",
    }

    from app.novel_services.chapter_utils import get_chapter

    for i, r in enumerate(results, 1):
        label = type_label.get(r["entry_type"], "📌")
        chapter = _chapter_label(get_chapter(project_path, r["chapter_no"]))
        lines.append(f"{i}. {label} {r['text']}")
        lines.append(f"   - 相关度: {r['score']:.2f} | {chapter}")
        lines.append("")

    return "\n".join(lines)


def _chapter_label(entry) -> str:
    """章节条目的显示标签；章节已删除时如实说明"""
    if entry is None:
        return "章节已删除"
    return entry.display_label


search_entities_events_tool = Tool(
    name="search_entities_events",
    description="搜索角色的详细信息、具体事件、人物关系等结构化数据。适合查询人物、事件、关系。",
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="query", type=ParameterType.STRING,
                      description="搜索内容", required=True),
        ToolParameter(name="search_type", type=ParameterType.STRING,
                      description="类型过滤（event/entity/relation/all）", required=False,
                      enum=["event", "entity", "relation", "all"]),
        ToolParameter(name="limit", type=ParameterType.INTEGER,
                      description="返回数量，默认 10", required=False),
    ],
    function=search_entities_events,
)

"""L1 图数据查询工具"""

import json
from typing import Optional
from pathlib import Path
from app.services.project.project_context import project_context
from app.tools.base import ToolResult
from app.tools.decorators import tool
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="query_chapter_l1_data",
    description="查询章节的 L1 图数据（实体、事件、关系、因果、冲突、状态）"
)
async def query_chapter_l1_data(
    chapter_id: Optional[str] = None,
    chapter_order: Optional[int] = None,
    data_type: Optional[str] = None,
    filter_name: Optional[str] = None,
    limit: int = 20,
    **kwargs
) -> ToolResult:
    """查询章节的 L1 图数据
    
    Args:
        chapter_id: 章节 ID（如 chapter_0001）
        chapter_order: 章节序号（如 1, 201），会自动转换为 chapter_id
        data_type: 数据类型（可选）
            - entities: 实体（人物、地点、物品）
            - events: 事件
            - relationships: 关系
            - causality: 因果关系
            - conflicts: 冲突
            - states: 状态变化
        filter_name: 过滤名称（模糊匹配）
        limit: 返回数量限制
        **kwargs: 其他参数
        
    Returns:
        ToolResult 对象
    """
    try:
        # 1. 获取项目路径
        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(
                success=False,
                error="未打开项目，无法查询 L1 数据"
            )
        
        # 🔥 2. 处理 chapter_order → chapter_id 转换
        if chapter_id is None and chapter_order is not None:
            from app.novel_services.chapter_utils import get_chapter_by_order
            chapter_info = get_chapter_by_order(project_path, chapter_order)
            if chapter_info:
                chapter_id = chapter_info.get("chapter_id")
                logger.info(f"🔄 章节序号 {chapter_order} → {chapter_id}")
            else:
                return ToolResult(
                    success=False,
                    error=f"章节序号 {chapter_order} 在映射表中不存在"
                )
        
        # 🔥 检查 chapter_id 是否有效
        if not chapter_id:
            return ToolResult(
                success=False,
                error="必须提供 chapter_id 或 chapter_order 参数"
            )
        
        # 3. 读取 L1 JSON 文件
        # 🔥 使用 StorageConfig 获取路径
        from app.services.summary.storage_config import StorageConfig
        l1_dir = StorageConfig.get_l1_data_dir(project_path)
        l1_file = l1_dir / f"{chapter_id}.json"
        
        if not l1_file.exists():
            return ToolResult(
                success=False,
                error=f"章节 {chapter_id} 的 L1 数据不存在，请先提取"
            )
        
        logger.info(f"🔍 查询 L1 数据: chapter={chapter_id}, type={data_type}, filter={filter_name}")
        
        with open(l1_file, 'r', encoding='utf-8') as f:
            l1_data = json.load(f)
        
        # 3. 过滤数据类型
        if data_type:
            # 返回指定类型的数据
            results = l1_data.get(data_type, [])
            
            if not isinstance(results, list):
                results = []
        else:
            # 返回所有类型
            results = {
                "entities": l1_data.get("entities", []),
                "events": l1_data.get("events", []),
                "relationships": l1_data.get("relationships", []),
                "causality": l1_data.get("causality", []),
                "conflicts": l1_data.get("conflicts", []),
                "states": l1_data.get("states", [])
            }
        
        # 4. 名称过滤
        if filter_name and isinstance(results, list):
            filtered = []
            for item in results:
                # 检查 name 字段
                if "name" in item and filter_name.lower() in item["name"].lower():
                    filtered.append(item)
                # 检查其他可能包含名称的字段
                elif any(filter_name.lower() in str(v).lower() for v in item.values()):
                    filtered.append(item)
            results = filtered
        
        # 5. 限制数量
        if isinstance(results, list):
            total_count = len(results)
            results = results[:limit]
        else:
            # 字典类型，限制每个类型的数量
            total_count = sum(len(v) if isinstance(v, list) else 0 for v in results.values())
            results = {k: v[:limit] if isinstance(v, list) else v for k, v in results.items()}
        
        # 6. 格式化输出
        message = _format_l1_results(chapter_id, data_type, results, total_count, limit)
        
        logger.info(f"✅ 找到 {total_count} 条 L1 数据")
        
        return ToolResult(
            success=True,
            data=results,
            message=message,
            extractable_values={
                "CHAPTER_ID": chapter_id,
                "DATA_TYPE": data_type,
                "TOTAL_COUNT": total_count
            }
        )
    
    except Exception as e:
        logger.error(f"❌ 查询 L1 数据失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"查询失败: {str(e)}"
        )


def _format_l1_results(
    chapter_id: str,
    data_type: Optional[str],
    results,
    total_count: int,
    limit: int
) -> str:
    """格式化 L1 查询结果
    
    Args:
        chapter_id: 章节 ID
        data_type: 数据类型
        results: 查询结果
        total_count: 总数量
        limit: 限制数量
        
    Returns:
        格式化的 Markdown 文本
    """
    output_lines = []
    
    # 标题
    output_lines.append(f"# L1 数据查询结果：{chapter_id}")
    output_lines.append("")
    
    if isinstance(results, dict):
        # 多类型结果
        output_lines.append(f"找到 {total_count} 条数据（显示前 {limit} 条）")
        output_lines.append("")
        
        for dtype, items in results.items():
            if not items:
                continue
            
            output_lines.append(f"## {_get_type_name(dtype)}（{len(items)} 条）")
            output_lines.append("")
            
            for i, item in enumerate(items[:5], 1):  # 每种类型最多显示 5 条
                output_lines.append(f"### {i}. {_format_item(item, dtype)}")
                output_lines.append("")
    
    else:
        # 单类型结果
        type_name = _get_type_name(data_type) if data_type else "数据"
        output_lines.append(f"找到 {total_count} 条{type_name}（显示前 {limit} 条）")
        output_lines.append("")
        
        for i, item in enumerate(results[:10], 1):  # 最多显示 10 条
            output_lines.append(f"## {i}. {_format_item(item, data_type)}")
            output_lines.append("")
    
    return "\n".join(output_lines)


def _get_type_name(data_type: str) -> str:
    """获取数据类型的中文名称"""
    type_names = {
        "entities": "实体",
        "events": "事件",
        "relationships": "关系",
        "causality": "因果关系",
        "conflicts": "冲突",
        "states": "状态变化"
    }
    return type_names.get(data_type, data_type)


def _format_item(item: dict, data_type: Optional[str]) -> str:
    """格式化单个数据项"""
    if data_type == "entities":
        name = item.get("name", "未知")
        entity_type = item.get("type", "")
        description = item.get("description", "")
        return f"{name}（{entity_type}）- {description[:50]}..."
    
    elif data_type == "events":
        summary = item.get("summary", "未知事件")
        participants = item.get("participants", [])
        return f"{summary} - 参与者: {', '.join(participants[:3])}"
    
    elif data_type == "relationships":
        from_entity = item.get("from", "")
        to_entity = item.get("to", "")
        rel_type = item.get("type", "")
        return f"{from_entity} → {to_entity}（{rel_type}）"
    
    elif data_type == "causality":
        cause = item.get("cause", "")
        effect = item.get("effect", "")
        return f"{cause} → {effect}"
    
    elif data_type == "conflicts":
        name = item.get("name", "未知冲突")
        conflict_type = item.get("type", "")
        return f"{name}（{conflict_type}）"
    
    elif data_type == "states":
        entity = item.get("entity", "")
        state_type = item.get("type", "")
        change = item.get("change", "")
        return f"{entity} - {state_type}: {change}"
    
    else:
        # 通用格式
        name = item.get("name", item.get("summary", str(item)[:50]))
        return name

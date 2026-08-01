"""L1 图数据查询工具"""

import json
from typing import Optional
from pathlib import Path
from app.services.project.project_context import project_context
from app.tools.base import ToolResult, ToolCategory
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


@tool(
    name="extract_chapter_l1",
    description="提取/补全章节的 L1 结构化摘要。当章节缺少 L1 数据时使用此工具进行按需提取。",
    category=ToolCategory.INSPECT,
    parameters=[
        {"name": "chapter_order", "type": "integer",
         "description": "章节序号（如 55），与 chapter_id 二选一，优先使用", "required": False},
        {"name": "chapter_id", "type": "string",
         "description": "章节 ID（如 chapter_00055），与 chapter_order 二选一", "required": False},
    ],
)
async def extract_chapter_l1(
    chapter_id: Optional[str] = None,
    chapter_order: Optional[int] = None,
    **kwargs
) -> ToolResult:
    """按需提取章节 L1 结构化摘要

    当 read_file 查询 chapter_NNNNN.json 返回"L1 数据不存在"时，
    调用此工具对原始章节文本执行 L1 提取（事件/实体/关系/冲突/伏笔），
    并持久化到 .novelai/indexes/l1_index/。

    Args:
        chapter_id: 章节 ID（如 chapter_00001），与 chapter_order 二选一
        chapter_order: 章节序号（如 1, 201），与 chapter_id 二选一，优先 chapter_order
        **kwargs: 其他参数

    Returns:
        ToolResult.data = {
            "chapter_id": "chapter_00001",
            "chapter_order": 1,
            "title": "第一章标题",
            "word_count": 3000,
            "event_count": 8,
            "entity_count": 5,
            "conflict_count": 2,
            "open_loop_count": 1,
            "detailed_summary": "剧情流程摘要...",
            "conflicts": [{"name": "...", "type": "..."}],
            "newly_extracted": true  # 是否本次新提取
        }
    """
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import (
            get_chapter_by_order, get_total_chapters, clear_cache
        )
        from app.services.summary.l1_index_store import L1IndexStore
        from app.services.summary.storage_config import StorageConfig
        from app.novel_services.data.chapter_reader import ChapterFileReader
        from app.core.logging_config import get_logger

        _log = get_logger(__name__)

        project_path = project_context.get_project_path()
        if not project_path:
            return ToolResult(success=False, error="未打开项目，无法提取 L1 数据")

        # 1. 解析章节信息
        chapter_info = None
        if chapter_order is not None:
            chapter_info = get_chapter_by_order(project_path, chapter_order)
        elif chapter_id:
            from app.novel_services.chapter_utils import get_chapter_by_id
            chapter_info = get_chapter_by_id(project_path, chapter_id)

        if not chapter_info:
            ref = f"order={chapter_order}" if chapter_order else f"id={chapter_id}"
            return ToolResult(success=False, error=f"章节不存在: {ref}")

        cid = chapter_info["chapter_id"]
        order = chapter_info.get("order", 0)
        title = chapter_info.get("title", f"第{order}章")
        _log.info(f"🔍 L1 按需提取: {cid} (order={order})")

        # 2. 检查是否已有 L1
        store = L1IndexStore(project_path)
        existing_l1 = store.get_l1(cid)

        if existing_l1:
            tree = existing_l1.get("tree_data", {})
            events = existing_l1.get("graph_data", {}).get("events", []) or tree.get("events", [])
            _log.info(f"✅ L1 已存在: {cid}，直接返回摘要")
            return ToolResult(
                success=True,
                data={
                    "chapter_id": cid,
                    "chapter_order": order,
                    "title": title,
                    "word_count": existing_l1.get("metadata", {}).get("word_count", 0),
                    "event_count": len(events),
                    "entity_count": len(existing_l1.get("graph_data", {}).get("entities", [])),
                    "conflict_count": len(tree.get("conflicts", [])),
                    "open_loop_count": len(tree.get("open_loops", [])),
                    "detailed_summary": tree.get("detailed_summary", ""),
                    "conflicts": tree.get("conflicts", [])[:5],
                    "newly_extracted": False,
                },
                message=(
                    f"## L1 已存在：第{order}章「{title}」\n"
                    f"- 事件: {len(events)} 条\n"
                    f"- 详细摘要: {tree.get('detailed_summary', '（无）')[:200]}\n"
                    f"- 冲突数: {len(tree.get('conflicts', []))}\n"
                    f"- 伏笔数: {len(tree.get('open_loops', []))}"
                )
            )

        # 3. 读取章节原文
        chapter_text = ChapterFileReader.read_chapter(project_path, cid)
        if not chapter_text:
            return ToolResult(success=False, error=f"章节文件不存在: {cid}")

        _log.info(f"📖 读取章节原文: {cid}, {len(chapter_text)} 字符")

        # 4. 执行 L1 提取
        from app.services.summary.unified_index_extractor import UnifiedIndexExtractor

        extractor = UnifiedIndexExtractor(project_path, max_concurrency=1)
        atomic_unit = await extractor.extract_chapter_l1(
            chapter_id=cid,
            chapter_text=chapter_text,
            chapter_title=title,
            chapter_order=order,
        )

        # 5. 清理缓存（确保下次查询能读取到新 L1）
        clear_cache(project_path)

        # 6. 组装返回结果
        tree = atomic_unit.get("tree_data", {})
        events = atomic_unit.get("graph_data", {}).get("events", [])
        entities = atomic_unit.get("graph_data", {}).get("entities", [])
        conflicts = tree.get("conflicts", [])
        open_loops = tree.get("open_loops", [])
        summary = tree.get("detailed_summary", "")
        tokens_used = atomic_unit.get("tokens_used", 0)

        _log.info(
            f"✅ L1 提取完成: {cid} "
            f"(events={len(events)}, entities={len(entities)}, "
            f"conflicts={len(conflicts)}, loops={len(open_loops)}, "
            f"tokens={tokens_used})"
        )

        # 构建消息摘要
        msg_lines = [
            f"## ✅ L1 提取完成：第{order}章「{title}」",
            f"- 字数: {len(chapter_text)}",
            f"- 事件: {len(events)} 条",
            f"- 实体: {len(entities)} 个",
            f"- 冲突: {len(conflicts)} 条",
            f"- 伏笔: {len(open_loops)} 条",
            f"- LLM 消耗: {tokens_used} tokens",
            "",
            f"### 详细摘要",
            summary[:400] if summary else "（无）",
        ]
        if conflicts:
            msg_lines.append("\n### 活跃冲突")
            for c in conflicts[:3]:
                msg_lines.append(f"- {c.get('name', c.get('desc', '未知'))}: {c.get('status', '')}")

        return ToolResult(
            success=True,
            data={
                "chapter_id": cid,
                "chapter_order": order,
                "title": title,
                "word_count": len(chapter_text),
                "event_count": len(events),
                "entity_count": len(entities),
                "conflict_count": len(conflicts),
                "open_loop_count": len(open_loops),
                "detailed_summary": summary,
                "conflicts": conflicts[:5],
                "tokens_used": tokens_used,
                "newly_extracted": True,
            },
            message="\n".join(msg_lines)
        )

    except Exception as e:
        logger.error(f"❌ L1 按需提取失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"L1 提取失败: {str(e)}")

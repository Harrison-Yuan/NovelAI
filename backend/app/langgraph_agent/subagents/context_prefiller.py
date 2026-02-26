"""
Context Pre-filler - 上下文并发预填充模块

设计原则：
- 放在 graph.py 包装器层调用，不在 subagent 内部
- 根据 scenario 的 context_needs 并发查询所有上下文
- 结果按类别组织，输出结构化文本供 subagent 使用
- 查询失败不阻塞整体流程（优雅降级）
- 相同参数的查询结果缓存 30 秒（避免热任务期间重复 IO）
"""

import asyncio
import json
from typing import Dict, Any, List, Optional, Tuple
from app.langgraph_agent.subagents.scenario_config import (
    CONTEXT_NEED_TOOL_MAP,
    CONTEXT_CATEGORY_LABELS,
    SCENARIO_DEFAULT_NEEDS,
    get_context_label,
)
from app.core.logging_config import get_logger
from app.core.log_utils import truncate_string

logger = get_logger(__name__)


# ==================== 上下文输出优先级顺序 ====================
# 从最关键到最不关键排列，限马 token 时优先保留前面的
CONTEXT_PRIORITY_ORDER: List[str] = [
    "latest_chapter_tail",      # 续写衔接最关键
    "current_chapter_l1",       # 当前章节摘要
    "character_states",         # 角色状态
    "active_conflicts",         # 活跃冲突 (必不可少)
    "world_settings",           # 世界设定
    "character_relationships",  # 角色关系网
    "prev_chapters_l1",         # 前文摘要
    "plot_events",              # 伏笔事件
    "continuation_context",     # 续写上下文
    "plot_summary",             # 情节进展
    "current_chapter_content",  # 最长，最后
]


async def prefill_context(
    context_needs: List[str],
    chapter_meta: Optional[Dict[str, Any]] = None,
    core: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    根据上下文需求列表，并发查询所有上下文

    Args:
        context_needs: 需要的上下文类别列表，如 ["current_chapter_l1", "character_states"]
        chapter_meta: 章节元数据 {"chapter_id": "chapter_00201", "chapter_order": 201}
        core: 主图 core 状态（用于获取 work_id 等信息）

    Returns:
        {
            "categorized": {"current_chapter_l1": "...", "character_states": "..."},
            "formatted": "结构化的完整上下文文本",
            "success_count": 3,
            "total_count": 4,
            "errors": ["prev_chapters_l1: 工具未找到"]
        }
    """
    if not context_needs:
        return {
            "categorized": {},
            "formatted": "",
            "success_count": 0,
            "total_count": 0,
            "errors": [],
        }

    chapter_meta = chapter_meta or {}
    core = core or {}

    # 🔥 结果缓存（相同 context_needs + chapter_id 的查询结果缓存 30 秒）
    chapter_id = chapter_meta.get("chapter_id") or chapter_meta.get("chapter_order", "none")
    cache_key = f"prefill:{hash(frozenset(context_needs))}:{chapter_id}"
    try:
        from app.langgraph_agent.context_cache import get_context_cache
        _cache = get_context_cache()
        cached = _cache.get(cache_key)  # expire_at 由 set() 时确定
        if cached:
            result = json.loads(cached)
            logger.info(f"✅ 预填充缓存命中: {cache_key[:60]}")
            return result
    except Exception as exc:
        logger.debug(f"缓存读取失败，继续执行查询: {exc}")

    logger.info(
        f"🔄 Context Pre-fill: 并发查询 {len(context_needs)} 个上下文 → {context_needs}"
    )

    # 构建并发任务
    tasks: List[Tuple[str, asyncio.Task]] = []
    skipped: List[str] = []

    for need in context_needs:
        tool_config = CONTEXT_NEED_TOOL_MAP.get(need)
        if not tool_config:
            logger.warning(f"⚠️ 未知的上下文需求: {need}，跳过")
            skipped.append(f"{need}: 未知的上下文需求类型")
            continue

        # 检查是否需要章节信息
        if tool_config.get("requires_chapter") and not chapter_meta:
            logger.warning(f"⚠️ {need} 需要章节信息但 chapter_meta 为空，跳过")
            skipped.append(f"{need}: 需要章节信息但未提供")
            continue

        # 填充参数模板
        params = _resolve_params(tool_config["params_template"], chapter_meta)
        tool_name = tool_config["tool"]

        tasks.append((need, _execute_single_query(tool_name, params, need)))

    if not tasks:
        logger.info("⚠️ 没有可执行的上下文查询")
        return {
            "categorized": {},
            "formatted": "",
            "success_count": 0,
            "total_count": 0,
            "errors": skipped,
        }

    # 🔥 并发执行所有查询
    task_names = [t[0] for t in tasks]
    task_coroutines = [t[1] for t in tasks]

    logger.info(f"🚀 开始并发执行 {len(task_coroutines)} 个查询: {task_names}")
    results = await asyncio.gather(*task_coroutines, return_exceptions=True)

    # 整理结果
    categorized: Dict[str, str] = {}
    errors: List[str] = list(skipped)
    success_count = 0

    for need, result in zip(task_names, results):
        if isinstance(result, Exception):
            error_msg = f"{need}: {str(result)[:200]}"
            errors.append(error_msg)
            logger.error(f"❌ 上下文查询失败 [{need}]: {result}")
        elif result.get("success"):
            content = str(result.get("data", ""))
            if content and content.strip():
                categorized[need] = content
                success_count += 1
                logger.info(
                    f"✅ [{need}] 查询成功: {truncate_string(content, 100)}"
                )
            else:
                errors.append(f"{need}: 查询返回空结果")
                logger.warning(f"⚠️ [{need}] 查询返回空结果")
        else:
            error_msg = result.get("error", "未知错误")
            errors.append(f"{need}: {truncate_string(str(error_msg), 200)}")
            logger.warning(f"⚠️ [{need}] 查询失败: {error_msg}")

    # 格式化输出
    formatted = format_categorized_context(categorized)

    logger.info(
        f"📦 Context Pre-fill 完成: {success_count}/{len(task_names)} 成功"
        f"{'，' + str(len(errors)) + ' 个错误' if errors else ''}"
    )

    final_result = {
        "categorized": categorized,
        "formatted": formatted,
        "success_count": success_count,
        "total_count": len(task_names),
        "errors": errors,
    }

    # 🔥 写入 30 秒短期缓存（热任务期间避免重复 IO）
    try:
        _cache.set(cache_key, json.dumps(final_result, ensure_ascii=False), ttl=30)
        logger.debug(f"💾 预填充结果已写入缓存: {cache_key[:60]} (30s)")
    except Exception as exc:
        logger.debug(f"缓存写入失败，不影响返回结果: {exc}")

    return final_result


async def _execute_single_query(
    tool_name: str, params: Dict[str, Any], context_need: str
) -> Dict[str, Any]:
    """
    执行单个工具查询

    Returns:
        {"success": True, "data": "..."} 或 {"success": False, "error": "..."}
    """
    try:
        from app.tools.registry import get_tool_registry

        registry = get_tool_registry()
        tool = registry.get(tool_name)

        if not tool:
            return {"success": False, "error": f"工具未找到: {tool_name}"}

        result = await tool.execute(**params)

        if result.success:
            return {"success": True, "data": result.data or result.message}
        else:
            return {"success": False, "error": result.error or "工具执行失败"}

    except Exception as e:
        return {"success": False, "error": str(e)}


def _resolve_params(
    params_template: Dict[str, Any], chapter_meta: Dict[str, Any]
) -> Dict[str, Any]:
    """
    将参数模板中的占位符替换为实际值

    支持的占位符：
    - {chapter_id}: 章节ID，如 "chapter_00201"
    - {chapter_order}: 章节序号，如 201
    - {prev_chapter_order}: 前一章序号，如 200
    """
    resolved = {}
    chapter_order = chapter_meta.get("chapter_order", 0)
    chapter_id = chapter_meta.get(
        "chapter_id", f"chapter_{chapter_order:05d}" if chapter_order else ""
    )

    for key, value in params_template.items():
        if isinstance(value, str):
            value = value.replace("{chapter_id}", str(chapter_id))
            value = value.replace("{chapter_order}", str(chapter_order))
            value = value.replace("{prev_chapter_order}", str(max(chapter_order - 1, 1)))
            # 如果替换后是纯数字，转为 int
            if value.isdigit():
                resolved[key] = int(value)
            else:
                resolved[key] = value
        else:
            resolved[key] = value

    return resolved


def format_categorized_context(
    categorized: Dict[str, str], max_per_category: int = 3000
) -> str:
    """
    将分类的上下文结果格式化为结构化文本

    🔥 升级：按 CONTEXT_PRIORITY_ORDER 对输出进行排序，
    确保续写衔接最关键的内容在 System Prompt 输出真正被安置在优先位置。

    输出格式：
    ## 📖 当前章节摘要
    <内容>

    ## 👤 角色状态
    <内容>
    ...
    """
    if not categorized:
        return ""

    sections = []
    # 按优先级顺序输出（先写入优先级高的）
    ordered_keys = [
        k for k in CONTEXT_PRIORITY_ORDER if k in categorized
    ] + [
        k for k in categorized if k not in CONTEXT_PRIORITY_ORDER
    ]
    for category in ordered_keys:
        content = categorized[category]
        label = get_context_label(category)
        # 截断过长的内容
        truncated = content[:max_per_category] if len(content) > max_per_category else content
        sections.append(f"## {label}\n\n{truncated}")

    return "\n\n---\n\n".join(sections)


def merge_with_existing_context(
    existing_context: str, prefilled_context: str
) -> str:
    """
    合并已有上下文和预填充上下文

    如果已有上下文不为空，将预填充内容追加到后面
    """
    if not existing_context or not existing_context.strip():
        return prefilled_context
    if not prefilled_context or not prefilled_context.strip():
        return existing_context

    return f"{existing_context}\n\n---\n\n## 🔄 预填充补充上下文\n\n{prefilled_context}"

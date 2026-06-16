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
import time
from typing import Dict, Any, List, Optional, Tuple
from langsmith import traceable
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
    "novel_outline",            # 🔥 全局大纲架构（续写必须先知道全文走向，首位）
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


@traceable(name="context_prefill", run_type="tool", metadata={"component": "context"})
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

    # 🔥 结果缓存（相同 context_needs + chapter_id + scenario 的查询结果缓存 30 秒）
    # Bug 修复：原版缓存 key 缺少 scenario 维度，导致「重写第203章」和「续写第203章」
    # 命中同一个缓存，返回错误的上下文数据（缺少 current_chapter_full 等重写专属数据）
    chapter_id = chapter_meta.get("chapter_id") or chapter_meta.get("chapter_order", "none")
    scenario_hint = core.get("scenario") or "default"
    cache_key = f"prefill:{hash(frozenset(context_needs))}:{chapter_id}:{scenario_hint}"
    try:
        from app.langgraph_agent.context_cache import get_context_cache
        _cache = get_context_cache()
        cached = _cache.get(cache_key)
        if cached:
            cached_data = json.loads(cached)
            cached_at = cached_data.get("_ts", 0)
            # 🔥 WorldBible 变更检测：如果有模块在缓存写入后被修改，废弃缓存
            try:
                from app.services.project.project_context import project_context
                wb_project_path = project_context.get_project_path()
                if wb_project_path:
                    from app.services.world_bible.manager import WorldBibleManager
                    if WorldBibleManager.is_any_module_stale_since(wb_project_path, cached_at):
                        logger.info(f"🔄 WorldBible 变更，刷新上下文缓存: {cache_key[:60]}")
                    else:
                        logger.info(f"✅ 预填充缓存命中: {cache_key[:80]}")
                        return cached_data
            except Exception as exc:
                logger.debug(f"WorldBible 变更检测失败，使用缓存: {exc}")
                logger.info(f"✅ 预填充缓存命中: {cache_key[:80]}")
                return cached_data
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
        "_ts": time.time(),  # 🔥 缓存写入时间戳，供 WorldBible 变更检测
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

    🔥 特殊处理：novel_outline 直接调用 NovelContextService，不走工具注册表

    Returns:
        {"success": True, "data": "..."} 或 {"success": False, "error": "..."}
    """
    # 🔥 novel_outline 特殊处理：直接调用 NovelContextService
    if context_need == "novel_outline":
        return await _fetch_novel_outline_context(params)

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


async def _fetch_novel_outline_context(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    直接调用 NovelContextService 获取 LN 层次化全局大纲：
      1. outline.json        — 作者手写创作大纲（最权威）
      2. L2 弧摘要（最近5个）— AI 聚合的章节组摘要
      3. 最近 3 章 L1 摘要  — 最新进展快照

    不走工具注册表，避免工具不存在问题。结果供 Ghostwriter 写细纲时参照。
    """
    try:
        from pathlib import Path
        from app.services.summary.novel_context_service import NovelContextService
        from app.services.project.project_context import project_context

        project_path = project_context.get_project_path()
        if not project_path:
            return {"success": False, "error": "项目未打开", "result_summary": "项目未打开"}

        svc = NovelContextService(Path(project_path))
        parts = []
        has_data = False

        # 1. outline.json（作者手写大纲，最权威）
        try:
            outline = svc.get_outline()
            if outline:
                parts.append("## 📐 创作大纲 (outline.json)\n" + _format_outline(outline))
                has_data = True
        except Exception as e:
            logger.warning(f"⚠️ 读取 outline.json 失败: {e}")

        # 2. L2 弧摘要（最近 5 个弧，了解宏观走向）
        try:
            arcs = await svc.get_arc_summaries(limit=5)
            if arcs:
                arc_text = svc.format_for_agent(arcs, max_chars=2000)
                parts.append("## 🗺️ 剧情弧摘要 (L2)\n" + arc_text)
                has_data = True
        except Exception as e:
            logger.warning(f"⚠️ 读取 L2 弧摘要失败: {e}")

        # 3. 最近 3 章 L1 精确上下文
        try:
            recent = await svc.get_recent_chapters(n=3)
            if recent:
                recent_text = svc.format_for_agent(recent, max_chars=1500)
                parts.append("## 📖 最近章节进展 (L1)\n" + recent_text)
                has_data = True
        except Exception as e:
            logger.warning(f"⚠️ 读取最近 L1 章节失败: {e}")

        if not has_data:
            # 尚无任何索引数据（新项目）
            return {
                "success": True,
                "data": "暂无全局大纲数据（outline/L1/L2 均为空，可能是新项目）",
                "result_summary": "暂无全局大纲数据",
            }

        result_text = "\n\n".join(parts)
        summary = (
            f"全局大纲已加载: "
            f"outline={'有' if outline else '无'}, "
            f"{len(arcs) if 'arcs' in dir() else 0}个弧摘要, "
            f"{len(recent) if 'recent' in dir() else 0}章L1"
        )
        logger.info(f"📐 {summary}，共 {len(result_text)} 字符")
        return {"success": True, "data": result_text, "result_summary": summary}

    except Exception as e:
        logger.error(f"❌ novel_outline 上下文加载失败: {e}", exc_info=True)
        return {"success": False, "error": str(e), "result_summary": f"加载失败: {str(e)[:100]}"}


def _format_outline(outline: dict) -> str:
    """将 outline.json dict 格式化为 Agent 可读的 Markdown 文本"""
    if not outline:
        return ""
    lines = []
    # 常见顶层字段
    for key in ["title", "genre", "theme", "premise", "synopsis", "protagonist"]:
        val = outline.get(key)
        if val and isinstance(val, str):
            lines.append(f"- **{key}**: {val}")
    # 列表类字段（卷/弧/情节点等）
    for key in ["volumes", "arcs", "chapters", "plot_points", "acts"]:
        val = outline.get(key)
        if val and isinstance(val, list) and len(val) > 0:
            lines.append(f"\n### {key}")
            for item in val[:10]:  # 最多显示10条
                if isinstance(item, dict):
                    title = item.get("title") or item.get("name") or ""
                    desc = item.get("summary") or item.get("desc") or item.get("description") or ""
                    lines.append(f"  - **{title}**: {str(desc)[:120]}")
                else:
                    lines.append(f"  - {str(item)[:120]}")
    if not lines:
        # 无法解析结构，直接序列化前 500 字符
        import json as _json
        return _json.dumps(outline, ensure_ascii=False)[:500]
    return "\n".join(lines)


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
    # 🔥 Bug 修复：chapter_order 跨节点传递时可能被 JSON 序列化为字符串
    # 强制转 int，确保后续 f"{chapter_order:05d}" 不因类型错误而崩溃
    _raw_order = chapter_meta.get("chapter_order", 0)
    try:
        chapter_order = int(_raw_order) if _raw_order else 0
    except (TypeError, ValueError):
        chapter_order = 0

    chapter_id = chapter_meta.get(
        "chapter_id", f"chapter_{chapter_order:05d}" if chapter_order else ""
    )

    # 🔥 如果 chapter_order 未指定（=0），从 ChapterRegistry 自动查最新章节
    # 避免 {prev_chapter_order} 始终计算为 max(0-1, 1)=1（第一章）
    if chapter_order == 0:
        try:
            from app.services.project.project_context import project_context
            from app.novel_services.chapter_utils import get_total_chapters
            project_path = project_context.get_project_path()
            if project_path:
                total = get_total_chapters(project_path)
                if total > 0:
                    chapter_order = total  # 把"当前章节"定为最后一章
                    logger.info(f"📚 chapter_order 未指定，自动推断为最新章节: order={chapter_order}")
        except Exception as e:
            logger.warning(f"⚠️ 自动推断最新章节失败，回退到1: {e}")
            chapter_order = 1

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

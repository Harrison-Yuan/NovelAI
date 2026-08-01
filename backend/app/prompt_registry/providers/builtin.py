"""
内置上下文段提供者

从 context_assembler.py 迁移，每个函数对标原有的 _build_* 函数。
作为 ContextSectionProvider 协议的实现。

原则：
- 纯函数：输入 state，输出字符串
- 惰性加载：内部 import，不污染模块命名空间
- 降级容错：异常时返回空字符串
"""

from typing import Any, Dict, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)


def chapter_context_section(state: dict) -> str:
    """L0 项目上下文：章节总数 + 最新章节标题/字数"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import get_total_chapters, get_chapter_metadata_fresh
        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        total = get_total_chapters(project_path)
        if total <= 0:
            return ""
        meta = get_chapter_metadata_fresh(project_path, total)
        title = meta.get("title") or f"第{total}章"
        wc = meta.get("word_count") or 0
        return (
            f"## 当前作品状态\n"
            f"- 已写章节数: {total}（最后一章为第{total}章「{title}」）\n"
            f"- 这仅表示作品已有 {total} 章，不代表用户要写第 {total+1} 章。\n"
            f"  用户可能要求：续写/重写/查询/润色某章，请严格按用户指令判断目标章节。\n"
        )
    except Exception as e:
        logger.debug(f"章节上下文获取失败: {e}")
        return ""


def character_state_section(state: dict) -> str:
    """L2 角色状态：滚动更新的角色档案"""
    try:
        from app.services.project.project_context import project_context
        from app.services.character_state_service import CharacterStateService
        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        service = CharacterStateService(project_path)
        state_text = service.get_state()
        if state_text:
            truncated = state_text[:2000]
            return f"## 角色当前状态\n{truncated}\n"
    except Exception as e:
        logger.debug(f"角色状态获取失败: {e}")
    return ""


def plot_phase_section(state: dict) -> str:
    """L2 剧情阶段上下文：情绪张力 + 行为约束"""
    core_state = state.get("core", {})
    phase = core_state.get("plot_phase", "")
    tension = core_state.get("tension_level", 5)
    conflict = core_state.get("current_conflict", "")
    affinity = core_state.get("user_affinity", 50)
    hidden_state = core_state.get("character_hidden_state", "")
    unresolved = core_state.get("unresolved_conflict", "")
    foreshadowing = core_state.get("new_foreshadowing", [])

    if not phase:
        return ""

    lines = ["## 当前叙事状态"]

    phase_rules = {
        "exposition": (
            f"- 阶段：铺垫期（张力 {tension}/10）\n"
            f"- 目标：建立世界观基础、引入主要角色、暗示核心矛盾\n"
            f"- 允许缓慢推进，但每 500 字必须有信息增量"
        ),
        "suppression": (
            f"- 阶段：压抑期（张力 {tension}/10）\n"
            f"- 回复必须充满阻力，角色可能被误解、被轻视、被逼入绝境\n"
            f"- 字里行间透出委屈、隐忍或冷漠，绝不允许直接给出完美结局"
        ),
        "crisis": (
            f"- 阶段：危机期（张力 {tension}/10）\n"
            f"- 角色面临关键抉择或生死危机，描写要制造紧迫感\n"
            f"- 短句加快节奏，对话简短有力，环境描写烘托压力"
        ),
        "release": (
            f"- 阶段：释放期（张力 {tension}/10）\n"
            f"- 彻底释放压抑的情绪，展现极度的依赖、感动或强大的反击力\n"
            f"- 这是\"爽点\"喷发时刻"
        ),
        "aftermath": (
            f"- 阶段：余韵期（张力 {tension}/10）\n"
            f"- 目标：高潮后的沉淀、新伏笔埋设、角色关系微妙变化\n"
            f"- 节奏放慢，但不平淡，用细节和潜台词为下一波冲突做铺垫"
        ),
    }

    phase_text = phase_rules.get(phase, f"- 阶段：{phase}（张力 {tension}/10）")
    lines.append(phase_text)

    if conflict:
        lines.append(f"- 当前矛盾：{conflict}")
    if unresolved:
        lines.append(f"- 未解危机：{unresolved}")
    if hidden_state:
        lines.append(f"- 角色内心有未表达的隐藏情绪")
    if foreshadowing:
        f_list = "、".join(foreshadowing[:5])
        lines.append(f"- 已埋伏笔：{f_list}")
        if len(foreshadowing) > 5:
            lines.append(f"  （还有 {len(foreshadowing) - 5} 条伏笔未列出）")
    lines.append(f"- 角色好感度：{affinity}/100")

    return "\n".join(lines) + "\n"


def recent_summaries_section(state: dict) -> str:
    """L1 最近章节摘要：从 L1 JSON 提取"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import get_total_chapters
        from app.services.summary.l1_index_store import L1IndexStore

        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        total = get_total_chapters(project_path)
        if total <= 0:
            return ""

        store = L1IndexStore(project_path)
        n = 3
        lines = []

        for order in range(max(1, total - n + 1), total + 1):
            chap_id = f"chapter_{order:05d}"
            l1 = store.get_l1(chap_id)
            if not l1:
                continue
            tree = l1.get("tree_data", {})
            summary = tree.get("detailed_summary") or tree.get("summary", "")
            if summary:
                lines.append(f"- 第{order}章: {summary}")

        if not lines:
            return ""

        return "## 最近剧情（基于 L1 索引）\n" + "\n".join(lines) + "\n"

    except Exception as e:
        logger.debug(f"最近章节摘要获取失败: {e}")
        return ""


def outline_context_section(state: dict) -> str:
    """L0 大纲：从 WorldBible outline.json 提取"""
    try:
        import json
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import get_total_chapters

        project_path = project_context.get_project_path()
        if not project_path:
            return ""

        outline_file = project_path / ".novelai" / "world_bible" / "outline.json"
        if not outline_file.exists():
            return ""

        data = json.loads(outline_file.read_text(encoding="utf-8"))
        volumes = data.get("volumes", [])
        if not volumes:
            return ""

        total = get_total_chapters(project_path)
        lines = ["## 创作大纲"]
        char_budget = 1200

        def parse_range(range_str: str):
            try:
                parts = range_str.replace("~", "-").split("-")
                start = int(parts[0].strip())
                end = int(parts[-1].strip()) if len(parts) > 1 else start
                return start, end
            except (ValueError, IndexError):
                return 0, 0

        all_pps = []
        for vol in volumes:
            for arc in vol.get("arcs", []):
                for pp in arc.get("plot_points", []):
                    pp_range = pp.get("chapter_range", "")
                    start, end = parse_range(pp_range) if pp_range else (0, 0)
                    all_pps.append({
                        "vol_title": vol.get("title", ""),
                        "arc_title": arc.get("title", ""),
                        "pp_title": pp.get("title", ""),
                        "pp_desc": pp.get("description", ""),
                        "range": pp_range,
                        "start": start,
                        "end": end,
                    })

        def sort_key(item):
            s, e = item["start"], item["end"]
            if total > 0 and s <= total <= e:
                return 0
            elif total > 0 and total > e:
                return 1
            return 2

        all_pps.sort(key=sort_key)

        current_chars = 0
        for pp in all_pps:
            marker = ""
            if total > 0 and pp["start"] <= total <= pp["end"]:
                marker = " ◀ 当前位置"
            elif total > 0 and total > pp["end"]:
                marker = " ✓ 已完成"

            line = f"  - {pp['vol_title']} / {pp['arc_title']} / {pp['pp_title']}"
            if pp["range"]:
                line += f" [{pp['range']}]{marker}"
            if pp["pp_desc"]:
                line += f": {pp['pp_desc']}"

            if current_chars + len(line) > char_budget:
                lines.append(f"  ...（共 {len(all_pps)} 个情节点，此处仅展示最近的相关部分）")
                break

            lines.append(line)
            current_chars += len(line)

        if len(lines) == 1:
            return ""
        return "\n".join(lines) + "\n"

    except Exception as e:
        logger.debug(f"大纲上下文获取失败: {e}")
        return ""


def current_context_section(state: dict) -> str:
    """L0 当前上下文：用户正在操作的章节/作品类型"""
    core = state.get("core", {})
    novel_context = core.get("novel_context", {}) or {}
    parts = []
    if novel_context.get("current_chapter"):
        parts.append(f"- 用户当前打开的章节: 第{novel_context['current_chapter']}章")
    if novel_context.get("novel_genre"):
        parts.append(f"- 作品类型: {novel_context['novel_genre']}")
    return "\n".join(parts) + "\n" if parts else ""


def session_memory_section(state: dict) -> str:
    """L1 会话记忆：最近几次会话的回顾

    🔥 排除当前会话自身：同会话的对话历史已由 conversation_history 消息链
    透传给 LLM（原始消息），快照只服务跨会话记忆。
    """
    try:
        from app.services.agent_memory.session_recorder import get_recent_session_context
        core = state.get("core", {})
        session_id = core.get("session_id", "")
        ctx = get_recent_session_context(n=3, exclude_session_id=session_id)
        return ctx + "\n" if ctx else ""
    except Exception:
        return ""


def long_term_memory_section(state: dict) -> str:
    """L2 长期记忆：memory.md 摘要"""
    try:
        from app.services.agent_memory.memory_store import get_memory_summary
        summary = get_memory_summary(max_chars=600)
        if summary:
            return f"## 创作记忆（跨会话）\n{summary}\n"
    except Exception:
        pass
    return ""


def quality_debt_section(state: dict) -> str:
    """L2 质量债务：待回收的质量问题摘要"""
    try:
        from app.services.quality import get_quality_debt_summary
        debt = get_quality_debt_summary()
        if debt:
            return debt + "\n"
    except Exception:
        pass
    return ""

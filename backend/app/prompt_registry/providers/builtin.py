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
        from app.novel_services import chapter_utils

        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        chapters = chapter_utils.list_chapters(project_path)
        if not chapters:
            return ""
        # 取列表末尾那条，而不是"order == 总数"的那一章：编号可以有空洞
        # （删过章），此时最大 order 与章数并不相等
        last = chapters[-1]
        return (
            f"## 当前作品状态\n"
            f"- 已写章节数: {len(chapters)}（最后一章为第{last.order}章「{last.title}」）\n"
            f"- 这仅表示作品已有 {len(chapters)} 章，不代表用户要写下一章。\n"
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
        from app.services.summary.l1_index_store import L1IndexStore
        from app.services.summary.l1_coverage import list_chapter_files

        project_path = project_context.get_project_path()
        if not project_path:
            return ""

        # 章节身份 = chapter_no 的规范形态（chapter_00042），L1 索引就按它命名
        chapters = list_chapter_files(project_path)
        if not chapters:
            return ""

        store = L1IndexStore(project_path)
        n = 3
        lines = []

        for ch in chapters[-n:]:
            l1 = store.get_l1(ch["id"])
            if not l1:
                continue
            tree = l1.get("tree_data", {})
            summary = tree.get("detailed_summary") or tree.get("summary", "")
            if summary:
                lines.append(f"- 第{ch['order']}章「{ch['title']}」: {summary}")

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
        from app.novel_services import chapter_utils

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

        total = chapter_utils.total_chapters(project_path)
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
    """L0 当前上下文：用户正在操作的章节

    前端传的 current_chapter 是规范章节标识（chapter_00042）。这里解析成
    「第几章 + 标题」再注入：模型既能读懂位置，也能把 chapter_id 原样喂给
    extract_chapter_l1 / deslop_chapter。
    解析不出来（章节已删、或切了作品）就整段不注入 —— 注入一个指不到东西的 id
    比不注入更坏，模型会拿它去调工具然后收到「章节不存在」。
    """
    try:
        core = state.get("core", {})
        novel_context = core.get("novel_context", {}) or {}
        chapter_id = novel_context.get("current_chapter")
        if not chapter_id:
            return ""

        from app.services.project.project_context import project_context
        from app.novel_services import chapter_utils

        project_path = project_context.get_project_path()
        if not project_path:
            return ""

        chapter = chapter_utils.get_chapter_by_id(project_path, chapter_id)
        if chapter is None:
            logger.debug(f"current_chapter 无法解析为已有章节，跳过注入: {chapter_id}")
            return ""

        return (
            f"- 用户当前打开的章节：第{chapter.order}章「{chapter.title}」"
            f"（chapter_id={chapter.chapter_id}）\n"
        )

    except Exception as e:
        logger.debug(f"当前上下文获取失败: {e}")
        return ""


def quality_debt_section(state: dict) -> str:
    """L2 质量债务：待回收的质量问题摘要（按作品取，A 书的债不端给 B 书）"""
    try:
        from app.services.project.project_context import project_context
        from app.services.quality import get_quality_debt_summary

        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        debt = get_quality_debt_summary(project_path)
        if debt:
            return debt + "\n"
    except Exception:
        pass
    return ""


def index_coverage_section(state: dict) -> str:
    """L1 索引缺口：仅在真有缺口时注入（稳态零 token 成本）

    判定与 index_status 工具、/api/global-index/coverage 同一真源（l1_coverage）。
    缺口是"模型能自救"的信息：告诉它缺哪几章 + 先 extract_chapter_l1 再分析，
    而不是等 analyze_structure 静默跳过后把「没索引」当成「没内容」。
    """
    try:
        from app.services.project.project_context import project_context
        from app.services.summary.l1_coverage import compute_l1_coverage

        project_path = project_context.get_project_path()
        if not project_path:
            return ""

        cov = compute_l1_coverage(project_path)
        if cov.total == 0 or cov.complete:
            return ""

        shown = cov.pending[:8]
        # 缺口必须带 chapter_id 一起给：只说"第3章"，模型会去拼一个 chapter_00003，
        # 而删过章的书第 3 章编号可能是 00007——那正好是这次改造要消灭的错认。
        gaps = "、".join(
            f"第{g['order']}章（{g['chapter_id']}）" for g in shown
        )
        if len(cov.pending) > len(shown):
            gaps += " …"

        return (
            "## 索引缺口\n"
            f"- L1 可用 {cov.indexed}/{cov.total}，缺 {len(cov.pending)} 章：{gaps}\n"
            "- 跨章分析或语义检索前，先按 chapter_id 并行调用 extract_chapter_l1 补齐；"
            "需要完整缺口清单调 index_status。\n"
        )
    except Exception as e:
        logger.debug(f"索引缺口获取失败: {e}")
        return ""

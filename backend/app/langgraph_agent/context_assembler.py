"""
上下文组装器 — System Prompt 的动态上下文段

将 agent_node 的 _build_system_prompt 中的上下文注入逻辑抽取为独立模块。
每个上下文段是一个可测试的纯函数，assembler 负责聚合。

2026 最佳实践：
- 单一职责：每个函数只取一种上下文
- 惰性加载：每个函数内部 import，不污染模块命名空间
- 降级容错：异常时返回空字符串，不中断 Prompt 构建
- 可组合：新增上下文段只需加一个函数 + 一行注册
"""

from typing import Optional, Dict, Any
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _build_chapter_context() -> str:
    """L0 项目上下文：章节总数 + 最新章节标题/字数
    
    🔥 只提供数据，不加"下一章是XX"的推断——让 LLM 自己根据用户指令判断方向。
    避免在改写/查询场景下 LLM 被"总数205 → 下一章206"误导为续写模式。
    """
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
            f"## 📚 当前作品状态\n"
            f"- 已写章节数: {total}（最后一章为第{total}章「{title}」）\n"
            f"- ⚠️ 这仅表示作品已有 {total} 章，不代表用户要写第 {total+1} 章。\n"
            f"  用户可能要求：续写/重写/查询/润色某章，请严格按用户指令判断目标章节。\n"
        )
    except Exception as e:
        logger.warning(f"章节上下文获取失败: {e}")
        return ""


def _build_recent_summaries(n: int = 3) -> str:
    """L1 最近章节摘要：从已有 L1 JSON 提取 detailed_summary，免调 LLM
    
    对标 AI_NovelGenerator 的"前3章浓缩摘要 + 下一章预告"，
    但直接复用已有 L1 数据，不额外调用 LLM。
    """
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import get_total_chapters
        from app.services.summary.l1_index_store import L1IndexStore
        from app.services.summary.storage_config import StorageConfig
        
        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        total = get_total_chapters(project_path)
        if total <= 0:
            return ""
        
        store = L1IndexStore(project_path)
        lines = []
        
        # 最近 n 章的 L1 摘要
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
        
        header = f"## 📖 最近剧情（基于 L1 索引，{n}章内）"
        return header + "\n" + "\n".join(lines) + "\n"
        
    except Exception as e:
        logger.warning(f"最近章节摘要获取失败: {e}")
        return ""


def _build_outline_context() -> str:
    """L0 大纲：读取用户撰写的大纲（WorldBible outline.json）
    
    有就用，没有就空 — Agent 在不给大纲时自主发挥。
    提取卷→篇章→情节点的树形结构，定位与当前章节相关的情节点。

    ⚡ Token 预算控制：只展示邻近章节的情节点（前后各 2 个），不展开完整大纲树。
    """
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
        
        lines = ["## 📋 创作大纲"]
        char_budget = 1200  # 大纲上下文字符上限
        
        def parse_chapter_range(range_str: str):
            """解析章节范围，返回 (start, end)。'1-5' → (1,5)，'3' → (3,3)"""
            try:
                parts = range_str.replace("~", "-").split("-")
                start = int(parts[0].strip())
                end = int(parts[-1].strip()) if len(parts) > 1 else start
                return start, end
            except (ValueError, IndexError):
                return 0, 0

        # 收集所有情节点并按与当前章节的距离排序
        all_pps = []
        for vol in volumes:
            for arc in vol.get("arcs", []):
                for pp in arc.get("plot_points", []):
                    pp_range = pp.get("chapter_range", "")
                    start, end = parse_chapter_range(pp_range) if pp_range else (0, 0)
                    all_pps.append({
                        "vol_title": vol.get("title", ""),
                        "arc_title": arc.get("title", ""),
                        "pp_title": pp.get("title", ""),
                        "pp_desc": pp.get("description", ""),
                        "range": pp_range,
                        "start": start,
                        "end": end,
                    })

        # 排序：当前激活的情节点优先，已完成次之，未开始最后
        def sort_key(item):
            s, e = item["start"], item["end"]
            if total > 0 and s <= total <= e:
                return 0  # 当前激活
            elif total > 0 and total > e:
                return 1  # 已完成
            else:
                return 2  # 未来

        all_pps.sort(key=sort_key)

        # 只取前 N 个情节点（预算内）
        current_chars = 0
        added = 0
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
            added += 1
        
        if added == 0:
            return ""
        
        return "\n".join(lines) + "\n"
        
    except Exception as e:
        logger.warning(f"大纲上下文获取失败: {e}")
        return ""


def _build_current_context_section(novel_context: dict) -> str:
    """L0 当前上下文：用户正在操作的章节/作品类型"""
    parts = []
    if novel_context.get("current_chapter"):
        parts.append(f"- 用户当前打开的章节: 第{novel_context['current_chapter']}章")
    if novel_context.get("novel_genre"):
        parts.append(f"- 作品类型: {novel_context['novel_genre']}")
    return "\n".join(parts) if parts else ""


def _build_session_context() -> str:
    """L1 会话记忆：最近几次会话的回顾"""
    try:
        from app.services.agent_memory.session_recorder import get_recent_session_context
        ctx = get_recent_session_context(n=3)
        return ctx if ctx else ""
    except Exception:
        return ""


def _build_memory_context(max_chars: int = 600) -> str:
    """L2 长期记忆：结构化 memory.md 摘要（写作偏好/进度/决策）"""
    try:
        from app.services.agent_memory.memory_store import get_memory_summary
        summary = get_memory_summary(max_chars=max_chars)
        if summary:
            return f"## 🧠 创作记忆（跨会话）\n{summary}\n"
    except Exception:
        pass
    return ""


def _build_character_state_context(max_chars: int = 2000) -> str:
    """L2 角色状态：滚动更新的角色档案（来自 .novelai/character_state.md）"""
    try:
        from app.services.project.project_context import project_context
        from app.services.character_state_service import CharacterStateService
        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        service = CharacterStateService(project_path)
        state = service.get_state()
        if state:
            truncated = state[:max_chars]
            return f"## 👤 角色当前状态\n{truncated}\n"
    except Exception:
        pass
    return ""


def _build_plot_phase_context(core_state: Optional[Dict[str, Any]] = None) -> str:
    """🔥 L2 剧情阶段上下文：情绪张力 + 行为约束（Writing Rule Engine 驱动）

    从 CoreState 读取 plot_phase / tension_level / current_conflict 等字段，
    生成对 Agent 的行为约束提示。

    Args:
        core_state: state["core"] 字典，包含叙事追踪字段

    Returns:
        剧情阶段约束文本
    """
    if not core_state:
        return ""

    phase = core_state.get("plot_phase", "")
    tension = core_state.get("tension_level", 5)
    conflict = core_state.get("current_conflict", "")
    affinity = core_state.get("user_affinity", 50)
    hidden_state = core_state.get("character_hidden_state", "")
    unresolved = core_state.get("unresolved_conflict", "")
    foreshadowing = core_state.get("new_foreshadowing", [])

    if not phase:
        return ""

    lines = ["## 🎭 当前叙事状态"]

    # 剧情阶段行为约束
    phase_rules = {
        "exposition": (
            f"- 阶段：铺垫期（张力 {tension}/10）\n"
            f"- 目标：建立世界观基础、引入主要角色、暗示核心矛盾\n"
            f"- 允许缓慢推进，但每 500 字必须有信息增量"
        ),
        "suppression": (
            f"- 阶段：压抑期（张力 {tension}/10）\n"
            f"- 【强制约束】回复必须充满阻力，角色可能被误解、被轻视、被逼入绝境\n"
            f"- 字里行间透出委屈、隐忍或冷漠，绝不允许直接给出完美结局或立刻笑脸相迎"
        ),
        "crisis": (
            f"- 阶段：危机期（张力 {tension}/10）\n"
            f"- 【强制约束】角色面临关键抉择或生死危机，描写要制造紧迫感\n"
            f"- 短句加快节奏，对话简短有力，环境描写烘托压力"
        ),
        "release": (
            f"- 阶段：释放期（张力 {tension}/10）\n"
            f"- 【强制约束】彻底释放压抑的情绪，展现极度的依赖、感动或强大的反击力\n"
            f"- 这是\"爽点\"喷发时刻，必须让读者产生强烈的情绪共鸣"
        ),
        "aftermath": (
            f"- 阶段：余韵期（张力 {tension}/10）\n"
            f"- 目标：高潮后的沉淀、新伏笔埋设、角色关系微妙变化\n"
            f"- 节奏放慢，但不平淡，用细节和潜台词为下一波冲突做铺垫"
        ),
    }

    phase_text = phase_rules.get(phase, f"- 阶段：{phase}（张力 {tension}/10）")
    lines.append(phase_text)

    # 当前矛盾
    if conflict:
        lines.append(f"- 当前矛盾：{conflict}")

    # 未解矛盾
    if unresolved:
        lines.append(f"- 未解危机：{unresolved}")

    # 角色潜台词（内部状态，不给用户看细节，只给提示）
    if hidden_state:
        lines.append(f"- 角色内心有未表达的隐藏情绪")

    # 活跃伏笔提醒
    if foreshadowing:
        f_list = "、".join(foreshadowing[:5])
        lines.append(f"- 已埋伏笔：{f_list}")
        if len(foreshadowing) > 5:
            lines.append(f"  （还有 {len(foreshadowing) - 5} 条伏笔未列出）")

    # 角色好感度
    lines.append(f"- 角色好感度：{affinity}/100")

    return "\n".join(lines) + "\n"


def assemble_context_sections(novel_context: Optional[dict] = None, core_state: Optional[Dict[str, Any]] = None) -> str:
    """聚合所有上下文段，返回注入 System Prompt 的文本块

    分层：
    - L0 项目上下文: 章节总数 + 最新章节
    - L0 当前操作: 用户打开的章节 + 作品类型
    - L1 会话记忆: 最近 3 次会话回顾
    - L2 长期记忆: memory.md 结构化条目
    - L2 叙事追踪: 剧情阶段 + 情绪张力 + 矛盾/伏笔

    Args:
        novel_context: state["core"]["novel_context"] 或 {}
        core_state: state["core"] 完整字典（用于叙事追踪上下文）

    Returns:
        由空行分隔的上下文段字符串
    """
    if novel_context is None:
        novel_context = {}

    sections = [
        _build_chapter_context(),
        _build_character_state_context(),
        _build_plot_phase_context(core_state),
        _build_recent_summaries(n=3),
        _build_outline_context(),
        _build_current_context_section(novel_context),
        _build_session_context(),
        _build_memory_context(),
    ]
    return "\n".join(s for s in sections if s)

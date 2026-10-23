"""
内置上下文段提供者

从 context_assembler.py 迁移，每个函数对标原有的 _build_* 函数。
作为 ContextSectionProvider 协议的实现。

原则：
- 纯函数：输入 state，输出字符串
- 惰性加载：内部 import，不污染模块命名空间
- 降级容错：异常时返回空字符串
- **"读不懂"不许演成"没有"**：读盘三下落（不存在 / 读不懂 / 读成功）由
  `services/world_bible/storage.py::_read_partition` 一处持有。本文件里唯一还自己读盘判
  "有没有大纲"的是 `outline_context_section`（它 `json.loads` 原始 JSON，不问存储层）。
  ⚠️ 但**不要以为它把读不懂的大纲演成了"有"**——实测（2026-10-22，
  `/tmp/probe_outline_segment.py`，只读成立）那部 6 卷的书这一段渲染出 **0 字符**：
  这一格的射程**只有情节点那一层**（`volumes → arcs → plot_points` 三层里只产第三层的行，
  `len(lines) == 1` 就整段撤回），所以"有卷、没篇章"的书在提示词里与"没大纲"长得一模一样，
  **不管它读不读得懂**。⇒ 两条不同的债（v5.9 的进展如实记在这里）：
   ①这一格改问存储层 —— **只还了路径那一半**（`get_world_bible_dir` 已是唯一产地），
     判态仍自己 `json.loads`，没并进 `readiness::partition_state`；
   ②卷/篇章两层要不要进提示词，得先有判据（`foundation` 段现在报"有几格、缺哪几格"，
     但三份 JSON 的**内容**仍不进上下文 —— 那是阶段 2 设计矛盾检测的硬前置）。
   判据本体住 `services/world_bible/readiness.py`，本文件只念事实、不另判一遍。
"""


from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _run_project_path():
    """本次运行所属的作品路径。

    上下文段是给模型看的，必须跟着「这次运行在哪本书上」走。直接读全局单例会让
    子运行拿到父作品（或者用户刚切换过去的那本书）的章节数、角色状态与质量债务，
    而模型无从得知这份上下文不是它正在写的那本。
    """
    from app.langgraph_agent.run_context import current_project_path
    return current_project_path()


#: 每一格的地基内容进常驻上下文的**字符**预算。标定出自 2026-10-23 的实测
#: （`/tmp/probe_foundation_render.py`，真实作品两部，只读成立）：《吞噬星空》1443 章
#: 那本书的 27 个概念**全量渲染是 1027 字符**、5 个角色 87 字符、1 条矛盾 24 字符
#: —— 注意别拿 JSON 序列化量当预算依据，那是 6562 / 3325 / 428，空字段与字段名占了九成。
#: 所以 1200 这一格今天装得下整本书的设定，只有作者写到 30 条以上才开始截断。
#: 三格合计 ≤2600，与本文件既有的三格预算（story_so_far 1200+800、outline 1200）同一量级。
#: 截断不是免费的：`foundation_section` 必须把"还有几条没列出"如实说出来。
FOUNDATION_CONTENT_BUDGET = {
    "worldbuilding": 1200,
    "characters": 600,
    "conflicts": 800,
}


def foundation_section(state: dict) -> str:
    """作者地基（设定/人物/矛盾/大纲）在盘上的现状**与已写的内容** —— 阶段 1 给现状，
    阶段 2 把内容也念出来（L1-12）。

    为什么常驻而不是"按需读取"：按需的前提是模型知道有这个东西可取。`[数据文件]` 清单里
    从来没列过 `characters.json` / `conflicts.json` / `worldbuilding.json`，所以它不是
    "没去读"，是**不知道存在** —— 于是它既说不出作者缺什么，也会去问作者要盘上已经有的东西。

    判据本体不住在这里（`services/world_bible/readiness.py`：四态、什么算内容、
    哪一栏算作者的设计、为什么伏笔不算、为什么 `characters.description` 不念）。
    这里只把**已经判好的事实**念成模型能执行的话，外加两样只属于呈现层的东西：
    字符预算（与 `story_so_far` 1200 / 800 同一量级）与**截断的如实披露**
    —— 少念几条必须说"还有几条没列出"，否则模型会以为作者只写了这些。
    大纲这一格的内容**不在这里念**：`outline_context_section` 已经占了那一格，
    两个家抢同一件事迟早给出两份不一致的答案，这里只指路。

    行动边界必须写在这一段里，不能只写"缺什么"：
    · 读不懂 ≠ 没有 —— 不说"你还没写大纲"，改为让它 `read_file` 那份 JSON（内容真在盘上）；
    · 地基四格**并行、互相依赖**（作者原话），所以这里绝不出现"先做 X 再做 Y"；
    · 也不是动笔的前置条件 —— 段里没有"能不能开始写"这个判断，因为它的依据（作者的念头
      与本轮指令）不在盘上。造一个布尔闸门就是 `detect_gaps` 第二版。
    """
    from app.services.world_bible.readiness import (
        CONTENT_FIELDS,
        STATE_ABSENT,
        STATE_EMPTY,
        STATE_UNREADABLE,
        design_lines,
        read_foundations,
        take_within_budget,
    )

    project_path = _run_project_path()
    if not project_path:
        return ""

    foundations = read_foundations(project_path)
    if not foundations.partitions:
        return ""

    lines = ["## 作者地基（盘上现状与已写内容，只读）"]
    for partition in foundations.partitions:
        if partition.state == STATE_UNREADABLE:
            lines.append(
                f"- {partition.label}：这份文件我们读不懂（{partition.reason}）。"
                "内容仍在盘上，需要看它就 read_file 那个路径；"
                "**不许**据此对作者说「还没有写」。"
            )
            continue
        if partition.state == STATE_ABSENT:
            lines.append(f"- {partition.label}：盘上还没有这份文件。")
            continue
        if partition.state == STATE_EMPTY:
            shells = "、".join(f"{k} {v}" for k, v in partition.shells.items())
            lines.append(
                f"- {partition.label}：还没有一条内容"
                + (f"（只有外壳：{shells}，空壳不算内容）" if shells else "") + "。"
            )
            continue

        # filled —— 现状那一行。括号里只拆**内容字段**（实测：《吞噬星空》那一格
        # 的计数是 `categories 4、characters 5`，把外壳混进来，"5 条"就像是被 9 样东西凑出来的）。
        # 单一主体字段时不拼括号：`1 条（conflicts 1）` 是同义反复。
        content_names = CONTENT_FIELDS[partition.module]
        detail = {
            k: v for k, v in sorted(partition.counts.items())
            if v and k in content_names
        }
        if len(detail) > 1:
            head = f"- {partition.label}：{partition.content_count} 条（" + \
                "、".join(f"{k} {v}" for k, v in detail.items()) + "）"
        else:
            head = f"- {partition.label}：{partition.content_count} 条"

        if partition.module == "outline":
            lines.append(head + "。内容见「创作大纲」那一节，这里不重复。")
            continue

        budget = FOUNDATION_CONTENT_BUDGET.get(partition.module, 0)
        kept = take_within_budget(design_lines(partition), budget)
        if not kept:
            # 一行都没拼出来：要么条目连名字都没有，要么预算小到装不下第一行。
            # 这一句必须说出来 —— 不说，模型看到的"有 5 条"与"有 5 行内容"是两件事。
            lines.append(head + "，但这里念不出内容（条目缺名字，或预算装不下第一行）。")
            continue
        lines.append(head + "：")
        lines.extend(f"  {line}" for line in kept)
        # 「条目数 − 列出的行数」是唯一的差额来源：它同时覆盖预算放下的与拼不出行的。
        unlisted = partition.content_count - len(kept)
        if unlisted > 0:
            lines.append(
                f"  （这里只列了 {len(kept)} 条，另有 {unlisted} 条没列出——按盘上原有顺序取的。"
                "我们没有作者真填过的「重要性」坐标，所以这里**不是**「重要的那些」；"
                "要全部就 read_file 这一格对应的 JSON，路径见开头 [数据文件] 那份清单）"
            )
        if partition.module == "characters":
            lines.append("  （角色的「当前状态」在「角色当前状态」那一节，这里不重复。）")

    lines.append(
        "\n这四样是**并行、互相依赖**的设计素材，没有先后顺序，也不是动笔的前置条件。"
        "缺哪几格就向作者收集哪几格（给方向或模板，不替作者编设定）；"
        "会改变故事走向的取舍必须由作者决策，不要代答。"
    )
    return "\n".join(lines) + "\n"


def chapter_context_section(state: dict) -> str:
    """L0 项目上下文：章节总数 + 最新章节标题/字数"""
    try:
        from app.novel_services import chapter_utils

        project_path = _run_project_path()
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
    """角色当前状态账本（§6.5 T4）：从"渲染文本截前 2000 字"改为"相关角色"。

    判据是账本投影（单一真源），不再拿 CharacterStateService 渲染出的 md——
    那是把给作者看的视图再解析回给模型，渲染格式一改注入就悄悄变样（律一同一课）。

    "相关"= 最近 2 章的 L1 图里出现的 Person 节点 ∩ 账本；交集为空（新书/未索引）
    退回"最近有动作"的 N 个：按 last_seen_chapter 降序，绝不按名字序取前 N——
    名字序会把早已退场的角色常驻在每一轮的上下文里。
    """
    try:
        from app.novel_services.data import story_state

        project_path = _run_project_path()
        if not project_path:
            return ""
        characters = (story_state.get_state(project_path) or {}).get("characters") or []
        if not characters:
            return ""

        relevant = _recent_person_names(project_path)
        picked = [
            c for c in characters
            if _norm_name(c.get("name")) in relevant or relevant & {
                _norm_name(a) for a in (c.get("aliases") or [])
            }
        ] if relevant else []
        if not picked:
            picked = sorted(
                characters,
                key=lambda c: int(c.get("last_seen_chapter") or 0),
                reverse=True,
            )
        picked = picked[:CHARACTER_STATE_MAX]

        lines = ["## 角色当前状态"]
        for c in picked:
            name = str(c.get("name") or "").strip()
            if not name:
                continue
            status = str(c.get("current_status") or "").strip()
            aliases = [a for a in (c.get("aliases") or []) if a]
            shown = name + (f"（别名：{'、'.join(aliases)}）" if aliases else "")
            tail = f"：{status}" if status else ""
            chapter = c.get("last_seen_chapter")
            where = f"〔第{chapter}章〕" if chapter else ""
            lines.append(f"- {shown}{tail}{where}")
        if len(lines) == 1:
            return ""
        lines.append("- 完整账本用 read_story_state 取；这里只列最近出场的相关角色。")
        return "\n".join(lines) + "\n"
    except Exception as e:
        logger.debug(f"角色状态获取失败: {e}")
        return ""


def _norm_name(value) -> str:
    return str(value or "").strip().replace("　", "")


def _recent_person_names(project_path, lookback: int = 2) -> set:
    """最近 lookback 章 L1 图里的 Person 节点名（归一后）。取不到返回空集。"""
    try:
        from app.services.summary.l1_coverage import list_chapter_files
        from app.services.summary.l1_index_store import L1IndexStore

        chapters = list_chapter_files(project_path)
        if not chapters:
            return set()
        store = L1IndexStore(project_path)
        names: set = set()
        for ch in chapters[-lookback:]:
            l1 = store.get_l1(ch["id"])
            if not l1:
                continue
            for node in ((l1.get("graph_data") or {}).get("nodes") or []):
                if node.get("label") == "Person":
                    name = str(
                        (node.get("properties") or {}).get("name")
                        or node.get("id")
                        or ""
                    )
                    if _norm_name(name):
                        names.add(_norm_name(name))
        return names
    except Exception as e:
        logger.debug(f"最近出场角色取名失败: {e}")
        return set()


STORY_SO_FAR_TOP_CHARS = 1200
STORY_SO_FAR_RECENT_CHARS = 800
STORY_SO_FAR_RECENT_UNITS = 2
CHARACTER_STATE_MAX = 8


def story_so_far_section(state: dict) -> str:
    """全书骨架（顶层 Ln）+ 最近剧情线（最新 L2 弧）——§6.5 T4，翻案 F2"树建了没人读"。

    为什么这段必须常驻注入、不像其他信息那样按需读：续写需要的"已经发生过什么"
    恰是模型不知道自己该去查的东西——它不会先读骨架再动笔，会直接编。
    细节（原文、完整账本、伏笔清单）仍旧走工具按需。预算固定且小：注意力是预算。
    """
    try:
        from app.services.summary.info_compressor import InfoCompressor
        from app.services.summary.ln_index_store import LnIndexStore

        project_path = _run_project_path()
        if not project_path:
            return ""
        store = LnIndexStore(project_path)
        top = store.top_unit()
        if top is None:
            # 树还没对出来：这里静默是对的——告知缺口是 T5 闸门的职责，
            # 本段的职责只有"有骨架就给骨架，没骨架不假装"。
            return ""

        def digest(unit: dict, budget: int) -> str:
            md = InfoCompressor.compress_ln_list_to_md(
                ln_list=[unit],
                source_layer=str(unit.get("layer") or "L2"),
                target_layer="概览",
                target_unit_id=str(unit.get("unit_id") or ""),
            )
            return md.strip()[:budget]

        lines = [
            "## 全书骨架（分层摘要·顶层）",
            digest(top, STORY_SO_FAR_TOP_CHARS),
        ]

        recents = [
            u for u in store.latest_units(layer="L2", n=STORY_SO_FAR_RECENT_UNITS)
            if u.get("unit_id") != top.get("unit_id")  # 短书顶层可能就是 L2，别重复给
        ]
        if recents:
            lines.append("## 最近剧情线（弧级摘要）")
            for unit in recents:
                lines.append(digest(unit, STORY_SO_FAR_RECENT_CHARS))

        return "\n".join(lines) + "\n"
    except Exception as e:
        logger.debug(f"全书骨架获取失败: {e}")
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
        lines.append("- 角色内心有未表达的隐藏情绪")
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
        from app.services.summary.l1_index_store import L1IndexStore
        from app.services.summary.l1_coverage import list_chapter_files

        project_path = _run_project_path()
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
        from app.novel_services import chapter_utils

        project_path = _run_project_path()
        if not project_path:
            return ""

        # 大纲在哪儿只有一个产地（`StorageConfig.get_world_bible_dir`）。这里曾自己拼
        # `project_path / ".novelai" / "world_bible" / "outline.json"`：getter 改了锚法时，
        # 模型那一侧会读到一份**不存在**的大纲而界面照常显示有 —— 同一条路径判据在
        # `world_bible/storage.py` 与本段各认一个地方，是 `data-sources.md` 早登记过的老病。
        from app.services.summary.storage_config import StorageConfig

        outline_file = StorageConfig.get_world_bible_dir(
            project_path, create=False
        ) / "outline.json"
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

        from app.novel_services import chapter_utils

        project_path = _run_project_path()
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
    """质量债：现稿重算还会发现的问题（按作品取，A 书的债不端给 B 书）

    它是**投影**不是账本 —— 作者改掉那段，这条就自动消失，不需要 TTL、不需要谁销账。
    改造前它住在进程字典里（重启即忘），而这段还注册着却没挂进注入清单：
    每章记债、每轮白记，模型一个字都没看到。

    无债时返回空串：稳态零 token 是这条注入能常驻的前提（与 index_coverage 同一条纪律）。
    """
    try:
        from app.services.quality import compute_quality_debt, debt_to_prompt

        project_path = _run_project_path()
        if not project_path:
            return ""
        return debt_to_prompt(compute_quality_debt(project_path))
    except Exception:
        return ""


def style_baseline_section(state: dict) -> str:
    """文风基线：这本书的调子 + 最近几章有没有偏离（按作品现算，不落基线文件）

    治的是 `style_features` 有生产者、**零消费者**那条（S12「这十章的调子变了」今天
    只靠"读上一章尾部 50 行"这一个 prompt 动作，没有任何代码验证）。
    它是**投影**：作者改回那几章，漂移自动消失；也不许在这里叫模型或写稿 ——
    文风是品味判断，误报三次的代价是作者不再相信系统对稿子做过的任何事。

    样本不足（新书前几章）返回空串 ⇒ 零 token；与 quality_debt / index_coverage 同纪律。
    """
    try:
        from app.services.style import baseline_to_prompt, style_snapshot

        project_path = _run_project_path()
        if not project_path:
            return ""
        return baseline_to_prompt(style_snapshot(project_path))
    except Exception:
        return ""


def index_coverage_section(state: dict) -> str:
    """索引缺口（L1 + 全书骨架）：仅在真有缺口时注入（稳态零 token 成本）

    判定与 index_status 工具、/api/global-index/coverage、T5 闸门同一真源：
    L1 尺子是 l1_coverage，树尺子是 ln_coverage，合成只经 understanding.get_coverage。
    缺口是"模型能自救"的信息：告诉它缺哪几章 + 先 extract_chapter_l1 再分析，
    而不是等 analyze_structure 静默跳过后把「没索引」当成「没内容」。

    T5（F6）补上 Ln 半边：story_so_far 缺骨架时是整段缺席的，模型分不清
    "这本书没有骨架"与"骨架没对上这一轮"——把沉默当前情，就会编一段没有的前情。
    """
    try:
        from app.services.summary import understanding
        from app.services.summary.l1_coverage import compute_l1_coverage

        project_path = _run_project_path()
        if not project_path:
            return ""

        cov = compute_l1_coverage(project_path)
        if cov.total == 0:
            return ""
        full = understanding.get_coverage(project_path)
        if full.complete:
            return ""

        parts = []
        if not cov.complete:
            shown = cov.pending[:8]
            # 缺口必须带 chapter_id 一起给：只说"第3章"，模型会去拼一个 chapter_00003，
            # 而删过章的书第 3 章编号可能是 00007——那正好是这次改造要消灭的错认。
            gaps = "、".join(
                f"第{g['order']}章（{g['chapter_id']}）" for g in shown
            )
            if len(cov.pending) > len(shown):
                gaps += " …"
            parts.append(
                "## 索引缺口\n"
                f"- L1 可用 {cov.indexed}/{cov.total}，缺 {len(cov.pending)} 章：{gaps}\n"
                "- 跨章分析或语义检索前，先按 chapter_id 并行调用 extract_chapter_l1 补齐；"
                "需要完整缺口清单调 index_status。\n"
            )
        if (
            full.tree_fresh < full.tree_expected
            and full.chapters_understood == full.chapters_total
        ):
            # L1 有缺口时不播这行：骨架未齐是缺章的必然结果，一句"先补 L1"就够了——
            # 两段并列只会让模型觉得有两个独立的活要干（§1：减少认知负担）。
            parts.append(
                "## 全书骨架未齐\n"
                f"- 分层摘要树还有 {full.tree_expected - full.tree_fresh} 个单元未对账，"
                "「全书骨架」段这轮缺席或落后于正文——**这不表示这本书没有前情**："
                "需要更早的剧情就按 chapter_id 逐章读原文，不要凭空缺编。\n"
            )
        return "".join(parts)
    except Exception as e:
        logger.debug(f"索引缺口获取失败: {e}")
        return ""

"""
内置上下文段提供者

从 context_assembler.py 迁移，每个函数对标原有的 _build_* 函数。
作为 ContextSectionProvider 协议的实现。

原则：
- 纯函数：输入 state，输出字符串
- 惰性加载：内部 import，不污染模块命名空间
- 降级容错：异常时返回空字符串
- **"读不懂"不许演成"没有"**：读盘三下落（不存在 / 读不懂 / 读成功）由
  `services/world_bible/storage.py::_read_partition` 一处持有。
  ⚠️ 2026-11-03 之前这里还有一句"本文件里唯一还自己读盘判有没有大纲的是
  `outline_context_section`（它 `json.loads` 原始 JSON，不问存储层）"——那句已随
  大纲读侧那一刀作废：这一格现在只问 `world_bible.outline_view`，本文件不再自己解析
  大纲（`test_project_structure.py::test_the_outline_lives_in_exactly_one_place`
  的读者名单当天换过一次，换的原因写在那条里）。
  当天实测（作品 `372bf698`，只读成立）旧写法对那部 6 卷的书渲染出 **0 字符**：
  射程只有情节点那一层（`volumes → arcs → plot_points` 三层里只产第三层的行），
  "有卷、没篇章"的书在提示词里与"没大纲"长得一模一样，**不管它读不读得懂**。
  剩下的债只有一条：
   ①`foundation` 段现在报"有几格、缺哪几格"，但 worldbuilding/characters/conflicts
     三份 JSON 的**内容**仍不进上下文 —— 那是阶段 2 设计矛盾检测的硬前置。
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


def _pending_note(partition) -> str:
    """等作者定夺那几条的申报。**唯一产地**（契约 38：段里每一句陈述都要实测，也要只有一个家；
    契约 40：一条判据一个家 —— 三处出口都念这一句，不许哪一处自己再拼一遍数字与措辞）。

    没有待批条目时返回空串 ⇒ 常驻段今天一个字都不多。有的时候必须说，
    因为 `state` 已经把它们滤掉了：不说的话，`empty` 这一句就让"作者真的一条没定"与
    "有条目、但全是他还没批的建议"两种事实共用同一句措辞 —— 那正是契约 41 禁的那类冒充。

    v1.28 起这里念**两件**事，因为它们是两种等待：`pending_content` 是"整条还没被批"
    （agent 完全读不到），`proposal_content` 是"条目批过了，但它填的某几格有人想改"
    （agent 读得到条目，读到的仍是作者那一版）。并成一句就是假话——模型会以为自己
    上次提的改法已经生效，或者干脆再提一遍。
    """
    bits = []
    if partition.pending_content:
        bits.append(f"另有 {partition.pending_content} 条**还没打标的建议**：没列进来，"
                    "我也不当它们已经定了 —— 要作者先在面板上采纳")
    proposals = partition.proposal_content
    if proposals:
        bits.append(f"另有 {proposals} 条**待采纳的改法**挂在已定的条目上："
                    "上面念到的字**就是作者自己那一版**（改法没生效，我也不照它写）；"
                    "要改作者填过的格子只能用 edit_world_bible 的 action=propose，"
                    "别拿 write_file / edit_file 去盖那份 JSON")
    return "（" + "；".join(bits) + "）" if bits else ""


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
        read_manuscripts,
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
                + (f"（只有外壳：{shells}，空壳不算内容）" if shells else "")
                + _pending_note(partition) + "。"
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
            lines.append(head + "，但这里念不出内容（条目缺名字，或预算装不下第一行）"
                         + _pending_note(partition) + "。")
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
        # 「要不要念这句申报」也只许问一处。以前这里写的是 `if partition.pending_content:` ——
        # 那个闸门只认第一种等待（整条没被批），v1.28 加了第二种（条目批了、某几格有人想改）
        # 之后，它会让"只有改法在等"的那一本书**一个字都不申报**，而模型以为自己提过就改成了。
        note = _pending_note(partition)
        if note:
            lines.append(f"  {note}。")
        if partition.module == "characters":
            lines.append("  （角色的「当前状态」在「角色当前状态」那一节，这里不重复。）")

    # 五个 json 之外的那一类：圣经目录里的 md 手稿。它们**不在上面四格里**，
    # 因为上面四格只认结构化条目；而实测作者真书里这类文件近两万七千字节（约一万字），
    # 全仓没有一个读取方、`glob` 也发现不了 —— 于是模型既不知道存在，
    # 又会据"四格都空"对作者说「你还没写设定」。这一段专门堵那一句。
    # ⚠️ 体积的单位不许写成"字"：字节数与汉字数是 3:1 的关系，
    #   我在 v2.21 与这段注释里都把它错说过成"近三万字"（实测订正见 `read_manuscripts`）。
    manuscripts, ms_total = read_manuscripts(project_path)
    if manuscripts:
        lines.append("")
        lines.append(
            f"📄 另外，`world_bible/` 下还有 {ms_total} 份 **md 手稿**（不属于上面四格）："
        )
        for ms in manuscripts:
            lines.append(f"  - `{ms.rel_path}`（{ms.bytes_} 字节）")
        if ms_total > len(manuscripts):
            lines.append(f"  （另有 {ms_total - len(manuscripts)} 份未列出）")
        lines.append(
            "  ⚠️ **`glob` / `grep` 看不见这一层**（作品内的 `.novelai/` 对它们是屏蔽的，"
            "实测列出来是 0 条）—— 要看内容就**照上面那个路径** `read_file`，"
            "读得到全文。别因为列不到就说这里没有东西。"
        )
        lines.append(
            "  这些文件里写了什么、算不算「设定」，我没有判据也不替你定（那需要一个"
            "还没确认的定义）；需要时先读它，再按读到的内容与作者对齐。"
        )
        # 归属的另一半：不判归属 ≠ 可以默认是作者写的。考古实测（`write_file` 事件逐条对过）
        # 真书里那两份 md **全部由 agent 自己写就**，作者原话里从未提过它们；
        # 而文件里那句「两份冲突时以这份为准」也是模型自铸的，不是作者说的。
        # 少了下面这一句，模型会把自家旧草稿读成作者的正本，再向作者转述成"你已经定过了"。
        lines.append(
            "  ⚠️ 也**不要默认这些是作者亲手写的**：它们完全可能是我自己往期的草稿。"
            "谁写的我这里没有判据，要当设计依据用，先读、再向作者确认。"
        )
        # 2026-11-03 作者把「这两份互指对方为权威」那件悬着的事裁了（原话：「**当然是json权威啊，
        # md只是伴生产物。md不是代码逻辑需要而是给人看的**」）。⇒ 这句不用再"向作者确认"了，
        # 而它必须说出来：`outline.json` 清空之后，盘上只剩这份有字的 md，
        # 模型极容易把它当成"作者唯一留着的那份大纲"读回去 —— 那是把伴生物当成本体。
        # ⚠️ 这一句只管**大纲**这一格的权威，不碰上面那两句（"算不算设定"与"谁写的"
        # 两问作者没裁，仍不许替作者定）；判据
        # `tests/test_readiness.py::test_the_resident_section_says_json_is_the_outline_authority`。
        lines.append(
            "  📌 但**大纲这一格的真值只住 `world_bible/outline.json`**（作者定）："
            "这些 md 是**给人看的伴生草稿，不是另一份大纲**。"
            "就算 `outline.json` 现在读出来是空的，也**不许**据此说作者的大纲没了、"
            "或把这份 md 里的内容当作者已定的事实读回来 —— 那要作者自己重新写进 json 才算数。"
        )

    lines.append(
        "\n这四样是**并行、互相依赖**的设计素材，没有先后顺序，也不是动笔的前置条件。"
        "缺哪几格就向作者收集哪几格（给方向或模板，不替作者编设定）；"
        "会改变故事走向的取舍必须由作者决策，不要代答。"
    )
    # ── 关系与势力的指路（不念内容，只念"去哪查"）────────────────────────
    # 为什么必须有这一格：关系图谱界面已删除，关系/势力从此只能经 `read_relationships` 取。
    # 而本仓量过一条硬读数 —— `use_capability` 61 轮只被调用 1 次：**写在按需侧的东西，
    # 被走概率的上界就是它被展开的次数**。工具存在而这里不提，等于它不存在；
    # 模型不会说"我没查关系"，它会直接编一段关系出来。
    #
    # 为什么不在这里念条数/名单：上面每一格的分区行**已经**念了「人物 N 条」
    # 「世界设定 N 条（organizations K）」——在这里再算一遍就是第二个产地，
    # 而两份计数迟早漂开（`read_foundations` 走 storage、这里若另起一次读盘就是两处判定）。
    # 这一格只做一件事：把工具名与它的射程说清，让模型知道"该查什么、能查到什么"。
    # ⚠️ `counts` 是 Optional：作品还没有 worldbuilding 那份文件时它是 None（STATE_ABSENT），
    # 直接 `.get` 会让这一整段常驻前缀抛异常（判据 test_readiness 那一组就是这么红的）。
    worldbuilding = foundations.of("worldbuilding")
    if foundations.of("characters").content_count or \
            (worldbuilding.counts or {}).get("organizations"):
        lines.append(
            "\n**关系与势力**：人物之间的关系、以及某个势力的首领/成员/层级，"
            "都可以用 `read_relationships(subject=\"某人名或势力名\")` 查（只读）。"
            "返回三样——他/她对外的关系、别人对他/她的关系、所属势力；"
            "给势力名则返回名册与成员之间的关系。"
            "安排对手戏、写多人场面、设计新冲突之前先查一次，别把关系写矛盾。"
        )
    return "\n".join(lines) + "\n"


def current_time_section(state: dict) -> str:
    """本轮时刻：作者问"几点/今天/刚才"时唯一可信的依据。

    为什么是一段注入而不是一个 `get_time` 工具 —— 与 `foundation` 那一段同一个判据：
    **按需的前提是模型知道有这东西可取，而这件东西它每轮都需要、且一行就装得下**。
    工具形态多付一次往返，还留一个更坏的下场：模型没想起来调它时，它不会说"我没查"，
    它会**猜**。实测就是这个：作者问「几点啦」，它答"我不知道几点，因为拿不到真实时钟"，
    然后建议用"今天/刚才"这类相对说法写进正文 —— "拿不到"是假的（进程就在作者机器上），
    而它宁可不说也没去编，这已经是这份上下文里最诚实的反应了。错在我们没给。

    ⚠️ 与 §6.11「债 = 现在重算还会发现的同一件事」、E5「一句回执必须写明兑现方在哪条
    通道上」同族：**一个事实一个产地，并且产地自己说清它是谁**。改前这仓里有三个钟
    （notices 的 naive 本地 / `tracking/context.md` 的标了 UTC / `tracking/timeline.md`
    的**裸 UTC**），没有一处说"现在是几点"。现在时刻只有一个产地（`app/core/clock.py`），
    那三处也都改由它出。

    这一段**每轮都在变**，所以它必须留在动态上下文（user turn）里，绝不进 system——
    进了就把 DeepSeek 前缀缓存整段废掉（命中 0.02 vs 未命中 1.0 元/M）。
    """
    from app.core.clock import now, stamp

    dt = now()
    return (
        "## 本轮时刻（作者机器上的时钟）\n"
        f"- {stamp(dt)}\n"
        "- 这一轮的绝对时刻只有上面这一行，来自运行进程的本机时钟。"
        "**不需要查、也不要联网搜** —— 搜到的缓存页给不出可信的现在。\n"
        "- 「刚才/今天/昨天」按这一行算；它说的是本轮开始的时刻，同一轮内不再刷新。\n"
    )


def chapter_context_section(state: dict) -> str:
    """全书规模：已有多少章、最后一章是哪一章。

    这是 `current_context` 给不了的半边：`current_context` 说"作者此刻开着哪一章"，
    这一句说"这本书一共到哪了"。删过章的书里两者可以差很远（最大 order 不等于章数）。

    ⚠️ 曾经在这里挂了 3 行"这不代表用户要写下一章，请严格按用户指令判断目标章节"。
    那是给一个已经不存在的失效打的补丁：当初注入只有"共 N 章/最后一章 X"而没有
    当前章节锚点，模型确实会把"看到末尾"当成"该续写"。今天 `current_context` 每轮
    都给出「用户此刻在操作第 N 章」，而指代绑定归 `[核心准则]` 管 —— 用一条事实能解决的
    事，不该再花三行散文防着（`[思考]` 那条"不解释自己"讲的是模型，这条纪律讲的是我们）。
    """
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
            "## 全书规模\n"
            f"- 已有 {len(chapters)} 章，最后一章是第{last.order}章「{last.title}」"
            f"（{last.chapter_id}）\n"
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
        # 账本里的 `last_seen_chapter` 是**身份号**（L1 的 unit_id 投影出来的，永不复用），
        # 而这一句是念给模型听的"第几章"。删过章的书里两套号必然错开（实测《第九条》：
        # 身份号 12/13/14 = 作者嘴里的第 1/2/3 章），以前这里直接 `〔第{chapter}章〕`，
        # 于是模型每轮都读到"〔第14章〕"这种这本里不存在的章号，并照着它说话与定位。
        # 换算一次拿整本的表（`ordinal_map`），别按角色一条条去 `by_no`（那是一条八次扫书）。
        from app.services.chapter.chapter_identity import format_id, to_chapter_no
        from app.services.chapter.chapter_index import ChapterIndex

        try:
            ordinals = ChapterIndex(project_path).ordinal_map()
        except Exception as e:  # 索引读不出来就不念序数：一句笨话比一个错号便宜
            logger.debug(f"角色状态：章节顺序表读不出来，改念身份号: {e}")
            ordinals = {}
        for c in picked:
            name = str(c.get("name") or "").strip()
            if not name:
                continue
            status = str(c.get("current_status") or "").strip()
            aliases = [a for a in (c.get("aliases") or []) if a]
            shown = name + (f"（别名：{'、'.join(aliases)}）" if aliases else "")
            tail = f"：{status}" if status else ""
            chapter = c.get("last_seen_chapter")
            where = ""
            # 归一走身份层那个口（`to_chapter_no`）：账本这一格历史上流通过裸整数与
            # `chapter_00014` 两种形态，`int()` 只接得住前一种，而这一句每轮都喂给模型
            no = to_chapter_no(chapter)
            if no is not None:
                order = ordinals.get(no)
                where = f"〔第{order}章〕" if order else f"〔{format_id(no)}〕"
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

# 最近剧情段：取最近 3 章，每章摘要单独封顶。
# 这两个常数过去**不存在** —— 这一段是唯一一条直接拼 L1 原文而不设预算的注入，
# 而摘要长度由抽取时那个模型决定，等于把预算交给一个不在这条链路上的地方。
RECENT_SUMMARY_CHAPTERS = 3
RECENT_SUMMARY_MAX_CHARS = 600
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


def recent_summaries_section(state: dict) -> str:
    """L1 最近章节摘要：从 L1 JSON 提取。

    ⚠️ 每条摘要有帽（`RECENT_SUMMARY_MAX_CHARS`），这不是预防性设计而是补一个漏洞：
    其余每一段都有自己的预算（`story_so_far` 1200/800、`foundation` 1200/600/800、
    `outline_context` 1200、`character_state` 8 行、`quality_debt`/`style_baseline` 各 3 条），
    只有这一段直接拼 `detailed_summary` 原文 —— 而 L1 摘要的长度由**模型抽取时**决定，
    一本 1443 章的书里三条长摘要就能把这段撑到几千字，且它每轮都在。
    截断必须如实说：不说，模型会把"这一章就这么点事"当成事实。
    """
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
        lines = []

        for ch in chapters[-RECENT_SUMMARY_CHAPTERS:]:
            l1 = store.get_l1(ch["id"])
            if not l1:
                continue
            tree = l1.get("tree_data", {})
            summary = tree.get("detailed_summary") or tree.get("summary", "")
            if not summary:
                continue
            summary = summary.strip()
            if len(summary) > RECENT_SUMMARY_MAX_CHARS:
                # 截哪头留哪头：摘要的落点（章末往往挂着钩子/新置的状态）比开头重要，
                # 但这里仍留头去尾 —— 与 `story_so_far` 同一口径，两处截法不同会让模型
                # 以为两段是两种东西。要全文有 extract_chapter_l1，那一格说清楚了。
                summary = (
                    summary[:RECENT_SUMMARY_MAX_CHARS].rstrip()
                    + f"…（摘要共 {len(summary)} 字，全文取 extract_chapter_l1({ch['id']})）"
                )
            lines.append(f"- 第{ch['order']}章「{ch['title']}」: {summary}")

        if not lines:
            return ""

        return "## 最近剧情（基于 L1 索引）\n" + "\n".join(lines) + "\n"

    except Exception as e:
        logger.debug(f"最近章节摘要获取失败: {e}")
        return ""


def outline_context_section(state: dict) -> str:
    """L0 大纲：念给模型的那一段，**交给唯一的产地去读**（`world_bible.outline_view`）。

    ⚠️ 这一格以前自己解析：`json.loads` 原始文件再走 `volumes → arcs → plot_points`
    三层，而且只产最深那一层的行。后果（实测，作品 `372bf698`）：那本书盘上有 6 卷大纲，
    但它没有 `arcs` 这一层 ⇒ 这里渲染 **0 字符**；而同一份文件在 `foundation_section`
    里被判成"有 6 条"，紧挨着还写着「内容见「创作大纲」那一节，这里不重复」
    （本文件 147-149 行）⇒ **模型先被承诺有一节，翻到那一节是空的**。
    一份数据在三处各解析一遍，就必然有三种说法 —— 与下面那段注释里"路径的权威定义只有一处"
    是同一条纪律，只不过这一次长在解析上而不是长在路径拼接上。

    随旧解析一起撤掉的还有那对 `◀ 当前位置 / ✓ 已完成` 标记。撤它不是嫌它多余：
    它是拿 `chapter_range` 那个**自由字符串**去和"当前第几章"比出来的（`"1-5"` 到底指
    编号还是显示位置，全仓没人判过），而台账第 10 格早把它登记成 ⬛ 无 validator 无消费者。
    **把投影当事实存、再拿它去标"你现在写到哪"**，正是 N46 那一族 —— 等大纲本体改成绑定
    章身份之后，这个标记要在新产地之上重建，不许在这里继续猜字符串。
    """
    try:
        from app.services.world_bible.outline_view import (
            read_outline_view,
            render_for_prompt,
        )

        project_path = _run_project_path()
        if not project_path:
            return ""
        view = read_outline_view(project_path)
        # 当前章只在**解析得出来**时才标（与 `current_context_section` 同一口径：
        # 注入一个指不到东西的 id，比不标更坏）。解析依据就是投影交回的章名映射。
        current = ((state.get("core") or {}).get("novel_context") or {}).get("current_chapter")
        if current not in view.chapter_labels:
            current = None
        text = render_for_prompt(view, current_chapter=current).strip()
        return f"{text}\n" if text else ""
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


#: 跨章退回台账的预算。这段挂在**常驻**能力上（每一轮都在），所以稳态必须零 token：
#: 确实没有一笔活账就一个字都不占。
#: 窗口只盖最近这么多章：一笔退回的账几乎总在刚写的那几章里还热着，而更早的章真要改，
#: `rejected_review_note` 会在读到那一章时当场说。代价是这段**不是全书台账**，
#: 所以它得把自己没盖到的那部分说出来（见下面 `outside` 那一句）。
REJECTION_LEDGER_WINDOW = 40
REJECTION_LEDGER_CHAPTERS = 5

#: 措辞说的是**当时 AI 干了什么**（对调只发生在 `author_facing_kind` 那一层）。
REJECTION_KIND_WORDS = {
    "insert": "AI 新加的段落被删掉",
    "delete": "AI 删掉的段落被要回",
    "replace": "AI 改写的段落被改回",
}


def rejection_ledger_section(state: dict) -> str:
    """作者否掉过哪些 AI 改法（跨章聚合、现算、不落盘；确实无事可说才一个字都不占）。

    补的是 `rejected_review_note` 剩下那半边：那一句挂在**读某一章**的工具回执上，
    于是模型只有去读那一章时才知道"这一处作者撤过"。可它改写前往往并不读那一章 ——
    它按前情摘要与账本动手，而那两样里没有退回的痕迹。跨章台账就是把这件事
    提前到每轮都在的地方。

    两类原料（2026-12-01 起第二类才存在，见 `ARCHITECTURE.md` N62）：
    · **撤销**（`rej_`，作者点了退回）—— 归属确定，要的反应是"别把这些改回去"；
    · **被改走的 AI 稿**（`inv_`，落盘那一处后来在盘上找不到了）—— 要的反应是
      "先读现文"。**这两句不许合并**：合并之后模型拿到的是同一个动词
      （"别再改"），而真相是它记着的那一版已经不在稿子里了 —— 那正是它整段替换掉
      作者手稿的那次事故的形状。
      ⚠️ 第二类的**归属说不出口**：留痕只到"这次写入之前它就不在盘上了"，最常见的原因是
      作者懒得点按钮、直接在编辑器里把那段换成他自己的话，但另一轮任务或一次导入同样
      会留下这一档。⇒ 措辞只报"被改走了"＋动作，**不替作者编一句他没表过的态**。
      ⚠️ 第二类只数 `invalidated_by == before_this_write`（作者或别的任务动过手）那一档；
      `this_write`（这次 AI 写入自己盖的）与无归因（没对照）都不是作者的表态，
      把它们算进来 = 对模型谎称作者否过这一版，而那正是本仓反复罚过的那类错。

    五条纪律：
    · **只报处数与改法类型，不寄被退回的文字**（与 `rejected_review_note` 同一条）：
      那些措辞是 AI 写的、作者明确不要的东西，原样送回上下文等于再递一次。
    · 判"这笔账今天还算不算"只经 `reverted_change_is_live`：作者后来把那段整个重写掉，
      账就自动作废 ⇒ 不需要 TTL，也不需要谁销账（与读侧注解同一个定义处）。
    · 正文读不到的那一章**单列一句**："没核对"不是"没有退回"。
    · 只看了最近 N 章 ⇒ 没盖到的那部分必须说出来（两类各自说，不许互相顶数）。
    · 空串 = "这本书没人否过 AI 的稿子"，所以任何一类还有账没列出来时都不许返回空串。
    """
    try:
        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_proposal import (
            INVALIDATED_BEFORE,
            ChapterProposalStore,
            author_facing_kind,
            reverted_change_is_live,
        )
        from app.services.chapter.chapter_text import body_of
        from app.services.summary.l1_coverage import list_chapter_files

        project_path = _run_project_path()
        if not project_path:
            return ""

        store = ChapterProposalStore(project_path)
        by_chapter = dict(store.iter_rejected())
        # 第二份原料：作者**没点撤销、自己动手重写过**的那些处（`inv_` 留痕，N62）。
        # 它比撤销更值钱，也更早：撤销要作者看见工具条并且愿意点，而重写只是他在编辑器里
        # 把那句话换成自己的话——绝大多数否决其实走的是这条路，此前它一条痕都不留。
        # ⚠️ 只数 `before_this_write` 那一档（N62 (a) 立的三档归因）。另两档都不是作者的
        # 表态：`this_write` 是**这次 AI 写入自己盖掉的**，无归因是"没对照，不知道"。
        # 连它们一起念，模型连着改写同一章就会被整批数成"作者否掉了这一版" —— 而这段的
        # 措辞会把那个假信号送回每一轮，比工程读数念错严重得多（读数没人照着它动手）。
        inv_by_chapter = {
            no: sum(1 for r in recs if r.invalidated_by == INVALIDATED_BEFORE)
            for no, recs in store.iter_invalidated()
        }
        inv_by_chapter = {no: n for no, n in inv_by_chapter.items() if n}
        if not by_chapter and not inv_by_chapter:
            return ""

        chapters = list_chapter_files(project_path)
        window = chapters[-REJECTION_LEDGER_WINDOW:]
        in_window = {c["chapter_no"] for c in window}
        # 窗口外那些账也算进来（已删章的残留仍在盘上，见 `iter_rejected` 那条律）：
        # 它们不需要模型去动，但需要它知道"这里没查完"。
        outside = len([n for n in by_chapter if n not in in_window])
        outside_inv = len([n for n in inv_by_chapter if n not in in_window])

        lines = []
        unreadable = []
        deferred = 0
        for chapter in reversed(window):               # 最近的先说
            records = by_chapter.get(chapter["chapter_no"])
            if not records:
                continue
            if len(lines) >= REJECTION_LEDGER_CHAPTERS:
                deferred += 1
                continue
            raw = chapter_utils.read_chapter(project_path, chapter["chapter_no"])
            if raw is None:
                unreadable.append(chapter)
                continue
            current = body_of(raw)
            # 按 hunk id 去重：同一处退两遍是台账上两条记录，盘上仍只有一处别去动它
            live = {
                h.id: author_facing_kind(h)
                for r in records
                for h in r.hunks
                if reverted_change_is_live(h, current)
            }
            if not live:
                continue
            tally = {}
            for word in live.values():
                tally[word] = tally.get(word, 0) + 1
            detail = "、".join(
                f"{REJECTION_KIND_WORDS.get(k, k)} {v} 处"
                for k, v in sorted(tally.items(), key=lambda kv: (-kv[1], kv[0]))
            )
            lines.append(
                f"- 第{chapter['order']}章（{chapter['id']}）：{len(live)} 处仍然生效——{detail}"
            )

        # 重写这一族单独成组，**不与撤销混进同一句**：两者的正确反应恰好相反 ——
        # 撤销是"别把这些改回去"，重写是"先读现文"（模型记着的那一版已经不在稿子里了）。
        # 它也不需要读正文：留痕的那一刻已经判过定位，这里只数账。
        rewritten = [
            (chapter, inv_by_chapter[chapter["chapter_no"]])
            for chapter in reversed(window)
            if inv_by_chapter.get(chapter["chapter_no"])
        ]

        if not lines and not unreadable and not rewritten and not outside and not outside_inv:
            return ""

        parts = ["## 作者退回过的改法 / 被改走的 AI 稿"]
        parts.extend(lines)
        if lines:
            parts.append(
                "- 上面这些位置作者已经用一次撤销表过态：**不要再把它们改回去**。"
                "确实认为该改，就在回答里说明理由并直接问他，别提交。"
            )
        if rewritten:
            named = "、".join(
                f"第{chapter['order']}章（{chapter['id']}）" for chapter, _n in rewritten[:3]
            )
            # ⚠️ 措辞**不断言是作者动的手**：`before_this_write` 那一档的原文是
            # "这次写入之前就已经不在盘上了"，作者自己重写只是最常见的一种可能，
            # 另一轮任务/一次导入同样会留下这一档。要的动作（先读现文）不依赖是谁动的，
            # 所以这里少说一句归属、一句都不少地给出动作。
            parts.append(
                f"- {named}：合计 {sum(n for _c, n in rewritten)} 处 AI 写过的段落"
                "**后来被改走了**（没点撤销，是有人直接改了那段字 —— 可能是作者重写，"
                "也可能是另一轮改动）。你记着的那一版已经不在这份稿子里 —— "
                "**动这几章之前先读现文**，别照记忆续写，更别整段替换。"
            )
            if len(rewritten) > 3:
                parts.append(f"- 另有 {len(rewritten) - 3} 章同样有被改走的段落。")
        for chapter in unreadable[:3]:
            parts.append(
                f"- 第{chapter['order']}章（{chapter['id']}）的正文这次没读到：它那几处退回"
                "**没核对过**，按\"不知道\"处理——既别当成已撤销，也别当成没撤销。"
            )
        if len(unreadable) > 3:
            parts.append(f"- 另有 {len(unreadable) - 3} 章同样没读到正文、没核对。")
        if deferred:
            parts.append(
                f"- 另有 {deferred} 章（比上面这些更早）也有退回记录，"
                "这次为控制篇幅没逐条核对——读到那一章时工具会当场说。"
            )
        if outside or outside_inv:
            # 只念真有数的那一类：一句"0 章压着退回记录"会让人以为系统在凑篇幅，
            # 而这一段的每一条都要能指挥一个动作。
            kinds = []
            if outside:
                kinds.append(f"{outside} 章退回记录")
            if outside_inv:
                kinds.append(f"{outside_inv} 章 AI 稿被改走的记录")
            listed = "、".join(kinds)
            if not window:
                # 册子被删空了还留着账：这时念"核对了最近 40 章"是假话（一章都没得核对）。
                parts.append(
                    f"- ⚠️ 这本书当前没有在册章节可核对；台账里 {listed}"
                    "都落在已删或没登记的章上。别据此说\"这本书没人否过 AI 的稿子\"。"
                )
            else:
                parts.append(
                    f"- ⚠️ 这里只核对了最近 {REJECTION_LEDGER_WINDOW} 章；那之外还有 "
                    f"{listed}（含已删章的残留）。动手改**更早**的章之前，先读那一章。"
                )
        return "\n".join(parts) + "\n"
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

"""工艺料的**口径单一产地**判据（`docs/harness-alignment.md` §E6 第三刀·第一口 A+B+D，
第二口追加 F+G —— 分组号 T34–T41 在这一族里连续）。

这一刀不动装载机制、不删料，只做一件事：**同一件工艺要求只许有一个产地，而产地必须自足**。
起因是实读 16 份料撞出来的口径病（读数 `scripts/report_craft_loading.py` 提供了
"哪份料真有人读"的证据，才敢动内容）：

| 编号 | 病灶 | 收法 |
|---|---|---|
| A | 钩子/情绪密度四个产地四组数（rules 每 500 字 / refs 爽文 3000 / 情感文 5000 / 起点 3000 / 番茄 1000） | 题材分档落进 `rules/rhythm_control.json`（被读的那一族），`hooks-chapter.md` 那份改成引用 |
| B | 章尾禁止清单三个产地、条目互不重合（`golden_three_chapters` 禁"他睡着了"，`hooks-chapter` 禁"总结感悟"，`deslop` 检 5 条正则） | 清单唯一产地 = `rules/golden_three_chapters.json`；`deslop_chapter` 的可检 label 必须是它的子集 |
| C | `opening-design.md` 里那份也叫「黄金三章铁律」，与 rules 那份同名不同源（不变量 3） | 改名为「前三章的任务清单」，并写明冲突时以 rules 的 300 字口径为准 |
| D | 料里两处指向**不存在的东西**：六个 `评分维度`（hook_strength 等全仓零命中）＋「情绪张力值指南」（`tension_level` 生产者早已整块删除） | 六维删除；张力四档保留但明说"系统不给你这个数"，要看走势调 `analyze_structure` |
| F | **第一口自己造出来的**：产地把"B 档"的定义与"平台线"的权威押在两份实测**零读者**的料上 ⇒ 那几条密度线没法执行；而「以平台线为准」是一句模型无从执行的指示 | 档位定义与每章底线**收进产地**（`refs` 那份改成只讲写法与往哪埋）；平台线改成"你读它之前它对你不存在，要用先 `read_file`" |
| G | 情绪标尺有两把：料要「-9 ~ +9（虐为负）」，观测侧记 `intensity` **1-10 不带方向** ⇒ "强度 8" 有两种读法，而 `analyze_structure` 只认 ≥7 | 数字整条去掉、料里的标尺对齐 1-10、方向交回四感那张词表（作者定形）|

⇒ 这些判据全部**认文本形状**（料是人写的 markdown，不是代码），但刻意只认
「必须出现的声明」与「不许出现的旧口径」，不认措辞的完整相似度 —— 否则判据会抓到
自己在料里写的事故说明（§E6 第一刀犯过这个错，第二口的 F 条**又犯了一次**：
`hooks-chapter.md` 里那句"每 3000 字…"的证词被 T34 抓到，处置照旧是**证词改成不点字面**，
而不是放宽判据）。
"""

import ast
import json
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
RULES_DIR = APP / "data" / "writing_rules"
REFS_DIR = APP / "langgraph_agent" / "data" / "writing_references"
CAPABILITY = APP / "prompt_registry" / "prompts" / "capabilities" / "chapter-dialogue.json"
DESLOP = APP / "tools" / "knowledge" / "deslop_tool.py"


def rule(name: str) -> str:
    """`rules/<name>.json` 的 `content` —— 那是模型唯一会被喂到的那一格。"""
    parsed = json.loads((RULES_DIR / name).read_text(encoding="utf-8"))
    return parsed["content"]


def ref(name: str) -> str:
    return (REFS_DIR / name).read_text(encoding="utf-8")


RHYTHM = rule("rhythm_control.json")
GOLDEN = rule("golden_three_chapters.json")
SHOW = rule("show_dont_tell.json")


def _section(text: str, heading: str) -> str:
    """取 `### <heading>` 那一节（到下一个 `### ` 为止）。

    为什么按小节切而不是全文：产地里每一节都是模型读到的一段独立话，
    把"另一节里恰好出现过 `read_file`"算成这一节的背书，判据就成了摆设。
    """
    start = text.index(heading)
    nxt = text.find("### ", start + len(heading))
    return text[start:nxt] if nxt > 0 else text[start:]

# 章尾禁项里可以被机器检的那五类（deslop 的 label 必须落在这个集合里）
DETECTABLE = ("总结式感悟", "升华式感叹", "哲理式收尾", "伏笔式预告", "预告腔")


# ═════════════════════ T34｜密度阈值：题材分档只有一个产地 ═════════════════════


def test_the_hook_density_ladder_has_one_home_and_drops_the_shot_in_number():
    """「每 500 字必须有一个钩子」是当初拍的，与网文实际与 refs 的分档都打脸（差 6 倍）。
    作者定形：3000/5000 那组是对的 ⇒ 分档住进 rules，500 那个数不许留在铁律里。"""
    assert "500 字" not in RHYTHM, "每 500 字一个钩子又长回来了 —— 它会与分档表同时生效"
    for need in ("3000 字", "5000 字", "爽文", "情感文"):
        assert need in RHYTHM, f"题材分档缺了「{need}」—— 产地不全，refs 那份就会被认为是另一套口径"


def test_the_platform_line_names_the_loading_act_not_just_who_wins():
    """起点 3000 / 番茄 1000 与题材分档并存时，必须有**一句**说清两者的关系。

    ⚠️ 这条判据在第三刀·第二口**被作者改口重写过**（原断言是 `"以平台线为准" in RHYTHM`）。
    原收法把权威交给了一份从没被读过的料：三份 `refs/rubric-*.md` 的实测读数是 **0 次**，
    于是"以平台线为准"是一句**模型无从执行**的指示 —— 它比不写更坏，因为模型会以为自己有那条线。
    ⇒ 新的形状：产地凡提到平台线，必须同时说出两件事 —— **没读过它就不存在**，
    以及**要用就先 `read_file`**（把装载动作写在让渡关系里，而不是假设它已经发生）。
    """
    seg = _section(RHYTHM, "钩子密度")
    assert "平台线" in seg and "rubric" in seg, "平台线的指路没了：那它就又变成一个无人认领的口径"
    assert "read_file" in seg, "让位给平台线却没说怎么拿到它 —— 那句话对没读过的人是不可执行的"
    assert "不存在" in seg or "没读" in seg, (
        "没写「读不到就没有这条线」的免责：模型会以为自己手上有一条它从没见过的通过线"
    )
    assert "以平台线为准" not in RHYTHM, (
        "那句无条件的让位回来了 —— 它押的是一份实测零读者的料（§E6 第三刀·第二口 F 条）"
    )


def test_hooks_chapter_no_longer_copies_the_numbers_it_should_reference():
    """`refs/hooks-chapter.md` 被读 0 次，却抄着一份与 rules 不同的密度表 ——
    它一旦被读，冲突就从潜在变成现实。改成引用之后，它只留 rules 没覆盖的"往哪埋"。"""
    text = ref("hooks-chapter.md")
    assert "3000 字" not in text and "5000 字" not in text, (
        "又抄了一份密度表 —— 抄的那份过期时不会有任何报错"
    )
    assert "rhythm_control" in text, "引用没写回去：读它的人不知道分档在哪"


# ═══════════════════ T35｜章尾禁项清单：唯一产地 + 检测器是它的子集 ═══════════════════


def _deslop_end_labels() -> tuple:
    """从 deslop_tool 里读 CHAPTER_END_PATTERNS 的 label（AST，不比对文案）。"""
    import ast

    tree = ast.parse(DESLOP.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "CHAPTER_END_PATTERNS" for t in node.targets
        ):
            labels = []
            for item in node.value.elts:
                labels.append(item.elts[1].value)   # (正则, label)
            return tuple(labels)
    raise AssertionError("CHAPTER_END_PATTERNS 不在了 —— 检测器被删，这份判据该跟着改")


def test_the_chapter_end_banned_list_has_one_home():
    """同一件"章尾不许这么收"以前有三处、条目互不重合：模型按一份自检说没问题，
    `deslop_chapter` 按另一份报出问题 —— 两个答案并存时作者永远不知道信谁。"""
    for label in DETECTABLE:
        assert label in GOLDEN, f"章尾禁项清单缺「{label}」—— 它不是产地了"
    assert "他睡着了" in GOLDEN, "平铺直叙那几条也不许丢（它们是 rules 独有的那半）"

    text = ref("hooks-chapter.md")
    assert "总结式感悟" not in text and "总结性感悟" not in text, (
        "又抄了一份章尾禁项清单 —— 两份清单的条目本来就不重合，那才是病"
    )
    assert "golden_three_chapters" in text, "引用没写回去"


def test_the_detector_only_checks_what_the_list_declares():
    """检测器的 label 必须是清单的**子集**（反向不成立：叙事判断正则抓不住，
    故意不检的两条在 deslop 的注释里说明了 —— 宁可少检也不假装检到）。"""
    labels = _deslop_end_labels()
    assert labels, "deslop 的章末模式空了"
    for label in labels:
        assert label in GOLDEN, (
            f"deslop 在检「{label}」，而唯一的清单里没有它 —— 这就是模型自检与工具报告分叉的现场"
        )


# ══════════════════ T36｜「黄金三章铁律」这个名字只有一个产地 ══════════════════


def test_the_golden_three_name_is_not_reused_in_the_reference():
    """§E6 第一刀把**工具侧**那份改了名，声明"铁律只住 rules/" —— 当时漏了 refs 这第三处：
    `opening-design.md` 里那一节标题就叫「黄金三章铁律」，内容却与 rules 那份不同源。
    判据当时没覆盖料，所以这个洞安静留着（同一族的第四次的形状：修了一处没修全部）。"""
    text = ref("opening-design.md")
    assert "## 黄金三章铁律" not in text, "又一个产地顶着同一个名字"
    assert "前三章的任务清单" in text, "改名之后要说清它是什么，不然读的人以为少了东西"
    assert "300 字" in text and "以它为准" in text, (
        "必须写明冲突时以 rules 的 300 字口径为准 —— 只改名不写覆盖关系，等于把矛盾藏进标题"
    )
    assert "黄金三章铁律" in GOLDEN, "rules 那份才是名字的家，它不许跟着丢"


def test_the_capability_body_stops_promising_a_tension_guide():
    """能力正文那行曾写「情绪节奏(波浪式推进+**张力指南**)」—— 而张力值的读数早没了。
    清单里的名字也是口径：它承诺了一个不存在的指南。"""
    body = CAPABILITY.read_text(encoding="utf-8")
    assert "张力指南" not in body, "正文又去承诺一个没有读数的指南"
    assert "钩子密度分档" in body, "那行得说出 rules 里真装了什么"


# ══════════════════ T37｜不许指示模型去读一个不存在的数（D 族） ══════════════════


FAKE_DIMENSIONS = ("hook_strength", "uniqueness", "suppression_depth",
                   "character_resolve", "catharsis_intensity", "hook_for_next")


def test_the_rules_stop_asking_for_scores_nothing_can_receive():
    """六个「评分维度（1-10）」全仓零命中（grep 只命中 json 自己）：规则要模型打分，
    没有任何地方接收、落盘或显示 ⇒ 模型只能编一个。这与 §E6 第一刀禁止的
    plausible default 同族，只是它长在料里而不是代码里。"""
    for name in FAKE_DIMENSIONS:
        assert name not in GOLDEN, f"「{name}」回来了 —— 它仍然没有任何读者"
        for other in (RHYTHM, SHOW):
            assert name not in other
    assert "评分维度" not in GOLDEN, "不许留一个没人接的评分框架"
    all_rules = "\n".join(p.read_text(encoding="utf-8") for p in RULES_DIR.glob("*.json"))
    assert not re.search(r"（1-10）|\(1-10\)", all_rules), (
        "任何「1-10 打分」的措辞都要求有一个接得住它的读数，现在没有"
    )


def test_the_pressure_ladder_says_the_system_does_not_give_that_number():
    """「根据当前情绪张力值调整写作策略」是一处**悬空引用**：`tension_level` 那一族状态字段
    的生产者早已整块删除（`state.py` 记着，判据是 `test_capability_registry.py::
    test_plot_phase_is_not_coming_back`——原先这里指的是 `test_prompt_registry.py`，
    那个文件是一个 pytest **一条也收不到**的 `main()` 诊断脚本，里面只有注释没有断言，
    所以那句话是"指着一个不存在的东西说它钉着"，本轮删掉那个文件并把指针改到这里）。
    四档策略本身有用，所以不删 —— 改成明说"这个数你自己判断，系统不给"。"""
    assert "根据当前情绪张力值" not in RHYTHM, "又是「照着这个数写」，而这个数不存在"
    assert "不给你" in RHYTHM and "生产者早已整块删除" in RHYTHM, (
        "必须把「系统没有这个数」当着模型说清，否则它只能编一个再照着编的数写"
    )
    assert "analyze_structure" in RHYTHM, "要指出真能拿到走势的那条路，而不是只删掉指引"
    assert "没有数据" in RHYTHM, "那一层零覆盖时的如实说法也要一并写清（§E6 不变量：没测到不说成 0）"
    for tier in ("低压", "中压", "高压", "极限"):
        assert tier in RHYTHM, f"四档策略丢了「{tier}」—— 收口径不该顺手丢掉有用的创作指导"


# ════════════ T40｜情绪标尺只有一把：料不许另起量纲（G 族·第二口） ════════════

#: 双极刻度（负到正）的形状。它一旦出现，"强度 8"就有两种读法，而 `analyze_structure`
#: 只认 `intensity` 1-10 里的 ≥7。
BIPOLAR = re.compile(r"[-−]\s*\d+\s*~\s*\+?\s*\d+")


def test_the_material_uses_the_one_ruler_the_system_keeps():
    """`refs/short-writing-workflow.md` 曾要求「每个情节点标注情绪强度（-9 ~ +9）」，
    而观测侧记的是 `intensity` **1-10（1=平淡，10=极致，不带方向）** —— 两把尺混用之后
    "强度 8" 到底是虐透了还是爽透了，两种读法都成立。

    这是 §E6 不变量 4 **换了对象没管住的第二半**：词表对账钉住了（四感），
    **标尺**却没有尺子钉 ⇒ 它可以在一份料里长出自己的量纲。作者定形：**数字整条去掉，
    标尺对齐 1-10，方向交回四感**（"虐/爽"是两种体验，不是一个数的两个符号）。
    """
    text = ref("short-writing-workflow.md")
    assert "情绪强度" in text, (
        "那一节被整条删了 —— 收量纲不等于丢掉「短篇要逐点标情绪」这条有用的指导"
    )
    seg = _section(text, "## 情绪标记")
    assert "1-10" in seg, "料里声明情绪强度却不写系统那把尺：它必须与 `intensity` 同一个量纲"
    assert not BIPOLAR.search(text), "双极刻度回来了，那是第二把尺"
    assert "[情绪优先]" in seg and "core_emotion" in seg, (
        "方向要交回四感那张词表（产地在能力正文），不许在这份料里另立一套情绪名字"
    )
    assert "没有数据" in seg, (
        "这条曲线能不能真被读出来取决于 `emotional_engine` 落没落盘 —— 那份免责必须写在料里，"
        "否则模型会拿自己标的分数向作者汇报「这本书的情绪曲线是…」"
    )


def test_no_other_material_invents_an_emotion_scale():
    """12 份 refs 全扫：凡声明「情绪强度」的地方都必须写 1-10、都不许有第二把尺。

    只盯出问题那一份，等于假设只有它犯过这个错 —— 而这一族病每次都是
    **「产地没找全」**（与 T38 是同一条教训的两次应用）。
    """
    checked = 0
    for p in sorted(REFS_DIR.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        if "情绪强度" not in text:
            continue
        checked += 1
        assert "1-10" in text, f"{p.name} 声明了情绪强度却没写 1-10"
        assert not BIPOLAR.search(text), f"{p.name} 用了第二把尺"
    assert checked, "没有任何一份料再提情绪强度 —— 那要么这条指导被删了，要么这一格尺子没了读者"


# ═══════ T41｜产地不许把「这说的到底是什么」押在装载不到的料上（F 族·上一口造的） ═══════


def test_the_density_ladder_defines_its_own_units():
    """上一口把「爽文每 3000 字至少 1 个 **B 档**钩子」写进产地，而 A/B/C 的定义留在
    `refs/hooks-chapter.md` —— 那份的实测读数是 **0 次**。于是那三条密度线**没法执行**：
    模型拿到「B 档」却不知道 B 档是什么。

    ⚠️ 这是一次**倒退，且是上一口自己造的**（原来那句「每 500 字一个钩子」虽然数错了，
    但它自足）。所以这条判据钉的是「产地必须自带它所用单位的定义」，而不是"别处不许抄"。
    """
    seg = _section(RHYTHM, "钩子密度")
    for tier in ("A 档", "B 档", "C 档"):
        assert tier in seg, f"档位「{tier}」的定义不在产地里：引用它的那几条线就成了空话"
    assert "付费" in seg and "等到明天" in seg, "档位要有可判的含义，不能只留三个字母"

    body = ref("hooks-chapter.md")
    assert "读者愿意付费看的转折点" not in body, (
        "定义又被抄回 refs 了 —— 那就是第二个产地，两份会各说一套"
    )
    assert "rhythm_control" in body, "指路要留着：那份只管钩子长什么样与往哪埋"


def test_the_per_chapter_floor_is_declared_where_the_units_are():
    """「每章至少 1 个 B 档钩子」是按章的**底线**，与按字数的密度是两件事；
    它以前只写在零读者的那份里 ⇒ 读过产地的人会把密度当成全部要求。"""
    seg = _section(RHYTHM, "钩子密度")
    assert "底线" in seg and "每章至少 1 个 B 档" in seg, "底线没进产地"
    assert "两件事" in seg or "两条都要" in seg, (
        "必须说出底线与密度并存，否则「每 5000 字 1 个」会被读成「一章 3000 字就可以没有」"
    )


# ═══════ T48｜**模型眼前**的每一个料路径都必须指到盘上真有的文件 ═══════

CAP_DIR = APP / "prompt_registry" / "prompts" / "capabilities"
# 名字里不许带 PATH：`test_global_paths.py` 那条"全局路径常量不许是进程相对"的尺子会把
# 任何 `*_PATH = re.compile(...)` 当成路径常量抓出来（本口第一版就叫 `_PATH`，被它当场抓到）。
# 那条判据是对的 —— 处置是改名，不是放宽它。
_MATERIAL_POINTER = re.compile(r"\b(refs|rules)/([A-Za-z0-9_\-]+\.(?:md|json))")


def _model_facing_texts():
    """只扫**会递给模型**的三类文本：能力正文、12 份 refs、3 份 rules 的 `content`。

    为什么不扫整棵 `app/`（那才是本仓一贯的"射程扩到全仓"打法）：源代码注释里满是
    `refs/xxx.md` 这种占位符（`file_tools.py:388`、`registry.py:354`…），扫进去就是把
    判据写成必红，而下一步一定是放宽 —— 这条病的定义是"**模型**被指到一个不存在的东西"，
    所以边界就按"模型的可见面"划。
    """
    out = {}
    for p in sorted(CAP_DIR.glob("*.json")):
        out[f"capabilities/{p.name}"] = p.read_text(encoding="utf-8")
    for p in sorted(REFS_DIR.glob("*.md")):
        out[f"refs/{p.name}"] = p.read_text(encoding="utf-8")
    for p in sorted(RULES_DIR.glob("*.json")):
        out[f"rules/{p.name}"] = json.loads(p.read_text(encoding="utf-8"))["content"]
    return out


def _dangling(text: str) -> list:
    """这段文本里指到**盘上不存在**的料路径。"""
    bad = []
    for prefix, name in _MATERIAL_POINTER.findall(text):
        if name.startswith(("xxx", "yyy", "<")) or "*" in name:
            continue          # 占位符不算指针（它们出现在"举例"的语气里）
        target = REFS_DIR / name if prefix == "refs" else RULES_DIR / name
        if not target.exists():
            bad.append(f"{prefix}/{name}")
    return bad


def test_no_material_points_at_a_reference_that_is_not_on_disk():
    """这一口删掉 `refs/show-dont-tell.md`，而常驻能力正文里正好有一行指着它 ——
    删料的那一刻就把这条病变成了**现场**：模型照那句话调 `read_file` 只会拿到"文件不存在"，
    而它会以为系统坏了（§E6 第三刀·第一口 D 那条"悬空引用"，只不过那次指的是不存在的**读数**）。

    本仓早就有一条同族封条，但它只管**工具名**（`test_prompt_never_points_at_a_tool_that_does_not_exist`）；
    料路径没人管 —— 于是"料里指路"成了唯一没人核对的指针面。**指路了≠会被走**（契约 27）
    的前提是那条路**存在**。
    """
    checked = 0
    for where, text in _model_facing_texts().items():
        found = _dangling(text)
        checked += len(_MATERIAL_POINTER.findall(text))
        assert not found, f"{where} 指路 {found}，盘上没有这些文件 —— 模型照着读只会得到「文件不存在」"
    assert checked > 20, f"只核对到 {checked} 个料路径指针，多半是正则没抓到东西"


def test_the_dangling_pointer_check_itself_is_not_a_no_op():
    """上一条件"盘上没有悬空"，这一条件"**如果有，这把尺子量得出来**"。

    两条都要：只写前一条的话，`_dangling` 退化成恒空（正则写错、目录拼错、存在性核对被删）
    都会让它**永远绿**，而那份绿看着正是"我们核对过了"。变异验真第一次跑就抓到我自己
    把 `assert target.exists()` 改成 `assert True or ...` 时全线无感 —— 所以这条不是装饰。
    """
    assert _dangling('读它：refs/definitely-not-on-disk.md 与 rules/nope_too.json') == [
        "refs/definitely-not-on-disk.md", "rules/nope_too.json"]
    assert _dangling("读它：refs/hooks-chapter.md 与 rules/rhythm_control.json") == []
    assert _dangling("占位符：refs/xxx.md、refs/rubric-*.md") == [], "举例语气不该被抓"


# ═══════ T49｜短篇那族的数字：允许三份副本，但它们必须逐字相等 ═══════

SHORT_TOOL = APP / "tools" / "knowledge" / "short_story_tool.py"
SHORT_CAP = CAP_DIR / "short-story.json"
SHORT_REF = "short-writing-workflow.md"


def _ratio_from_code() -> tuple:
    """从 AST 取 `SINGLE_CURVE_RATIO` —— 那份是**执行者**（`_word_quota` 真的按它切字数配额）。"""
    tree = ast.parse(SHORT_TOOL.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "SINGLE_CURVE_RATIO" for t in node.targets
        ):
            return tuple(
                (e.elts[0].value, e.elts[1].value) for e in node.value.elts
            )
    raise AssertionError("`SINGLE_CURVE_RATIO` 不在了 —— 那这条封条就没了执行者")


def _ratio_from_text(text: str) -> tuple:
    """抓「引入(20%) → 铺垫(30%) → …」那一串箭头。空格与百分号写法允许不同，**数不许不同**。"""
    pairs = re.findall(r"([\u4e00-\u9fa5]{2})\s*\(\s*(\d+)\s*%\s*\)", text)
    return tuple((name, int(pct)) for name, pct in pairs)


def test_the_single_curve_ratio_agrees_across_the_code_and_both_materials():
    """同一份配比住在三处：工具常量（切字数配额用它）、`short-story` 能力正文、
    `refs/short-writing-workflow.md`。三处**目前**逐字相等 —— 而"目前相等"不是契约。

    为什么不收成单产地（这是本仓第一次**允许**副本，所以理由必须写下来）：
    这三个消费者互不可见。代码那份是算术；能力正文只在 `use_capability` 命中后才存在
    （实测 61 轮里只命中 **1** 次）；那份 refs 要 `read_file` 才存在。
    把数字从任何一侧抽走，那一侧就当场不可执行 —— 与 §E6 第三刀·第二口 F
    「把定义押在装载不到的料上」是同一件事的另一面。
    ⇒ 形状改成**等值封条**：副本可以存在，但漂移必须被抓到（同 T35 拿 AST 比对 label、
    T38/T39 把两侧词表钉成同一集合那两个先例）。
    """
    ratio = _ratio_from_code()
    assert ratio == (("引入", 20), ("铺垫", 30), ("转折", 30), ("引爆", 15), ("收束", 5)), (
        f"配比本身被改了（{ratio}）—— 改了执行者就得同时改判据，别让它悄悄漂"
    )
    for where, text in (("能力正文", SHORT_CAP.read_text(encoding="utf-8")),
                        ("refs 那份", ref(SHORT_REF))):
        got = _ratio_from_text(text)
        assert got == ratio, f"{where} 的单曲线配比与代码那份不等：{got} ≠ {ratio}"
        # 副本必须**当场承认自己是副本**并指出执行者：只钉等值，读料的人仍然不知道自己
        # 手上那份是第二份，会拿它去算字数（契约 21 那句"让渡权威要说出怎么拿到权威"的形状）。
        assert "同源" in text or "副本" in text, (
            f"{where} 没说这条配比是副本 —— 等值封条护得住数，护不住「改一处不改另一处」这个人"
        )
        assert "write_short_story" in text and "配额" in text, (
            f"{where} 没指出执行者是工具的字数配额 —— 模型会以为自己的乘法更权威"
        )


def test_the_short_form_rhythm_thresholds_agree_between_the_two_materials():
    """三条节奏阈值（每 N 字一个小冲突 / 虐点间隔 ≤N% / 最大爽点落在 A-B%）住在能力正文与
    refs 两份里，措辞不同（"每 300 字" vs "每300字"）—— 所以判据抓的是**数值集合**，不是字符串。

    两侧都必须**只有一套数**：如果哪天一侧冒出第二个"每 200 字"，抓出来的是它自己。

    ⚠️ 三条都**按行锚**取数而不是全文扫：那份 refs 里还住着对话占比（45-65%）、
    伤人性对话（35-45%）、对话条数/千字（12-18）这些**别的事**的数 —— 全文正则会把它们
    一起抓进"爽点位置"那一格里，报出一个假的不一致（本口第一版就是这么红的）。
    按行锚还有一层好处：判据抓到的是"那一行说的数"，与人的读法一致。
    """
    cap = SHORT_CAP.read_text(encoding="utf-8")
    body = ref(SHORT_REF)

    def triple(text: str) -> tuple:
        per, gap, peak = set(), set(), set()
        for line in text.splitlines():
            if "小冲突" in line:
                per |= set(re.findall(r"每\s*(\d+)\s*字", line))
            if "间隔" in line:
                gap |= set(re.findall(r"(\d+)\s*%", line))
            if "爽点" in line and ("位置" in line or "落在" in line or "必须在" in line):
                peak |= set(re.findall(r"(\d{2}-\d{2})", line))
        return per, gap, peak

    cap_per, cap_gap, cap_peak = triple(cap)
    ref_per, ref_gap, ref_peak = triple(body)
    assert cap_per == ref_per, f"每多少字一个小冲突两边不一致：{cap_per} vs {ref_per}"
    assert cap_gap == ref_gap, f"虐点间隔两边不一致：{cap_gap} vs {ref_gap}"
    assert cap_peak == ref_peak, f"最大爽点的位置区间两边不一致：{cap_peak} vs {ref_peak}"
    assert cap_per and cap_gap and cap_peak, "三条里有任何一条彻底消失了 —— 那这条封条就是空转"
    assert cap_per == {"300"} and cap_gap == {"30"} and cap_peak == {"70-85"}, (
        f"三条阈值本身被改了（{cap_per} / {cap_gap} / {cap_peak}）"
        "—— 改数值要过作者定形，不许顺着这条刀悄悄换数"
    )

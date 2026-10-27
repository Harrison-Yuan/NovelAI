"""工艺料的**口径单一产地**判据（`docs/harness-alignment.md` §E6 第三刀第一刀口：A+B+D）。

这一刀不动装载机制、不删料，只做一件事：**同一件工艺要求只许有一个产地**。
起因是实读 16 份料撞出来的四处口径病（读数 `scripts/report_craft_loading.py` 提供了
"哪份料真有人读"的证据，才敢动内容）：

| 编号 | 病灶 | 收法 |
|---|---|---|
| A | 钩子/情绪密度四个产地四组数（rules 每 500 字 / refs 爽文 3000 / 情感文 5000 / 起点 3000 / 番茄 1000） | 题材分档落进 `rules/rhythm_control.json`（被读的那一族），`hooks-chapter.md` 那份改成引用；平台线声明为**覆盖**不是并列 |
| B | 章尾禁止清单三个产地、条目互不重合（`golden_three_chapters` 禁"他睡着了"，`hooks-chapter` 禁"总结感悟"，`deslop` 检 5 条正则） | 清单唯一产地 = `rules/golden_three_chapters.json`；`deslop_chapter` 的可检 label 必须是它的子集 |
| C | `opening-design.md` 里那份也叫「黄金三章铁律」，与 rules 那份同名不同源（不变量 3） | 改名为「前三章的任务清单」，并写明冲突时以 rules 的 300 字口径为准 |
| D | 料里两处指向**不存在的东西**：六个 `评分维度`（hook_strength 等全仓零命中）＋「情绪张力值指南」（`tension_level` 生产者早已整块删除） | 六维删除；张力四档保留但明说"系统不给你这个数"，要看走势调 `analyze_structure` |

⇒ 这些判据全部**认文本形状**（料是人写的 markdown，不是代码），但刻意只认
「必须出现的声明」与「不许出现的旧口径」，不认措辞的完整相似度 —— 否则判据会抓到
自己在料里写的事故说明（§E6 第一刀犯过这个错，处置是升尺子层级而不是放宽判据）。
"""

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

# 章尾禁项里可以被机器检的那五类（deslop 的 label 必须落在这个集合里）
DETECTABLE = ("总结式感悟", "升华式感叹", "哲理式收尾", "伏笔式预告", "预告腔")


# ═════════════════════ T34｜密度阈值：题材分档只有一个产地 ═════════════════════


def test_the_hook_density_ladder_has_one_home_and_drops_the_shot_in_number():
    """「每 500 字必须有一个钩子」是当初拍的，与网文实际与 refs 的分档都打脸（差 6 倍）。
    作者定形：3000/5000 那组是对的 ⇒ 分档住进 rules，500 那个数不许留在铁律里。"""
    assert "500 字" not in RHYTHM, "每 500 字一个钩子又长回来了 —— 它会与分档表同时生效"
    for need in ("3000 字", "5000 字", "爽文", "情感文"):
        assert need in RHYTHM, f"题材分档缺了「{need}」—— 产地不全，refs 那份就会被认为是另一套口径"


def test_the_platform_line_is_declared_as_override_not_alongside():
    """起点 3000 / 番茄 1000 与题材分档并存时，必须有**一句**说清谁覆盖谁。
    没有这句，模型读到两份就自己挑一份，而挑到哪份没有任何一处知道。"""
    assert "以平台线为准" in RHYTHM and "覆盖" in RHYTHM, "覆盖关系没写：两叠阈值会各说一套"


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
    的生产者早已整块删除（`state.py` 记着，`test_prompt_registry.py` 也钉着）。
    四档策略本身有用，所以不删 —— 改成明说"这个数你自己判断，系统不给"。"""
    assert "根据当前情绪张力值" not in RHYTHM, "又是「照着这个数写」，而这个数不存在"
    assert "不给你" in RHYTHM and "生产者早已整块删除" in RHYTHM, (
        "必须把「系统没有这个数」当着模型说清，否则它只能编一个再照着编的数写"
    )
    assert "analyze_structure" in RHYTHM, "要指出真能拿到走势的那条路，而不是只删掉指引"
    assert "没有数据" in RHYTHM, "那一层零覆盖时的如实说法也要一并写清（§E6 不变量：没测到不说成 0）"
    for tier in ("低压", "中压", "高压", "极限"):
        assert tier in RHYTHM, f"四档策略丢了「{tier}」—— 收口径不该顺手丢掉有用的创作指导"

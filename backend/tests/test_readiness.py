"""作者地基的现状判据（`services/world_bible/readiness.py`）—— L1-12 阶段 1 的第一刀。

要治的是作者报的那件事：**新手不知道如何入手，而 agent 连"盘上有几份地基"都不知道。**
它不是没去读那三份 JSON，是**不知道存在**（`[数据文件]` 清单里从来没列过它们），
于是它既说不出作者缺什么，也会去问作者要盘上已经有的东西。

钉五组，各管一件事：
· **P** 判据本体（纯函数）：四态互斥穷尽、"读不懂"优先于"缺不缺"、空壳不算内容、三张表同源；
· **R** 只读消费：新书四格皆 absent 且**盘面一个字节不多**；真实形状（读不懂的那部书）
      不许被报成 absent —— 这是 v5.7 那一族的正面断言；
· **S** 念给模型听的那段话：注册 ≠ 挂载（两条一起断）、行动边界必须在段里；
· **B** 射程边界：这一格**不回答"能不能动笔"**。那条判据的依据不在盘上，
      在这里造布尔闸门就是刚删掉的 `detect_gaps` 第二版。
· **C** 内容投影（阶段 2 的 B）：哪一栏算作者写的设计、预算与截断的如实披露。
      这一组的三条"不许"都来自 2026-10-23 的实测，不是设想：角色的 `description`
      是采纳候选时从状态账本镜像过来的一句话（面板没有入口写它，而那句话在上下文里已有家）、
      `importance` 27/27 全是默认值 5（所以不许据它排序）、嵌套模型的对象永远非空
      （所以取值必须取到叶子）。
"""

import ast
import asyncio
import json
from pathlib import Path

import pytest

from app.services.world_bible.readiness import (
    CONTENT_FIELDS,
    FOUNDATION_MODULES,
    STATE_ABSENT,
    STATE_EMPTY,
    STATE_FILLED,
    STATE_UNREADABLE,
    content_count_of,
    design_line,
    design_lines,
    partition_state,
    read_foundations,
    take_within_budget,
)
from app.services.world_bible.assets import ASSET_MODULES
from app.services.world_bible.manager import WorldBibleManager

APP = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"

#: 实测形状（作者真实作品 `372bf698` 的 outline.json 缩到 6 卷，同一份证物）
UNREADABLE_OUTLINE = {
    "version": "4.0",
    "logline": "少年在宇宙中向上",
    "volumes": [
        {"no": i, "name": f"第{i}卷", "what_happens": "事件"} for i in range(1, 7)
    ],
}


@pytest.fixture
def work(tmp_path):
    root = tmp_path / "book"
    (root / WB).mkdir(parents=True)
    WorldBibleManager.clear_cache()
    yield root
    WorldBibleManager.clear_cache()


def _write(root, module, doc):
    (root / WB / f"{module}.json").write_text(
        json.dumps(doc, ensure_ascii=False), "utf-8"
    )


# ═══════════════════════ P：判据本体（纯函数） ═══════════════════════


def test_unreadable_outranks_missing_because_the_count_is_unknown_not_zero():
    """读不懂排在"没有"之前：那一刻条目数是**未知**，不是零。

    反过来排就会说出假警报："你还没有大纲"——而那部书的大纲有 6 卷在盘上（v5.7 的证物）。
    假警报的代价本仓量过两次：`detect_gaps` 每轮教模型怀疑一本有大纲的书，删了。
    """
    assert partition_state("outline", None, "结构对不上（12 处）") == STATE_UNREADABLE
    assert partition_state("outline", {"volumes": 6}) == STATE_FILLED
    assert partition_state("outline", None) == STATE_ABSENT
    # 空 dict 与 None 也不许并格：读出来是个空对象，与"盘上没这份文件"是两种事实
    assert partition_state("outline", {}) == STATE_EMPTY


def test_an_empty_shell_is_not_content():
    """实测：那部书 `characters` 有 **2 个分类、0 个角色**。

    把外壳当内容，判据就会说"作者有人物了"，而面板上一个人也没有。
    所以"算不算内容"由 `CONTENT_FIELDS` 逐模块点名，其余计数只能用来把话说清楚。
    """
    counts = {"categories": 2, "characters": 0}
    assert partition_state("characters", counts) == STATE_EMPTY
    assert content_count_of("characters", counts) == 0
    assert content_count_of("characters", {"categories": 2, "characters": 3}) == 3


def test_the_multi_subject_partition_counts_every_subject_field():
    """设定这一格没有单一主体（概念/体系/地点/组织都算内容）。

    漏点一个字段，那种"作者只建了组织"的书就会被说成"还没有设定"。
    """
    assert partition_state(
        "worldbuilding", {"organizations": 4, "concepts": 0, "power_systems": 0, "locations": 0}
    ) == STATE_FILLED


def test_the_three_tables_are_the_same_on_both_sides():
    """`FOUNDATION_MODULES` / `CONTENT_FIELDS` / 存储层的分区表必须同源。

    三张表各写一遍"这一格算什么"，迟早有一处认得 `worldbuilding` 而另一处不认得 ——
    那种漏法的表现是某一格永远判不出来，而没有任何一条测试会红。
    """
    from app.services.world_bible.storage import WorldBibleStorage

    assert set(CONTENT_FIELDS) == set(FOUNDATION_MODULES), "点名表与射程表不是同一批格子"
    assert set(FOUNDATION_MODULES) <= set(ASSET_MODULES), "地基射程越出了作者资产的五个模块"
    assert set(FOUNDATION_MODULES) <= set(WorldBibleStorage._PARTITION_MODELS), \
        "这一格没有对应的 load_* 可问"
    for fields in CONTENT_FIELDS.values():
        assert fields, "主体字段不许是空表 —— 那会把这一格永远判成 empty"


def test_foreshadowing_is_deliberately_not_a_foundation():
    """伏笔**不在**地基四格里，这条要显式钉住，否则下一个人会"补全"它。

    它是写作过程中登记的账（`Foreshadowing.planted_at` 是必填章号），不是开书前的地基。
    把它算进"缺什么"，就会在一本还没开写的书上说"你缺伏笔"——
    与刚删掉的 `detect_gaps` 那条"伏笔状态异常"是同一类假警报。
    """
    assert "foreshadowing" not in FOUNDATION_MODULES
    assert "foreshadowing" in ASSET_MODULES, "它是作者资产，只是不是地基（两个问题）"


# ═══════════════════════ R：只读消费 ═══════════════════════


def test_a_new_book_reads_as_four_absent_partitions(work):
    """新书四格皆 absent。"""
    foundations = read_foundations(work)
    assert [p.state for p in foundations.partitions] == [STATE_ABSENT] * 4
    assert {p.module for p in foundations.missing} == set(FOUNDATION_MODULES)
    assert foundations.filled == []


def test_reading_the_foundations_creates_nothing_at_all(tmp_path):
    """**只读封条**：判据说"还没有"的时候，不许顺手把目录建出来。

    ⚠️ 这条必须用一部**连 `world_bible/` 都还没有**的书来测。先前它写在上面那条测试里，
    而那条的 fixture 先 `mkdir` 了目录 ⇒ `mkdir(exist_ok=True)` 成了空操作，
    变异（在 `read_foundations` 里插一句 `_ensure_wb_dir()`）**全绿存活** ——
    它测的是空气。与 v5.4"恰好先落过一版基线所以看不见"是同一种洞：
    **只读封条的 fixture 不许比被测代码先做过它要做的事。**
    指纹也比 `(路径, 类型, 长度, mtime_ns)`：只比路径集合，抓不到原地重写。
    """
    book = tmp_path / "brand-new"
    book.mkdir()

    def digest() -> dict:
        return {
            str(p.relative_to(book)): ("d" if p.is_dir() else "f", p.lstat().st_size,
                                       p.lstat().st_mtime_ns)
            for p in sorted(book.rglob("*"))
        }

    before = digest()
    assert before == {}, "这部新书本来就不该有目录 —— 那样这条封条又空转了"

    foundations = read_foundations(book)
    assert [p.state for p in foundations.partitions] == [STATE_ABSENT] * 4
    assert digest() == before, "只读的判据改变了作品目录"


def test_the_unreadable_outline_is_never_reported_as_absent(work):
    """证物级的一条：那部有 6 卷大纲的书，判据必须说"读不懂"，不许说"没有"。

    这是 `v5.7` 那条防线在**读侧的第二个消费者**。两处各判一遍"读不读得懂"，
    迟早一边拦着保存、一边告诉模型"作者还没写大纲" —— 同一件事只有一个产地
    （这里问的是 `storage.read_error`，与保存侧同一句回答）。
    """
    _write(work, "outline", UNREADABLE_OUTLINE)
    foundations = read_foundations(work)

    outline = foundations.of("outline")
    assert outline.state == STATE_UNREADABLE
    assert "12" in outline.reason, outline.reason
    assert outline.path.endswith("outline.json")
    assert outline in foundations.blocked, "读不懂的那格该出现在 blocked 里"
    assert outline not in foundations.missing, "它不是缺口，是障碍 —— 两种动作不同"


def test_an_empty_shell_is_distinguishable_from_a_blank_slate(work):
    """"建了两个分类、一个人也没放"必须与"什么都没建"说得不一样的话。

    前者要问的是"先往哪个分类里放第一个人"，后者要问的是"这本书记不记得要有谁"。
    并成一格，引导就会问错问题。
    """
    _write(work, "characters", {"categories": [{"id": "c1", "name": "主角"}]})
    partition = read_foundations(work).of("characters")
    assert partition.state == STATE_EMPTY
    assert partition.shells == {"categories": 1}, partition.shells


def test_a_filled_partition_reports_its_own_numbers(work):
    """走**作者真实的保存链**造一份有内容的矛盾，不在测试里手写 JSON 形状。

    （这条不是讲究：第一版这里手写了 `type: "interpersonal"`、`status: "active"`，
    两个都不是模型认的值 ⇒ 这一格被判成 unreadable，测试红的是我的假数据而不是判据。
    判据的输入必须是真的送达过盘上的那一份。）
    """
    from app.services.world_bible.models import Conflict
    from app.services.world_bible.manager import WorldBibleManager

    body = WorldBibleManager.get_instance(work)
    body.conflicts.conflicts.append(
        Conflict(id="k1", name="主角与宗门", type="person_vs_society", description="")
    )
    body.save_module("conflicts")

    partition = read_foundations(work).of("conflicts")
    assert partition.state == STATE_FILLED
    assert partition.content_count == 1


def test_a_single_subject_line_does_not_repeat_itself(work, monkeypatch):
    """只有一个主体字段时不许再拼 `1 条（conflicts 1）` —— 同义反复的括号是噪声。

    这条钉的是**措辞的射程**：细节只在多主体并存时帮到模型（设定 = 概念 27、体系 3）。
    段里的字每多一行都在花上下文预算，说重复的话不是"更清楚"。
    """
    from app.prompt_registry.providers.builtin import foundation_section
    from app.services.world_bible.models import Conflict
    from app.services.world_bible.manager import WorldBibleManager

    body = WorldBibleManager.get_instance(work)
    body.conflicts.conflicts.append(
        Conflict(id="k1", name="主角与宗门", type="person_vs_society", description="")
    )
    body.save_module("conflicts")
    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work
    )

    text = foundation_section({"core": {}})
    assert "- 矛盾：1 条：\n" in text, text
    assert "conflicts 1）" not in text


# ═══════════════════════ S：念给模型听的那段话 ═══════════════════════


def test_the_section_is_registered_and_mounted():
    """**注册 ≠ 挂载**（同一处已栽过两次：`quality_debt`、`plot_phase`）。

    新增一段必须同时动注册表与挂载清单，两条一起断。

    挂载清单过去是 `agent_node._build_dynamic_context` 里手写的 9 项，所以这条曾经
    去 grep 那个函数的源码。v3 起它由 resident 能力在 `prompts/capabilities/*.json`
    的 `context_sections` 里声明、经 `PromptRegistry.mounted_context_sections()` 取出 ——
    于是判据从"源码里有没有这行字"升级成"运行时拿到的清单里有没有它"，
    前者会因为改名而假失败、因为注释而假通过，后者两样都不会。
    """
    from app.prompt_registry.providers import BUILTIN_SECTIONS
    from app.prompt_registry import get_prompt_registry

    registered = {sid for sid, _ in BUILTIN_SECTIONS}
    assert "foundation" in registered, "只注册不挂载：算得再准模型也一个字看不到"

    assert "foundation" in get_prompt_registry().mounted_context_sections(), (
        "注入清单里没有它 —— 这段永远进不了上下文"
    )


def test_the_unreadable_line_tells_the_model_where_the_content_is(work, monkeypatch):
    """读不懂那一格必须给**可执行的下一步**（read_file 那个路径），并且当场禁止说"还没写"。

    只说"读不懂"，模型下一句就是"你还没写大纲吧"——那正是把系统的失败转嫁给作者的措辞。
    """
    from app.prompt_registry.providers.builtin import foundation_section

    _write(work, "outline", UNREADABLE_OUTLINE)
    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work
    )
    text = foundation_section({"core": {}})

    assert "## 作者地基" in text
    assert "大纲：这份文件我们读不懂" in text
    assert "read_file" in text
    assert "「还没有写」" in text, "少了那句禁令，模型会替系统把失败说成作者的缺失"


def test_the_section_carries_the_action_boundaries_not_just_the_gaps(work, monkeypatch):
    """段里的三句行动边界是判据的一部分，不是文案装饰。

    · 并行无先后（作者原话）——写成"先做 X"就成了没人要的闸门；
    · 不替作者编设定 —— 这是"给方向或模板"与"代笔"的分界；
    · 会改变故事走向的取舍归作者 —— 这条线由作者本人定（阶段 1 采用他的话），
      写进段里才算生效过，只写在文档里等于没写。
    """
    from app.prompt_registry.providers.builtin import foundation_section

    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work
    )
    text = foundation_section({"core": {}})
    for phrase in ("并行、互相依赖", "没有先后顺序", "不替作者编设定", "由作者决策"):
        assert phrase in text, f"段里少了那句行动边界：{phrase}"
    assert "先设计设定" not in text and "第一步" not in text


def test_the_section_reaches_the_dynamic_context_of_a_real_turn(work, monkeypatch):
    """真链：`_build_dynamic_context` 的产出里必须有这一段。

    上面那条封条钉的是"注入清单里写了这个名字"，这条钉的是"模型这一轮真收到了"——
    两者不等价：`agent_system.json` 不声明 `context_policy`，段完全走动态上下文这条路，
    而 `build_context_sections` 对 optional 段是**静默跳过**的（算错一个 import，
    这段就永远进不了上下文，没有任何一条测试会红 —— 与 `quality_debt` 断两代同形）。
    """
    from app.langgraph_agent.nodes.agent_node import _build_dynamic_context

    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work
    )
    text = asyncio.run(_build_dynamic_context({"core": {"novel_context": {}}}))
    assert "## 作者地基" in text, "注册了、也挂进清单了，但这一段没到模型眼前"


def test_no_project_open_emits_nothing(work):
    """没开作品时整段静默 —— 不许说"四份都没有"（那是把"不知道"说成"没有"）。"""
    from app.prompt_registry.providers.builtin import foundation_section

    assert foundation_section({"core": {}}) == ""


# ═══════════════════════ B：射程边界 ═══════════════════════


def test_this_judgement_never_claims_writing_readiness():
    """这一格**不回答**"能不能动笔"，也不许长出回答它的字段。

    依据不在盘上：动笔的前提是作者有一个念头、这一轮想写哪一章，那是会话里的信息。
    在这里造一个 `writing_ready` 布尔，等于把刚删掉的 `detect_gaps` 换件衣服请回来
    —— 而它这次会穿着"判据"的衣服，更难被删。
    """
    source = (APP / "services" / "world_bible" / "readiness.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name.lower())
        if isinstance(node, ast.Attribute):
            names.add(node.attr.lower())
        if isinstance(node, ast.Name):
            names.add(node.id.lower())
    forbidden = {"writing_ready", "can_start", "ready_to_write", "can_write", "gate"}
    assert not (names & forbidden), f"判据越界长出了闸门：{sorted(names & forbidden)}"


# ═══════════════ C：内容投影 —— 哪一栏算作者写的设计（阶段 2 的 B） ═══════════════


def _concept(name, *, category="能力系统", description="", importance=5):
    from app.services.world_bible.models import Concept

    return Concept(id=name, name=name, category=category,
                   description=description, importance=importance)


def _partition(module, content):
    """直接搭一个 filled 的 Partition 给纯函数用（不碰盘：这一组测的是投影，不是 IO）。"""
    from app.services.world_bible.readiness import Partition

    counts = {k: len(v) for k, v in content.items()}
    return Partition(module, module, partition_state(module, counts),
                     counts=counts, content=content)


def test_the_character_status_mirror_is_not_design_content():
    """角色的 `description` **不进地基段**。这不是洁癖，是实测撞出来的两个家：
    《吞噬星空》5 个角色的 `description` 与状态账本的 `current_status` 字面完全相同
    （连章号都一样），因为采纳候选那条路把账本那句搬进了资产；而角色面板上
    根本没有写这一栏的控件。那句话的家是「角色当前状态」（按最近出场章筛过、每章刷新），
    地基段再念一遍，长跑的书里就是两条互相矛盾的"罗峰现在的状态"。
    """
    from app.services.world_bible.models import Character, DataSource

    c = Character(id="罗峰", name="罗峰", description="首战胜利，拒绝暴露秘密，心口气息异动",
                  source=DataSource.L1_EXTRACTED)
    assert design_line("characters", "characters", c) == "- 罗峰"


def test_an_empty_nested_model_prints_no_labels_at_all():
    """嵌套模型的对象**永远非空**：`BasicInfo(age=None, gender=None, race=None, occupation=None)`
    曾被探测记成"有值 5/5"。所以取值取到叶子，全空就一个标签都不印 ——
    否则模型收到的是一串 `- 罗华（性格：；背景：；基本信息：）`。
    """
    from app.services.world_bible.models import Character

    c = Character(id="罗华", name="罗华", aliases=["小华"])
    assert design_line("characters", "characters", c) == "- 罗华（别名：小华）"


def test_a_name_that_equals_the_note_is_printed_once():
    """实测：采纳候选写进来的矛盾 `name == description`（1/1 条）。印两遍是噪声。"""
    from app.services.world_bible.models import Conflict

    k = Conflict(id="k1", name="季杳与猎手的追捕对抗", type="external",
                 description="季杳与猎手的追捕对抗")
    line = design_line("conflicts", "conflicts", k)
    assert line.count("季杳与猎手的追捕对抗") == 1, line


def test_an_enum_prints_its_value_not_our_class_name():
    """`str(ConflictStatus.ONGOING)` 是 `ConflictStatus.ONGOING` —— 模型不需要我们的类名。"""
    from app.services.world_bible.models import Conflict

    k = Conflict(id="k1", name="夺嫡", type="external", description="两派相争",
                 status="ongoing")
    assert "状态：ongoing" in design_line("conflicts", "conflicts", k)
    assert "ConflictStatus" not in design_line("conflicts", "conflicts", k)


def test_the_default_importance_is_not_a_fact_the_author_asserted():
    """判据②：真实作品里 27 个概念的 `importance` **全是 5**（`candidates.py` 里那句 `or 5`）。

    默认值不是作者做过的事实，印出来就是替他编一个他没做过的判断；
    而整行相等断言顺带钉住"这行里没有重要性"这件事本身。
    """
    line = design_line("worldbuilding", "concepts",
                       _concept("基因原能", description="人类优化基因后的力量"))
    assert line == "- 基因原能（能力系统）：人类优化基因后的力量"


def test_no_relevance_coordinate_means_no_sorting():
    """设定这一格**没有**能筛"相关"的坐标（实测 `origin_chapters` 0/27、`importance` 全默认），
    所以只能按盘上原有顺序念。哪天有人加"按重要性排一下"，这条会红 ——
    因为那个字段从来没被作者填过，排序等于按我们的猜测重排作者的东西。
    """
    part = _partition("worldbuilding", {"concepts": [
        _concept("甲", description="一号", importance=1),
        _concept("乙", description="二号", importance=9),
        _concept("丙", description="三号", importance=5),
    ]})
    assert [x.split("（")[0][2:] for x in design_lines(part)] == ["甲", "乙", "丙"]


def test_the_budget_keeps_whole_lines_and_never_half_a_sentence():
    """预算这条纯函数管三件事：**装得下几条就放几条**、放不下的一整条不进来、
    绝不切半句（半句会被模型当成原文引用）。

    第一条断言是变异 v07 教出来的：原来只写了"预算 30 / 每行 26 字符 ⇒ 留 1 行"，
    而那恰好是"第一行之后就停"的 mutant 也能过的形状 —— 没钉住"能放两条时必须放两条"。
    """
    lines = [f"- 概念{i}：" + "字" * 20 for i in range(3)]
    assert take_within_budget(lines, 30) == [lines[0]]
    assert take_within_budget(lines, len(lines[0]) - 1) == []

    short = ["- 甲", "- 乙", "- 丙"]
    assert take_within_budget(short, 7) == short[:2], "预算够放两条时不许只放一条"
    assert take_within_budget(short, 11) == short, "全放得下时一条都不许少"

    long_first = ["- 一个足够长的名字：" + "句" * 40, "- 短"]
    assert take_within_budget(long_first, 30) == [], "第一行放不下就整条不进来"
    kept = take_within_budget(long_first, 200)
    assert kept == long_first
    assert all(k in long_first for k in kept), "绝不允许出现被切开的半句"


def test_saved_concepts_reach_the_section_through_the_real_chain(work, monkeypatch):
    """真链：走 `save_module` 落盘的设定，必须在地基段里念出来。

    不在测试里手写 JSON —— 上一轮就是手写枚举值被判成 unreadable，红的是假数据不是判据。
    """
    from app.services.world_bible.models import Concept
    from app.prompt_registry.providers.builtin import foundation_section

    body = WorldBibleManager.get_instance(work)
    body.worldbuilding.concepts.append(
        Concept(id="c1", name="五心向天修炼法", category="能力系统",
                description="地球上唯一一种修炼基因原能的方法")
    )
    body.save_module("worldbuilding")
    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work
    )

    text = foundation_section({"core": {}})
    assert "- 五心向天修炼法（能力系统）：地球上唯一一种修炼基因原能的方法" in text, text


def test_a_truncated_partition_says_what_it_left_out(work, monkeypatch):
    """截断不是免费的：少念几条必须**当场说数量**，而且不许谎称"这里列的是重要的"。

    悄悄少念的作者的设计 = 模型以为作者只写了这些，然后回头向作者要已经有了的东西。
    """
    from app.services.world_bible.models import Concept
    from app.prompt_registry.providers import builtin

    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work
    )
    body = WorldBibleManager.get_instance(work)
    for i in range(4):
        body.worldbuilding.concepts.append(
            Concept(id=f"c{i}", name=f"概念{i}", category="能力系统",
                    description="一句足够长的描述，用来把预算顶到溢出。" * 2)
        )
    body.save_module("worldbuilding")
    monkeypatch.setitem(builtin.FOUNDATION_CONTENT_BUDGET, "worldbuilding", 60)

    text = builtin.foundation_section({"core": {}})
    plain = text.replace("**", "")  # 强调符号不是判据，去掉再比对那句否定
    assert "条没列出" in text, text
    assert "按盘上原有顺序" in text, "得说清是按什么取的"
    assert "所以这里不是「重要的那些」" in plain, "不许把顺序截取说成重要性筛选"


def test_the_outline_content_belongs_to_the_other_section(work, monkeypatch):
    """两个家不许抢同一件事：大纲内容归 `outline_context_section`，地基段只报有几卷并指路。"""
    from app.services.world_bible.models import Volume
    from app.prompt_registry.providers.builtin import foundation_section

    body = WorldBibleManager.get_instance(work)
    body.outline.volumes.append(Volume(id="v1", title="第一卷·崛起"))
    body.save_module("outline")
    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work
    )

    text = foundation_section({"core": {}})
    assert "第一卷·崛起" not in text, "大纲内容在两处各念一遍，改一处忘一处就分叉了"
    assert "内容见「创作大纲」" in text


def test_rendering_the_content_reads_the_partition_exactly_once(work, monkeypatch):
    """内容跟着 `read_foundations` 那**一次** `load_*` 一起带出来，渲染时不许再读一遍盘。

    钉的是阶段 2 之后"只读"仍然成立：这一格每轮都跑，多一次读盘就是 80 轮工具循环里
    多 80 次 stat+open；而"顺手在渲染处 load 一次"正是最容易写出来的形状。
    只读的另一半（盘面字节不动）由 `test_reading_the_foundations_creates_nothing_at_all` 钉。
    """
    from app.prompt_registry.providers.builtin import foundation_section
    from app.services.world_bible.storage import WorldBibleStorage

    body = WorldBibleManager.get_instance(work)
    body.worldbuilding.concepts.append(_concept("基因原能"))
    body.save_module("worldbuilding")
    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work
    )

    target = work / WB / "worldbuilding.json"
    before = (target.stat().st_size, target.stat().st_mtime_ns)

    calls = []
    original = WorldBibleStorage._read_partition

    def counting(self, module):
        calls.append(module)
        return original(self, module)

    monkeypatch.setattr(WorldBibleStorage, "_read_partition", counting)

    read_foundations(work)
    alone = sorted(calls)
    calls.clear()
    text = foundation_section({"core": {}})

    assert "基因原能" in text, "这段没真走到内容渲染，计数就白数了"
    # 渲染内容**一次都不额外读盘**：整段的读次数 == 光判态的读次数
    assert sorted(calls) == alone, f"渲染内容多读了盘：{sorted(calls)} vs {alone}"
    assert (target.stat().st_size, target.stat().st_mtime_ns) == before, "渲染内容改了盘"


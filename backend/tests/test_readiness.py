"""作者地基的现状判据（`services/world_bible/readiness.py`）—— L1-12 阶段 1 的第一刀。

要治的是作者报的那件事：**新手不知道如何入手，而 agent 连"盘上有几份地基"都不知道。**
它不是没去读那三份 JSON，是**不知道存在**（`[数据文件]` 清单里从来没列过它们），
于是它既说不出作者缺什么，也会去问作者要盘上已经有的东西。

钉四组，各管一件事：
· **P** 判据本体（纯函数）：四态互斥穷尽、"读不懂"优先于"缺不缺"、空壳不算内容、三张表同源；
· **R** 只读消费：新书四格皆 absent 且**盘面一个字节不多**；真实形状（读不懂的那部书）
      不许被报成 absent —— 这是 v5.7 那一族的正面断言；
· **S** 念给模型听的那段话：注册 ≠ 挂载（两条一起断）、行动边界必须在段里；
· **B** 射程边界：这一格**不回答"能不能动笔"**。那条判据的依据不在盘上，
      在这里造布尔闸门就是刚删掉的 `detect_gaps` 第二版。
"""

import ast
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
    partition_state,
    read_foundations,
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
    assert "- 矛盾：1 条\n" in text, text
    assert "conflicts 1）" not in text


# ═══════════════════════ S：念给模型听的那段话 ═══════════════════════


def test_the_section_is_registered_and_mounted():
    """**注册 ≠ 挂载**（同一处已栽过两次：`quality_debt`、`plot_phase`）。

    新增一段必须同时动注册表与 `agent_node` 的注入清单，两条一起断。
    """
    from app.prompt_registry.providers import BUILTIN_SECTIONS

    registered = {sid for sid, _ in BUILTIN_SECTIONS}
    assert "foundation" in registered, "只注册不挂载：算得再准模型也一个字看不到"

    source = (APP / "langgraph_agent" / "nodes" / "agent_node.py").read_text(encoding="utf-8")
    assert '"foundation",' in source, "注入清单里没有它 —— 这段永远进不了上下文"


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
    text = _build_dynamic_context({"core": {"novel_context": {}}})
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

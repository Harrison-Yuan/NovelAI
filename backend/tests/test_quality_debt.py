"""质量债 = 重算这一章的检查还会发现的同一件事（投影，不落盘）。

改造前的形状（读码实证，不是推测）：

· 三套重复实现：`quality/checks.py` 的三个检查、`agent_node._self_review` 里**手抄一遍
  同样的结构/节奏判据**（零调用方，死代码）、收尾那段 `audit_text(final_output)`；
· 收尾审计评的是 `final_output`——模型**说给人看的那段话**（含"我先看一眼原文"这类
  过渡语），不是稿件正文；结论还 `store.append` 进消息链，于是"这一章有 AI 味"这句话
  进了跨轮记忆，下一轮模型把它当自己说过的话；
· `check_logical` 的判据是"模型回答里没有『无问题』『一致』就算有问题"——**把沉默当罪证**，
  一次空返回/一次换词就产生随机误报，而误报会被作者学会无视（§6.10 同一条教训）；
· 债住在 `repair.py` 的进程内字典 `_ledgers` 里：既不是事实源也不是可重算投影，重启即忘，
  于是同一本书两次运行被告知的内容不同 —— 违律一的第三种形状（一本内存账）；
· `quality_debt_section` 注册在 `BUILTIN_SECTIONS` 里，但 `agent_node` 的 optional 清单
  **不含它**：每章记的债，模型一个字都没看到。审计在跑、成本在付、产物没人接。

这一轮不做新功能，只把这条链接上：判定下沉成**纯函数投影**（读最近 N 章正文 → 三个免费
检查 → 归并同类），接进续写上下文；删掉内存账本、评错对象的收尾审计、把沉默当罪证的
LLM 判据、零调用方的修复阶梯与死代码。

钉四层：P 投影判据（纯函数）、R 枚举与实现同产地、W 接线（注入 + 热路径）、S 已删的复活警报。
"""

import re
from pathlib import Path

import pytest

from app.services.chapter.chapter_store import ChapterStore
from app.services.quality import (
    QualityDimension,
    compute_quality_debt,
    compute_quality_debt_from_bodies,
    debt_to_prompt,
)
from app.services.quality.checks import CHECKS, scan_body
from app.services.quality.types import IssueSeverity

APP = Path(__file__).resolve().parents[1] / "app"

# 一句就触发 AI 味高危词 + 章尾总结体，用来造"确实有债"的正文
DIRTY_BODY = (
    "他内心涌起一股暖流，仿佛整个世界都亮了起来。阳光洒在他的脸上，带着一种莫名的感动。"
    "这种微妙的情绪变化，仿佛也在诉说着什么。他想起从前的事，那些温暖的片段浮上心头。"
    "时光荏苒，岁月如梭。他站在窗前，看着远处的山峦，心中涌起万千思绪。往事如潮水般涌来，"
    "一幕幕画面在脑海中闪现。他深知，这一切都回不去了。那一刻，他终于明白了什么叫成长。"
)
CLEAN_BODY = (
    "他把伞收起来，甩了甩水。\n\n"
    "老周蹲在棺盖前，指甲沿封条边缘刮了一下。他问什么时候的事，老周说今早。\n\n"
    "守夜的人没进来过。老周站起来，拍了拍手上的灰，说棺材里换过东西。\n\n"
    "我没接话。门外的雨声忽然大了，他回头看了一眼那口石棺，没再出声。"
)


def _bodies(pairs):
    """[(chapter_no, body)] 的简写，order 默认取 chapter_no。

    order≠编号那种书另有一条专门的测试（`_bodies_with_order` 用武之地）。
    """
    return [(no, no, body) for no, body in pairs]


def _ordered_bodies(triples):
    """[(chapter_no, order, body)] —— 编号与叙事位置故意不一致时用这个。"""
    return list(triples)


# ═══════════════════════ P：投影判据（纯函数） ═══════════════════════


def test_clean_body_carries_no_debt():
    debt = compute_quality_debt_from_bodies(_bodies([(1, CLEAN_BODY)]))
    assert not debt.items, [i.summary for i in debt.items]
    assert debt.chapters_scanned == 1


def test_every_debt_item_says_what_the_problem_is():
    """一笔债必须说得出"哪里怎么了"。

    这条不是洁癖：`check_ai_patterns` 曾按不存在的键取摘要（`item["description"]`，
    deslop 的扫描结果里只有 `type`/`detail`），于是每条明细都是一句空话。
    债住在没人读的内存账里时没人发现，改成每轮都出现在提示词上之后，
    那就是清单里一行"- chapter_00002"：占着额度、什么都没说。
    """
    debt = compute_quality_debt_from_bodies(_bodies([(1, DIRTY_BODY)]))
    assert debt.items
    for item in debt.items:
        assert item.summary.strip(), f"空摘要的债：{item}"
        assert item.signature.strip(), f"没有归并键的债：{item}"


def test_dirty_body_reports_the_same_thing_once_per_chapter():
    debt = compute_quality_debt_from_bodies(_bodies([(1, DIRTY_BODY)]))
    assert debt.items, "正文里明明有可机械检出的问题，债却是空的"
    signatures = [i.signature for i in debt.items]
    assert len(signatures) == len(set(signatures)), "同一章里同一件事被记成两笔"


def test_recompute_is_idempotent_and_order_free():
    """律一的三条硬指标：重算同结果、与章顺序无关、不许有"上次记了几次"这种状态。"""
    a = compute_quality_debt_from_bodies(_bodies([(1, DIRTY_BODY), (2, CLEAN_BODY)]))
    b = compute_quality_debt_from_bodies(_bodies([(1, DIRTY_BODY), (2, CLEAN_BODY)]))
    assert a.items == b.items

    c = compute_quality_debt_from_bodies(_bodies([(2, CLEAN_BODY), (1, DIRTY_BODY)]))
    assert sorted(i.signature for i in c.items) == sorted(i.signature for i in a.items)


def test_fixing_the_passage_makes_that_debt_go_away():
    """债随正文消失，不设 TTL：判据就是"现在重算还会发现它"。

    这条是"投影"与"账本"的分水岭 —— 账本要么等过期、要么等谁去销账；投影不需要。
    """
    before = compute_quality_debt_from_bodies(_bodies([(1, DIRTY_BODY)]))
    after = compute_quality_debt_from_bodies(_bodies([(1, CLEAN_BODY)]))
    assert before.items and not after.items


def test_a_debt_with_a_known_place_says_where_it_is():
    """带位置的发现必须把位置**单独**说出来（"（在章尾）"），不能靠摘要里恰好提到"章尾"。

    这条测试第一版断的是 `"章尾" in prompt` —— 假测试：摘要文本本身就叫
    "章尾疑似总结体"，位置字段整个丢掉也照样绿。变异验证（D8）把它抓出来了。
    """
    debt = compute_quality_debt_from_bodies(_bodies([(1, DIRTY_BODY)]))
    assert any(i.location for i in debt.items), "章尾那条发现没带位置（checks 侧丢了）"
    prompt = debt_to_prompt(debt, limit=debt.total)
    assert "（在章尾）" in prompt, prompt


def test_the_same_chapter_listed_twice_yields_one_debt_per_finding():
    """归并要有牙：同一章被喂两遍时，每件事仍然只报一笔。

    这是一条**防御性**判据，别把它读成"读盘会给出重复章节"—— `list_chapter_files`
    一个编号只认一份正文（§6.2 的孪生文件就是这么被拦住的）。它钉的是投影自己的性质：
    输入里出现两次同一个事实，输出不许出现两次同一笔债 —— 否则"共 6 处"里有 3 处
    是复制品，三行额度被吃掉一半，而数字本身在撒谎。
    """
    once = compute_quality_debt_from_bodies(_bodies([(1, DIRTY_BODY)]))
    twice = compute_quality_debt_from_bodies(
        _bodies([(1, DIRTY_BODY), (1, DIRTY_BODY)])
    )
    assert once.items
    assert [i.signature for i in twice.items] == [i.signature for i in once.items], (
        "同一章喂两遍，债也翻了一倍 —— 归并没生效"
    )
    assert twice.chapters_scanned == 2, "扫了几章要照实说，别把重复输入藏起来"


def test_two_different_findings_are_not_merged_into_one():
    """归并的边界是"同一件事"，不是"同一类事"。

    「映入眼帘」与「心中暗道」都是"疑似AI味用词"，但它们是**两处可以分别改的文字**：
    signature 用 kind 粗归并会把后者整个吞掉 —— 少报比多报更难发现，因为清单看起来
    一切正常。（这一条是变异验证 D2 逼出来的：当时 signature 确实是 `ai_pattern:{kind}`。）
    """
    two = "那座塔映入眼帘。他心中暗道不好，脚步却停住了。"
    debt = compute_quality_debt_from_bodies(_bodies([(1, two)]))
    summaries = "／".join(i.summary for i in debt.items)
    assert "映入眼帘" in summaries and "心中暗道" in summaries, summaries
    assert len({i.signature for i in debt.items}) == len(debt.items)


def test_low_severity_findings_are_not_debt():
    """`IssueSeverity.LOW` 的定义就是"可忽略"，别把它变成每轮都在喊的清单。"""
    issues = scan_body(DIRTY_BODY)
    debt = compute_quality_debt_from_bodies(_bodies([(1, DIRTY_BODY)]))
    assert all(i.severity != IssueSeverity.LOW for i in debt.items), (
        f"低级发现进了债：{[i.summary for i in debt.items if i.severity == IssueSeverity.LOW]}"
    )
    assert len(debt.items) <= len(issues)


def test_debt_carries_the_chapter_identity_not_which_number_it_is():
    """条目里给的是 chapter_id：这段文字会被模型当下一步动作的依据，而删过章的书里
    "第 42 章"指不到原本那一章（从旧账本测试继承下来的那条纪律）。"""
    debt = compute_quality_debt_from_bodies(_bodies([(42, DIRTY_BODY)]))
    prompt = debt_to_prompt(debt)
    assert "chapter_00042" in prompt
    assert "第42章" not in prompt and "第 42 章" not in prompt


def test_empty_book_is_quiet_not_an_error():
    debt = compute_quality_debt_from_bodies(_bodies([]))
    assert not debt.items
    assert debt_to_prompt(debt) == ""


def test_prompt_names_how_many_are_left_out():
    """注入有预算上限，但被压掉的数量必须说出来——"共 9 处，此处只列 3 处"与
    "只有 3 处"是两个事实，前者才让模型知道自己看到的不是全部。"""
    bodies = [(no, DIRTY_BODY) for no in range(1, 9)]
    debt = compute_quality_debt_from_bodies(_bodies(bodies))
    prompt = debt_to_prompt(debt, limit=3)
    assert len(debt.items) > 3
    assert "另有" in prompt


# 文案里"点名一个工具"的两种写法：动词后面跟 snake_case，或反引号/「」括起来的名字。
_TOOL_MENTION = re.compile(r"(?:调用|调|使用|用)\s*([a-z][a-z_]{3,})|[`「]([a-z][a-z_]{4,})[」`]")


def test_prompt_never_points_at_a_tool_that_does_not_exist():
    """这条文案曾写「需要全量时调 audit_quality 工具」，而全仓没有这个工具。

    指一个不存在的名字比不指更糟：模型照着调，失败之后以为系统坏了，作者看到的是
    一次没有下文的尝试。判据是「文案里点名的工具 ⊆ 注册表里真有的工具」。
    """
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    auto_load_tools()
    registered = {t.name for t in get_tool_registry().list_tools()}

    prompt = debt_to_prompt(
        compute_quality_debt_from_bodies(_bodies([(no, DIRTY_BODY) for no in range(1, 9)])),
        limit=3,
    )
    mentioned = {m for pair in _TOOL_MENTION.findall(prompt) for m in pair if m}
    assert mentioned <= registered, f"文案指了不存在的工具：{sorted(mentioned - registered)}"


def test_prompt_leads_with_the_chapters_nearest_the_frontier():
    """作者即将往下写的是最后一章之后，债要从最靠近这条线的那一章报起。"""
    bodies = [(1, DIRTY_BODY), (2, DIRTY_BODY), (30, DIRTY_BODY)]
    debt = compute_quality_debt_from_bodies(_bodies(bodies))
    assert debt.items[0].chapter_no == 30, "离 frontier 最远的那一章排在最前"
    prompt = debt_to_prompt(debt, limit=1)
    assert "chapter_00030" in prompt and "chapter_00001" not in prompt


def test_the_frontier_is_narrative_position_not_chapter_number():
    """插过序章的书里 chapter_no 与 order 不同向（编号发号递增，位置由作者摆）。
    "离作者往下写那条线最近"必须按 order 排 —— 拿编号排会把序章当成全书最新。"""
    debt = compute_quality_debt_from_bodies(_ordered_bodies([
        (7, 1, DIRTY_BODY),   # 序章：编号大、位置最前
        (3, 5, DIRTY_BODY),   # 正文的一章：编号小、位置在最后
    ]))
    prompt = debt_to_prompt(debt, limit=1)
    assert "chapter_00003" in prompt, "按位置排的第一条应该是最后一章那条"
    assert "chapter_00007" not in prompt


# ═══════════════════════ R：枚举与实现同产地 ═══════════════════════


def test_every_dimension_has_an_implementing_check():
    """`QualityDimension` 曾有六个值，其中 LOGICAL / REPETITION / CONSISTENCY 没有任何
    实现产地 —— 枚举与 checks.py 两套各说各话（§八 那笔欠账的真形状）。
    现在：加一个维度必须同时注册一个检查，否则这里红。"""
    registered = {c.dimension for c in CHECKS}
    declared = set(QualityDimension)
    assert registered == declared, (
        f"枚举与注册表不一致：只在枚举={sorted(d.value for d in declared - registered)}，"
        f"只在注册表={sorted(d.value for d in registered - declared)}"
    )


def test_scan_is_free_of_llm_calls():
    """三个检查必须是纯函数式的免费扫描（投影每轮都要算，带 LLM 就不是投影是开销）。"""
    assert scan_body(DIRTY_BODY)  # 不传任何 provider 也能出结果


# ═══════════════════════ W：接线 ═══════════════════════

WORK = "testwork"


@pytest.fixture
def book(tmp_path, monkeypatch):
    from app.services.project.project_context import project_context

    store = ChapterStore(tmp_path)
    store.create("第一章 开棺", CLEAN_BODY)
    store.create("第二章 起尸", DIRTY_BODY)

    from app.services.project.project_manager import ProjectManager

    monkeypatch.setattr(
        ProjectManager, "get_work_id", classmethod(lambda cls, path: WORK), raising=False
    )
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    return tmp_path


def test_the_debt_is_read_from_disk_by_default(book):
    """读盘版本取"最近 N 章"，用的是章节清单那把尺（与 l1_coverage 同一个 order 口径）。"""
    debt = compute_quality_debt(book)
    assert debt.chapters_scanned == 2
    assert {i.chapter_no for i in debt.items} == {2}, "有债的是第二章，读数却说第一章有问题"


def test_debt_is_scoped_per_work(book, tmp_path):
    """一个进程同时开两部书：A 书的债不许出现在 B 书的 prompt 里（旧账本测试的那条纪律）。"""
    other = tmp_path / "another"
    other.mkdir()
    ChapterStore(other).create("唯一一章", CLEAN_BODY)

    assert compute_quality_debt(book).items
    assert not compute_quality_debt(other).items


def test_the_debt_section_is_mounted_where_the_model_will_see_it():
    """改造前它是"注册了但没挂"的一段：每章记债、每轮白记。

    挂载清单现在由 resident 能力声明（v3），所以这里断的是运行时那份清单本身，
    而不是 `agent_node` 里某个函数恰好写过的那个字面量。
    """
    from app.prompt_registry import get_prompt_registry
    from app.prompt_registry.providers import BUILTIN_SECTIONS

    registered = {sid for sid, _ in BUILTIN_SECTIONS}
    assert "quality_debt" in registered

    assert "quality_debt" in get_prompt_registry().mounted_context_sections(), (
        "quality_debt 没进挂载清单：模型继续一个字都看不到"
    )


def test_injection_is_zero_token_when_there_is_no_debt(tmp_path, monkeypatch):
    """稳态零打扰是这条注入能常驻的前提（与 index_coverage 同一条纪律）。"""
    from app.prompt_registry.providers.builtin import quality_debt_section
    from app.services.project.project_context import project_context

    clean = tmp_path / "clean"
    clean.mkdir()
    ChapterStore(clean).create("第一章", CLEAN_BODY)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: clean)

    assert quality_debt_section({}) == ""


def test_injection_says_what_to_do_not_just_that_something_is_wrong(book, monkeypatch):
    from app.prompt_registry.providers.builtin import quality_debt_section
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: book)

    text = quality_debt_section({})
    assert "质量" in text
    assert "chapter_00002" in text
    assert "改对应那一段" in text and "不要重写整章" in text, (
        "只报问题不给行动边界的文案，会让模型把整章推倒重来"
    )


def test_the_projection_has_no_way_to_call_a_model():
    """判据不是"测试里没见它调模型"，而是**签名里根本没有 provider 参数**：
    轮内每次写章都叫一次 LLM 去"评估逻辑一致性"的那条链，从形状上就不该存在。"""
    import inspect

    from app.services.quality import (
        compute_quality_debt,
        compute_quality_debt_from_bodies,
        debt_for_chapter,
    )

    for fn in (scan_body, compute_quality_debt_from_bodies, compute_quality_debt, debt_for_chapter):
        params = set(inspect.signature(fn).parameters)
        assert not params & {"llm", "llm_provider", "provider", "model"}, (
            f"{fn.__name__} 又能拿到 provider：质量投影不再免费了"
        )


def test_a_poisoned_provider_does_not_break_the_debt(book, monkeypatch):
    """真跑一遍：把 LLM 工厂换成一调就炸的桩，债照样算得出来。"""

    def _boom(*args, **kwargs):
        raise AssertionError("质量投影在调模型")

    monkeypatch.setattr("app.llm.factory.get_llm_provider", _boom)
    assert compute_quality_debt(book).items


def test_the_hot_path_reads_the_landed_chapter_not_the_tool_argument(book):
    """闸门扣住时磁盘一个字没动，评工具入参等于评一份还没落地的稿子；
    edit_file 只改一段，入参更不是整章 —— 热路径读的是那一章现在在盘上的正文。"""
    from app.services.quality import debt_for_chapter

    assert {i.chapter_no for i in debt_for_chapter(book, 2)} == {2}
    assert debt_for_chapter(book, 1) == []
    assert debt_for_chapter(book, 999) == [], "不存在的章不该抛出，也不该编出一笔债"


# ═══════════════════════ S：已删的复活警报 ═══════════════════════


def test_the_memory_ledger_and_the_unwired_ladder_stay_gone():
    """这些都被证明"在跑但没有下家"，留着就是让人以为质量闭环存在。"""
    import app.services.quality as quality

    for gone in (
        "record_debt",
        "get_quality_ledger",
        "get_quality_debt_summary",
        "reset_quality_ledger",
        "decide_repair",
        "audit_text",
    ):
        assert not hasattr(quality, gone), f"{gone} 回来了"

    assert not hasattr(QualityDimension, "LOGICAL"), "无产地的枚举值又回来凑数了"
    assert not (APP / "services" / "quality" / "repair.py").exists(), (
        "repair.py（PATCH→HEAVY_REPAIR→DEFER）零生产调用方，删了就不该复活"
    )


def test_agent_node_no_longer_audits_what_it_said_to_the_human():
    """收尾审计评的是 `final_output`（给人看的那段话，含过渡语），不是稿件。
    封法：agent_node 里不许再出现对该变量的质量审计调用。"""
    source = (APP / "langgraph_agent" / "nodes" / "agent_node.py").read_text(encoding="utf-8")
    assert "_self_review" not in source, "手抄一遍结构/节奏判据的死代码（零调用方）回来了"
    assert "audit_text" not in source, "收尾审计回来了：它评的对象根本不是稿件"

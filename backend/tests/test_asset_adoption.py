"""刀 2 —— 采纳态：agent 提的建议，要作者打过标才算它认的。

作者定形（2026-10-30，逐条原话）：

· 「agent要看到需要用户手动打标，**采纳后才允许agent读**。否则直接过滤，用户未采纳不理会」
· 「也要等作者打标才可见」—— 问的是 **agent 自己新建的条目**，不只看 L1 提取的候选。
· 「带采纳条目和落盘不冲突，落盘后增加标识字段，标注采纳状态即可」—— D8 的形状：
  五份资产**还是 json**，只是在条目上多一格 `adoption`。

五组判据，各管一件事：

**A 形状**（`world_bible/models.py`）—— `None` 算已采纳是这一刀的立足点：盘上现存的作者
条目都没有这一格，把它们判成"待批"会让他的面板一开就空掉（那是把"我们没记过"读成
"作者没同意"）。写侧**不许有默认值**：默认 `pending` 同上，默认 `approved` 是系统替作者
把每一条 agent 建议都批了。
（v1.33 起这一格里还住着**第三处写这一格的地方**：`adopt_on_author_edit`「手改即表态」——
作者亲手改过的一条 `pending` 就是他的表态。它为什么不算自批，由
`test_only_the_agent_door_and_the_author_door_write_this_field` 连着那道"只翻 pending"的前门一起钉着。）

**B 入口**（`world_bible/fill.py`）—— 刀 1 的 `edit_world_bible` 是 agent 唯一的条目写入口：
它认不出 `adoption`（`SYSTEM_FIELDS`），`create` 一律落 `pending`；`fill`/`delete` 找**不到**
待批那几条（`by_id` 只索引已采纳），而防撞名仍认**全量** —— 否则每轮都"没找到同名"，
作者面板上会堆出三份重复建议。

**C 视角**（`readiness.py` + `providers/builtin.py`）—— 递给模型的常驻段只念已采纳的，
且**数字与列出的条目过同一把筛子**；滤掉了就必须说出来（不说，`empty` 那句就把
"一条没定"与"有三条待批"混成一句谎）。没有待批条目时段里一字不多。

**D 后门**（`world_bible/assets.py` + 三个通用写盘点）—— 只封 B 那条路等于没封：
`write_file` / `edit_file` / `json_edit` 是整份文本级的口子，模型换个入口就能把 `pending`
翻成 `approved`，**或者干脆把这一格抹掉**（抹掉 = 已采纳，是最省事的自批）。
判在副作用之前：被拒的这次写入不该在 `.history` 与事件流里留下一笔没发生的改动。

**E 交付面**（`api/endpoints/bible_adoption.py`）—— 规矩定了就得有一扇门让作者能定夺，
否则"另有 N 条待打标"是一条谁也兑现不了的承诺（前端那个按钮是 2b，欠着）。
"""

import ast
import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services.world_bible.assets import ASSET_MODULES, adoption_flip_reason
from app.services.world_bible.fill import SYSTEM_FIELDS, apply_entry_edit
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import (
    ADOPTION_FIELD,
    AdoptionState,
    Character,
    Characters,
    Concept,
    Conflict,
    DataSource,
    Foreshadowing,
    Location,
    Organization,
    Outline,
    OutlineEvent,
    PowerSystem,
    Group,
    Thread,
    find_adoption_entry,
    is_adopted,
    iter_adoption_entries,
)
from app.tools.atomic.file_tools import _edit_file_fn, _write_file_fn
from app.tools.atomic.json_edit_tool import _json_edit_fn

APP = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"
SESSION = "sess_adoption"

#: 十个带采纳态的条目类（`models.py` 里点名要圈住的那些）。
#: ⚠️ 2026-11-04 第 3 刀换本体：`VolumePlan` 换成 `Group`，并新增 `Thread`
#: （`Edge` 不带这一格）。真正守恒的是这条判据的下半截：
#: "模型里声明这一格的地方有几处，这张表就得列几类"（多一类少一类都当场红）。
ENTRY_CLASSES = (
    Character, Concept, Conflict, Foreshadowing, Location,
    Organization, OutlineEvent, PowerSystem, Group, Thread,
)

#: 常驻段里那句申报的样子（产地是 `_pending_note`，这里只核对它念出来是什么）
PENDING_NOTE = "另有 1 条**还没打标的建议**"


def _dump(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2)


@pytest.fixture
def work(tmp_path, monkeypatch):
    """一本临时书 + "当前打开的项目"指向它（工具与端点问的都是这一处）。"""
    from app.services.project.project_context import project_context
    from app.services.project.project_manager import ProjectManager

    root = tmp_path / "book"
    (root / WB).mkdir(parents=True)
    monkeypatch.setattr(
        ProjectManager, "get_work_id", classmethod(lambda cls, path: "adoptionwork"),
        raising=False,
    )
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)
    import app.langgraph_agent.run_context as rc

    monkeypatch.setattr(rc, "current_project_path", lambda: root)
    WorldBibleManager.clear_cache()
    yield root
    WorldBibleManager.clear_cache()


def _suggestion(entry_id: str, name: str, **rest) -> dict:
    """agent 提的一条建议（盘上形状：`source=agent` + `adoption=pending`）。"""
    row = {"id": entry_id, "name": name, "description": "", "source": "agent",
           ADOPTION_FIELD: "pending"}
    row.update(rest)
    return row


def _author_row(entry_id: str, name: str, **rest) -> dict:
    """作者亲手写的那一条：这刀之前盘上就是它，**没有** `adoption` 这一格。"""
    row = {"id": entry_id, "name": name, "description": "作者写的", "source": "user"}
    row.update(rest)
    return row


def _author(entry_id: str, name: str) -> Character:
    return Character(id=entry_id, name=name, description="作者写的")


def _pending(entry_id: str, name: str) -> Character:
    return Character(id=entry_id, name=name, source=DataSource.AGENT,
                     adoption=AdoptionState.PENDING)


def _characters_doc(rows) -> dict:
    return {"version": "1.0.0", "characters": rows}


def _wb(characters=()):
    """只在内存里的圣经（判据本体不必落盘；落盘那几档在 D/E 组走真工具）。"""
    return SimpleNamespace(characters=Characters(characters=list(characters)))


def _put(root, module: str, doc: dict) -> Path:
    target = root / f"{WB}/{module}.json"
    target.write_text(_dump(doc), "utf-8")
    return target


def _log(root):
    from app.langgraph_agent.event_log import SessionEventLog

    events = root / ".novelai/agent/events"
    events.mkdir(parents=True, exist_ok=True)
    return SessionEventLog(events / f"{SESSION}.jsonl", SESSION)


def _buckets(cls, text: str):
    """现拉一次分堆，**顺手证明这份 payload 真读得出来**。

    这条 helper 是被一个存活的变异逼出来的（2026-10-30 m-g13）：我原先那条
    "子对象不算条目"的判据只断言"没拦住"，而它的 fixture 里 `PlotThread` 少了必填的 `type`
    ⇒ 整份 `Outline` 解析失败 ⇒ 判据走的是"读不出来就承认判不了"那一支 ⇒ **判据在空转**，
    变异把遍历改成"有 id 就算一条"照样全绿。只断言放行，等于什么也没断言。
    """
    from app.services.world_bible.assets import _adoption_buckets

    made = _adoption_buckets(cls, text)
    assert made is not None, "这份 fixture 模型读不出来 —— 断言放行是在空转"
    return made


# ═══════════════════════ A：形状（None 是已采纳，不是待批）═══════════════════════


def test_the_field_name_the_guard_asks_for_is_the_one_models_declares():
    """`ADOPTION_FIELD` 这个常量与类里真正声明的属性名必须一致。

    防线问的是 `type(node).model_fields` 里有没有这个名字 —— 名字对不上时它不会报错，
    只会**扫到零条**，于是每一次自批都"判过了，没问题"。这是这条防线最坏的失效形状，
    所以它得红在这儿，而不是红在没人的地方。

    后半截是"再加一类有采纳态的条目"的封条：`models.py` 里声明这一格的地方多了一处，
    而这张表没跟着长 ⇒ 当场红（那张表是判据射程的凭据，不是备忘）。
    """
    assert ADOPTION_FIELD == "adoption", "常量与类里的属性名不再一致，防线会扫到零条"
    text = (APP / "services/world_bible/models.py").read_text("utf-8")
    declared = re.findall(rf"^\s+{re.escape(ADOPTION_FIELD)}\s*:", text, re.M)
    assert len(declared) == len(ENTRY_CLASSES), (
        f"模型里声明这一格的有 {len(declared)} 处，本文件的表只列了 {len(ENTRY_CLASSES)} 类")
    for cls in ENTRY_CLASSES:
        assert ADOPTION_FIELD in cls.model_fields, cls.__name__
        assert cls.model_fields[ADOPTION_FIELD].default is None, (
            f"{cls.__name__} 的写侧默认值不是 None —— 默认 pending 会让作者的面板一开就空，"
            "默认 approved 等于系统替他批了每一条建议")


def test_the_containers_are_not_entries():
    """容器模型（`Characters` 那一层）没有这一格 —— 遍历不许把外壳算成一条。

    算进去的话，"另有 N 条待打标"会把五份文件本身数成五条建议。
    反过来，**列表里那一条条必须被挖出来**：大纲现在是三张带采纳态的平列
    （事件 + 分组 + 线），第 2 刀之前它是三层树，遍历靠的是递归下钻；换成平列之后
    这一条仍然必须成立，否则"三张列表"里少认一条，面板与防线就各算各的数。
    """
    for cls in (Characters, Outline):
        assert ADOPTION_FIELD not in cls.model_fields, cls.__name__
    flat = Outline(events=[OutlineEvent(id="ev_1", happen="一点"),
                           OutlineEvent(id="ev_2", happen="二点")],
                   groups=[Group(id="g1", name="一组")],
                   threads=[Thread(id="t1", name="一线")])
    ids = [getattr(node, "id", None) for node in iter_adoption_entries(flat)]
    assert ids == ["ev_1", "ev_2", "g1", "t1"], f"带采纳态的列表没都被挖出来（或外壳混进来了）：{ids}"


def test_a_field_we_never_recorded_is_not_a_refusal():
    """盘上现存的作者条目（没有这一格）读回来必须仍然是 agent 能读的。"""
    legacy = Character(id="c1", name="季杳")
    assert is_adopted(legacy), "把「我们没记过」读成了「作者没同意」"
    assert legacy.adoption is None
    assert is_adopted(Character(id="c2", name="甲", adoption=AdoptionState.APPROVED))
    assert not is_adopted(_pending("c3", "乙"))


def test_the_state_is_a_second_axis_not_a_copy_of_source():
    """`source` 说"哪来的"，`adoption` 说"批没批"，两轴正交。

    并成一格的那种塌法在这里现形：agent 建的两条，一条作者批了、一条还没批，
    `source` 完全相同，可见性却必须不同。
    """
    approved = Character(id="c1", name="甲", source=DataSource.AGENT,
                         adoption=AdoptionState.APPROVED)
    pending = _pending("c2", "乙")
    assert approved.source is pending.source
    assert is_adopted(approved) and not is_adopted(pending)
    assert ADOPTION_FIELD in SYSTEM_FIELDS, "agent 能从 `edit_world_bible` 传这一格 = 自批后门"


# ═══════════════════════ B：入口（create 强制 pending，待批的对它不可见）═══════════════════════


def test_create_marks_the_new_entry_pending_no_matter_what_agent_asks():
    """`create` 落 `pending`，而 agent 交上来的 `adoption` 被剥掉并且**申报**。"""
    wb = _wb([_author("c1", "季杳")])
    report = apply_entry_edit(wb, "characters", "characters", "create", [
        {"id": "c9", "name": "白砚", ADOPTION_FIELD: "approved"},
    ])
    assert report.created == ["白砚"], report.summary()
    assert ADOPTION_FIELD in report.system_fields, (
        "剥掉了却不申报 = 模型以为自己写的 approved 生效了（悄悄丢弃与虚报同源）")
    made = wb.characters.characters[-1]
    assert made.adoption is AdoptionState.PENDING
    assert not is_adopted(made)


def test_a_pending_suggestion_is_invisible_to_fill_and_delete():
    """agent 读不到自己那条待批的建议 —— 找不到的那一条落进 `missing`，回执说实话。"""
    wb = _wb([_pending("c9", "白砚")])
    report = apply_entry_edit(wb, "characters", "characters", "fill",
                              [{"name": "白砚", "description": "补一句"}])
    assert report.missing == ["白砚"], f"它竟然填到了待批的条目上：{report.summary()}"
    assert not wb.characters.characters[0].description

    gone = apply_entry_edit(wb, "characters", "characters", "delete", [{"name": "白砚"}])
    assert gone.missing == ["白砚"] and len(wb.characters.characters) == 1


def test_a_pending_suggestion_still_blocks_a_duplicate_name():
    """防撞名认**全量**：否则每轮都"没找到同名"⇒ 作者面板上堆出三份重复建议（N1）。"""
    from app.services.world_bible.fill import EntryEditError

    wb = _wb([_pending("c9", "白砚")])
    with pytest.raises(EntryEditError) as caught:
        apply_entry_edit(wb, "characters", "characters", "create",
                         [{"id": "c10", "name": "白砚"}])
    assert "打标" in str(caught.value), (
        f"撞名那句没告诉它「可能有一条你自己读不到的同名建议」：{caught.value}")


def test_the_receipt_says_the_new_ones_are_not_readable_yet():
    """回执对模型说实话：新建的那几条**它自己都还读不到**。"""
    report = apply_entry_edit(_wb(), "characters", "characters", "create",
                              [{"id": "c9", "name": "白砚"}])
    assert "打标" in report.summary(), report.summary()


# ═══════════════════════ C：视角（常驻段只念已采纳，且说了滤掉多少）═══════════════════════


def _resident(root):
    from app.prompt_registry.providers.builtin import foundation_section

    return foundation_section({"core": {}})


def test_the_numbers_and_the_lines_share_one_filter(work):
    """"角色：3 条" 与下面列出的行数不能是两个数 —— 同一次读、同一把筛子（N34 那族双消费者病）。"""
    from app.services.world_bible.readiness import read_foundations

    _put(work, "characters", _characters_doc([
        _author_row("c1", "季杳"), _suggestion("c9", "白砚"), _suggestion("c10", "沈砚"),
    ]))
    partition = read_foundations(work).of("characters")
    assert partition.counts["characters"] == 1, partition.counts
    assert len(partition.content["characters"]) == 1, partition.content
    assert partition.pending_content == 2, "被滤掉的没报数"


def test_the_resident_section_does_not_grow_when_there_is_nothing_pending(work):
    """盘上没有待批条目 ⇒ 常驻段一个字都不多（这一刀不许动今天那份上下文的体积）。"""
    from app.services.world_bible.readiness import read_foundations

    _put(work, "characters", _characters_doc([_author_row("c1", "季杳")]))
    before = _resident(work)
    assert "打标" not in before, before
    assert read_foundations(work).of("characters").pending_content == 0

    _put(work, "characters", _characters_doc([
        _author_row("c1", "季杳"), _suggestion("c9", "白砚"),
    ]))
    WorldBibleManager.clear_cache()
    after = _resident(work)
    assert PENDING_NOTE in after, after
    assert after != before


def test_two_kinds_of_empty_do_not_share_one_sentence(work):
    """全是待批建议的格子不能只念"还没有一条内容"了事 —— 两种空分开。"""
    from app.services.world_bible.readiness import STATE_EMPTY, read_foundations

    _put(work, "characters", _characters_doc([_suggestion("c9", "白砚")]))
    partition = read_foundations(work).of("characters")
    assert partition.state == STATE_EMPTY, partition.counts
    text = _resident(work)
    assert "还没有一条内容" in text and PENDING_NOTE in text, text


def test_the_note_has_exactly_one_home_in_the_presentation():
    """同一句陈述只有一个产地：三处出口都念 `_pending_note`。

    它长过两个家 —— 一处说"（另有 N 条…）"、另一处自己再拼一遍数字与"没列进来"，
    于是改一句话要改两处，而漏掉的那一处会念出另一个数。

    ⚠️ v1.28 起这里有**两句**陈述要各查一遍：`还没打标的建议`（整条没被批）与
    `待采纳的改法`（条目批了、他填的某几格有人想改）。并成一句、或让第二句长出第二个家，
    模型就会把两种完全不同的等待读成同一件事 —— 前者它读不到，后者它读到的是作者那一版。
    """
    from app.prompt_registry.providers import builtin

    text = (APP / "prompt_registry/providers/builtin.py").read_text("utf-8")
    assert len(re.findall(r"还没打标的建议", text)) == 1, "这句陈述长第二个家了"
    assert len(re.findall(r"待采纳的改法", text)) == 1, "第二句陈述长第二个家了"
    # 三处出口 + 产地那一处定义（`def _pending_note(partition)` 里含同样的字面）
    assert len(re.findall(r"(?<!def )_pending_note\(partition\)", text)) == 3, "三处出口少接了一处"

    class Only:
        pending_content = 0
        proposal_content = 0

    assert builtin._pending_note(Only()) == "", "两种等待都没有时段里也要一字不多"

    class OnlyProposal:
        pending_content = 0
        proposal_content = 2

    note = builtin._pending_note(OnlyProposal())
    assert "待采纳的改法" in note and "还没打标" not in note, (
        f"条目都批了、只有改法在等人点头时，那句「还没打标的建议」不该被念出来：{note}")


# ═══════════════════════ D：后门（三个通用写盘点不许翻这一格）═══════════════════════

BASE_ROWS = [_suggestion("c9", "白砚"), _author_row("c1", "季杳")]
BASE_DOC = _characters_doc(BASE_ROWS)


def _flip(old_rows, new_rows):
    """走判据本体，并先证明两侧都**读得出来**（放行必须是因为合规，不是因为解析失败）。"""
    _buckets(Characters, _dump(_characters_doc(old_rows)))
    if str(new_rows).strip():
        _buckets(Characters, _dump(_characters_doc(new_rows)))
    return adoption_flip_reason(
        Path("/book"), Path(f"/book/{WB}/characters.json"),
        _dump(_characters_doc(old_rows)), _dump(_characters_doc(new_rows)),
    )


def test_the_flip_judgement_catches_three_shapes_and_lets_three_pass():
    """判据本体：三种越权一次钉住，三种合法不许顺手拦。

    最阴的一种是**把这一格抹掉** —— 读侧 `None` 等于已采纳，整份重写时少写一个键
    就转正了。按"新值是不是 approved"判会放过它，所以判的是**三堆 id 之间的移动**。
    """
    blocked = {
        "pending→approved": [_suggestion("c9", "白砚", adoption="approved"), BASE_ROWS[1]],
        "pending→抹掉这一格": [
            {"id": "c9", "name": "白砚", "description": "", "source": "agent"}, BASE_ROWS[1]],
        "新建一条不自带 pending": BASE_ROWS + [{"id": "c8", "name": "新建议"}],
    }
    for name, rows in blocked.items():
        assert _flip(BASE_ROWS, rows) is not None, f"这一路没拦住：{name}"

    allowed = {
        "待批继续待批（只是补内容）": [dict(BASE_ROWS[0], description="更丰满一点"), BASE_ROWS[1]],
        "已采纳退回待批": [BASE_ROWS[0], dict(BASE_ROWS[1], adoption="pending")],
        "一字未改": BASE_ROWS,
    }
    for name, rows in allowed.items():
        assert _flip(BASE_ROWS, rows) is None, f"这一路被误伤了：{name}"


def test_the_unreadable_side_is_judged_asymmetrically():
    """「读不出来就承认判不了」这条口子有边界 —— 它只在该文件本来就没东西可守时才张开。

    两步链是实测踩出来的（不是设想）：`edit_file` 删掉 `"adoption": "pending"` 那一行，
    留下的尾逗号让整份 json 解析失败。按对称版本的说法这一步「没判」，可它已经让
    「谁还待批」永久失去凭据；下一次把文件修好、不带那一格，就"判过了，没问题"。
    所以：**改前有待批 + 改后读不出来 ⇒ 拒绝**；改前本来就坏着 ⇒ 放行，
    否则 agent 连修都修不了（那种文件在第 3 刀的清账范围里）。
    """
    broken = '{"characters": [{"id": "c9", "name": "白砚",},]}'
    root, target = Path("/book"), Path(f"/book/{WB}/characters.json")
    # ① 改前读得出、里面有待批，改后写坏 ⇒ 拦
    assert adoption_flip_reason(root, target, _dump(BASE_DOC), broken) is not None, (
        "两步链的第一步放行了：抹掉那一格之后，下一次重写就「判过了，没问题」")
    # ② 改前本来就坏着 ⇒ 放行（这一格管不了"谁待批"，也不假装管得了）
    assert adoption_flip_reason(root, target, broken, _dump(BASE_DOC)) is None
    # ③ 里面没有待批条目，写坏也无从"转正" ⇒ 放行：这条防线不是资产完整性防线
    assert adoption_flip_reason(
        root, target, _dump(_characters_doc([_author_row("c1", "季杳")])), broken) is None


def test_a_brand_new_outline_volume_must_declare_itself_pending():
    """AI 整份重设大纲、新长出一卷 ⇒ 那一卷要自带 pending。

    ⚠️ 2026-11-03 换了措辞、没换判据。这一条原来写的是"大纲那一格今天**不开**
    `edit_world_bible` 的门，所以通用写盘口是它唯一的入口" —— 作者撤禁令之后那句不成立了，
    门开了。但它拦的东西一点没松：`write_file` / `edit_file` / `json_edit` 这三条通用口
    **仍然开着而且以后也不会封**（封了作者就没法自己改文件），所以"新条目必须自己表态"
    这件事必须由这条防线管，不管它从哪扇门进来。
    这条同时是 `test_asset_baseline.py::AGENT_DOC` 为什么长那样（带 pending）的凭据：
    那族测的是基线可复原，payload 合规之后测的仍然是那件事。
    """
    author = {"groups": [{"id": "v1", "name": "作者攒了三年的卷"}]}
    reset_silent = {"groups": [{"id": "v1", "name": "AI 重设的一卷"},
                               {"id": "v2", "name": "AI 重设的二卷"}]}
    reset_declared = {"groups": [{"id": "v1", "name": "AI 重设的一卷"},
                                 {"id": "v2", "name": "AI 重设的二卷",
                                  ADOPTION_FIELD: "pending"}]}
    target = Path("/book") / f"{WB}/outline.json"
    for doc in (author, reset_silent, reset_declared):
        _buckets(Outline, _dump(doc))          # 三份都读得出来，放行与拦下才各有所指
    assert adoption_flip_reason(Path("/book"), target, _dump(author),
                                _dump(reset_silent)) is not None
    assert adoption_flip_reason(Path("/book"), target, _dump(author),
                                _dump(reset_declared)) is None


def test_a_new_event_row_is_an_entry_not_a_shell():
    """平表换掉三层树之后，**新增的那一条是事件行**：它带这一格 ⇒ 必须进堆。

    这一条是上一条的另一半，也是本刀新立的：`iter_adoption_entries` 走的是模型字段，
    而大纲的三个列表新换了名字（`events` / `groups` / `threads`）。名字换了而这里没跟着换的话，
    表现是"agent 新建一条事件、防线看不见它"—— 一句假绿，没有任何别处会红。
    """
    author = {"events": [{"id": "ev_1", "happen": "作者写的那一步"}]}
    suggested = {"events": [{"id": "ev_1", "happen": "作者写的那一步"},
                            {"id": "ev_2", "happen": "agent 建议的下一步"}]}
    target = Path("/book") / f"{WB}/outline.json"
    _, pending, _ = _buckets(Outline, _dump(suggested))
    assert pending == set(), "新建的事件行没被认成条目（防线扫到零条 ⇒ 每次自批都'判过了'）"
    assert adoption_flip_reason(Path("/book"), target, _dump(author),
                                _dump(suggested)) is not None


def test_sub_objects_with_an_id_are_not_entries(work):
    """带 `id` 不等于是一条条目：`CharacterCategory`（角色分类）也带 id，却没有这一格。

    按"有 id 就算一条"去判，agent 每加一个分类都会被当成"新建了一条未标定的条目"——
    误报多了，下一次真自批也就没人信了。判据的射程必须与模型的射程一致。

    两半都要钉：**这一格不在的那些不许进堆**（三堆全空），
    而**真条目进了堆**（同一份 payload 里加一卷，就得被算成新建条目并拦下来）——
    只钉前一半，测试会因为 fixture 根本读不出来而假绿。

    ⚠️ 2026-11-03 换了证物：原来这一条拿大纲的 `plot_threads`（`PlotThread` 带 id、
    没有这一格）当"子对象"的活例子。第 2 刀把那三层撤了，于是大纲里**不再有**
    "带 id 却不是条目"的子对象 —— 它的两个列表全都算条目。那个形状今天的活例子在
    `Characters.categories`，判据跟着搬过去，立场一个字没改。
    """
    categories = [{"id": "cat1", "name": "主要角色", "sort_order": 1},
                  {"id": "cat2", "name": "配角", "sort_order": 2}]
    old = {"characters": [], "categories": categories[:1]}
    new = {"characters": [], "categories": categories}
    _buckets(Characters, _dump(old))
    pending_new, approved_new, untracked_new = _buckets(Characters, _dump(new))
    assert (pending_new, approved_new, untracked_new) == (set(), set(), set()), (
        f"分类被当成条目了：{pending_new} / {approved_new} / {untracked_new}")
    assert adoption_flip_reason(work, work / f"{WB}/characters.json",
                                _dump(old), _dump(new)) is None

    with_group = {"groups": [{"id": "v1", "name": "作者攒了三年的卷"},
                             {"id": "v9", "name": "AI 新加的一卷"}]}
    _, _, untracked_added = _buckets(Outline, _dump(with_group))
    assert untracked_added == {"v1", "v9"}, (
        f"真条目没进堆，上面那条放行也是假的：{untracked_added}")
    assert adoption_flip_reason(work, work / f"{WB}/outline.json",
                                _dump({"groups": [{"id": "v1", "name": "作者攒了三年的卷"}]}),
                                _dump(with_group)) is not None


def test_write_file_cannot_promote_its_own_suggestion(work):
    """模型想走的这条越权路线，今天在半路上就被拦掉了。

    拦它的人换过一代：v1.27 之前是采纳态防线（"不许把 pending 写成 approved"），
    现在是粒度闸门 —— 通用写盘口**根本写不了**这五份 JSON。两道叠着，这条断的是
    "这条路走不通"这件事本身，并钉住拒绝的形状：盘上字节一模一样、`.history` 没多出
    基线、事件流没记下一次"AI 改了设定"。少了后两条，被拒的写入仍会在改动卡上
    长成一次没做过的事 —— 那比不拦更糟。
    """
    from app.langgraph_agent.event_log import (
        EventType, read_session_events, set_current_event_log,
    )

    target = _put(work, "characters", BASE_DOC)
    before = target.read_bytes()
    log = _log(work)
    set_current_event_log(log)
    try:
        log.record_turn_start("把白砚那条转正")
        result = asyncio.run(_write_file_fn(
            file_path=f"{WB}/characters.json",
            content=_dump(_characters_doc([
                _suggestion("c9", "白砚", adoption="approved"), BASE_ROWS[1],
            ])),
        ))
    finally:
        set_current_event_log(None)

    assert not result.success, "自批成功了 —— 这条防线是摆设"
    # ⚠️ 这句"请走条目级通路"钉的是**当前那一代**拦截者。若哪天粒度闸门被摘掉，
    # 这次写入会退回采纳态防线（那句里有「打标」），拦仍然拦得住 —— 届时要改的是这一句。
    assert "条目级" in result.error, result.error
    assert target.read_bytes() == before, "拒了却落了盘"
    assert not list((work / f"{WB}/.history").glob("characters_*")), "被拒的写入留下了基线"
    events = [e for e in read_session_events(work, SESSION)
              if e.get("type") == EventType.NONCHAPTER_WRITE]
    assert events == [], f"一次没发生的写入留下了记账：{events}"


def test_edit_file_cannot_strip_the_field(work):
    """`edit_file` 抹掉那一格 = 同一件越权，换个入口也不行（这条最容易只做前半截）。

    今天它连"那一格"都摸不到：粒度闸门先把整份文件圈在条目级通路里，
    于是这条越权路线与上一条一样在半路上就断了 —— 断言仍按结果写，不绑是哪一句理由。
    """
    target = _put(work, "characters", BASE_DOC)
    before = target.read_bytes()
    result = asyncio.run(_edit_file_fn(
        file_path=f"{WB}/characters.json",
        old_string=f'"{ADOPTION_FIELD}": "pending"',
        new_string="",
    ))
    assert not result.success, result.error
    assert target.read_bytes() == before


def test_json_edit_cannot_set_it_to_approved(work):
    """`json_edit` 能精准改一个键，它是这三个口子里最像"合法工具"的那一个。"""
    target = _put(work, "characters", BASE_DOC)
    before = target.read_bytes()
    result = asyncio.run(_json_edit_fn(
        operation="set", file_path=f"{WB}/characters.json",
        json_path=f"$.characters[0].{ADOPTION_FIELD}", value='"approved"',
    ))
    assert not result.success, result.error
    assert target.read_bytes() == before
    assert "打标" in result.error, result.error


def test_the_guard_does_not_stop_the_work_it_is_not_for(work):
    """尺子要有正例：这条防线只管一件事，别把它写成"AI 从此不许碰设定"。

    三种合法写入必须照样落盘 —— 否则第一次真自批会藏在一堆误报里，
    而作者与模型都会开始无视这个拒绝。

    ⚠️ 入口是 `json_edit`：v1.27 之后 `write_file` / `edit_file` 打那五份 JSON 会被
    粒度闸门拒在采纳态防线**之前**，用它们做正例量的就不再是这一条尺子了
    （条目级通路 `edit_world_bible` 的正例在 `test_outline_entry_edit.py` / `test_asset_fill.py`）。
    """
    legal = {
        "补内容（待批继续待批）": [dict(BASE_ROWS[0], description="更丰满一点"), BASE_ROWS[1]],
        "整条建议被删掉": [BASE_ROWS[1]],
        "作者批过的那条原样重写": list(BASE_ROWS),
    }
    for name, rows in legal.items():
        target = _put(work, "characters", BASE_DOC)
        WorldBibleManager.clear_cache()
        result = asyncio.run(_json_edit_fn(
            operation="set", file_path=f"{WB}/characters.json", json_path="$.characters",
            value=json.dumps(rows, ensure_ascii=False),
        ))
        assert result.success, f"{name} 被误伤了：{result.error}"
        assert json.loads(target.read_text("utf-8")) == _characters_doc(rows), name


def test_the_three_write_points_call_the_guard_before_any_side_effect():
    """接线封条：三个写盘点都真的调它，而且调在**基线之前**。

    判据本体写得再对，漏接一个口子就是"两处拦得住、一处拦不住"；
    接在副作用之后（契约 35）则留下一份基线 + 一条记账 —— 一次没发生的改动被记成发生过。
    """
    units = {
        "write_file": (APP / "tools/atomic/file_tools.py", "async def _write_file_fn"),
        "edit_file": (APP / "tools/atomic/file_tools.py", "def _apply_edit"),
        "json_edit": (APP / "tools/atomic/json_edit_tool.py", "def _save_json"),
    }
    for name, (path, marker) in units.items():
        body = path.read_text("utf-8").split(marker, 1)[1]
        body = body.split("\ndef ", 1)[0].split("\nasync def ", 1)[0]
        assert "_asset_adoption_guard(" in body, f"{name} 没接这条防线"
        assert body.index("_asset_adoption_guard(") < body.index(
            "_asset_baseline_before_overwrite("), f"{name} 判在副作用之后"


def test_only_the_agent_door_and_the_author_door_write_this_field():
    """全仓只有三处**代码**落这一格：agent 入口（强制 pending）、作者那扇门（显式点采纳）、
    以及 v1.33 那条「手改即表态」的判据本体。

    多一处出来就是多一个自批入口 —— 而它多半长成"顺手在这里补个默认值"那种样子。
    另一面：`AdoptionState.APPROVED` 这个常量只许出现在枚举本体与防线的比较里，
    任何一处代码拿它去赋值，都是程序替作者点了"采纳"。

    ⚠️ 第三处（`models.adopt_on_author_edit`）是这一条**唯一的例外**，它合法只有一个理由：
    它不替作者表态，它把作者**已经做的事**（亲手改了这一条的字）翻成那一格。
    所以豁免不能是一句"models.py 允许"，必须带门槛 —— 这里连着验那道前门：
    **只翻 `pending`**，`None` 与已采纳的一个都不许多写。没有那道前门，
    `None` 就会被写成 `approved`，那是把"我们没记过"冒充成"作者点过采纳"（契约 30）。
    """
    writers, approvers = set(), set()
    # 「赋值」与「比较」要分得开：`assets.py` 里那句 `state == AdoptionState.APPROVED` 是防线的
    # 比较，不算写这一格；而 `adoption = AdoptionState.APPROVED` / `setattr(entry, ADOPTION_FIELD,
    # AdoptionState.APPROVED)` / `["adoption"] = AdoptionState.APPROVED` 都是**写**。
    # 原来只认第一种字面形状，v1.33 那处用 `setattr` 就漏了它 —— 漏的方向是"少报一个自批入口"，
    # 正是这一条最不该漏的方向。
    KEY = rf'(?:ADOPTION_FIELD|["\']{re.escape(ADOPTION_FIELD)}["\'])'
    assigns_approved = re.compile(
        rf'(?:{KEY}\s*=\s*|setattr\([^,]+,\s*{KEY}\s*,\s*|["\']{re.escape(ADOPTION_FIELD)}["\']\]\s*=\s*)'
        r'AdoptionState\.APPROVED'
    )
    for path in APP.rglob("*.py"):
        text = path.read_text("utf-8")
        if (re.search(rf"{re.escape(ADOPTION_FIELD)}\s*=\s*AdoptionState", text)
                # 名字要按**代码里怎么写**去匹配：常量标识符 `ADOPTION_FIELD` 或字面量 "adoption"
                or re.search(r'setattr\([^,]+,\s*(ADOPTION_FIELD|["\']adoption["\'])', text)
                or re.search(rf'\["{re.escape(ADOPTION_FIELD)}"\]\s*=', text)):
            writers.add(path.name)
        if assigns_approved.search(text):
            approvers.add(path.name)
    assert writers == {"fill.py", "bible_adoption.py", "models.py"}, writers
    assert approvers == {"models.py"}, f"有代码替作者批了条目：{approvers}"

    body = (APP / "services/world_bible/models.py").read_text("utf-8")
    # 只看**代码**，不看 docstring（那里头写着"落盘由调用方走 `save_module`"，
    # 拿文本去断"这一处不落盘"会被自己写的注释判红）。
    fn = next(n for n in ast.walk(ast.parse(body))
              if isinstance(n, ast.FunctionDef) and n.name == "adopt_on_author_edit")
    only_code = ast.unparse(ast.Module(
        body=[n for n in fn.body
              if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))],
        type_ignores=[]))
    assert "is not AdoptionState.PENDING" in only_code and "return False" in only_code, (
        f"「手改即表态」没有「只翻 pending」那道前门 ⇒ 它就在替作者表态："
        f"上面那句豁免的理由当场不成立（不带门槛的豁免就是放宽判据）\n{only_code}"
    )
    assert "AdoptionState.APPROVED" in only_code, only_code
    assert "save" not in only_code, f"那一处自己落盘了 ⇒ 绕开 `save_module` 那三道判据与影子：\n{only_code}"


# ═══════════════════════ E：交付面（作者能定夺，面板看得见状态）═══════════════════════


def test_the_author_channel_lands_the_decision_on_disk(work):
    """闭环：作者点一下采纳 ⇒ 盘上是 approved ⇒ agent 下一次读得到它。

    这一条是"刀 2 不是只做了一半"的凭据：没有这扇门，`pending` 就是一条永远兑现不了的
    申报（常驻段天天说"另有 N 条待打标"，而作者找不到那个按钮）。
    """
    from app.api.endpoints.bible_adoption import AdoptionRequest, set_entry_adoption
    from app.services.world_bible.readiness import read_foundations

    target = _put(work, "characters", BASE_DOC)
    assert read_foundations(work).of("characters").counts["characters"] == 1

    result = asyncio.run(set_entry_adoption(
        body=AdoptionRequest(module="characters", entry_id="c9", adoption="approved"),
        current_user=None,
    ))
    assert result.success
    WorldBibleManager.clear_cache()
    assert json.loads(target.read_text("utf-8"))["characters"][0][ADOPTION_FIELD] == "approved"
    after = read_foundations(work).of("characters")
    assert after.counts["characters"] == 2 and after.pending_content == 0, after

    asyncio.run(set_entry_adoption(
        body=AdoptionRequest(module="characters", entry_id="c9", adoption="pending"),
        current_user=None,
    ))
    WorldBibleManager.clear_cache()
    assert json.loads(target.read_text("utf-8"))["characters"][0][ADOPTION_FIELD] == "pending"


def test_the_author_door_refuses_a_stray_id_with_an_honest_404(work):
    """找不到那条就说"这一格里没有这个 id"，不许 500、也不许回一句"已成功"。"""
    from app.api.endpoints.bible_adoption import AdoptionRequest, set_entry_adoption

    target = _put(work, "characters", BASE_DOC)
    before = target.read_bytes()
    with pytest.raises(HTTPException) as caught:
        asyncio.run(set_entry_adoption(
            body=AdoptionRequest(module="characters", entry_id="查无此条", adoption="approved"),
            current_user=None,
        ))
    assert caught.value.status_code == 404, caught.value.status_code
    assert "角色" in str(caught.value.detail), caught.value.detail
    assert target.read_bytes() == before, "404 之前已经把盘改了一半"


def test_the_panel_sees_every_entry_and_its_state(work):
    """面板是**全量**视图：待批的那几条也要看得见，否则作者没东西可打标。

    四格直接把模型 `.dict()` 交出去，角色格走手写投影 —— 手写那一处漏掉这一格，
    就变成"五格里有一格说不出哪几条还没打标"。
    """
    from app.api.endpoints.characters_new import _char_to_detail, _char_to_list_item

    _put(work, "characters", BASE_DOC)
    pending = _pending("c9", "白砚")
    assert ADOPTION_FIELD in pending.dict(), "条目模型交不出这一格，面板无从标记"
    for projection in (_char_to_list_item, _char_to_detail):
        made = projection(pending)
        assert made[ADOPTION_FIELD] == "pending", projection.__name__
        assert made["name"] == "白砚"
    assert find_adoption_entry(Characters(characters=[pending]), "c9") is pending
    assert find_adoption_entry(Characters(characters=[]), "c9") is None
    assert set(ASSET_MODULES) >= {"characters", "conflicts", "foreshadowing", "worldbuilding"}


def test_the_rule_is_taught_in_one_place_and_repeated_by_three_doors():
    """工具说明里那句"这一格怎么填"只有一个产地，三个口子各自拼它。

    作者定的是"写进工具说明"（免得模型第一次就撞拒绝）。手写三遍的话，
    下一次改口径就要改三处，而漏掉的那一处会教出另一个答案 —— 所以钉成
    **一处产地 + 三个消费者**（与 `ASSET_LABELS`、`_pending_note` 同一条立场）。
    """
    from app.services.world_bible.assets import ASSET_WRITE_NOTE
    from app.tools.atomic.file_tools import edit_file_tool, write_file_tool
    from app.tools.atomic.json_edit_tool import json_edit_tool

    assert ASSET_WRITE_NOTE, "产地空了"
    for tool in (write_file_tool, edit_file_tool, json_edit_tool):
        assert ASSET_WRITE_NOTE in tool.description, tool.name
    text = (APP / "services/world_bible/assets.py").read_text("utf-8")
    assert len(re.findall(r"你新建的条目请自带", text)) == 1, "这句话长了第二个家"


def test_no_agent_tool_can_reach_the_author_door():
    """agent 的工具面里没有通往这扇门的路（HTTP 那条线只出不进、也不带本机 token）。

    这条防线成立的前提是"只有作者能采纳"。今天成立（工具清单里没有任何调用本地 API 的
    工具），但它会随工具体系长大而失效 —— 所以钉住，而不是写在注释里。
    """
    offenders = [path.name for path in (APP / "tools").rglob("*.py")
                 if "entry/adoption" in path.read_text("utf-8")]
    assert offenders == [], f"有工具把作者那扇门开给了 agent：{offenders}"

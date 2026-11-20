"""条目上的**待采纳改法**（v1.28）：AI 可以改设定，但点头之前不算数。

作者的定形是这一整套的唯一依据（原话）：「**ai 可以改设定，前提是作者采纳了才真正可以生效
即 agent 后续读取。作者不采纳就是无效设定**」。v1.27 那一刀把整份覆盖那两扇门关上之后，
这句话只兑现了一半 —— `edit_world_bible` 能让 agent **新增**待批条目（`adoption=pending`
的条目 agent 读不到），却没有任何地方放得下"作者已经填过的那一格，AI 想改成什么"：
`adoption` 是整条一格的，`fill` 又只许往空位补。这一族判据钉的就是补上的那一格。

锁七件事，按"能被谁悄悄改坏"排序：

1. **提的时候条目一个字没变**（这一条是这一格存在的全部理由）。若 propose 顺手把
   `patch` 套进条目，它就退化成"允许 agent 改作者填过的值"，而界面上还挂着"待采纳"
   —— 那是一句当着作者面说的谎。
2. **它不改采纳态**。改法被丢弃 / 被套用之后，`adoption` 必须还是作者那一格；
   否则作者点一次"采纳这条改法"就顺带把整条转正了（自批后门换了一条路进来）。
3. **出口重新过同一条白名单**。`json_edit` 那扇门仍开着，它能往 `proposed_edit` 里
   塞任意形状；作者点采纳若照单全收，等于我们替他自批。身份字段、系统登记的字段、
   模型不认的键，一律套不进去。
4. **agent 读不到改法内容，但知道有几条在等**。原文照旧进它的眼；不申报数量，
   它就以为自己提过已经改成了，或者下一轮再提一遍。
5. **它有轮次坐标**（`session_id` + `turn_seq`）。这是"这一轮提的那几条一起算不算数"
   第一次问得出来 —— §6.9 把"设定撤回"往后放，缺的就是这把坐标。
6. **拒写的回执指的那条路真的存在**（`action=propose` 在注册表里、参数名对得上）。
   指路指到一个没有的动作上，比不指更坏（契约 35 那族）。
7. **空格子不许走这条路**（那该走 `fill`，当场生效），**同值不算一条改法**
   （给作者摆一个"采纳了也什么都没变"的按钮，是让他白点一次）。
"""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.world_bible.assets import ORIGIN_AGENT_WRITE, ORIGIN_USER_SAVE
from app.services.world_bible.fill import (
    PROPOSAL_NOTE_KEY, SYSTEM_FIELDS, EntryEditError, apply_entry_edit, apply_proposal,
    proposable_fields,
)
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import (
    ADOPTION_FIELD,
    PROPOSED_EDIT_FIELD,
    AdoptionState,
    Character,
    Characters,
    Outline,
    ProposedEdit,
    is_adopted,
    pending_edit_on,
    proposal_to_api,
)

APP = Path(__file__).resolve().parents[1] / "app"
FRONTEND = Path(__file__).resolve().parents[2] / "frontend-electron" / "src"
WB = ".novelai/world_bible"
EVENTS = ".novelai/agent/events"
SESSION = "sess_proposal"

#: 作者亲手写的那一条：`description` 他填过（想改它才需要这一格），`appearance` 是空格子
AUTHOR_CHAR = Character(
    id="c1", name="季杳", description="作者写的简介",
    basic_info={"age": 18, "gender": "女"}, origin_chapters=[3],
)


def _wb(characters=()):
    return SimpleNamespace(
        characters=Characters(characters=list(characters)),
        outline=Outline(),
    )


def _propose(wb, rows, **kw):
    return apply_entry_edit(wb, "characters", "characters", "propose", rows, **kw)


# ═══════════════ 1 & 2：提的时候什么都没变，采纳态也没被碰 ═══════════════


def test_proposing_changes_nothing_on_the_entry_itself():
    """这一格的全部意义：**改法与改动是两个时刻**。

    断的是最贵的那一格：条目内容一个字没动、`adoption` 没被碰、只有那一格里放着改法。
    反向也验：`patch` 里那个值没有以某种方式漏进条目的任何一格。
    """
    wb = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    report = _propose(wb, [{"name": "季杳", "description": "AI 想改的简介",
                            PROPOSAL_NOTE_KEY: "和第一章的出场对齐"}])

    assert report.applied and report.proposed == [("季杳", ["description"])], report.summary()
    entry = wb.characters.characters[0]
    assert entry.description == "作者写的简介", "propose 当场就改了条目的字 —— 这一格就是谎"
    assert entry.adoption is None and is_adopted(entry), "提一条改法顺带动了采纳态"
    assert entry.proposed_edit.patch == {"description": "AI 想改的简介"}
    assert entry.proposed_edit.note == "和第一章的出场对齐"
    assert "待采纳的改法" in report.summary() and "一个字都没变" in report.summary()


def test_the_receipt_says_what_did_not_happen():
    """回执不许只报"提了 1 条"就完事：模型是照着它向作者转述的。

    少了那句"作者点头之前你读到的仍是作者那一版"，模型下一轮会以为简介已经改成它的了。
    """
    wb = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    summary = _propose(wb, [{"name": "季杳", "description": "AI 想改的简介"}]).summary()
    assert "作者点头之前" in summary and "作者那一版" in summary, summary


# ═══════════════ 3：出口重新过同一条白名单（后门）═══════════════


def test_a_proposal_cannot_carry_the_adoption_field():
    """从条目级入口交上来的 `adoption` 算没交（与 `create` 那条同一个道理）。"""
    wb = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    report = _propose(wb, [{"name": "季杳", "description": "新简介",
                            ADOPTION_FIELD: "approved"}])
    assert "adoption" in report.system_fields, report.summary()
    assert report.proposed == [("季杳", ["description"])], report.proposed
    assert wb.characters.characters[0].proposed_edit.patch == {"description": "新简介"}


def test_accepting_a_hand_made_proposal_never_flips_adoption_or_identity():
    """**这一族最要紧的一条**：`json_edit` 写进来的改法，作者点采纳也不许照单全收。

    判据本体（`assets.adoption_flip_reason`）只管三个通用写盘点写的**原文**，
    它管不到"作者自己点了一次采纳"。所以出口这里再问一次同一份白名单：
    采纳态、来源、时间戳、身份字段、模型不认的键 —— 五类都套不进去。
    """
    entry = AUTHOR_CHAR.model_copy(deep=True)
    entry.proposed_edit = ProposedEdit(patch={
        "description": "改得动", ADOPTION_FIELD: "approved", "source": "agent",
        "name": "改成别人的名字", "he_wants": "模型没这一格",
    })
    replaced, applied, dropped = apply_proposal(Character, entry, accept=True)

    assert applied == ["description"], "只许套用作者那几格里被改的内容"
    assert set(dropped) == {ADOPTION_FIELD, "source", "name", "he_wants"}, dropped
    assert replaced.description == "改得动"
    assert replaced.adoption is None, "作者点一次采纳就把整条转正了"
    assert replaced.name == "季杳", "改法把身份换了 ⇒ 面板与出处记录会集体错位"
    assert replaced.proposed_edit is None, "采纳之后这一格必须清空（不然按钮会留在原地）"


def test_rejecting_leaves_the_author_wording_untouched():
    """丢弃 = 只清空那一格。原文本来就没被改过，所以没有"还原"这一步。"""
    entry = AUTHOR_CHAR.model_copy(deep=True)
    entry.proposed_edit = ProposedEdit(patch={"description": "不想要的那一版"})
    replaced, applied, dropped = apply_proposal(Character, entry, accept=False)

    assert (applied, dropped) == ([], [])
    assert replaced.description == "作者写的简介" and replaced.proposed_edit is None


def test_the_identity_field_is_not_proposable():
    """改名这条路今天仍然不存在（N35：面板、出处记录、忽略名单的 key 都认名字）。"""
    assert "name" not in proposable_fields(Character, "name")
    wb = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    with pytest.raises(EntryEditError) as caught:
        _propose(wb, [{"name": "季杳", "id": "c99"}])
    assert "要改哪几格" in str(caught.value), caught.value


# ═══════════════ 4：agent 读得到条目、读不到改法的内容 ═══════════════


# ═══════════════ 落盘那几组共用的那本书（作者写的一条 + 一条挂着的改法）═══════════════


@pytest.fixture
def work(tmp_path, monkeypatch):
    """一份真书：`characters.json` 里躺着作者手写的那一条（`appearance` 刻意留空）。

    三条通路都指向它（工具问 `run_context.current_project_path`、端点问 `project_context`、
    缓存按 work_id 认书），一环都不 mock —— 这一族最贵的错（改法当场生效、采纳时翻了采纳态）
    只在真落盘上量得出来。改法由各条测试自己通过工具提上去，不在夹具里预置。
    """
    from app.langgraph_agent.event_log import SessionEventLog, set_current_event_log

    root = tmp_path / "book"
    (root / WB).mkdir(parents=True)
    doc = {"characters": [{"id": "c1", "name": "季杳", "description": "作者写的简介",
                           "basic_info": {"age": 18, "gender": "女"},
                           "source": "user", "origin_chapters": [3]}]}
    (root / f"{WB}/characters.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")

    import app.langgraph_agent.run_context as rc

    monkeypatch.setattr(rc, "current_project_path", lambda: root)
    from app.services.project.project_context import project_context
    from app.services.project.project_manager import ProjectManager

    monkeypatch.setattr(ProjectManager, "get_work_id",
                        classmethod(lambda cls, path: "proposalwork"), raising=False)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)

    WorldBibleManager.clear_cache()
    (root / EVENTS).mkdir(parents=True, exist_ok=True)
    log = SessionEventLog(root / EVENTS / f"{SESSION}.jsonl", SESSION)
    log.record_turn_start("把季杳的简介改一版")
    set_current_event_log(log)
    try:
        yield root
    finally:
        set_current_event_log(None)
        WorldBibleManager.clear_cache()


def test_the_resident_section_counts_the_proposals_without_printing_them(work, monkeypatch):
    """申报数量、不念内容。念了内容 = 模型以为那一版已经生效了。"""
    from app.prompt_registry.providers.builtin import foundation_section
    from app.services.world_bible.readiness import read_foundations

    _tool(module="characters", action="propose",
          entries=[{"name": "季杳", "description": "AI 想改的简介"}])
    WorldBibleManager.clear_cache()
    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work)
    entry = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))["characters"][0]
    assert entry["description"] == "作者写的简介"

    partition = read_foundations(work).of("characters")
    assert partition.proposal_content == 1, partition.proposal_content

    text = foundation_section({"core": {}})
    assert "待采纳的改法" in text, text
    assert "AI 想改的简介" not in text, "改法的内容被念进了每轮都付的常驻段"
    # 念出来的是作者自己那一版（`季杳` 这行进段的方式由 CONTENT_FIELDS 那三条判据决定，
    # `description` 本来就不进段 —— 这里断的是"段里没有第二个版本"，不是"作者的字一定被念出"）
    assert "季杳" in text, text
    shown = read_foundations(work).of("characters").content["characters"][0]
    assert shown.description == "作者写的简介"


def test_the_outline_lane_announces_the_count_and_hides_the_patch():
    """大纲那一格走的是另一条注入通路（`render_for_prompt`），两件事同样都要成立。"""
    from app.services.world_bible.outline_view import project_outline, render_for_prompt

    view = project_outline({"events": [
        {"id": "ev_1", "happen": "作者写的一场戏",
         PROPOSED_EDIT_FIELD: {"patch": {"happen": "AI 想改的那场戏"}, "note": "钩子更硬"}},
    ]})
    text = render_for_prompt(view)

    assert len(view.proposal_rows) == 1
    assert "待采纳的改法" in text and "作者自己那一版" in text, text
    assert "AI 想改的那场戏" not in text, "改法被念进了大纲常驻段"
    assert "作者写的一场戏" in text


# ═══════════════ 5 & 7：坐标、空格子、同值 ═══════════════


def test_a_proposal_carries_the_turn_that_raised_it():
    """这一格第一次让"这一轮提的改法"问得出来（§6.9 里撤回缺的那把坐标）。"""
    wb = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    _propose(wb, [{"name": "季杳", "description": "新简介"}],
             attribution=("sess_a", 3))
    got = wb.characters.characters[0].proposed_edit
    assert (got.session_id, got.turn_seq) == ("sess_a", 3), got

    plain = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    _propose(plain, [{"name": "季杳", "description": "新简介"}])
    quiet = plain.characters.characters[0].proposed_edit
    assert (quiet.session_id, quiet.turn_seq) == (None, None), (
        "不在任何轮次之内却折成 0/1 = 把一次没人提的动作记成了第 0 轮")


def test_a_blank_cell_goes_to_fill_not_to_a_proposal():
    """空格子当场就能补，不必占作者一次"采纳"。"""
    wb = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    with pytest.raises(EntryEditError) as caught:
        _propose(wb, [{"name": "季杳", "appearance": "左眉有一道疤"}])
    assert "action=fill" in str(caught.value), caught.value
    assert wb.characters.characters[0].proposed_edit is None, "拒了却还是挂上了一条改法"


def test_an_unchanged_value_is_not_offered_as_a_proposal():
    """同值不算改法 —— 否则作者会点一次"采纳"，然后什么都没发生。"""
    wb = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    report = _propose(wb, [{"name": "季杳", "description": "作者写的简介"}])
    assert report.proposed == [] and report.unchanged == ["季杳"], report.summary()
    assert report.applied is False
    assert wb.characters.characters[0].proposed_edit is None


def test_a_second_proposal_replaces_the_first_whole():
    """整份替换而不是逐键合并，并**说出口**：合并会让上一轮的键冒充这一轮提的。"""
    wb = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    _propose(wb, [{"name": "季杳", "description": "第一版改法", "origin_chapters": [3, 7]}],
             attribution=("sess_a", 1))
    report = _propose(wb, [{"name": "季杳", "description": "第二版改法"}],
                      attribution=("sess_a", 2))

    got = wb.characters.characters[0].proposed_edit
    assert got.patch == {"description": "第二版改法"}, got.patch
    assert got.turn_seq == 2
    assert report.superseded == ["季杳"] and "覆盖了上一版" in report.summary(), report.summary()


def test_an_invented_key_is_refused_before_it_lands():
    """改法也得认识 schema：作者采纳时套不进模型，比拒一次调用贵得多（N34）。"""
    wb = _wb([AUTHOR_CHAR.model_copy(deep=True)])
    with pytest.raises(EntryEditError) as caught:
        _propose(wb, [{"name": "季杳", "reveal_ladder": "模型没这一格"}])
    assert "没有这些字段" in str(caught.value), caught.value
    assert wb.characters.characters[0].proposed_edit is None


def test_an_entry_the_agent_cannot_see_has_nothing_to_propose_onto():
    """待批那条对 agent 不存在 ⇒ 它连"往那条上挂改法"都做不到（与 fill 同一个筛子）。"""
    pending = AUTHOR_CHAR.model_copy(deep=True)
    pending.name, pending.adoption = "白砚", AdoptionState.PENDING
    wb = _wb([pending])
    report = _propose(wb, [{"name": "白砚", "description": "再改一版"}])
    assert report.missing == ["白砚"] and report.applied is False, report.summary()


# ═══════════════ 6：一句话只有一个产地（判据与指路对账）═══════════════


def test_the_field_name_the_door_asks_for_is_the_one_models_declares():
    """与 `ADOPTION_FIELD` 那条同形：常量与类里的属性名一不一致，当场红。"""
    import re

    text = (APP / "services/world_bible/models.py").read_text("utf-8")
    assert PROPOSED_EDIT_FIELD == "proposed_edit"
    declared = re.findall(rf"^\s+{re.escape(PROPOSED_EDIT_FIELD)}\s*:", text, re.M)
    adopted = re.findall(rf"^\s+{re.escape(ADOPTION_FIELD)}\s*:", text, re.M)
    assert len(declared) == len(adopted), (
        f"带采纳态的条目类有 {len(adopted)} 个，带改法的只有 {len(declared)} 个 —— "
        "少一个就等于那一格的作者点不到「采纳这一改法」")
    from app.services.world_bible.models import Edge

    assert PROPOSED_EDIT_FIELD not in Edge.model_fields, "因果边没有采纳态，也不该挂着改法"


def test_the_proposal_slot_is_a_system_field_on_both_doors():
    """条目级入口传这一格算没传；作者面写它也报错（两处共用同一个名单）。"""
    assert PROPOSED_EDIT_FIELD in SYSTEM_FIELDS, (
        "agent 能从 edit_world_bible 直接写这一格 = 自己摆一个采纳按钮")
    from app.services.world_bible.outline_edit import OutlineEditError, _reject_system_fields

    with pytest.raises(OutlineEditError) as caught:
        _reject_system_fields({PROPOSED_EDIT_FIELD: {"patch": {"happen": "x"}}})
    assert "/api/bible/entry/proposal" in str(caught.value), caught.value


def test_the_refusal_points_at_an_action_that_actually_exists():
    """指路只念真存在的动作：拒写回执里那句 `action=propose` 必须对得上注册表。

    这是本仓反复清点的同一族病（契约 35 + `test_craft_loading_reminder` 那条）的反面一侧：
    v1.27 的拒写回执说"请走条目级通路"，如果那条通路里没有 `propose`，模型照着回执做
    就只会撞上第二道墙。三处名字一起对账：回执、工具枚举、判据本体（`fill` 认的 action）。
    """
    from app.tools.atomic.bible_edit_tool import _ACTIONS
    from app.tools.atomic.file_tools import ASSET_JSON_ENTRY_LEVEL_ONLY_REASON

    text = (APP / "services/world_bible/fill.py").read_text("utf-8")
    assert "propose" in _ACTIONS, "注册表里没有这个动作，回执却在指它"
    assert 'action == "propose"' in text, "工具枚举长了，判据本体没接"
    assert "action=propose" in ASSET_JSON_ENTRY_LEVEL_ONLY_REASON
    assert "当场不改条目的字" in ASSET_JSON_ENTRY_LEVEL_ONLY_REASON, (
        "回执没讲这一格最关键的那件事：提的时候原文一个字没变")
    for name in ("module", "action", "entries", "collection"):
        assert name in ASSET_JSON_ENTRY_LEVEL_ONLY_REASON or name in _ACTIONS


def test_the_tools_own_description_says_the_same_thing():
    """工具自述与判据不许各说一套：`fill` 改不动的格子该走哪，两处得给同一个答案。"""
    from app.tools.atomic.bible_edit_tool import edit_world_bible_tool

    description = edit_world_bible_tool.description
    assert "action=propose" not in description or "propose" in description
    assert "当场不生效" in description, description
    assert "整份替换" in description, "第二条改法覆盖第一条这件事，得写在自述里"


# ═══════════════ E：工具那条真通路（落盘、基线、埋点）═══════════════


def _tool(**kwargs):
    from app.tools.atomic.bible_edit_tool import _edit_world_bible_fn

    return asyncio.run(_edit_world_bible_fn(**kwargs))


def test_a_proposal_lands_on_disk_without_touching_the_authors_words(work):
    """端到端：propose 之后盘上那条的 `description` 还是作者那一版，多出来的只有那一格。

    同时钉归属：这一次落盘**是** agent 写的（基线名带 `agent_write`），
    而改法本身没生效 —— 这两句不矛盾，正因为不矛盾才要各写一次。
    """
    from app.langgraph_agent.event_log import EventType, read_session_events

    result = _tool(module="characters", action="propose",
                   entries=[{"name": "季杳", "description": "AI 想改的简介"}])
    assert result.success, result.error
    assert "待采纳的改法" in result.message, result.message

    doc = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))
    row = doc["characters"][0]
    assert row["description"] == "作者写的简介"
    assert row[PROPOSED_EDIT_FIELD]["patch"] == {"description": "AI 想改的简介"}
    assert ADOPTION_FIELD not in row[PROPOSED_EDIT_FIELD]["patch"]

    made = sorted((work / f"{WB}/.history").glob("characters_*"))
    assert len(made) == 1 and made[0].name.endswith(f"_{ORIGIN_AGENT_WRITE}.json"), made
    events = [e for e in read_session_events(work, SESSION)
              if e["type"] == EventType.NONCHAPTER_WRITE]
    assert len(events) == 1 and events[0]["data"]["tool"] == "edit_world_bible", events


def test_a_refused_proposal_lands_nothing_and_is_not_recorded(work):
    """判据拦下的那次（空格子该走 fill）不留盘、不留账 —— 与正文那本账同一条纪律。"""
    from app.langgraph_agent.event_log import EventType, read_session_events

    before = (work / f"{WB}/characters.json").read_bytes()
    result = _tool(module="characters", action="propose",
                   entries=[{"name": "季杳", "appearance": "左眉有一道疤"}])
    assert not result.success, result.error
    assert "fill" in result.error, result.error
    assert (work / f"{WB}/characters.json").read_bytes() == before
    assert [e for e in read_session_events(work, SESSION)
            if e["type"] == EventType.NONCHAPTER_WRITE] == []


# ═══════════════ D：作者那扇门（采纳 / 丢弃 / 没有改法可处理）═══════════════


def _resolve(work, accept):
    from app.api.endpoints.bible_adoption import ProposalRequest, resolve_entry_proposal

    return asyncio.run(resolve_entry_proposal(
        body=ProposalRequest(module="characters", entry_id="c1", accept=accept),
        current_user=None,
    ))


def test_accepting_replaces_the_cell_and_clears_the_slot(work):
    """作者点采纳：那一格换成改法里那一版，改法本身消失，落盘算作者自己保存。"""
    _tool(module="characters", action="propose",
          entries=[{"name": "季杳", "description": "AI 想改的简介"}])
    WorldBibleManager.clear_cache()

    answer = _resolve(work, True)

    assert answer.success and "已采纳这一改法" in answer.message, answer.message
    row = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))["characters"][0]
    assert row["description"] == "AI 想改的简介"
    assert row[PROPOSED_EDIT_FIELD] is None, "采纳之后按钮还挂在原地"
    assert row[ADOPTION_FIELD] in (None, "approved")     # 采纳态没被这次动作碰过
    made = sorted((work / f"{WB}/.history").glob("characters_*"))
    assert made[-1].name.endswith(f"_{ORIGIN_USER_SAVE}.json"), made


def test_rejecting_keeps_every_author_word(work):
    """丢弃之后原文一字不变 —— 这一句是这一格存在的理由，也是它最容易被写反的地方。"""
    before = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))
    _tool(module="characters", action="propose",
          entries=[{"name": "季杳", "description": "AI 想改的简介"}])
    WorldBibleManager.clear_cache()

    answer = _resolve(work, False)

    assert "已丢弃这一改法" in answer.message, answer.message
    after = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))
    assert after["characters"][0]["description"] == before["characters"][0]["description"]
    assert after["characters"][0][PROPOSED_EDIT_FIELD] is None


def test_resolving_twice_says_so_instead_of_inventing_a_success(work):
    """同一改法处理两次：第二次的实话是"这里没有待采纳的改法"，不是又一句"已采纳"。"""
    from fastapi import HTTPException

    _tool(module="characters", action="propose",
          entries=[{"name": "季杳", "description": "AI 想改的简介"}])
    WorldBibleManager.clear_cache()
    _resolve(work, True)
    WorldBibleManager.clear_cache()

    with pytest.raises(HTTPException) as caught:
        _resolve(work, True)
    assert caught.value.status_code == 409, caught.value.status_code
    assert "没有待采纳的改法" in str(caught.value.detail), caught.value.detail


def test_an_empty_proposal_is_not_counted_as_one_waiting(work):
    """`{}` 与 `null` 都不算"有一条在等"（同一判据在两处：注入段的数、门那儿的 409）。"""
    doc = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))
    doc["characters"][0][PROPOSED_EDIT_FIELD] = {"patch": {}, "note": "空的"}
    (work / f"{WB}/characters.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    WorldBibleManager.clear_cache()

    assert pending_edit_on(Character(**doc["characters"][0])) is None
    assert proposal_to_api(Character(**doc["characters"][0])) is None
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        _resolve(work, True)


# ═══════════════ P：五格都交得出这一格（序列化只有一个家）═══════════════


def test_the_hand_written_projections_carry_the_slot():
    """角色与设定是五格里唯一手写投影的两处 —— 漏一处就是那一格的面板画不出按钮。

    （`adoption` 当年就是这么漏过一次，见 `settings.py` 那段注释。）
    """
    from app.api.endpoints.characters_new import _char_to_detail, _char_to_list_item
    from app.api.endpoints.settings import _concept_to_dict
    from app.services.world_bible.models import Concept
    from app.services.world_bible.outline_view import OutlineRow

    entry = AUTHOR_CHAR.model_copy(deep=True)
    entry.proposed_edit = ProposedEdit(patch={"description": "新"})
    for projection in (_char_to_list_item, _char_to_detail):
        got = projection(entry)[PROPOSED_EDIT_FIELD]
        assert got["cells"] == [{"key": "description", "label": "简介", "value": "新"}], got
        assert (got["note"], got["by"], got["session_id"], got["turn_seq"]) == (
            "", "agent", None, None), got
        assert got["at"], "作者要看得见这条改法是什么时候提的"

    concept = Concept(id="k1", name="体系", category="能力", description="作者的")
    assert _concept_to_dict(concept)[PROPOSED_EDIT_FIELD] is None, "没有改法时要交 None，不是漏键"

    row = OutlineRow(id="ev_1", label="一场戏", cells=(),
                     proposed_edit=ProposedEdit(patch={"happen": "新"}))
    assert row.proposed_edit.patch == {"happen": "新"}


def test_the_serializer_has_exactly_one_home():
    """`cells/note/by/session_id/turn_seq/at` 那份形状只许有一个产地。

    五个面板照同一份渲染；哪一格各拼一遍，就会长出"面板上有的格子读不出内容"那种
    两边都不报错的裂缝（与 `ASSET_LABELS`、`_pending_note` 同一条立场）。

    ⚠️ 两处手写投影（`characters_new` / `settings`）与 `outline_view` 直接调序列化本体；
    矛盾与伏笔那两格一直是把模型整条 `.dict()` 交出去的，它们走 `entry_to_api` ——
    那一层只是"整条交出去、只把改法那一格换成作者面形状"，**不自己拼第二份形状**，
    所以判"有几个家"要连着看它，否则"少一个产地"会被读成"那一格漏了"（实测漏过 `adoption`）。
    """
    def calls(marker, definition):
        found = {}
        for py in sorted(APP.rglob("*.py")):
            text = py.read_text("utf-8")
            n = text.count(marker) - (1 if definition in text else 0)
            if n:
                found[py.relative_to(APP).as_posix()] = n
        return found

    assert calls("proposal_to_api(", "def proposal_to_api(") == {
        "services/world_bible/models.py": 1,          # `entry_to_api` 里那一处（本体同文件）
        "api/endpoints/characters_new.py": 2,          # 列表与详情各一处（本来就是两处手写投影）
        "api/endpoints/settings.py": 2,                # `_proposal_of` + `_concept_to_dict`
        "services/world_bible/outline_view.py": 1,
    }, "改法的形状长第二个家了"
    assert calls("entry_to_api(", "def entry_to_api(") == {
        # v1.33 那一路把"一格都没变"也交回同一条读路（回执里那一条必须与盘上同一份），
        # 所以矛盾这一格从 4 处变 5 处：**数字动了要说为什么**，不许顺手把数改大。
        "api/endpoints/conflicts_new.py": 5,           # 列表 / 详情 / 创建 / 更新 / 无改动那一条
        "api/endpoints/foreshadowing.py": 4,
    }, "整条 .dict() 那两格各抄了一份改法形状"
    assert calls("pending_edit_on(", "def pending_edit_on(") == {
        "services/world_bible/outline_view.py": 1,
        "services/world_bible/readiness.py": 1,
        "services/world_bible/models.py": 1,           # 本体往下那一层（序列化用同一判据）
    }, "「有没有改法」这件事被别处各判了一遍"


def test_the_frontend_mirror_matches_the_proposal_shape():
    """后端那份形状与前端 interface 的字段名逐字对账（只改一边的病本仓清点过多次）。

    断两头：`EntryProposal` 的键 ↔ `proposal_to_api` 返回的键；
    `ProposalCell` 的键 ↔ `cells` 里那一项的键。少一个 ⇒ 面板读出一个 undefined，
    而它连"读不到"都不会说（`pendingProposal` 只认 `cells` 非空）。
    """
    import re

    ts = (FRONTEND / "lib" / "entryAdoption.ts").read_text("utf-8")

    def interface_keys(name: str) -> set:
        found = re.search(r"export interface %s \{(.*?)\n\}" % name, ts, re.S)
        assert found, f"前端没有 `export interface {name}` 这一格"
        return set(re.findall(r"^ {2}([A-Za-z_]\w*)[?]?:", found.group(1), re.M))

    entry = AUTHOR_CHAR.model_copy(deep=True)
    entry.proposed_edit = ProposedEdit(patch={"description": "新"})
    assert interface_keys("EntryProposal") == set(proposal_to_api(entry)), "字段只改了一边"
    assert interface_keys("ProposalCell") == set(proposal_to_api(entry)["cells"][0])

    # 「采纳这一改法 / 丢弃这一改法」这两个名字必须与后端回执那两句同字：
    # 文案念的把手名要和界面上真有的控件同名（`test_the_handoff_names_only_controls_that_exist_on_screen` 同理）
    source = (APP / "api/endpoints/bible_adoption.py").read_text("utf-8")
    for phrase in ("已采纳这一改法", "已丢弃这一改法", "现在没有待采纳的改法"):
        assert phrase in source, f"后端回执少了那句：{phrase}"
    assert "采纳这一改法" in ts and "丢弃这一改法" in ts, "界面上没有这两枚按钮，回执却在指它们"


"""刀 1 —— agent 的作者资产写入口：「只补空格」这条判据本体。

作者三条定形（2026-10-29，逐条原话，本文件的每条判据都对着其中一条）：
· 「字段级：只补空格，不盖作者填过的值」
· 「允许删 agent 自己建的（source=AGENT）」（**改名不在里面**）
· ~~「先不开大纲那一格」（卷要整格退出，先开入口等于固化要拆的形状）~~
  **2026-11-03 作者本人撤了这条**（「先不开大纲的禁令去掉」），同日第 2 刀把本体落成
  「一条事件队列 + 一张卷的平表」。于是本文件里那两条"门是关的"判据**反向改判**：
  一条正面钉"门开着且只有两格条目"，一条钉"agent 编的键照样当场拒、新条目照样带待打标"。

外加一条我自己勘察出来的冒充：五个 `storage.save_*` 硬编码 `ORIGIN_USER_SAVE`，
agent 走 `save_module` 会让基线写成"作者点了一次保存"。那是**凭空造一次作者动作**，
与契约 30 是同一条病的镜像面 —— 所以 C 组钉的是归属，不是格式。

判据本体住 `services/world_bible/fill.py`；工具层（`edit_world_bible`）只许调它。
"""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.world_bible.fill import (
    WRITABLE_MODULES,
    EntryEditError,
    apply_entry_edit,
    entry_collections,
    fill_blank_only,
    identity_field,
    is_blank,
    normalize_name,
)
from app.services.world_bible.manager import WorldBible
from app.services.world_bible.models import (
    AdoptionState,
    Character,
    Characters,
    Conflicts,
    DataSource,
    ForeshadowingCollection,
    Outline,
)
from app.services.world_bible.assets import ORIGIN_AGENT_WRITE, ORIGIN_USER_SAVE

APP = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"


def _wb(characters=(), conflicts=(), foreshadowing=(), outline=None):
    """一份只在内存里的圣经（单测判据本体不需要落盘，落盘那一档在 C 组单独验）。"""
    return SimpleNamespace(
        characters=Characters(characters=list(characters)),
        conflicts=Conflicts(conflicts=list(conflicts)),
        foreshadowing=ForeshadowingCollection(foreshadowing=list(foreshadowing)),
        outline=outline if outline is not None else Outline(),
    )


#: 作者亲手写的那一条：`age` / `description` 他填过，`appearance` / `background` 是空格子
AUTHOR_CHAR = Character(
    id="c1", name="季杳", description="作者写的简介",
    basic_info={"age": 18, "gender": "女"},
    origin_chapters=[3],
)


# ═════════════════ A：空与非空只有一把尺子 ═════════════════


def test_zero_and_false_are_not_blank():
    """`0` 与 `False` **不是空位** —— 把它们当"没填"，agent 就能"好心"改掉作者填的强度。

    正例同在校准这把尺子：`None` / `""` / 纯空白 / `[]` / `{}` 才是空。
    """
    assert not is_blank(0), "0 被当成没填过：作者的 intensity=0 就保不住了"
    assert not is_blank(False)
    assert not is_blank(0.0)
    assert not is_blank("季杳")
    assert not is_blank([0])
    for blank in (None, "", "   \n\t ", [], {}, set()):
        assert is_blank(blank), f"{blank!r} 该算空位"


def test_only_blank_slots_accept_a_value():
    merged, filled, conflicts = fill_blank_only(
        {"description": "作者写的简介", "appearance": None},
        {"description": "AI 想改的简介", "appearance": "左眉有一道疤"},
    )
    assert merged["description"] == "作者写的简介", "作者填过的值被盖掉了"
    assert merged["appearance"] == "左眉有一道疤"
    assert filled == ["appearance"] and conflicts == ["description"]


def test_nested_blank_is_reachable_while_the_filled_one_is_not():
    """递归要能钻进 `basic_info`：作者填了 `gender`、没填 `age`，那就只许补 `age`。

    第 0 刀那条"寄生键藏在嵌套层里"同形 —— 只判顶层的尺子等于没有尺子。
    """
    merged, filled, conflicts = fill_blank_only(
        {"basic_info": {"age": None, "gender": "女", "occupation": ""}},
        {"basic_info": {"age": 27, "gender": "男", "occupation": "剑客"}},
    )
    assert merged["basic_info"]["age"] == 27
    assert merged["basic_info"]["occupation"] == "剑客"
    assert merged["basic_info"]["gender"] == "女", "作者填的性别被改了"
    assert sorted(filled) == ["basic_info.age", "basic_info.occupation"]
    assert conflicts == ["basic_info.gender"]


def test_a_key_the_caller_never_mentioned_survives_intact():
    """**不许删键**，也不许因为"没提"就把模型默认值顶上去。

    这里连 schema 外的寄生键（`properties` / `synced_from_l1`）一起验：
    第 0 刀治的是"读进来再写回去时被吃掉"，这一条治的是"从条目这一侧动手时被吃掉"。
    """
    current = {
        "id": "k1", "name": "灵气", "properties": {"importance": 10},
        "synced_from_l1": [1, 2],
    }
    merged, filled, conflicts = fill_blank_only(current, {"description": "补一句"})
    assert merged["properties"] == {"importance": 10}
    assert merged["synced_from_l1"] == [1, 2]
    assert merged["id"] == "k1" and merged["name"] == "灵气"
    assert conflicts == [] and filled == ["description"]


def test_idempotent_replay_is_not_a_conflict():
    """同一个"补空"重放两次不该在第二次报错 —— 报错了模型就学不会重试是安全的。"""
    first, filled, conflicts = fill_blank_only({"appearance": None}, {"appearance": "疤"})
    assert filled == ["appearance"] and conflicts == []
    second, filled2, conflicts2 = fill_blank_only(first, {"appearance": "疤"})
    assert second == first and filled2 == [] and conflicts2 == []


# ═════════════════ B：条目级的三个动作 ═════════════════


def test_create_marks_the_entry_agents_own():
    wb = _wb()
    report = apply_entry_edit(wb, "characters", "characters", "create",
                              [{"id": "c9", "name": "白砚", "description": ""}])
    made = wb.characters.characters[-1]
    assert made.name == "白砚" and made.source == DataSource.AGENT, report.summary()
    assert report.created == ["白砚"]
    # 作者没在这格里写过东西 ⇒ 新建不冲突，但也不许顺手把 source 让模型自己挑
    report2 = apply_entry_edit(wb, "characters", "characters", "create",
                               [{"id": "c8", "name": "裴照", "source": "user"}])
    assert report2.created == ["裴照"]
    assert wb.characters.characters[-1].source == DataSource.AGENT, "模型自称 user 就冒充成功了"
    assert "source" in report2.system_fields, "替模型改了它的字段却没申报"


def test_create_refuses_a_name_the_author_already_has():
    wb = _wb(characters=[AUTHOR_CHAR])
    with pytest.raises(EntryEditError) as caught:
        apply_entry_edit(wb, "characters", "characters", "create",
                         [{"id": "c2", "name": " 季 杳 "}])
    assert "fill" in str(caught.value), "只说撞名、不指出该走哪条路，模型只能再猜一次"
    assert len(wb.characters.characters) == 1, "拒了却还是把重复条目塞进去了"


def test_schema_error_ends_up_the_fields_the_model_must_fill():
    """这一条是 N34 那格病根的直接解药：模型编一套形状，是因为**没人把形状端给它**。

    走的是"字段名都对、但少给了必填"那一支（少键那一支由 E 组那条
    `test_an_invented_key_is_refused_...` 管，它现在被发明键的检查先拦下）。
    """
    wb = _wb()
    with pytest.raises(EntryEditError) as caught:
        apply_entry_edit(wb, "conflicts", "conflicts", "create",
                         [{"id": "k1", "name": "主角与宗门"}])
    text = str(caught.value)
    assert "必填" in text and "type" in text, text        # Conflict.type 没给
    assert "description" in text, text


def test_one_conflict_refuses_the_whole_call():
    """作者定形「整次拒绝，报出冲突字段」：能补的那半也**不许**先落盘。

    ⚠️ 这条一开始是**假**的（变异 m-d7 撤掉总闸后全线仍绿）：实现里逐条 `continue`
    已经把冲突那一条挡掉了，而我第二项写的是"不存在的条目"，于是"整次拒绝"这件事
    根本没有被测试到 —— 撤掉那道总闸，同一次调用里的**别的**条目照样会落盘，
    那就正是作者否掉的"部分成功"。所以这里第二项必须是一条**本来能补成功**的条目。
    """
    other = Character(id="c2", name="白砚", appearance=None, description=None)
    wb = _wb(characters=[AUTHOR_CHAR, other])
    report = apply_entry_edit(
        wb, "characters", "characters", "fill",
        [{"name": "季杳", "appearance": "左眉有一道疤", "description": "AI 的新简介"},
         {"name": "白砚", "appearance": "总闸撤掉之后这条会偷偷落盘"}])
    assert report.conflicts and report.conflicts[0][0] == "季杳"
    assert "description" in report.conflicts[0][1], "得说清撞在哪一个字段上"
    kept, other_after = wb.characters.characters
    assert kept.appearance is None, "整次拒绝却把能补的那半落盘了"
    assert kept.description == "作者写的简介"
    assert other_after.appearance is None, \
        "冲突只发生在第一条，第二条照落 —— 那就是作者否掉的「部分成功」"
    assert not report.touched


def test_fill_writes_only_the_blank_slots_and_keeps_the_parasite_keys():
    wb = _wb(characters=[AUTHOR_CHAR])
    wb.characters.characters[0] = type(AUTHOR_CHAR)(
        **{**AUTHOR_CHAR.dict(), "properties": {"importance": 10}})
    report = apply_entry_edit(wb, "characters", "characters", "fill",
                              [{"name": "季杳", "appearance": "左眉有一道疤"}])
    assert report.filled == [("季杳", ["appearance"])], report.summary()
    after = wb.characters.characters[0]
    assert after.appearance == "左眉有一道疤"
    assert after.description == "作者写的简介" and after.basic_info.age == 18
    assert after.dict()["properties"] == {"importance": 10}, "补一次空格吃掉了作者一个键"


def test_delete_only_touches_agents_own_entries():
    author = AUTHOR_CHAR
    mine = Character(id="c9", name="白砚", source=DataSource.AGENT)
    adopted = Character(id="c7", name="裴照", source=DataSource.L1_EXTRACTED)
    wb = _wb(characters=[author, mine, adopted])

    report = apply_entry_edit(wb, "characters", "characters", "delete",
                              [{"name": "季杳"}, {"name": "裴照"}, {"name": "白砚"}])
    assert report.not_agent == ["季杳", "裴照"], "作者建的与采纳链建的都不该动"
    assert report.deleted == [], "整次拒绝的回执不许还列着「删了谁」——那一次什么都没做"
    assert [c.name for c in wb.characters.characters] == ["季杳", "白砚", "裴照"], \
        "有删不动的就该整次不落盘"

    ok = apply_entry_edit(wb, "characters", "characters", "delete", [{"name": "白砚"}])
    assert ok.deleted == ["白砚"]
    # 剩下两条都还在：第一次整次拒绝，所以 `裴照`（采纳链建的）从头到尾没人动过
    assert [c.name for c in wb.characters.characters] == ["季杳", "裴照"]


def test_there_is_no_way_to_rename_an_entry():
    """改名不在这条定形里，而**没有这个动作**比"有这个动作但被拒"更难写错。"""
    wb = _wb(characters=[AUTHOR_CHAR])
    with pytest.raises(EntryEditError):
        apply_entry_edit(wb, "characters", "characters", "rename", [{"name": "季杳"}])


# ═════════════════ C：形状表只有一个产地 ═════════════════


def test_the_container_table_agrees_with_the_savers():
    """`fill.py` 那张模块→容器表必须与 `manager.savers` 对得上。

    漏一格的形状是：`read_file` 看得见那格、面板能存，而这个入口说"这一格不在可写范围里"，
    而且没有任何一条别的测试会红。
    """
    import ast

    src = (APP / "services/world_bible/manager.py").read_text("utf-8")
    tree = ast.parse(src)
    keys = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "savers" for t in node.targets):
            keys = {k.value for k in node.value.keys if isinstance(k, ast.Constant)}
    assert keys >= set(WRITABLE_MODULES), keys
    # ⚠️ 2026-11-03 改判：这里原来还有一句 `"outline" not in WRITABLE_MODULES`（作者那天
    # 定的是"先不开大纲那一格"）。同一位作者把那条禁令撤了，于是那句话失去对象 ——
    # 大纲**进射程**由 `test_the_outline_door_is_open_and_hands_out_four_collections` 正面钉，
    # 这里只留仍然成立的那一半：`meta` 是系统自己的账，永远不是作者的素材。
    assert "meta" not in WRITABLE_MODULES


def test_the_outline_door_is_open_and_hands_out_four_collections():
    """作者撤禁令之后：大纲这一格有**四类条目**，且 agent 必须点名往哪一格放。

    这不是"多了一条口"：`events` / `edges` / `groups` / `threads` 由 `entry_collections`
    从容器模型的类型标注**现推**出来，与 `worldbuilding` 那几类列表是同一套机制。所以以后
    给大纲加一类条目，这里不需要回来改名单 —— 而**忘了**给某个新类声明 `source: DataSource`，
    它会当场不在射程里（那条筛法的理由写在 `fill.py` 里，不是这里的判据）。
    """
    assert "outline" in WRITABLE_MODULES
    assert set(entry_collections("outline")) == {"events", "edges", "groups", "threads"}

    wb = _wb(outline=Outline())
    created = apply_entry_edit(wb, "outline", "events", "create",
                               [{"id": "ev_001", "happen": "他一个人守完了整个冬天"}])
    assert created.created == ["ev_001"], created.summary()
    assert len(wb.outline.events) == 1
    assert wb.outline.events[0].adoption is AdoptionState.PENDING, \
        "agent 建的一条事件如果不自带待打标，它当场就是「作者已定」的东西"

    # 没点 collection 就是没点：这一格有四类条目，猜哪一类等于替作者决定形状
    with pytest.raises(EntryEditError):
        apply_entry_edit(wb, "outline", "", "create", [{"id": "ev_002", "happen": "x"}])


def test_the_identity_judgement_has_exactly_one_home():
    """认"同一条目"的判据只许有一处：这里与采纳链（`candidates._TARGETS`）必须同一个答案。

    否则会长出"adopt 说不是同一条、fill 说是同一条"那种两边各判一遍的分歧 ——
    现场就是作者书里同时躺着「季杳」与「 季 杳 」两条角色。
    """
    from app.services.world_bible import candidates, fill

    # ① 采纳链认得的每一格，这个入口也认得，且条目类与身份字段是同一个答案
    for _kind, (module, attr, name_field) in candidates._TARGETS.items():
        entries = entry_collections(module)
        assert attr in entries, f"采纳链认得 {module}.{attr}，这个入口认不出来"
        assert identity_field(entries[attr]) == name_field, (_kind, name_field)

    # ② 归一逻辑只有一个本体：candidates 里那份必须**就是** fill.normalize_name，
    #    而不是"长得一样的第二份实现"（反向自核：把 `_norm` 换回独立实现这条就红）
    assert candidates._norm is fill.normalize_name
    assert normalize_name(" 季 杳 ") == "季杳" == _norm_from_the_other_side(" 季 杳 ")


def _norm_from_the_other_side(text):
    """从 candidates 那一侧走一遍归一 —— 用来证明两边确实是同一个函数在算。"""
    from app.services.world_bible.candidates import _norm

    return _norm(text)


# ═════════════════ D：归属冒充 —— 一次 agent 保存不许长成作者的一次保存 ═════════════════


@pytest.fixture
def work(tmp_path, monkeypatch):
    root = tmp_path / "book"
    (root / WB).mkdir(parents=True)
    doc = {"characters": [{"id": "c1", "name": "季杳", "description": "作者写的简介",
                           "basic_info": {"age": None, "gender": "女"},
                           "source": "user", "origin_chapters": [3],
                           "properties": {"importance": 10}}]}
    (root / f"{WB}/characters.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    # 工具那两条通路问的是"当前打开的项目"，所以这里把它指到这份临时书上
    import app.langgraph_agent.run_context as rc

    monkeypatch.setattr(rc, "current_project_path", lambda: root)
    from app.services.project.project_context import project_context
    from app.services.project.project_manager import ProjectManager

    monkeypatch.setattr(ProjectManager, "get_work_id",
                        classmethod(lambda cls, path: "fillwork"), raising=False)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)
    return root


def test_an_agent_fill_is_recorded_as_an_agent_write(work):
    """端到端：补一次空格 ⇒ 基线文件名说 agent，而作者填的一切原样在盘上。"""
    from app.services.world_bible.manager import WorldBibleManager

    wb = WorldBibleManager.get_instance(work)
    report = apply_entry_edit(wb, "characters", "characters", "fill",
                              [{"name": "季杳", "appearance": "左眉有一道疤"}])
    assert report.filled, report.summary()
    wb.save_module("characters", origin=ORIGIN_AGENT_WRITE)

    on_disk = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))
    kept = on_disk["characters"][0]
    assert kept["appearance"] == "左眉有一道疤"
    assert kept["description"] == "作者写的简介" and kept["basic_info"]["gender"] == "女"
    assert kept["properties"] == {"importance": 10}, "补一次空格把作者一个模型外的键吃掉了"
    assert kept["origin_chapters"] == [3]

    baselines = sorted((work / f"{WB}/.history").glob("characters_*"))
    assert len(baselines) == 1, f"落了两份基线，作者分不清哪一份是改前那版：{baselines}"
    assert baselines[0].name.endswith(f"_{ORIGIN_AGENT_WRITE}.json"), baselines[0].name


def test_the_author_path_still_baselines_as_user_save(work):
    """回归正例：作者那条通路一个字没动 —— 默认值必须还是 `user_save`。

    这一条不是为了好看：C 组的修法只要写反一步（默认值给成 agent_write），
    作者每次点保存都会变成"AI 改了我一次"，而上面那条测试照样绿。
    """
    from app.services.world_bible.manager import WorldBibleManager

    wb = WorldBibleManager.get_instance(work)
    _ = wb.characters                     # 面板读过一次（`save_module` 只认已加载的那份）
    wb.save_module("characters")
    made = sorted((work / f"{WB}/.history").glob("characters_*"))
    assert len(made) == 1 and made[0].name.endswith(f"_{ORIGIN_USER_SAVE}.json"), made


def test_an_agent_save_never_reaches_the_resident_section_as_an_author_decision(work):
    """统计侧读到的下落必须是 agent，不能被并回"作者自己的决定"那一桶。"""
    from app.services.world_bible.manager import WorldBibleManager

    wb = WorldBibleManager.get_instance(work)
    apply_entry_edit(wb, "characters", "characters", "create",
                     [{"id": "c9", "name": "白砚"}])
    wb.save_module("characters", origin=ORIGIN_AGENT_WRITE)
    on_disk = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))
    assert [c["source"] for c in on_disk["characters"]] == ["user", "agent"], on_disk
    assert WorldBible is not None


# ═══════════════ E：工具那条真通路（埋点、改动卡、拒绝的回执）═══════════════


EVENTS = ".novelai/agent/events"
SESSION = "sess_fill"


def _tool(**kwargs):
    from app.tools.atomic.bible_edit_tool import _edit_world_bible_fn

    return asyncio.run(_edit_world_bible_fn(**kwargs))


def _log(root):
    from app.langgraph_agent.event_log import SessionEventLog

    (root / EVENTS).mkdir(parents=True, exist_ok=True)
    return SessionEventLog(root / EVENTS / f"{SESSION}.jsonl", SESSION)


def test_the_tool_call_shows_up_on_the_change_card_with_a_real_before(work):
    """走工具：改动卡必须列得出这一行，而且说的是"改过"、不是"本轮新建"。

    这一条钉两件我很容易只做一件的事：① 埋点（不埋 = 作者看不见 AI 动了设定）；
    ② 埋点里那个 `baseline` 坐标（不传 = 卡把一次有改前的写入说成**新建**，
    那是比不埋更糟的形状 —— 它看起来像 answered）。
    """
    from app.langgraph_agent.event_log import set_current_event_log
    from app.services.world_bible.changes import NET_MODIFIED, describe_asset_changes

    log = _log(work)
    set_current_event_log(log)
    try:
        log.record_turn_start("给季杳补一句外貌")
        result = _tool(module="characters", action="fill",
                       entries=[{"name": "季杳", "appearance": "左眉有一道疤"}])
    finally:
        set_current_event_log(None)
    assert result.success, result.error

    rows = describe_asset_changes(work, SESSION, [1]).changes
    assert [r.label for r in rows] == ["角色"], rows
    assert rows[0].net == NET_MODIFIED, "有改前的写入被说成了新建"
    assert rows[0].baseline.endswith("_agent_write.json"), rows[0].baseline
    # 作者点保存留下的基线是 user_save，agent 这条绝不能长成那一个
    assert "_user_save" not in rows[0].baseline


def test_a_refusal_lands_nothing_on_disk_and_emits_no_event(work):
    """整次拒绝 ⇒ 盘上一个字节没多、事件流一条没记。

    "说了拒绝却没拦住" 与 "拦住了却记了一笔改动" 是两个方向的假，这里一次钉两条。
    """
    from app.langgraph_agent.event_log import EventType, read_session_events, set_current_event_log

    before = (work / f"{WB}/characters.json").read_bytes()
    log = _log(work)
    set_current_event_log(log)
    try:
        log.record_turn_start("改掉作者写的简介")
        result = _tool(module="characters", action="fill",
                       entries=[{"name": "季杳", "description": "AI 的新简介"},
                                {"name": "季杳", "appearance": "同一次调用里的第二条"}])
    finally:
        set_current_event_log(None)

    assert not result.success, "作者填过的字段被 agent 改掉了"
    assert "description" in result.error, result.error
    assert (work / f"{WB}/characters.json").read_bytes() == before, "拒了却落了盘"
    writes = [e for e in read_session_events(work, SESSION)
              if e.get("type") == EventType.NONCHAPTER_WRITE]
    assert writes == [], f"一次没发生的写入留下了记录：{writes}"


def test_an_invented_key_is_refused_even_though_allow_would_swallow_it(work):
    """⚠️ 第 0 刀那条 `extra='allow'` 与本条**方向相反**，两边都得钉住。

    allow 之后 pydantic 不再对陌生键报错 —— 于是模型编一个 `he_wants` 会"写成功"，
    作者那份文件却朝"12 处读不懂"再走一步（N34 的成因就是这个）。
    所以：盘上**已有**的模型外键必须保住（0a），agent **新交上来**的必须当场拒（这一条）。
    报错还要把合法字段与必填字段一起端回去，否则模型下一轮只是换个键名再猜。
    """
    result = _tool(module="characters", action="create",
                   entries=[{"id": "c5", "name": "新人", "he_wants": "作者那一套键"}])
    assert not result.success, "allow 把 agent 编的键静静收下了：这正是那本坏书的成因"
    assert "he_wants" in result.error and "必填" in result.error, result.error
    assert not (work / f"{WB}/characters.json").read_text("utf-8").count("he_wants")

    # 反面对照：盘上作者那份模型外的 `properties` 依然是保住的（别把这条修成 0a 的反面）
    kept = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))
    assert kept["characters"][0]["properties"] == {"importance": 10}
    filled = _tool(module="characters", action="fill",
                   entries=[{"name": "季杳", "appearance": "左眉有一道疤"}])
    assert filled.success, filled.error
    after = json.loads((work / f"{WB}/characters.json").read_text("utf-8"))
    assert after["characters"][0]["properties"] == {"importance": 10}, \
        "拦 agent 编键的时候顺手把作者的寄生键吃掉了"


def test_the_outline_door_now_refuses_invented_keys_and_names_the_required_cells(work):
    """门开了，而**开的那一半不是"什么都收"**：这条钉的是 agent 为大纲写形状时的三道闸。

    ⚠️ 2026-11-03 反向改判。这一条原来叫 `test_the_outline_door_is_shut_and_says_why`，
    断的是"大纲这一格根本没入口"。作者撤了那条禁令，于是它的对象没了；
    但它防的那件事**一点没过时** —— 作者那本 `he_wants`/`reveal_ladder` 的坏文件，
    正是 agent 在没有闸的地方自己编形状编出来的。禁令挡住的是"进门"，
    这三道闸挡住的是"进来以后把房间改成没人认得的样子"，后者才是那本坏书的成因。

    三道闸：① 必须点名 `collection`（这一格有四类条目，猜等于替作者定形状）；
    ② 模型外的键当场拒，且把合法字段与必填字段一起端回去（只说"不认"，模型下一轮换名再猜）；
    ③ 新建那条一律带 `pending` —— 作者没打标之前，agent 自己也不该读得到它。
    """
    named = _tool(module="outline", action="create",
                  entries=[{"id": "ev_001", "happen": "他一个人守完了整个冬天"}])
    assert not named.success and "collection" in named.error, named.error
    assert "events" in named.error and "groups" in named.error and "threads" in named.error, \
        f"报错没把这一格的四类条目端给模型：{named.error}"

    invented = _tool(module="outline", collection="events", action="create",
                     entries=[{"id": "ev_002", "he_wants": "作者那一套键",
                               "reveal_ladder": "模型根本没有的格子"}])
    assert not invented.success, "allow 之后 agent 编的键被静静收下了：那本坏书的成因"
    assert "he_wants" in invented.error and "必填" in invented.error, invented.error
    assert not (work / f"{WB}/outline.json").exists(), "拒了却已经落盘"

    bare = _tool(module="outline", collection="events", action="create",
                 entries=[{"id": "ev_003"}])
    assert not bare.success and "happen" in bare.error, \
        f"缺必填时那句要把缺的格子端出来：{bare.error}"

    ok = _tool(module="outline", collection="events", action="create",
               entries=[{"id": "ev_004", "happen": "名单上他的名字被划掉了",
                         "adoption": "approved"}])
    assert ok.success, ok.error
    on_disk = json.loads((work / f"{WB}/outline.json").read_text("utf-8"))
    row = on_disk["events"][0]
    assert row["adoption"] == "pending", \
        f"agent 交上来的 adoption 穿过了这道门（自批后门）：{row}"
    assert row["source"] == "agent", row


def test_the_tool_description_names_every_writable_module():
    """工具的**那段说明**必须把射程里的每一格、以及大纲那五格都讲给模型听。

    为什么这一条要在本刀立：`outline` 2026-11-03 进了射程，而模型对"哪几格能写、
    一条事件要填哪五格"**唯一的已知来源就是这段文字**。漏一格它不会报错 ——
    它会绕到 `write_file` / `json_edit` 去直接改 `outline.json`，那正是 N34
    那本 12 处读不懂的文件的成因。所以这不是文案对账，是**通路对账**。

    ⚠️ 变异 N23 教出来的一个分界：原来这里把 `parameters` 的说明一起拼进来量，
    于是判据恒真 —— `module` 那只参数写的是 `"作者资产分区：" + " / ".join(WRITABLE_MODULES)`，
    **从产地现生成**，永远不会漏。拿它去证明"说明里提到了这一格"等于自己给自己作证。
    现在只量 `description` 本体（那段手写的 prose），而"枚举会不会漏"这件事由
    那句现生成自己保证，不需要判据 —— 一条规则只该有一个证法。

    量的是**名字**（英文模块名或 `ASSET_LABELS` 里那个中文名，任一即可）与大纲那五个
    字段名，不抄整句：封死措辞会让下一次改文案红三条，那种判据早晚会被人连着判据一起删掉。
    """
    from app.services.world_bible.assets import ASSET_LABELS, ASSET_MODULES
    from app.tools.atomic.bible_edit_tool import edit_world_bible_tool
    from app.services.world_bible.outline_view import EVENT_CELLS

    said = edit_world_bible_tool.description
    for module in WRITABLE_MODULES:
        assert module in said or ASSET_LABELS[module] in said, (
            f"{module}（「{ASSET_LABELS[module]}」）在射程里，却没出现在工具说明里 —— "
            "模型不知道它能写，就会绕到不认识 schema 的那三条通用路子上去"
        )

    # 大纲那五格的名字必须一起交出去：这是本刀新教给模型的东西，
    # 只说"能写 outline"不够 —— 它会继续编 `he_wants` / `reveal_ladder`。
    for field, label, _hint in EVENT_CELLS:
        assert field in said, f"工具说明没提 `{field}`（{label}）那一格：五格口径断了"

    # 反向那一半（说了不能干的事，比少说一格更疼）：射程外的那一格不许出现在说明里。
    # 清单是从 `ASSET_MODULES` 与 `WRITABLE_MODULES` 两张产地**求差**现算的，不是手写的。
    for module in sorted(set(ASSET_MODULES) - set(WRITABLE_MODULES)):
        assert module not in said, f"说明里出现了射程外的格：{module}"


def test_the_presentation_does_not_claim_an_edit_that_never_landed(work):
    """过程面板那一句在"没落盘"与"落盘了"两种下落里必须是两句话。

    画成 edit 就等于界面替 AI 向作者作保，而这块面板正是作者唯一的观测口（L0-8）。
    """
    from app.tools.presentation import KIND_EDIT, KIND_OTHER, present

    refused = _tool(module="characters", action="fill",
                    entries=[{"name": "季杳", "description": "AI 的新简介"}])
    line = present("edit_world_bible", {"module": "characters"}, refused)
    assert line.kind == KIND_OTHER and "没有改动落地" in line.headline, line

    ok_result = _tool(module="characters", action="fill",
                      entries=[{"name": "季杳", "appearance": "左眉有一道疤"}])
    assert ok_result.success, ok_result.error
    assert ok_result.data["written"] is True, ok_result.data
    done = present("edit_world_bible", {"module": "characters"}, ok_result)
    assert done.kind == KIND_EDIT and "角色" in done.headline, done

    # ⚠️ 第三档才是这条判据的正例。上面那两条之间隔着 `success` 这一道，
    # 而 `present` 里的判据是 `not success or not written` —— 只测"失败"与"真写了"，
    # 把 `written` 那半截整个撤掉照样绿（落盘后复跑变异 m-d14 就是这么存活的）。
    # "调用成功但一个字节都没落盘"（没找到那条 / 那条没有空格可补）走的正是这一格。
    idle = _tool(module="characters", action="fill",
                 entries=[{"name": "书里没有的人", "appearance": "AI 想补的描述"}])
    assert idle.success and idle.data["written"] is False, idle.data
    quiet = present("edit_world_bible", {"module": "characters"}, idle)
    assert quiet.kind == KIND_OTHER and "没有改动落地" in quiet.headline, quiet


def test_a_collection_the_agent_cannot_attribute_is_not_writable():
    """`CharacterCategory` 没有 `source` 字段 ⇒ 这一类条目整个不进射程。

    放开它的两个后果都是这一口刚治过的病：让 agent 替作者定"角色怎么分类"（归属），
    以及往一个不认这个字段的模型里塞 `source`（寄生键）。
    筛选条件是**从类型标注现推**的，所以这条测的是"确实推出来了"，不是"我手抄对了"。
    """
    names = set(entry_collections("characters"))
    assert names == {"characters"}, names
    assert "categories" not in names

    # 正例：这一类**确实**有 source 字段（否则上面那句"不在射程"只是因为字段全员缺失）
    from app.services.world_bible.models import Character, CharacterCategory

    assert Character.model_fields["source"].annotation is DataSource
    assert "source" not in CharacterCategory.model_fields

    for module in WRITABLE_MODULES:
        for entry_cls in entry_collections(module).values():
            assert entry_cls.model_fields["source"].annotation is DataSource, entry_cls

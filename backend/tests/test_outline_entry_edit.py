"""作者面·大纲条目级写通路：与 agent 面**相反的覆盖判据、相同的三条自律**。

2026-11-03 作者要的那一屏是画布（「**以灵活的画布或者类似可编辑的思维导图形式展示**」），
于是这一格第一次有了"作者逐条改"的通路。本文件每条判据都对着那一句里的一件事：

· **A 组（分界）**：作者与 agent 差在哪三处 —— 覆盖作者填过的值、新建的采纳态、删谁。
  这一组刻意**拿同一份夹具跑两遍两条通路**，因为"两面"这件事最坏的失败形状是
  其中一面被写成另一面的复制品（那要么让作者改不动自己的东西，要么让 agent 能自批）。
· **B 组（投影进不来）**：画布上最容易顺手存进本体的是**节点坐标**。这一组的价值在于
  它不是原则声明 —— 它当场把 `{"x": 12}` 打回去，并把合法格名单端出来。
  ⚠️ 断言只钉"拒了"与"作者手写的指路句在场"，**不拿产地现生成的名单当独立证据**（契约 44）。
· **C 组（采纳态只有一个家）**：`adoption` 走 `POST /bible/entry/adoption`，这条编辑通路收到就报错。
  否则画布上一个误按就能把 agent 的建议悄悄转正，而面板那枚「待批」徽标还背着。
· **D 组（编号与顺序）**：编号的家在后端；`move` 改的是**列表位置**而**不许长出 `order` 字段**
  （N46 同族：把投影当事实存）。`shifted` 回执那一条防的是 off-by-one 画回原位。
· **E 组（防线不绕过）**：这条新通路必须经 `save_module` —— 陈旧副本 409 在**真盘**上验一次，
  不是读源码文本"我看到它调了"就算数（契约 22 那一族的反面：验通路要跑通路本身）。
· **F 组（一张表，不是两张）**：条目格名单与 `fill.entry_collections` 同源。

判据本体住 `services/world_bible/outline_edit.py`；端点只许调它。
"""
import ast
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.exceptions import AuthorAssetOutOfDate
from app.services.world_bible.fill import (
    SYSTEM_FIELDS, EntryEditError, apply_entry_edit, entry_collections, identity_field,
)
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import (
    AdoptionState, DataSource, Outline, is_adopted,
)
from app.services.world_bible.outline_edit import (
    ENTRY_ACTIONS, OutlineEditError, apply_outline_edit, editable_fields, next_entry_id,
)
from app.services.world_bible.outline_view import read_outline_view

APP = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"

#: 作者亲手写的第一条：`hook_in`（进钩）他填过，agent 不许覆盖它、作者可以
AUTHOR_EVENT = {
    "id": "ev_001", "groups": ["g_001"],
    "happen": "他在签字台上签了「待核」",
    "conflict_shape": "期限到了",
    "hook_in": "他从档案室拿出来的一张牌",
    "hook_out": "他手上还留着什么底牌",
    "emotion_beat": "他从核证的人变成要被核证的人",
}
AUTHOR_GROUP = {
    "id": "g_001", "name": "卷一 签字台",
    "goal": "他得亲手毁掉自己的清白证明",
}


def _wb(events=(AUTHOR_EVENT,), groups=(AUTHOR_GROUP,), threads=()):
    """一份只在内存里的圣经（落盘那一档在 E 组用真 tmp 目录单独验）。"""
    return SimpleNamespace(
        outline=Outline(
            events=[dict(e) for e in events],
            groups=[dict(g) for g in groups],
            threads=[dict(t) for t in threads],
        ),
    )


def _agent_wb(events=(AUTHOR_EVENT,)):
    """agent 面那一份同形状的圣经（`apply_entry_edit` 要的三个键都在，别的格它用不上）。"""
    return SimpleNamespace(
        characters=SimpleNamespace(characters=[]),
        conflicts=SimpleNamespace(conflicts=[]),
        foreshadowing=SimpleNamespace(foreshadowing=[]),
        outline=Outline(events=[dict(e) for e in events], groups=[]),
    )


# ═════════════ A：作者面与 agent 面的分界（同一份夹具跑两遍）═════════════


def test_the_author_may_overwrite_what_the_agent_may_not():
    """同一句改动：agent 面**整次拒并报出是哪一格**，作者面**写得进去**。

    这一条是两面之分的全部理由 —— 作者是他资产里唯一的权威，
    而"只补空格"那条定形是给 agent 的（`fill.py` 顶部三条原话之一）。
    """
    want = {"hook_in": "他改成另一句话"}

    refused = apply_entry_edit(_agent_wb(), "outline", "events", "fill",
                               [{"id": "ev_001", **want}])
    assert refused.refused and refused.conflicts, "agent 面居然改得动作者填过的值：那条定形失守了"
    assert refused.conflicts[0][1] == ["hook_in"], refused.conflicts
    assert not refused.applied, "拒了却还是 applied=True —— 那份说谎的回执 m-d7 刚治过"

    wb = _wb()
    report = apply_outline_edit(wb, "events", "update", entry_id="ev_001", fields=want)
    assert report.applied and report.written == ["hook_in"], report.summary()
    assert wb.outline.events[0].hook_in == "他改成另一句话"
    # 其余各格一个字不许跟着动（画布发的是"改这一格"，不是整份替换）
    assert wb.outline.events[0].happen == AUTHOR_EVENT["happen"]
    assert wb.outline.events[0].groups == ["g_001"]


def test_the_author_creates_a_row_that_needs_no_approval_from_himself():
    """作者新建的一条 `source=user`、**没有** `adoption` ⇒ 读侧算已采纳。

    对照 agent 新建那一律 `pending`（刀 2 的定形）。两面若搞反，要么是作者每写一行
    都要自己批一次（界面立刻变成一个自相矛盾的按钮），要么是 agent 能自批。
    """
    wb = _wb()
    report = apply_outline_edit(wb, "events", "create",
                                fields={"happen": "第二天早上档案被调走了"})
    created = wb.outline.events[-1]
    assert report.entry_id == created.id == "ev_002", report.summary()
    assert created.source is DataSource.USER
    assert getattr(created, "adoption") is None, "作者自己写的一行不该带待批这一格"
    assert is_adopted(created), "读侧把作者新建的算成读不到 —— 他刚写的东西自己 agent 都看不见"

    agent_side = _agent_wb()
    apply_entry_edit(agent_side, "outline", "events", "create",
                     [{"id": "ev_009", "happen": "agent 提的一条"}])
    pending = agent_side.outline.events[-1]
    assert pending.adoption is AdoptionState.PENDING
    assert pending.source is DataSource.AGENT
    assert not is_adopted(pending), "agent 新建的绕过待批进了作者已定范围 —— 那是自批后门"


def test_a_pasted_entry_carries_its_group_and_thread_labels_in_one_create():
    """粘贴一条 = **一次 create**：九格与归属标签一起交（画布不先建再改两次归属）。

    标签引的是已有的分组 / 线 id —— 粘贴不复制分组与线本身。
    分成两步的话，第二步失败就会留下一条"内容进来了、归属丢了"的残卡。
    """
    wb = _wb(threads=({"id": "t_001", "name": "主线"},))
    report = apply_outline_edit(wb, "events", "create", fields={
        "happen": "粘出来的一场",
        "groups": ["g_001"],
        "threads": ["t_001"],
    })
    created = wb.outline.events[-1]
    assert report.applied, report.summary()
    assert created.groups == ["g_001"]
    assert created.threads == ["t_001"]


def test_the_author_can_delete_any_row_agent_built_or_his_own():
    """删除这一面**两边不对称**：agent 只能删自己建的，作者什么都可以删。"""
    wb = _wb(events=(AUTHOR_EVENT, {**AUTHOR_EVENT, "id": "ev_002", "happen": "别的一天",
                                    "source": DataSource.AGENT, "adoption": "pending"}))
    mine = apply_outline_edit(wb, "events", "delete", entry_id="ev_001")
    assert mine.applied and [e.id for e in wb.outline.events] == ["ev_002"], mine.summary()
    theirs = apply_outline_edit(wb, "events", "delete", entry_id="ev_002")
    assert theirs.applied and wb.outline.events == []


def test_a_deleted_group_takes_its_label_off_every_event():
    """删一个分组 ⇒ 事件身上那条 `groups` 标签必须一起摘。

    留着不叫"归属为空"，叫一条指向不存在的东西的引用；而画布上那就是一朵没人认领的标签。
    """
    wb = _wb(events=({**AUTHOR_EVENT, "id": "ev_002", "groups": ["g_001", "g_002"]},),
             groups=(AUTHOR_GROUP,
                     {"id": "g_002", "name": "卷二 档案室"}))
    report = apply_outline_edit(wb, "groups", "delete", entry_id="g_002")
    assert report.unlinked == ["ev_002"], report.summary()
    assert wb.outline.events[0].groups == ["g_001"]
    assert [g.id for g in wb.outline.groups] == ["g_001"]


# ═════════════ B：展示层的东西进不来（「别把投影当事实存」的写侧闸门）═════════════


@pytest.mark.parametrize("collection", ["events", "groups"])
def test_a_canvas_coordinate_is_refused_where_a_cell_is_accepted(collection):
    """`{"x": 12}` 当场拒，而合法的格收 —— 同一条动作、两种下落。

    ⚠️ 这一条不许被读成"参数校验顺带拦住了"：`extra='allow'`（第 0 刀付过账的那个 allow）
    **本来会把它照收**，于是下一次 `GET` 把它列进 `unknown_keys` 当众念出来。
    拦在这里的是 `editable_fields`，不是 pydantic。
    """
    wb = _wb()
    fields = {"x": 12} if collection == "events" else {"collapsed": True}
    with pytest.raises(OutlineEditError) as refused:
        apply_outline_edit(wb, collection, "update", entry_id="ev_001" if collection == "events" else "g_001",
                           fields=fields)
    assert refused.value.fields == list(fields), "拒了却没说是哪个键 —— 作者看不到该改哪儿"
    assert "展示层" in str(refused.value), refused.value

    allowed = editable_fields(collection)
    assert "x" not in allowed and "collapsed" not in allowed, "坐标已经变成模型里的格了"
    # 正例：同一格位置、合法格名，写得进去（否则上面那条红的可能是"任何写入都红"）
    good = "happen" if collection == "events" else "goal"
    wb2 = _wb()
    ok = apply_outline_edit(wb2, collection, "update",
                           entry_id="ev_001" if collection == "events" else "g_001",
                           fields={good: "作者刚写的那一句"})
    assert ok.applied and ok.written == [good]


def test_the_rejection_uses_the_same_shape_as_the_agent_face():
    """两面拒"发明的键"用的是**同一个立场**，所以两边都得拒、都报得出是哪个键。

    这条是配对判据：只测一面会放过"作者面放宽了"那种改法 —— 而那正是坐标溜进本体的路。
    """
    with pytest.raises(EntryEditError) as agent:
        apply_entry_edit(_agent_wb(), "outline", "events", "create",
                         [{"id": "ev_050", "happen": "x", "reveal_ladder": "编的形状"}])
    assert "reveal_ladder" in str(agent.value)
    with pytest.raises(OutlineEditError) as author:
        apply_outline_edit(_wb(), "events", "create",
                           fields={"happen": "x", "reveal_ladder": "编的形状"})
    assert author.value.fields == ["reveal_ladder"]


# ═════════════ C：`adoption` 只有一个交付通道 ═════════════


def test_adoption_is_not_writable_here_and_points_at_the_door():
    """画布上顺手把某条建议转正，这条路要报错，并把作者指去那枚按钮。

    agent 面那一侧静默忽略就够了（`fill.SYSTEM_FIELDS`）；这一侧对面是人，
    误按一次必须看得见一句实话 —— 否则「待批」就有了两个家（面板徽标与盘上的态各说一套）。
    """
    with pytest.raises(OutlineEditError) as refused:
        apply_outline_edit(_wb(), "events", "update", entry_id="ev_001",
                           fields={"adoption": "approved"})
    reason = str(refused.value)
    assert "bible/entry/adoption" in reason, reason
    assert refused.value.fields == ["adoption"]

    for field in ("source", "created_at", "updated_at"):
        with pytest.raises(OutlineEditError):
            apply_outline_edit(_wb(), "events", "update", entry_id="ev_001", fields={field: "x"})
    assert set(SYSTEM_FIELDS) >= {"source", "adoption", "created_at", "updated_at"}


def test_the_identity_is_not_a_writable_cell():
    """`id` 不在 `editable_fields` 里：改身份会把别人身上的标签与画布选区一起错位。"""
    assert "id" not in editable_fields("events")
    assert "id" not in editable_fields("groups")
    with pytest.raises(OutlineEditError):
        apply_outline_edit(_wb(), "events", "update", entry_id="ev_001",
                           fields={"id": "ev_099"})


def test_the_author_can_rename_an_event_card_without_touching_its_id():
    """卡片名（`label`）是**普通内容格**：改得动，而且不动 id、不牵动标签与边。

    作者 2026-11-06：「事件卡片名称要提供更改能力」。名字单独一格（不叫 `title`）的理由是
    `fill.identity_field` 的顺位 name→title→id —— 叫 name/title 就把身份改成了标题，
    同一本书里两条同名事件会让 agent 的 fill 串条；`label` 不在顺位里，身份仍是 id。
    """
    wb = _wb()
    report = apply_outline_edit(wb, "events", "update", entry_id="ev_001",
                                fields={"label": "签字台那一夜"})
    assert report.applied and report.written == ["label"], report.summary()
    assert wb.outline.events[0].id == "ev_001", "改名把身份也改了"
    assert wb.outline.events[0].label == "签字台那一夜"
    assert wb.outline.events[0].groups == ["g_001"], "改名牵动了归属标签"
    assert identity_field(type(wb.outline.events[0])) == "id", (
        "卡片名进了身份顺位：agent 的 fill 会按名字找条，两条同名就串了"
    )


def test_chapter_binding_is_writable_but_only_identity_is_accepted():
    """绑章是事件卡片上的一格（规范章身份列表）；显示号在这里进不来。

    作者与 agent 都能写它（作者覆盖、agent 只补空），与其余内容格同一条路。
    """
    wb = _wb()
    report = apply_outline_edit(wb, "events", "update", entry_id="ev_001",
                                fields={"chapters": ["chapter_00003", "chapter_00004"]})
    assert report.applied and report.written == ["chapters"], report.summary()
    assert wb.outline.events[0].chapters == ["chapter_00003", "chapter_00004"]

    with pytest.raises(OutlineEditError):
        apply_outline_edit(wb, "events", "update", entry_id="ev_001",
                           fields={"chapters": ["第3章"]})


def test_renaming_a_group_does_not_move_any_label():
    """分组名可以改，而**归属标签引的是 id** ⇒ 一条事件的 `groups` 一个字都不动。

    这条判据防的是"以为标签认名字"那种改法：若哪天有人把标签改成按 name 匹配，
    作者改一次分组名就会让所有事件掉出他的分组。
    """
    wb = _wb()
    apply_outline_edit(wb, "groups", "update", entry_id="g_001",
                       fields={"name": "卷一 签字台（改）"})
    assert wb.outline.groups[0].name == "卷一 签字台（改）"
    assert wb.outline.events[0].groups == ["g_001"], "标签跟着分组名跑了：它认的该是 id"


# ═════════════ D：编号的家与顺序的形状 ═════════════


def test_the_backend_names_new_entries_and_the_canvas_cannot():
    """编号由 `next_entry_id` 起（`ev_` / `e_` / `g_` / `t_`），前端传 id 一律算发明的键。

    两处排号迟早排出两个 `ev_004` —— 那正是 N34 那本坏文件的形状（各写各的键）。
    """
    assert next_entry_id("events", ["ev_001", "ev_002", "ev_003"]) == "ev_004"
    assert next_entry_id("groups", ["g_001"]) == "g_002"
    assert next_entry_id("edges", ["e_001"]) == "e_002"
    assert next_entry_id("threads", ["t_001"]) == "t_002"
    assert next_entry_id("events", []) == "ev_001"
    with pytest.raises(OutlineEditError):
        apply_outline_edit(_wb(), "events", "create", fields={"id": "ev_777", "happen": "x"})


def test_create_at_a_position_inserts_it_rather_than_appending_it():
    """画布上「插到第几位」= `to_index`，不是只能接到队尾。"""
    wb = _wb(events=(_event("ev_001", "第一条"), _event("ev_002", "第二条")))
    report = apply_outline_edit(wb, "events", "create",
                                fields={"happen": "插进来的那条"}, to_index=1)
    assert [e.id for e in wb.outline.events] == ["ev_001", "ev_003", "ev_002"]
    assert wb.outline.events[1].happen == "插进来的那条"
    assert report.index == 1, f"插到第 1 位，回执说的却是 {report.index}"

    clamped = apply_outline_edit(wb, "events", "create",
                                 fields={"happen": "越界也要落在末尾"}, to_index=99)
    assert clamped.index == len(wb.outline.events) - 1 == 3


def _event(ident: str, happen: str) -> dict:
    return {**AUTHOR_EVENT, "id": ident, "happen": happen}


def test_nothing_downstream_uses_the_event_id_as_a_coordinate():
    """**前提封条**：全仓没有任何一格能存"一串事件 id"，所以事件号复用不会让谁的账错位。

    这条不是在证明"复用是对的"，是在钉住那个结论的**前提**：哪天给卷加一个 `events`/`event_ids`
    字段（容器身份回来了），这里当场红，而那条「编号永不复用」的规矩就得跟着变严 ——
    与章侧那条（台账第 8 行）同律。差别从来不在"要不要复用"，在**有没有人拿它当坐标**。
    """
    holders = []
    for cls in (_entry("events"), _entry("edges"), _entry("groups"), _entry("threads"), Outline):
        for name, field in cls.model_fields.items():
            # 只拦"一串 id"那种字段：`Outline.events` 装的是条目对象，那是容器本身、不是外键
            if "event" in name.lower() and _is_id_list(field.annotation):
                holders.append(f"{cls.__name__}.{name}")
    assert holders == [], f"有格子开始按事件 id 记外键了：{holders}"
    # 分组/线身上唯一指向事件的途径就是事件自己那条标签（反向确认，免得这条只在空集合上成立）
    assert "groups" in _entry("events").model_fields
    assert "threads" in _entry("events").model_fields
    assert "groups" not in _entry("groups").model_fields
    assert "threads" not in _entry("threads").model_fields


def _is_id_list(annotation: object) -> bool:
    """`List[str]` 这种"一串 id"的字段；`List[OutlineEvent]`（对象列表）不算。"""
    origin = getattr(annotation, "__origin__", None)
    args = getattr(annotation, "__args__", None) or ()
    return origin is list and len(args) == 1 and args[0] is str


def _entry(collection: str):
    return entry_collections("outline")[collection]


# ═════════════ E：落盘仍走那三道防线（真 tmp 目录，一个字不碰作者的真书）═════════════


def _project(tmp_path: Path, outline: dict) -> Path:
    root = tmp_path / "book"
    (root / WB).mkdir(parents=True)
    (root / WB / "outline.json").write_text(json.dumps(outline, ensure_ascii=False), encoding="utf-8")
    return root


def call(coro):
    """端点函数直接调（这一组不需要 HTTP 那一层，也不该需要）。"""
    return asyncio.run(coro)


def test_an_entry_edit_lands_on_disk_and_reads_back_one_cell_changed(tmp_path):
    """改一格 ⇒ 落盘 ⇒ 用**产品那条读路**读回来：这一格是新值，其余一字未动。

    ⚠️ 这里读回来用的是 `read_outline_view`（面板与注入段共用的那个产地），不是我自己解析 json ——
    写通路只证"我调了 save_module"没意义，要证的是**作者看得见的那一屏拿到了什么**（复现第 28 条）。
    """
    root = _project(tmp_path, {"version": "3.0.0", "events": [dict(AUTHOR_EVENT)],
                               "groups": [dict(AUTHOR_GROUP)]})
    wb = WorldBibleManager.get_instance(root)
    report = apply_outline_edit(wb, "events", "update", entry_id="ev_001",
                                fields={"conflict_shape": "档案被调走的第二天"})
    wb.save_module("outline")
    assert report.applied

    view = read_outline_view(root)
    row = next(r for r in view.events if r.id == "ev_001")
    by_key = {key: text for key, _label, text in row.cells}
    assert by_key["conflict_shape"] == "档案被调走的第二天", by_key
    assert by_key["happen"] == AUTHOR_EVENT["happen"], "改一格带走别格：整份替换的老病"
    assert not view.unknown_keys, f"落盘长出模型外的键了：{view.unknown_keys}"

    raw = json.loads((root / WB / "outline.json").read_text(encoding="utf-8"))
    assert raw["groups"][0]["name"] == AUTHOR_GROUP["name"]


def test_a_stale_copy_still_refuses_this_write_path(tmp_path):
    """陈旧副本 409 对这条**新**通路同样生效 —— 在真盘上验一次，不是读源码。

    形状是这一口最容易漏的：新写通路各自决定"要不要过防线"，只要有一条没过，
    作者就能用画布把 agent 刚写的那一版盖掉而界面报"保存成功"（`save_module` 那段记的正是这句）。
    """
    root = _project(tmp_path, {"version": "3.0.0", "events": [dict(AUTHOR_EVENT)], "groups": []})
    wb = WorldBibleManager.get_instance(root)
    apply_outline_edit(wb, "events", "update", entry_id="ev_001", fields={"conflict_shape": "我要写的"})

    # 有人在作者点这一下之前把盘改了（这里直接落文件模拟那一次写 ——
    # ⚠️ 不能"再取一个实例"来模拟：`get_instance` 按路径缓存，两次拿到的是**同一个对象**，
    # 那样的"陈旧"是假的，这条判据就会空转）。
    disk = root / WB / "outline.json"
    landed = json.loads(disk.read_text(encoding="utf-8"))
    landed["events"][0]["conflict_shape"] = "别人先写了"
    disk.write_text(json.dumps(landed, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(AuthorAssetOutOfDate):
        wb.save_module("outline")
    after = json.loads(disk.read_text(encoding="utf-8"))
    assert after["events"][0]["conflict_shape"] == "别人先写了", "陈旧那份还是盖上去了一次"


#: 一份"有字但系统没格子放"的大纲：四张列表全空，顶层躺着旧那本的内容。
#: `Outline` 是 `extra='allow'` ⇒ 这一份**解析得动**（不是读不懂那一档），
#: 面板与注入段都能逐格指名它（`unknown_keys`），头部也正对着作者念"一个字都没被改"。
V2_LEFTOVER_OUTLINE = {
    "version": "2.0.0",
    "logline": "一个清道夫在最后一夜发现雇主是未来的自己",
    "theme": "成长",
    "volumes": [{"id": "v1", "title": "第一卷", "arcs": []}],
    "events": [], "edges": [], "groups": [], "threads": [],
}

#: 一个结构模板的画布数据（`apply` 端点收的就是这个形状）
TEMPLATE_CANVAS = {
    "events": [],
    "edges": [],
    "groups": [{"id": "g_001", "name": "开局"}],
    "threads": [],
}


def _template_canvas(monkeypatch):
    """把那个模板挂上 `LocalTemplateService`，不去动 43 条目的那份静态文件。"""
    from app.services import local_template_service as lts

    monkeypatch.setattr(
        lts.LocalTemplateService, "get_template_by_id",
        lambda self, template_id: {
            "id": template_id, "title": "三幕骨架", "canvas": dict(TEMPLATE_CANVAS),
        },
    )


def test_applying_a_template_refuses_to_erase_content_there_is_no_cell_for(
    tmp_path, monkeypatch
):
    """**只有"没格子放"的内容**时套用模板必须先确认，否则 409 —— 不许静默整份覆盖。

    这条判据的位置很隐蔽：闸问的是 `current.events / groups / threads / edges`
    那四张列表，而这一份大纲那四张**全是空的**，于是两道闸都不触发，
    `wb._outline = Outline(**canvas)` 直接落下去，`logline`/`theme`/`volumes` 三格没了。
    同一时刻画布头部还在对作者念"它们确实写在盘上、一个字都没被改"
    （`has_anything` 那一族读侧判据），而那句话在这一版里是**假话**。

    ⚠️ 这里刻意用 `read_outline_view` 的判据而不是模型的四张列表：读侧早就为了
    "不许演空"立了 `has_anything`，写侧不接它，那条判据就只剩测试在读（实测生产零消费者）。
    """
    from app.api.endpoints.outline import apply_outline_template

    root = _project(tmp_path, dict(V2_LEFTOVER_OUTLINE))
    _template_canvas(monkeypatch)
    WorldBibleManager.clear_cache()
    try:
        view = read_outline_view(root)
        assert view.parsable, "这份夹具必须是读得懂的，否则测的是另一档"
        assert not (view.events or view.edges or view.groups or view.threads)
        assert view.unknown_keys, "夹具里没有模型外的键，这条判据就会空转"

        with pytest.raises(HTTPException) as refused:
            call(apply_outline_template("t_x", str(root), False))
        assert refused.value.status_code == 409
        left = json.loads((root / WB / "outline.json").read_text(encoding="utf-8"))
        assert left["logline"] == V2_LEFTOVER_OUTLINE["logline"], "409 之前就已经盖下去了"
        assert left["volumes"], "409 之后那些没格子放的内容不该少一条"

        # 显式确认之后仍然可以替换（这一档不是"永远不许套模板"）
        ok = call(apply_outline_template("t_x", str(root), True))
        assert ok.success
        after = json.loads((root / WB / "outline.json").read_text(encoding="utf-8"))
        assert [g["name"] for g in after["groups"]] == ["开局"]
    finally:
        WorldBibleManager.clear_cache()


def test_the_endpoint_route_saves_through_save_module_and_writes_no_disk_itself():
    """静态射程封条：那条端点函数里**只有** `save_module` 这一只落盘口。

    直接写文件（`write_text` / `json.dump` / `open(...,'w')`）会绕过三道防线，
    而那正是这一族判据要防的"第二条写通路"。认**动作**不认注释：注释里写"走 save_module"没用。
    """
    tree = ast.parse((APP / "api/endpoints/outline.py").read_text(encoding="utf-8"))
    fn = next((n for n in ast.walk(tree)
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
               and n.name == "edit_outline_entry"), None)
    assert fn is not None, "端点函数不在了 —— 这条封条一直在空转"
    calls = {
        node.func.attr for node in ast.walk(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "save_module" in calls, calls
    assert not (calls & {"write_text", "dump", "open"}), f"端点自己写盘了：{calls}"


def test_the_entry_actions_are_exactly_the_three_the_canvas_dispatches():
    """动作名单只有一个产地，且三种都在（画布键盘映射的封条走 `ENTRY_ACTIONS`，不另抄一份）。"""
    assert ENTRY_ACTIONS == ("create", "update", "delete")


def test_the_two_faces_share_one_collection_table():
    """`events` / `edges` / `groups` / `threads` 这张表**不写第二份**：作者面问的就是 agent 面那个产地。

    手抄一张的后果那天已经付过一次（本体换成四条平列时，凡手抄处皆漏改）。
    """
    from app.services.world_bible.outline_edit import collections as author_collections

    assert author_collections() is entry_collections("outline") or \
        set(author_collections()) == set(entry_collections("outline"))
    assert set(author_collections()) == {"events", "edges", "groups", "threads"}


# ═════════════ G：图的不变量（无环 / 主线单一路径）═════════════
#
# 这两条写在 `Edge` 的文档里已经很久，但写侧一直没人判 —— 于是画布能连出一条成环的因果，
# 或者让两个事件各自有一条主线前驱（"读者下一步读哪一场"没有唯一答案）。
# 判据本体在 `graph_rules.edge_problem`，作者面与 agent 面**共用同一份**。


def _graph(edges=(), events=("ev_001", "ev_002", "ev_003")):
    return SimpleNamespace(outline=Outline(
        events=[{"id": e, "happen": f"第 {e} 场"} for e in events],
        edges=[dict(x) for x in edges],
    ))


def test_an_edge_must_point_at_existing_events():
    """from_id / to_id 必须指向已存在的事件 —— 否则画出来是一条指向空气的因果。"""
    with pytest.raises(OutlineEditError) as bad:
        apply_outline_edit(_graph(), "edges", "create",
                           fields={"from_id": "ev_001", "to_id": "ev_999"})
    assert "ev_999" in str(bad.value), bad.value


def test_the_agent_face_obeys_the_same_graph_rules():
    """agent 面与作者面共用 `graph_rules` 那一份判断：两条写通路各判一遍就会漂。"""
    agent = _agent_wb(events=(
        {"id": "ev_001", "happen": "一"},
        {"id": "ev_002", "happen": "二"},
        {"id": "ev_003", "happen": "三"},
    ))
    apply_entry_edit(agent, "outline", "edges", "create",
                     [{"id": "e_001", "from_id": "ev_001", "to_id": "ev_002", "main": True}])
    apply_entry_edit(agent, "outline", "edges", "create",
                     [{"id": "e_002", "from_id": "ev_002", "to_id": "ev_003", "main": True}])
    with pytest.raises(EntryEditError) as bad:
        apply_entry_edit(agent, "outline", "edges", "create",
                         [{"id": "e_003", "from_id": "ev_003", "to_id": "ev_001", "main": False}])
    assert "成环" in str(bad.value), bad.value


def test_a_self_loop_is_refused():
    with pytest.raises(OutlineEditError) as bad:
        apply_outline_edit(_graph(), "edges", "create",
                           fields={"from_id": "ev_001", "to_id": "ev_001"})
    assert "自己" in str(bad.value), bad.value


def test_a_duplicate_edge_is_refused():
    wb = _graph(edges=[{"id": "e_001", "from_id": "ev_001", "to_id": "ev_002", "main": True}])
    with pytest.raises(OutlineEditError) as bad:
        apply_outline_edit(wb, "edges", "create",
                           fields={"from_id": "ev_001", "to_id": "ev_002", "main": False})
    assert "已经有一条边" in str(bad.value), bad.value


def test_a_cycle_is_refused_even_for_a_branch():
    wb = _graph(edges=[
        {"id": "e_001", "from_id": "ev_001", "to_id": "ev_002", "main": True},
        {"id": "e_002", "from_id": "ev_002", "to_id": "ev_003", "main": True},
    ])
    with pytest.raises(OutlineEditError) as bad:
        apply_outline_edit(wb, "edges", "create",
                           fields={"from_id": "ev_003", "to_id": "ev_001", "main": False})
    assert "成环" in str(bad.value), bad.value


def test_a_main_edge_must_be_a_single_path():
    """主线是读者读的顺序：一个事件至多一个主线后继、至多一个主线前驱。

    分叉 / 合入仍然允许 —— 但那些边是**支线**（`main: false`），不是主线。
    """
    wb = _graph(edges=[{"id": "e_001", "from_id": "ev_001", "to_id": "ev_002", "main": True}])
    with pytest.raises(OutlineEditError) as out:
        apply_outline_edit(wb, "edges", "create",
                           fields={"from_id": "ev_001", "to_id": "ev_003", "main": True})
    assert "主线后继" in str(out.value), out.value
    with pytest.raises(OutlineEditError) as into:
        apply_outline_edit(wb, "edges", "create",
                           fields={"from_id": "ev_003", "to_id": "ev_002", "main": True})
    assert "主线前驱" in str(into.value), into.value

    ok = apply_outline_edit(wb, "edges", "create",
                            fields={"from_id": "ev_001", "to_id": "ev_003", "main": False})
    assert ok.applied, ok.summary()
    assert any(edge.to_id == "ev_003" and edge.main is False for edge in wb.outline.edges)


def test_updating_an_edge_re_validates_the_whole_graph():
    """改一条边（把它升成主线）也要重新过闸 —— 只判 create 等于留了后门。"""
    wb = _graph(edges=[
        {"id": "e_001", "from_id": "ev_001", "to_id": "ev_002", "main": False},
        {"id": "e_002", "from_id": "ev_001", "to_id": "ev_003", "main": True},
    ])
    with pytest.raises(OutlineEditError) as bad:
        apply_outline_edit(wb, "edges", "update", entry_id="e_001", fields={"main": True})
    assert "主线后继" in str(bad.value), bad.value

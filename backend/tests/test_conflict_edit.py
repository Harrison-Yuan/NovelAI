"""矛盾面板开的那扇门：新建与编辑（v1.33）。

作者定形三件事，这一族照着钉：**先产地、后面板** / 编辑**只开后端已有的五格** /
**手改即表态**（作者亲手改过的条目如果正躺在 `pending`，这次改动就是他的采纳表态）。
删除那一族在 `tests/test_conflict_delete.py`，回滚在 `tests/test_asset_baseline.py` 的 G 组。

钉三件事：

· **开着的格子只有那五格**。`participants` / `timeline` 没有写入口 —— 判据不许靠
  "反正前端不传"，要能接住一个真把这两个键 POST 上来的调用方（curl、别的客户端、
  以后的第二块面板）。
· **同名判据只有一个家**。建与改引同一个函数，而且认的是 `fill.normalize_name`
  （那个名字同时是 L1 候选的**合并键**与候选区「已收录」的现算依据）；
  改名时**自己不算撞车** —— 这条最容易写错，写错了作者连"只改描述"都存不下去。
· **手改即表态，但"没改"不算表态**。一次空保存替作者把 `pending` 翻成 `approved`，
  与 v1.28 禁的"凭空造出来的一次作者动作"是同一件事，只是换了方向；
  顺带它还多一份基线、多一个 `user_save` 版本，而盘上的字一个字没变。
"""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.endpoints import conflicts_new
from app.api.endpoints.conflicts_new import ConflictCreateRequest, ConflictUpdateRequest
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import (
    ADOPTION_FIELD,
    Conflict,
    Conflicts,
    ConflictStatus,
    ConflictType,
    DataSource,
)

CONF_FILE = ".novelai/world_bible/conflicts.json"
HISTORY = ".novelai/world_bible/.history"

#: 面板开着的五格（作者 2026-11-12 定形）
EDITABLE = {"name", "type", "description", "status", "intensity"}
#: 「新建矛盾」那张表单送出去的四格（状态由后端定 `planning`，表单不许摆一个填了没用的格子）
CREATABLE = {"name", "type", "description", "intensity"}


def call(coro):
    return asyncio.run(coro)


def make(name: str, **patch) -> Conflict:
    base = dict(
        id=f"cf_{name}",
        name=name,
        type=ConflictType.PERSON_VS_PERSON,
        description="谁有权把事实定下来",
        status=ConflictStatus.PLANNING,
        intensity=5,
        source=DataSource.USER,
    )
    base.update(patch)
    return Conflict(**base)


def seed(book: Path, *conflicts: Conflict) -> None:
    WorldBibleManager.get_instance(book).storage.save_conflicts(
        Conflicts(conflicts=list(conflicts))
    )


@pytest.fixture
def book(tmp_path):
    seed(tmp_path, make("核证权之争"), make("旧屋的账"))
    WorldBibleManager.clear_cache()
    yield tmp_path
    WorldBibleManager.clear_cache()


def create(book: Path, **body):
    return call(conflicts_new.create_conflict(
        project_path=str(book),
        conflict_data=ConflictCreateRequest(**{
            "name": "新起的矛盾", "type": ConflictType.INTERNAL, "description": "", **body}),
        current_user=None, _=None,
    ))


def edit(book: Path, conflict_id: str, **body):
    return call(conflicts_new.update_conflict(
        project_path=str(book), conflict_id=conflict_id,
        conflict_data=ConflictUpdateRequest(**body), current_user=None, _=None,
    ))


def disk(book: Path):
    return json.loads((book / CONF_FILE).read_text("utf-8"))["conflicts"]


def disk_of(book: Path, conflict_id: str):
    return next(c for c in disk(book) if c["id"] == conflict_id)


def baselines(book: Path):
    return sorted((book / HISTORY).glob("conflicts_*.json"))


def listed(book: Path):
    res = call(conflicts_new.get_conflicts(
        project_path=str(book), status_filter=None, current_user=None))
    return [c["id"] for c in res.data["conflicts"]]


# ═══════════════════ 开着的格子恰好是那五格 ═══════════════════


def test_the_edit_door_takes_exactly_the_five_opened_cells():
    """`ConflictUpdateRequest` 的字段集必须**逐字**是那五格，多一格少一格都当场红。

    这条判据的方向是双向的：多一个字段 = 有人偷偷开了一格没经作者定的门
    （`participants` / `timeline` 就是被刻意留在门外的两格）；少一个字段 = 面板上
    某个输入框发出去会被 pydantic 当陌生键丢掉，作者以为存好了而盘上没动。
    """
    assert set(ConflictUpdateRequest.model_fields) == EDITABLE
    assert set(ConflictCreateRequest.model_fields) == CREATABLE


def test_participants_and_timeline_have_no_write_door(book):
    """真有调用方把门外那两格 POST 上来：既不报错也不生效（判据不靠"反正没人传"）。"""
    before = disk_of(book, "cf_核证权之争")

    raw = ConflictUpdateRequest.model_validate({
        "description": "改了这一格",
        "participants": [{"entity": "季杳", "role": "protagonist", "stance": "x"}],
        "timeline": [{"chapter": 3, "event": "e", "action": "introduced"}],
    })
    call(conflicts_new.update_conflict(
        project_path=str(book), conflict_id="cf_核证权之争",
        conflict_data=raw, current_user=None, _=None))

    after = disk_of(book, "cf_核证权之争")
    assert after["description"] == "改了这一格", "门内那一格没落成，下面两句就都是空话"
    assert after["participants"] == before["participants"] == []
    assert after["timeline"] == before["timeline"] == []


def test_the_two_door_cells_are_enums_not_free_text(book):
    """类型与状态收**枚举**，不收 `str`。

    放行 `str` 的后果不在界面上，在盘上：`AssetModel` 没开 `validate_assignment`，
    脏值 `setattr` 得进去、`.dict()` 原样写盘，下一次读盘时那一条矛盾直接读不懂。
    """
    with pytest.raises(ValidationError):
        ConflictCreateRequest(name="x", type="person_vs_everyone", description="")
    with pytest.raises(ValidationError):
        ConflictUpdateRequest(status="already_over")
    # 强度也不能免：模型那格本来就写着 `ge=1, le=10`，边界却住在请求层才拦得住落盘
    with pytest.raises(ValidationError):
        ConflictUpdateRequest(intensity=11)
    with pytest.raises(ValidationError):
        ConflictCreateRequest(name="x", type=ConflictType.INTERNAL, description="", intensity=0)
    # 枚举的原样取值必须能过（否则面板那条 `<select>` 送什么都得被拒）
    assert ConflictUpdateRequest(status="resolved").status is ConflictStatus.RESOLVED
    assert ConflictCreateRequest(
        name="x", type="person_vs_self", description="").type is ConflictType.PERSON_VS_SELF


# ═══════════════════ 同名：建与改一个家，自己不算撞车 ═══════════════════


def test_a_second_conflict_with_the_same_name_is_refused(book):
    with pytest.raises(HTTPException) as caught:
        create(book, name="核证权之争")
    assert caught.value.status_code == 400
    assert "核证权之争" in str(caught.value.detail)
    assert [c["id"] for c in disk(book)] == ["cf_核证权之争", "cf_旧屋的账"], "拒了却建上了"


def test_the_same_name_judgement_is_normalised_not_verbatim(book):
    """同名认的是 `normalize_name`（剪掉**全部**空白 + 大小写折叠），不是逐字比。

    ⚠️ 夹具里那两条名字是 `create` 走真通路建的（`_author_name` 已经剪过首尾），
    拿它们比"首尾空格"证不出归一 —— 逐字比也一样拒。真正会漏的是**别的通路落进盘上的名字**：
    L1 提取的候选名带中间空格、agent 建的条目大小写混着。那些名字今天落在那儿，
    逐字比就会放过第二条同名的条目；而它在 L1 候选那一侧与第一条**是同一个合并键**，
    候选区那句「已收录」也是现算的 ⇒ 作者看见两条条目、一个「已收录」，
    而哪一条会被合并掉没有任何地方说得出。
    """
    seed(book, make("核证 权之争"), make("旧屋的账"), make("对抗NPC控制"))
    WorldBibleManager.clear_cache()

    for clash in ("核证权之争", "核证  权之争", "对抗npc控制"):
        with pytest.raises(HTTPException) as caught:
            create(book, name=clash)
        assert caught.value.status_code == 400, clash

    # 改名那一路引的是同一个家 ⇒ 同一个判据
    with pytest.raises(HTTPException) as caught:
        edit(book, "cf_旧屋的账", name="对抗npc控制")
    assert caught.value.status_code == 400
    assert disk_of(book, "cf_旧屋的账")["name"] == "旧屋的账", "拒了改名却改了盘"


def test_a_genuinely_different_name_still_gets_through(book):
    """归一只用来认撞车，不许顺手把不同名字也拒了（误报会让机制被无视）。"""
    made = create(book, name="长夜里的账")
    assert made.data["name"] == "长夜里的账"
    assert listed(book) == ["cf_核证权之争", "cf_旧屋的账", made.data["id"]]


def test_a_blank_name_is_refused_and_changes_nothing(book):
    """一串空格不是名字：界面上留得下一条没有名字的矛盾，以后谁也认不回它。"""
    for blank in ("", "   ", "\n"):
        with pytest.raises(HTTPException) as caught:
            create(book, name=blank)
        assert caught.value.status_code == 400, repr(blank)
        assert "空" in str(caught.value.detail)
    assert listed(book) == ["cf_核证权之争", "cf_旧屋的账"]


def test_a_typed_name_is_stored_trimmed(book):
    """收下之前先剪首尾：名字是候选合并键，带空白的那一份会在盘上长成第二条。"""
    made = create(book, name="  长夜里的账  ")
    assert made.data["name"] == "长夜里的账"
    assert disk_of(book, made.data["id"])["name"] == "长夜里的账"


def test_renaming_onto_another_conflict_is_refused(book):
    with pytest.raises(HTTPException) as caught:
        edit(book, "cf_旧屋的账", name="核证权之争")
    assert caught.value.status_code == 400
    assert disk_of(book, "cf_旧屋的账")["name"] == "旧屋的账", "拒了改名却改了盘"


def test_the_untouched_name_does_not_collide_with_itself(book):
    """⚠️ 改名查重最要紧的一格：**自己不算撞车**。

    同名判据写成"列表里有任何一条同名"时，作者只改描述、把名字原样 PUT 回来
    （面板是失焦即存，这是最常见的形状）会当场被自己拒掉 —— 那扇门就白开了。
    """
    res = edit(book, "cf_核证权之争", name="核证权之争", description="这次只改了描述")
    assert res.success is True
    assert disk_of(book, "cf_核证权之争")["description"] == "这次只改了描述"


# ═══════════════════ 手改即表态（以及"没改"不算表态）═══════════════════


def test_a_hand_edit_on_a_pending_entry_is_a_statement(book):
    """作者亲手改过的一条 `pending` ⇒ 这次改动就是表态：翻成 `approved` 并落到盘上。"""
    seed(book, make("核证权之争", adoption=None), make("季杳不肯认的账",
                                                     adoption="pending", source=DataSource.AGENT))
    WorldBibleManager.clear_cache()

    res = edit(book, "cf_季杳不肯认的账", name="季杳不肯认的那笔账")
    assert res.success is True
    assert res.message == "更新矛盾成功：这一条你亲手改过，已按你的改动采纳，agent 读得到它", (
        "回执不说这一句，作者改完看见列表上还挂着「待批」，界面与盘就各说一套"
    )
    assert disk_of(book, "cf_季杳不肯认的账")[ADOPTION_FIELD] == "approved"
    # 另一条（没被碰过的）一个字不许跟着动
    assert disk_of(book, "cf_核证权之争")[ADOPTION_FIELD] is None


def test_an_empty_save_is_not_a_statement(book):
    """🔴 一个字都没变的 PUT **什么都不许做**：不翻采纳态、不落基线、不动 `updated_at`。

    详情里那几格是失焦即存，空保存是会真实发生的形状（点一下输入框又走开）。
    让它算表态，等于我们替作者翻了一次采纳态 —— v1.28 禁的"凭空造出来的一次作者动作"
    换了个方向而已；而它照样落盘的话，还会多一份基线、多一个 `user_save` 版本，
    盘上的字却一个字没变。
    """
    seed(book, make("核证权之争", adoption=None),
         make("季杳不肯认的账", adoption="pending", source=DataSource.AGENT))
    WorldBibleManager.clear_cache()
    before = disk(book)
    shots = len(baselines(book))

    res = edit(book, "cf_季杳不肯认的账",
               name="季杳不肯认的账", intensity=5, description="谁有权把事实定下来")
    assert res.success is True
    assert res.message == "没有需要保存的改动"

    assert disk(book) == before, "一次没改任何字的保存动了盘"
    assert len(baselines(book)) == shots, "一次没发生的改动留下一份「改前那一版」"
    assert disk_of(book, "cf_季杳不肯认的账")[ADOPTION_FIELD] == "pending", (
        "空保存替作者表了一次态：这一条本来 agent 读不到，现在读得到了"
    )


def test_a_noop_put_with_no_fields_at_all_saves_nothing(book):
    """`PUT {}`（一格都没带）同上一条：连 `updated_at` 都不许多动一次。"""
    seed(book, make("核证权之争"))
    WorldBibleManager.clear_cache()
    stamp = disk_of(book, "cf_核证权之争")["updated_at"]
    shots = len(baselines(book))

    edit(book, "cf_核证权之争")
    assert disk_of(book, "cf_核证权之争")["updated_at"] == stamp
    assert len(baselines(book)) == shots


def test_the_axis_that_is_not_statement_does_not_get_written(book):
    """`None`（没记过）不许被这次编辑写成 `approved`：那是把"我们没记过"改写成"作者点过采纳"。

    `is_adopted` 本来就把 `None` 算已采纳，agent 现在就读得到它 —— 多落一个值不改变任何
    行为，只改变**将来谁能猜出这一格从来没被点过**（契约 30 那一族的反面）。
    """
    edit(book, "cf_核证权之争", description="作者补的一句")
    assert disk_of(book, "cf_核证权之争")[ADOPTION_FIELD] is None
    assert disk_of(book, "cf_核证权之争")["description"] == "作者补的一句"


def test_an_already_approved_entry_stays_approved_without_extra_writes(book):
    """已采纳的再改一次：那一格不许被"重复表态"改写（也不该因此多出一次写盘的理由）。"""
    seed(book, make("核证权之争", adoption="approved"))
    WorldBibleManager.clear_cache()
    edit(book, "cf_核证权之争", intensity=9)
    assert disk_of(book, "cf_核证权之争")[ADOPTION_FIELD] == "approved"
    assert disk_of(book, "cf_核证权之争")["intensity"] == 9


# ═══════════════════ 建与改之后，读路与盘是同一个事实 ═══════════════════


def test_a_created_conflict_appears_on_both_the_disk_and_the_read_path(book):
    """与删除那族对称：建一条 ⇒ 盘上有、读路念得出，两边同时成立才叫"建好了"。"""
    made = create(book, name="长夜里的账", type=ConflictType.PERSON_VS_NATURE, intensity=7)
    assert disk_of(book, made.data["id"])["name"] == "长夜里的账"
    assert listed(book) == ["cf_核证权之争", "cf_旧屋的账", made.data["id"]]
    # 状态是后端定的那一格（表单没有它，作者也不该被要求猜它）
    assert made.data["status"] == "planning"
    assert made.data["source"] == DataSource.USER.value
    assert made.data[ADOPTION_FIELD] is None, "作者手填的一条不该一建出来就背着待批或已采纳"


def test_the_conflict_read_paths_hand_the_proposal_in_the_author_face_shape(book):
    """矛盾那两条读路交的是 `cells` 那一份作者面形状，不是裸 `patch`。

    这一条是来**还一句注释的账**的：`types/conflict.types.ts` 以前写着"这一格后端交的是
    `Conflict.dict()` 本体（`patch`），不是 `proposal_to_api` 那份 ⇒ 行上那枚徽标与详情里
    那块定夺都什么都不画"。实测 `conflicts_new` 那两条读路都走 `entry_to_api` ⇒ 那句话是错的，
    而界面上"改法读不出来"这个假象会被下一个读注释的人当成既定事实继续绕。
    注释不该是一个人的推断，所以钉在**真读路**上（列表与详情两条都要）。
    """
    from app.services.world_bible.models import PROPOSED_EDIT_FIELD, ProposedEdit

    edit(book, "cf_核证权之争", description="作者写的那一版")
    wb = WorldBibleManager.get_instance(book)
    entry = next(c for c in wb.conflicts.conflicts if c.id == "cf_核证权之争")
    entry.proposed_edit = ProposedEdit(patch={"description": "AI 想改的那一版"}, note="更清楚")
    wb.save_module("conflicts")

    listed_entry = next(
        c for c in call(conflicts_new.get_conflicts(
            project_path=str(book), status_filter=None, current_user=None)
        ).data["conflicts"] if c["id"] == "cf_核证权之争"
    )
    detailed = call(conflicts_new.get_conflict(
        conflict_id="cf_核证权之争", project_path=str(book), current_user=None)).data

    for got in (listed_entry[PROPOSED_EDIT_FIELD], detailed[PROPOSED_EDIT_FIELD]):
        assert got["cells"] == [
            {"key": "description", "label": "描述", "value": "AI 想改的那一版"}], got
        assert "patch" not in got, "裸的 `patch` 漏到作者面 = 第二份形状"
        assert got["note"] == "更清楚" and got["by"] == "agent", got


def test_an_edit_of_an_unknown_id_says_so_and_changes_nothing(book):
    """面板手里那份是旧的（条目已被别的通路改掉/删掉）⇒ 404，而不是"存好了"。"""
    before = disk(book)
    with pytest.raises(HTTPException) as caught:
        edit(book, "cf_没有这一条", name="换个名")
    assert caught.value.status_code == 404
    assert disk(book) == before

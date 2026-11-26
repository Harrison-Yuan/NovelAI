"""手填角色关系：世界圣经是唯一的存储。

取代 SQL 表 character_relationships 那条线：它写进自己的表，图谱读不到，
角色面板写不进圣经，两条线各自空转（详见 characters_new.py 文件头）。
这里的闭环测试锁的是"面板存下去的关系，图谱上真的看得见"。
"""

import asyncio
import json

import pytest

from app.api.endpoints import characters_new as api
from app.services.chapter.chapter_identity import format_id
from app.services.graph import projection as proj
from app.services.summary.esm_graph_builder import ESMGraphBuilder
from app.services.summary.storage_config import StorageConfig
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import (
    AdoptionState,
    Character,
    CharacterRelationship,
)


@pytest.fixture
def project(tmp_path, monkeypatch):
    from app.services.project.project_context import project_context

    proj.clear_projection_cache()
    WorldBibleManager.clear_cache()
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    yield tmp_path
    proj.clear_projection_cache()
    WorldBibleManager.clear_cache()


def call(coro):
    return asyncio.run(coro)


def add_character(path, char_id, name, origin_chapters=()):
    wb = WorldBibleManager.get_instance(path)
    wb.characters.characters.append(Character(
        id=char_id, name=name, origin_chapters=list(origin_chapters),
    ))
    wb.save_module("characters")


def req(*items):
    return api.RelationshipsRequest(items=[api.RelationshipItem(**i) for i in items])


# ==================== 主角唯一：三条写口一起守 ====================


def _roles(path):
    wb = WorldBibleManager.get_instance(path)
    return {c.name: c.role for c in wb.characters.characters}


def test_the_author_switching_protagonist_demotes_the_previous_one(project):
    """作者点「换成 ta」= 意图明确，旧的降成「主要」，全盘只剩一枚主角徽标。"""
    add_character(project, "c_a", "陆沉")
    add_character(project, "c_b", "白砚")

    call(api.update_character_field("c_a", field="role", value="主角"))
    call(api.update_character_field("c_b", field="role", value="主角"))

    assert _roles(project) == {"陆沉": "主要", "白砚": "主角"}


def test_an_out_of_range_role_is_refused_not_stored(project):
    """越界值不能让四枚按钮全不亮：面板上会读成"这人没有身份"。"""
    add_character(project, "c_a", "陆沉")

    with pytest.raises(api.HTTPException) as caught:
        call(api.update_character_field("c_a", field="role", value="男主角"))

    assert caught.value.status_code == 400
    assert _roles(project) == {"陆沉": ""}, "拒绝就不该留下那个值"


def test_the_agent_cannot_create_a_second_protagonist(project):
    """agent 那一侧不许替作者换主角：它是这条不变量的第二个写口。

    规则以前只写在作者面的端点里，于是这条路是敞开的：连 fill 两条 `role=主角`
    就落下两个主角，面板同时亮两枚徽标、"与主角的关系"那一行随机挑一个，
    而 `Character.role` 的注释还写着"至多一个，由作者面写口保证"。
    """
    from app.services.world_bible.fill import EntryEditError, apply_entry_edit

    add_character(project, "c_a", "陆沉")
    add_character(project, "c_b", "白砚")
    call(api.update_character_field("c_a", field="role", value="主角"))
    wb = WorldBibleManager.get_instance(project)

    with pytest.raises(EntryEditError, match="至多一个主角"):
        apply_entry_edit(
            wb, "characters", "characters", "fill", [{"name": "白砚", "role": "主角"}]
        )

    assert _roles(project) == {"陆沉": "主角", "白砚": ""}, "拒绝时一个字都不许落盘"


def test_the_agent_can_still_fill_other_roles_and_plain_fields(project):
    """闸门只管"多出来一个主角"，别的一概放行——否则角色就再也改不动了。"""
    from app.services.world_bible.fill import apply_entry_edit

    add_character(project, "c_a", "陆沉")
    add_character(project, "c_b", "白砚")
    call(api.update_character_field("c_a", field="role", value="主角"))
    wb = WorldBibleManager.get_instance(project)

    report = apply_entry_edit(
        wb, "characters", "characters", "fill",
        [{"name": "白砚", "role": "配角", "description": "净化司的档案官"}],
    )

    assert report.applied is True
    assert _roles(project) == {"陆沉": "主角", "白砚": "配角"}


def test_a_book_that_already_has_two_protagonists_is_not_locked_out(project):
    """这条规矩立起来之前落下的坏状态不该让 agent 永远改不动角色：
    只拦"这一批新造出来的"，不拦"本来就这样"。"""
    from app.services.world_bible.fill import apply_entry_edit

    add_character(project, "c_a", "陆沉")
    add_character(project, "c_b", "白砚")
    wb = WorldBibleManager.get_instance(project)
    for item in wb.characters.characters:
        item.role = "主角"

    report = apply_entry_edit(
        wb, "characters", "characters", "fill", [{"name": "白砚", "description": "补一格"}]
    )

    assert report.applied is True


# ==================== 写与读 ====================


def test_save_relationships_persists_to_the_bible_file(project):
    add_character(project, "c_luchen", "陆沉", origin_chapters=[1])

    call(api.save_character_relationships("c_luchen", req(
        {"target": "白砚", "type": "姐姐", "description": "墓园里的人"},
        {"target": " 净化司员 ", "type": " 敌对 "},
    )))

    # 换一个实例重新读盘：证明真落了文件，不是只在内存里改了改
    WorldBibleManager.clear_cache()
    reloaded = WorldBibleManager.get_instance(project).characters.characters[0]
    assert [(r.target, r.type, r.description) for r in reloaded.relationships] == [
        ("白砚", "姐姐", "墓园里的人"),
        ("净化司员", "敌对", ""),
    ]
    raw = json.loads(
        (StorageConfig.get_world_bible_dir(project) / "characters.json")
        .read_text(encoding="utf-8")
    )
    assert len(raw["characters"][0]["relationships"]) == 2


def test_save_is_a_full_replace_not_an_append(project):
    """整份覆盖：面板提交的就是用户最终想要的那张表"""
    add_character(project, "c_luchen", "陆沉")
    call(api.save_character_relationships("c_luchen", req(
        {"target": "白砚", "type": "姐姐"}, {"target": "净化司员", "type": "敌对"},
    )))

    call(api.save_character_relationships("c_luchen", req({"target": "白砚", "type": "姐姐"})))

    WorldBibleManager.clear_cache()
    char = WorldBibleManager.get_instance(project).characters.characters[0]
    assert [(r.target, r.type) for r in char.relationships] == [("白砚", "姐姐")]


def test_list_relationships_flattens_every_character(project):
    add_character(project, "c_luchen", "陆沉")
    add_character(project, "c_baiyan", "白砚")
    call(api.save_character_relationships("c_luchen", req({"target": "白砚", "type": "姐姐"})))
    call(api.save_character_relationships("c_baiyan", req({"target": "陆沉", "type": "妹妹"})))

    data = call(api.list_relationships()).data

    assert data["total"] == 2
    assert [(i["source_name"], i["target"], i["type"]) for i in data["items"]] == [
        ("陆沉", "白砚", "姐姐"), ("白砚", "陆沉", "妹妹"),
    ]
    assert data["items"][0]["source_id"] == "c_luchen"
    # 详情接口也带关系，面板才不会自己去拼第二个来源
    detail = call(api.get_character("c_luchen")).data
    assert detail["relationships"] == [
        {"target": "白砚", "type": "姐姐", "description": ""},
    ]


def test_relationship_to_an_unregistered_name_is_kept(project):
    """对方还没建档（例如"陆沉的姐姐是白砚"里的白砚）：这条设定也是事实，不许被静默丢掉"""
    add_character(project, "c_luchen", "陆沉")
    call(api.save_character_relationships("c_luchen", req({"target": "白砚", "type": "姐姐"})))

    item = call(api.list_relationships()).data["items"][0]

    assert item["target"] == "白砚"
    assert "白砚" not in [c.name for c in WorldBibleManager.get_instance(project).characters.characters]


# ==================== 拒绝什么 ====================


def test_self_relationship_is_rejected(project):
    add_character(project, "c_luchen", "陆沉")

    with pytest.raises(api.HTTPException) as exc:
        call(api.save_character_relationships("c_luchen", req({"target": "陆沉", "type": "心魔"})))

    assert exc.value.status_code == 400
    WorldBibleManager.clear_cache()
    char = WorldBibleManager.get_instance(project).characters.characters[0]
    assert char.relationships == [], "报错时不许留下半份数据"


def test_duplicate_target_is_rejected(project):
    add_character(project, "c_luchen", "陆沉")

    with pytest.raises(api.HTTPException) as exc:
        call(api.save_character_relationships("c_luchen", req(
            {"target": "白砚", "type": "姐姐"}, {"target": "白砚", "type": "姐姐"},
        )))

    assert exc.value.status_code == 400


def test_empty_target_is_rejected(project):
    add_character(project, "c_luchen", "陆沉")

    with pytest.raises(api.HTTPException) as exc:
        call(api.save_character_relationships("c_luchen", req({"target": "  ", "type": "姐姐"})))

    assert exc.value.status_code == 400


def test_unknown_character_is_404_not_silently_saved(project):
    with pytest.raises(api.HTTPException) as exc:
        call(api.save_character_relationships("c_ghost", req({"target": "白砚", "type": "姐姐"})))

    assert exc.value.status_code == 404


# ==================== 关系表那四条判据：两条写口同一把尺子 ====================


def test_a_relationship_pointing_at_an_alias_of_the_same_person_is_refused(project):
    """自指要按**所有叫法**认。只比正名的闸门会放行「陆沉 → 沉兄：师兄」：
    图上是一条指向自己的线，而读的人只会以为书里另有一个叫沉兄的人。
    """
    add_character(project, "c_luchen", "陆沉")
    wb = WorldBibleManager.get_instance(project)
    wb.characters.characters[0].aliases = ["沉兄"]
    wb.save_module("characters")

    with pytest.raises(api.HTTPException) as exc:
        call(api.save_character_relationships("c_luchen", req({"target": "沉兄", "type": "师兄"})))

    assert exc.value.status_code == 400
    assert "别名" in exc.value.detail, "得说清是被哪个名字认出来的，否则作者以为在拦白砚"


def test_an_alias_self_loop_is_not_handed_to_the_agent(project):
    """写侧拦今天，读侧还得兜住那条规矩立起来之前就落盘的旧形状。"""
    from app.tools.atomic.relationship_tools import _user_edges

    add_character(project, "c_luchen", "陆沉")
    wb = WorldBibleManager.get_instance(project)
    wb.characters.characters[0].aliases = ["沉兄"]
    wb.characters.characters[0].relationships = [
        CharacterRelationship(target="沉兄", type="师兄")
    ]
    wb.save_module("characters")
    WorldBibleManager.clear_cache()

    edges = _user_edges(WorldBibleManager.get_instance(project))

    assert [e.target for e in edges] == []


def test_a_relationship_without_a_relation_word_is_refused(project):
    """空关系词不能被补成"关系"：那个词不是作者写的，补上去盘上就多出一条
    从没发生过的设定，图上还会把它标成一个真的关系词。"""
    add_character(project, "c_luchen", "陆沉")

    with pytest.raises(api.HTTPException) as exc:
        call(api.save_character_relationships("c_luchen", req({"target": "白砚", "type": "  "})))

    assert exc.value.status_code == 400
    assert "没写关系词" in exc.value.detail
    WorldBibleManager.clear_cache()
    assert WorldBibleManager.get_instance(project).characters.characters[0].relationships == []


def test_the_agent_write_door_judges_the_same_table(project):
    """作者面 PUT 有的四条判据，agent 那条路（create / fill / 采纳改法）同样要有 ——
    规则只写在一条通路上等于没守，而 agent 写的这一条作者看不见是谁写坏的。"""
    from app.services.world_bible.fill import EntryEditError, apply_entry_edit

    add_character(project, "c_luchen", "陆沉")
    wb = WorldBibleManager.get_instance(project)

    with pytest.raises(EntryEditError, match="关系表不成形"):
        apply_entry_edit(wb, "characters", "characters", "fill", [{
            "name": "陆沉",
            "relationships": [{"target": "白砚", "type": ""}],
        }])

    assert wb.characters.characters[0].relationships == [], "拒绝时一个字都不许落盘"


def test_the_agent_may_write_a_well_formed_relationship(project):
    """闸门只管不合格的形状，别的一概放行：关系目标可以还没建档。"""
    from app.services.world_bible.fill import apply_entry_edit

    add_character(project, "c_luchen", "陆沉")
    wb = WorldBibleManager.get_instance(project)

    report = apply_entry_edit(wb, "characters", "characters", "fill", [{
        "name": "陆沉",
        "relationships": [{"target": "白砚", "type": "姐姐", "description": "墓园里的人"}],
    }])

    assert report.applied is True
    rows = wb.characters.characters[0].relationships
    assert [(r.target, r.type) for r in rows] == [("白砚", "姐姐")]


def test_a_legacy_blank_relation_word_does_not_lock_the_character(project):
    """旧书里躺着这条规矩立起来之前的形状时，agent 改**别的**格子照样放行 ——
    连带拒绝会让这个角色永远改不动，而作者并不会因此知道该清一次。"""
    from app.services.world_bible.fill import apply_entry_edit

    add_character(project, "c_luchen", "陆沉")
    wb = WorldBibleManager.get_instance(project)
    wb.characters.characters[0].relationships = [CharacterRelationship(target="白砚", type="")]
    wb.save_module("characters")

    report = apply_entry_edit(
        wb, "characters", "characters", "fill", [{"name": "陆沉", "description": "补一格简介"}]
    )

    assert report.applied is True


# ==================== 手改即表态：作者面那两个写口 ====================


def _pending_luchen(project):
    add_character(project, "c_luchen", "陆沉")
    wb = WorldBibleManager.get_instance(project)
    wb.characters.characters[0].adoption = AdoptionState.PENDING
    wb.characters.characters[0].description = "墓园里爬出来的人"
    wb.save_module("characters")


def _adoption(path):
    WorldBibleManager.clear_cache()
    return WorldBibleManager.get_instance(path).characters.characters[0].adoption


def test_editing_a_pending_character_declares_it(project):
    """作者亲手改了字 ⇒ 那一格不能再躺在 pending：面板上挂着「待批」而字是他写的，
    agent 却读不到，他还以为自己在跟 agent 说这个人（判据 `models.adopt_on_author_edit`）。"""
    _pending_luchen(project)

    result = call(api.update_character_field("c_luchen", "role", "主角"))

    assert result.data["flipped"] is True
    assert "agent 读得到" in result.message, "回了盘上的事却不告诉作者，他会再点一次采纳"
    assert _adoption(project) is AdoptionState.APPROVED


def test_editing_the_relationship_table_declares_it(project):
    """关系表是这张表的第二个写口，同一个理。"""
    _pending_luchen(project)

    result = call(api.save_character_relationships("c_luchen", req(
        {"target": "白砚", "type": "姐姐"}
    )))

    assert result.data["flipped"] is True
    assert _adoption(project) is AdoptionState.APPROVED


def test_an_unchanged_save_declares_nothing(project):
    """详情里那几格是**失焦即存**：作者点一下输入框再走开就发一次空保存。
    放行等于替他翻一次采纳态，还多落一份基线与一个版本（同 `conflicts_new`）。"""
    _pending_luchen(project)

    result = call(api.update_character_field("c_luchen", "description", "墓园里爬出来的人"))

    assert result.data["flipped"] is False
    assert _adoption(project) is AdoptionState.PENDING


def test_an_unchanged_relationship_table_declares_nothing(project):
    _pending_luchen(project)
    call(api.save_character_relationships("c_luchen", req({"target": "白砚", "type": "姐姐"})))
    WorldBibleManager.clear_cache()
    stored = [(r.target, r.type, r.description)
              for r in WorldBibleManager.get_instance(project).characters.characters[0].relationships]
    wb = WorldBibleManager.get_instance(project)
    wb.characters.characters[0].adoption = AdoptionState.PENDING
    wb.save_module("characters")

    result = call(api.save_character_relationships("c_luchen", req(*[
        {"target": t, "type": k, "description": d} for t, k, d in stored
    ])))

    assert result.message == "没有需要保存的改动"
    assert _adoption(project) is AdoptionState.PENDING


def test_an_unknown_field_is_refused_instead_of_reported_saved(project):
    """以前未知字段只 log 一句就回"保存成功"：作者看到的是一次没发生的保存。"""
    add_character(project, "c_luchen", "陆沉")

    with pytest.raises(api.HTTPException) as exc:
        call(api.update_character_field("c_luchen", "aliases", "沉兄"))

    assert exc.value.status_code == 400


# ==================== 改名留下什么 ====================


def test_renaming_says_which_relationships_are_left_behind(project):
    """别人关系表里的 `target` 存的是**名字**：改名既不更新它、也不该更新
    （旧名字在别人嘴里指谁，全链没有一处能确定）。以前面板那句是"会自动更新提及关系"，
    一句吹了没兑现的话 —— 现在当场数出留下几条，作者才知道要去对方那一页改。"""
    add_character(project, "c_luchen", "陆沉")
    add_character(project, "c_baiyan", "白砚")
    call(api.save_character_relationships("c_baiyan", req({"target": "陆沉", "type": "哥哥"})))

    result = call(api.update_character_field("c_luchen", "name", "陆鸣"))

    assert "1 条" in result.data["notice"]
    assert "陆沉" in result.data["notice"], "得念出旧名字，作者才知道那几条挂在谁名下"


def test_renaming_someone_nobody_points_at_needs_no_warning(project):
    """没有被任何关系指到就不许警告：一次普通的改名被念成"你弄坏了什么"，
    警告就废了（同"两档必须分开"那条纪律）。"""
    add_character(project, "c_luchen", "陆沉")

    result = call(api.update_character_field("c_luchen", "name", "陆鸣"))

    assert result.data["notice"] == ""


# ==================== 首屏：读不懂不等于没有 ====================


def test_the_list_says_when_the_file_is_unreadable(project):
    """坏掉的 characters.json 与"这本书还没有角色"在条目数上完全一样（`WorldBibleManager`
    对 `AuthorAssetUnreadable` 交回空模型）。不交这一格，面板只能念"还没有创建角色"。"""
    add_character(project, "c_luchen", "陆沉")
    broken = StorageConfig.get_world_bible_dir(project) / "characters.json"
    broken.write_text(json.dumps({"characters": [{"id": "c_luchen"}]}), encoding="utf-8")

    data = call(api.list_characters()).data

    assert data["items"] == []
    assert "结构对不上" in data["unreadable"]


def test_the_list_says_nothing_when_the_book_simply_has_no_characters(project):
    """两档必须分开：好好的一个空列表被念成"文件坏了"，是同一句假话换了方向。"""
    data = call(api.list_characters()).data

    assert data["items"] == []
    assert data["unreadable"] == ""


# ==================== 闭环：存进去的关系读得回来 ====================


def test_saved_relationship_shows_up_in_the_projection(project):
    """闭环：面板写进去的那份，就是 agent `read_relationships` 读到的那份。

    ⚠️ 这一章的正文必须真存在：投影只折叠**在册**章的 L1（`live_l1_files`），
    光往 `l1_index/` 里塞一份文件，造出来的是"删章没清派生"的残局而不是正常的一章。
    """
    from app.services.chapter.chapter_store import ChapterStore

    ChapterStore(project).create("第一章 开棺", "正文。")
    l1_dir = StorageConfig.get_l1_index_dir(project)
    (l1_dir / f"{format_id(1)}.json").write_text(
        json.dumps({
            "unit_id": format_id(1),
            "graph_data": ESMGraphBuilder.build_graph({
                "events": [{"id": format_id(1) + "_evt_0001", "summary": "陆沉开棺",
                            "type": "Setup", "importance": 6, "participants": ["陆沉"]}],
                "entities": [], "relations": [],
            }),
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    add_character(project, "c_luchen", "陆沉", origin_chapters=[1])
    call(api.save_character_relationships("c_luchen", req({"target": "白砚", "type": "姐姐"})))

    # 读端 = 工具的同一份数据层（agent 的 `read_relationships` 走的就是这条）
    from app.services.graph.projection import get_projection, merge_user_relationships
    from app.tools.atomic.relationship_tools import _user_edges
    from app.services.world_bible import WorldBibleManager

    wb = WorldBibleManager.get_instance(project)
    merged = merge_user_relationships(get_projection(project), _user_edges(wb))

    user_edges = [e for e in merged.relationships if e.origin == "user"]
    assert [(e.source, e.target, e.relation_type) for e in user_edges] == [
        ("陆沉", "白砚", "姐姐"),
    ]


# ==================== 角色身份：一本书只有一个主角 ====================


def test_marking_a_new_protagonist_demotes_the_old_one(project):
    """标主角是「换成 ta」，不是「再加一个」：旧的那个降成「主要」。"""
    add_character(project, "c_luchen", "陆沉")
    add_character(project, "c_baiyan", "白砚")
    call(api.update_character_field("c_luchen", "role", "主角"))

    call(api.update_character_field("c_baiyan", "role", "主角"))

    WorldBibleManager.clear_cache()
    roles = {c.name: c.role for c in WorldBibleManager.get_instance(project).characters.characters}
    assert roles == {"陆沉": "主要", "白砚": "主角"}


def test_role_is_in_both_list_and_detail(project):
    """面板的行徽标读列表、详情页读详情 —— 两个投影都得带身份，否则一处亮一处不亮。"""
    add_character(project, "c_luchen", "陆沉")
    call(api.update_character_field("c_luchen", "role", "主角"))

    item = call(api.list_characters()).data["items"][0]
    detail = call(api.get_character("c_luchen")).data
    assert item["role"] == "主角"
    assert detail["role"] == "主角"


def test_unknown_role_is_rejected(project):
    add_character(project, "c_luchen", "陆沉")

    with pytest.raises(api.HTTPException) as exc:
        call(api.update_character_field("c_luchen", "role", "路人甲"))

    assert exc.value.status_code == 400


# ==================== 状态词汇：旧写法读回来要认得 ====================


def test_legacy_status_words_are_canonicalised_on_read_and_write(project):
    """Alive / Deceased / Missing 与 active / dead / missing 不是两套事实。

    旧面板写下过 Alive，agent 那条路写的是 active；两套并存时同一个角色
    在不同入口会显示成不同答案，下拉还会显示"未选"。
    """
    add_character(project, "c_luchen", "陆沉")
    wb = WorldBibleManager.get_instance(project)
    wb.characters.characters[0].current_state.status = "Alive"
    wb.save_module("characters")

    assert call(api.get_character("c_luchen")).data["status"] == "active"

    call(api.update_character_field("c_luchen", "status", "Deceased"))
    WorldBibleManager.clear_cache()
    assert WorldBibleManager.get_instance(project).characters.characters[0].current_state.status == "dead"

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
from app.services.world_bible.models import Character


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

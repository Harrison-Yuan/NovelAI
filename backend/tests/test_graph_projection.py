"""关系图谱 = L1 的只读投影（app/services/graph/projection.py）。

锁一条：**提取写进 L1 的东西，图上必须看得见**。
这一层以前另存了一份 Kuzu 图库，两处事实之间没有对账 —— 一句写错的
``CREATE TABLE`` 让整条写入链停摆，L1 照旧落盘，图谱 API 照旧返回"成功 + 空图"。

所以这里的 graph_data 一律由真实的 ``ESMGraphBuilder`` 现算，节点形状一个都不手搓：
手搓的话，投影与生产者一旦漂移，测试仍然绿着 —— 那正是上一版的病灶。
"""

import asyncio
import json

import pytest

from app.api.endpoints import graph_relationships as api
from app.api.endpoints.project import _purge_chapter_derived
from app.novel_services import chapter_utils
from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_store import ChapterStore
from app.services.graph import projection as proj
from app.services.project.project_context import project_context
from app.services.summary.esm_graph_builder import ESMGraphBuilder
from app.services.summary.storage_config import StorageConfig
from app.services.summary.unified_index_extractor import prefix_ids_with_chapter
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import Character, CharacterRelationship


@pytest.fixture
def project(tmp_path):
    """干净作品目录：投影缓存与世界圣经单例都要清，否则会串到上一例"""
    proj.clear_projection_cache()
    WorldBibleManager.clear_cache()
    yield tmp_path
    proj.clear_projection_cache()
    WorldBibleManager.clear_cache()


def call(coro):
    return asyncio.run(coro)


def write_l1(project, chapter_no, events=(), entities=(), relations=()):
    """按提取器的真实顺序落一个 L1 单元：先加身份前缀，再交给 ESMGraphBuilder"""
    unit_id = format_id(chapter_no)
    payload = {"events": [dict(e) for e in events], "open_loops": [], "conflicts": []}
    prefix_ids_with_chapter(unit_id, payload)
    graph_data = ESMGraphBuilder.build_graph({
        "events": payload["events"],
        "entities": [dict(x) for x in entities],
        "relations": [dict(r) for r in relations],
    })
    l1_dir = StorageConfig.get_l1_index_dir(project)
    (l1_dir / f"{unit_id}.json").write_text(
        json.dumps(
            {
                "unit_id": unit_id,
                "metadata": {"chapter_no": chapter_no, "chapter_id": unit_id},
                "tree_data": {},
                "graph_data": graph_data,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


# 一章两事件：开棺 → 遗物认主。因果关系写在 preconditions 里（ENABLES），
# 状态变更挂在第二个事件的 effects 上。这正是旧 Kuzu 链一个都没写成的部分。
CHAPTER_1_EVENTS = [
    {
        "id": "evt_0001", "summary": "陆沉在雨夜挖开了那口石棺", "type": "Setup",
        "importance": 6, "participants": ["陆沉"],
    },
    {
        "id": "evt_0002", "summary": "遗物认主，陆沉能改写规则了", "type": "Climax",
        "importance": 9, "participants": ["陆沉", "净化司员"],
        "preconditions": [
            {"event_id": "evt_0001", "relation": "ENABLES", "description": "开棺在先"},
        ],
        "effects": [
            {"entity": "陆沉", "state_change": {
                "attribute": "能力", "old_value": "凡人", "new_value": "规则改写"}},
        ],
    },
]
CHAPTER_1_ENTITIES = [
    {"name": "陆沉", "type": "Person", "description": "盗墓人"},
    {"name": "石棺", "type": "Item", "description": "刻着禁忌铭文的棺椁"},
]
CHAPTER_2_EVENTS = [
    {
        "id": "evt_0001", "summary": "陆沉回墓园找姐姐的最后一件遗物", "type": "Climax",
        "importance": 8, "participants": ["陆沉"],
        # 跨章引用：指向第 1 章那个事件的规范主键
        "motivations": [
            {"source_event": "chapter_00001_evt_0002", "relation": "MOTIVATED_BY",
             "description": "能力越大，越想知道姐姐死因"},
        ],
        "effects": [
            {"entity": "陆沉", "state_change": {
                "attribute": "能力", "old_value": "规则改写", "new_value": "规则改写·二级"}},
        ],
    },
]
CHAPTER_2_ENTITIES = [
    {"name": "陆沉", "type": "Person", "description": "能改写规则的盗墓人，正在查姐姐的死因"},
]
RELATIONS = [
    {"source": "陆沉", "target": "净化司员", "type": "敌对", "sentiment": -0.8},
]


def seed_two_chapters(project):
    write_l1(project, 1, CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)
    write_l1(project, 2, CHAPTER_2_EVENTS, CHAPTER_2_ENTITIES, RELATIONS)


# ==================== 投影内容 ====================


def test_events_and_persons_project_from_l1(project):
    """事件、参与者、人物实体都从 L1 现算出来，seq 是章内叙述顺序"""
    seed_two_chapters(project)

    p = proj.build_projection(project)

    assert p.chapters == (1, 2)
    assert [(e.event_id, e.chapter_no, e.seq) for e in p.events] == [
        ("chapter_00001_evt_0001", 1, 0),
        ("chapter_00001_evt_0002", 1, 1),
        ("chapter_00002_evt_0001", 2, 0),
    ], "事件主键必须带章节身份前缀，否则跨章引用会指错"
    assert [e.importance for e in p.events] == [6, 9, 8]
    assert p.person_names() == ["陆沉", "净化司员"]
    assert {(x.person, x.event_id) for x in p.participations} == {
        ("陆沉", "chapter_00001_evt_0001"),
        ("陆沉", "chapter_00001_evt_0002"),
        ("净化司员", "chapter_00001_evt_0002"),
        ("陆沉", "chapter_00002_evt_0001"),
    }


def test_causality_edges_project_with_kind_and_description(project):
    """因果边来自 preconditions/motivations，而不是那个早已删掉的 caused_by 字段。

    旧写入链读的是 caused_by —— 字段在 schema 里删了，读端还在读，
    于是 CAUSED 边恒为 0，而真正的因果数据一直好好躺在 L1 里。
    """
    seed_two_chapters(project)

    p = proj.build_projection(project)

    assert [(c.from_id, c.to_id, c.relation, c.kind) for c in p.causalities] == [
        ("chapter_00001_evt_0001", "chapter_00001_evt_0002", "ENABLES", "physical"),
        ("chapter_00001_evt_0002", "chapter_00002_evt_0001", "MOTIVATED_BY", "psychological"),
    ]
    assert p.causalities[0].description == "开棺在先"


def test_state_changes_project_from_changes_state_edges(project):
    """状态变更：State 节点要经过 CHANGES_STATE 边才算"某实体变了"，孤节点不算"""
    seed_two_chapters(project)

    p = proj.build_projection(project)

    assert [(s.entity, s.attribute, s.old_value, s.value, s.chapter_no) for s in p.states] == [
        ("陆沉", "能力", "凡人", "规则改写", 1),
        ("陆沉", "能力", "规则改写", "规则改写·二级", 2),
    ]
    latest = proj.latest_states(p, "陆沉")
    assert len(latest) == 1, "同名属性只留最新那条，前端 tooltip 才不会出现两个'能力'"
    assert latest[0].value == "规则改写·二级"


def test_relationship_edges_carry_type_and_sentiment(project):
    seed_two_chapters(project)

    p = proj.build_projection(project)

    assert [(r.source, r.target, r.relation_type, r.sentiment, r.origin)
            for r in p.relationships] == [("陆沉", "净化司员", "敌对", -0.8, "l1")]


def test_relation_endpoint_keeps_its_own_entity_type(project):
    """关系两端不一定是人：机构按机构画，别统一染成"人"。

    旧端点把所有非事件节点一律叫 person，前端按 type 配色，
    于是"净化司"这种机构在图上长得跟角色一模一样。
    """
    write_l1(
        project, 1,
        events=[{"id": "evt_0001", "summary": "陆沉领了净化司的差", "type": "Setup",
                 "importance": 5, "participants": ["陆沉"]}],
        entities=[{"name": "净化司", "type": "Organization", "description": "管禁忌物的衙门"}],
        relations=[{"source": "陆沉", "target": "净化司", "type": "隶属"}],
    )

    nodes, edges = api._Assembler(project, proj.get_projection(project)).graph(
        None, 50, 200, "importance")

    types = {n["name"]: n["type"] for n in nodes}
    assert types["陆沉"] == "person" and types["净化司"] == "organization"
    assert [e["target"] for e in edges if e["type"] == "interact"] == ["organization_净化司"]


def test_entity_keeps_the_richer_description_across_chapters(project):
    """同一实体多章被描述过：留信息更多的那份，而不是最后一章的"""
    seed_two_chapters(project)

    p = proj.build_projection(project)

    lu = next(e for e in p.entities if e.name == "陆沉")
    assert lu.description == "能改写规则的盗墓人，正在查姐姐的死因"
    assert {e.name for e in p.entities} == {"陆沉", "净化司员", "石棺"}


def test_unit_without_canonical_id_is_skipped(project):
    """没有规范 unit_id 的 L1 单元直接跳过：宁可图上少个点，也不拿文件名反推章节"""
    write_l1(project, 1, CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)
    l1_dir = StorageConfig.get_l1_index_dir(project)
    (l1_dir / "chapter_00009.json").write_text(
        json.dumps({"tree_data": {}, "graph_data": {"nodes": [], "edges": []}}),
        encoding="utf-8",
    )

    p = proj.build_projection(project)

    assert p.chapters == (1,)


# ==================== 缓存与"删章即删图" ====================


def test_projection_cache_is_invalidated_by_l1_change(project):
    seed_two_chapters(project)
    first = proj.get_projection(project)
    assert proj.get_projection(project) is first, "L1 没动就该复用，别每次请求重扫全书"

    l1 = StorageConfig.get_l1_index_dir(project) / f"{format_id(2)}.json"
    l1.unlink()

    assert proj.get_projection(project) is not first
    assert proj.get_projection(project).chapters == (1,)


def test_deleting_a_chapter_deletes_its_part_of_the_graph(project):
    """图谱没有独立存储，所以"清图"这一步不存在：删掉 L1 就是删掉了图。

    取代旧测试 test_kuzu_graph_is_cleared_when_chapter_deleted ——
    那条断言的是"记得去图库 DELETE 一次"，而漏删、删失败、删了另一部书的图
    都有机会发生，且发生时无人知晓。
    """
    seed_two_chapters(project)
    assert proj.build_projection(project).chapters == (1, 2)

    _purge_chapter_derived(project, 2)

    p = proj.build_projection(project)
    assert p.chapters == (1,)
    assert p.relationships == (), "第 2 章提取出的关系边跟着 L1 一起消失"
    assert p.causalities and all(c.to_id.startswith("chapter_00001") for c in p.causalities)


# ==================== 手填关系并进投影 ====================


def test_user_relationship_wins_over_extracted_one(project):
    """同一个有向对上，用户说过"师徒"比提取器猜的"敌对"更该出现在图上"""
    seed_two_chapters(project)
    p = proj.build_projection(project)
    extracted = p.relationships[0]
    user = proj.RelationshipEdge(
        source=extracted.source, target=extracted.target,
        relation_type="师徒", sentiment=0.0, chapter_no=0, origin="user",
    )

    merged = proj.merge_user_relationships(p, (user,))

    assert [(r.relation_type, r.origin) for r in merged.relationships] == [("师徒", "user")]


def test_endpoint_merges_bible_relationships_as_user_origin(project):
    """圣经里手填的角色关系进图，并标 origin=user，前端才敢区分设定与提取"""
    seed_two_chapters(project)
    bible = WorldBibleManager.get_instance(project)
    bible.characters.characters.append(Character(
        id="c_luchen", name="陆沉", origin_chapters=[1, 2],
        relationships=[CharacterRelationship(target="白砚", type="姐姐")],
    ))

    nodes, edges = api._Assembler(
        project, api._load_projection(project),
    ).graph(None, 50, 200, "importance")

    user_edges = [e for e in edges if e.get("origin") == "user"]
    assert [(e["source"], e["target"], e["relationship_label"]) for e in user_edges] == [
        ("person_陆沉", "person_白砚", "姐姐"),
    ]
    bai = next(n for n in nodes if n["name"] == "白砚")
    assert bai["chapter_count"] == 0, "手填关系不是出场记录：把陆沉的出处章算到白砚头上就是编造"


# ==================== 端点装配 ====================


def open_project(monkeypatch, path):
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: path)


def test_chapter_graph_nodes_and_edges(project, monkeypatch):
    """限定某一章：事件给全、人物取该章参与者、边只连两端都在图上的节点"""
    store = ChapterStore(project)
    store.create("开棺", "雨夜。")
    seed_two_chapters(project)
    open_project(monkeypatch, project)

    resp = call(api.get_graph_relationships(
        work_id="", chapter_id=format_id(1), max_nodes=50, max_edges=200, sort_by="importance",
    ))

    nodes, edges = resp.data["nodes"], resp.data["edges"]
    assert [n["type"] for n in nodes] == ["person", "person", "event", "event"]
    assert [n["name"] for n in nodes if n["type"] == "event"] == [
        "陆沉在雨夜挖开了那口石棺", "遗物认主，陆沉能改写规则了",
    ]
    assert all(n["chapter_id"] == format_id(1) for n in nodes if n["type"] == "event")
    assert nodes[-2]["chapter_label"] == chapter_utils.get_chapter(
        project, 1).display_label
    assert {e["type"] for e in edges} == {"participated", "causality"}
    assert [e["relationship_label"] for e in edges if e["type"] == "causality"] == ["使能"]
    ids = {n["id"] for n in nodes}
    assert all(e["source"] in ids and e["target"] in ids for e in edges), "不许有悬空边"
    assert resp.data["total_nodes"] == len(nodes)


def test_person_node_carries_states(project):
    """人物的当前状态来自 State 节点。旧实现读的是从没被写过的 PersonState 表，
    所以整块 tooltip 一次也没渲染出来过。"""
    seed_two_chapters(project)

    nodes, _ = api._Assembler(project, proj.get_projection(project)).graph(
        None, 50, 200, "importance")

    lu = next(n for n in nodes if n["name"] == "陆沉")
    assert lu["states"] == [
        {"attribute": "能力", "value": "规则改写·二级", "old_value": "规则改写",
         "chapter_id": format_id(2), "chapter_label": "第2章"},
    ]


def test_chapter_labels_are_not_shared_across_works(project, tmp_path):
    """标题挂在装配器实例上，不是模块级字典。

    写成模块级缓存的话，看完 A 书第 1 章再看 B 书第 1 章，
    B 书的节点会被贴上 A 书的标题 —— 而且两边都"看着挺正常"。
    """
    other = tmp_path / "另一部书"
    other.mkdir()
    ChapterStore(project).create("雨夜开棺", "甲")
    ChapterStore(other).create("雪夜进城", "乙")
    write_l1(project, 1, CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)
    write_l1(other, 1, CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)

    a = api._Assembler(project, proj.get_projection(project))
    b = api._Assembler(other, proj.get_projection(other))
    a.graph(None, 50, 200, "importance")
    nodes_b, _ = b.graph(None, 50, 200, "importance")

    assert a.chapter_label(1) == "第1章 雨夜开棺"
    assert {n["chapter_label"] for n in nodes_b if n["type"] == "event"} == {"第1章 雪夜进城"}


def test_max_edges_budget_covers_all_three_edge_kinds(project):
    """三类边共用一个预算。分别限的话，前端拿到的边数能到上限的三倍，
    节点一多就直接卡住渲染。"""
    seed_two_chapters(project)

    _, edges = api._Assembler(project, proj.get_projection(project)).graph(
        None, 50, 3, "importance")

    assert len(edges) <= 3


def test_no_edges_are_invented_from_chapter_order(project):
    """图上的边只能是 L1 里真有的那些。旧前端会按章节顺序自己连"因果"，
    那是把叙述顺序当因果，读者看到的推理链是编出来的。"""
    seed_two_chapters(project)

    _, edges = api._Assembler(project, proj.get_projection(project)).graph(
        None, 50, 200, "importance")

    assert {e["type"] for e in edges} <= {"participated", "interact", "causality"}


def test_chapters_with_graph_lists_only_real_chapters(project, monkeypatch):
    """章节列表：只返回规范标识 + 标题 + 事件数。

    旧的 order / node_count 之外的字段（combos、location_text、gender）恒为空，
    前端却照着渲染，等于用空值骗人。
    """
    ChapterStore(project).create("开棺", "雨夜。")
    write_l1(project, 1, CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)
    write_l1(project, 77, CHAPTER_2_EVENTS, CHAPTER_2_ENTITIES)  # 盘上已无此章
    open_project(monkeypatch, project)

    resp = call(api.get_chapters_with_graph(work_id=""))

    assert resp.data["chapters"] == [
        {"chapter_id": format_id(1), "title": "第1章 开棺", "node_count": 2},
    ]
    assert resp.data["total"] == 1


def test_chapter_id_must_be_canonical(project, monkeypatch):
    """非规范章节标识是调用方的错，直接 400，不再悄悄返回空图"""
    seed_two_chapters(project)
    open_project(monkeypatch, project)

    with pytest.raises(api.HTTPException) as exc:
        call(api.get_graph_relationships(
            work_id="", chapter_id="1", max_nodes=50, max_edges=100, sort_by="importance"))
    assert exc.value.status_code == 400
    assert "chapter_00035" in exc.value.detail


def test_work_id_of_another_book_is_rejected(project, monkeypatch):
    """图只属于当前打开的作品。work_id 不符还照常返回数据，
    等于让用户以为自己在看另一部书的图。"""
    seed_two_chapters(project)
    open_project(monkeypatch, project)
    StorageConfig.get_project_config_path(project).parent.mkdir(parents=True, exist_ok=True)
    StorageConfig.get_project_config_path(project).write_text(
        json.dumps({"work_id": "aabbcc"}), encoding="utf-8",
    )

    with pytest.raises(api.HTTPException) as exc:
        call(api.get_chapters_with_graph(work_id="ddeeff"))
    assert exc.value.status_code == 400

    assert call(api.get_chapters_with_graph(work_id="aabbcc")).success is True


def test_no_open_project_is_400(project, monkeypatch):
    monkeypatch.setattr(project_context, "is_project_open", lambda: False)

    with pytest.raises(api.HTTPException) as exc:
        call(api.get_chapters_with_graph(work_id=""))
    assert exc.value.status_code == 400

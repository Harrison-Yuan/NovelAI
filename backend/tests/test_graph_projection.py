"""关系数据的唯一产地 = L1 的只读投影（app/services/graph/projection.py）。

锁一条：**提取写进 L1 的东西，读端必须看得见**。
这一层以前另存了一份 Kuzu 图库，两处事实之间没有对账 —— 一句写错的
``CREATE TABLE`` 让整条写入链停摆，L1 照旧落盘，图谱 API 照旧返回"成功 + 空图"。

所以这里的 graph_data 一律由真实的 ``ESMGraphBuilder`` 现算，节点形状一个都不手搓：
手搓的话，投影与生产者一旦漂移，测试仍然绿着 —— 那正是上一版的病灶。

⚠️ 关系图谱的 HTTP 端点与前端界面已删除（2026-11）。这一层没有跟着删，
因为它是 agent 的 `read_relationships` 工具的数据层：节点的装配（配色/预算/章节标题）
没了，但"L1 + 手填关系怎么合成一份关系边"这条规则仍然只有这一个家。
"""

import json

import pytest

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_store import ChapterStore
from app.services.graph import projection as proj
from app.services.summary.esm_graph_builder import ESMGraphBuilder
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.storage_config import StorageConfig
from app.services.summary.unified_index_extractor import prefix_ids_with_chapter
from app.services.world_bible.manager import WorldBibleManager


@pytest.fixture
def project(tmp_path):
    """干净作品目录：投影缓存与世界圣经单例都要清，否则会串到上一例"""
    proj.clear_projection_cache()
    WorldBibleManager.clear_cache()
    yield tmp_path
    proj.clear_projection_cache()
    WorldBibleManager.clear_cache()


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


def seed_chapters(project, count):
    """真的建 count 章正文（编号 1..count）—— 投影现在只折叠**在册**章。

    这个夹具以前只写 L1、不写正文（"图谱是 L1 的投影"，于是测试只造 L1 就够了）。
    册面判据接进投影之后，那种夹具造出来的是"一章都不存在、盘上却有两份索引"的书
    —— 而那正是 P0-a 要拦的形状，于是全体 L1 被判成孤儿、投影变空。
    夹具必须还原成一本正常的书，孤儿的场景另有专门的测试。
    """
    store = ChapterStore(project)
    return [store.create(f"第{i}章", "正文。").chapter_no for i in range(1, count + 1)]


def seed_two_chapters(project):
    seed_chapters(project, 2)
    write_l1(project, 1, CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)
    write_l1(project, 2, CHAPTER_2_EVENTS, CHAPTER_2_ENTITIES, RELATIONS)


def delete_text_only(project, chapter_no):
    """只删正文 + 退出顺序表，**不碰 L1** —— 复刻历史上那条漏清理的删章链。

    ⚠️ 单靠 `manifest.remove` 造不出孤儿：`ChapterIndex.entries()` 会把"磁盘上有、
    清单里没登记"的章追加在末尾（`registered=False`），册面照旧认它。
    必须连正文文件一起删掉，那一章才真的从册上退下去。
    """
    from app.novel_services import chapter_utils

    store = ChapterStore(project)
    chapter_utils.get_chapter(project, chapter_no).path.unlink()
    store.manifest.remove(chapter_no)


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
    assert len(latest) == 1, "同名属性只留最新那条，读端才不会出现两个'能力'"
    assert latest[0].value == "规则改写·二级"


def test_relationship_edges_carry_type_and_sentiment(project):
    seed_two_chapters(project)

    p = proj.build_projection(project)

    assert [(r.source, r.target, r.relation_type, r.sentiment, r.origin)
            for r in p.relationships] == [("陆沉", "净化司员", "敌对", -0.8, "l1")]


def test_entity_keeps_the_richer_description_across_chapters(project):
    """同一实体多章被描述过：留信息更多的那份，而不是最后一章的"""
    seed_two_chapters(project)

    p = proj.build_projection(project)

    lu = next(e for e in p.entities if e.name == "陆沉")
    assert lu.description == "能改写规则的盗墓人，正在查姐姐的死因"
    assert {e.name for e in p.entities} == {"陆沉", "净化司员", "石棺"}


def test_unit_without_canonical_id_is_skipped(project):
    """没有规范 unit_id 的 L1 单元直接跳过：宁可少一条关系，也不拿文件名反推章节

    ⚠️ 那份坏索引**必须**对应一本在册的章（这里连建 9 章正文）：若第 9 章不在册，
    它会被册面过滤先拦掉，这条"缺 unit_id 就跳过"的判据根本没被执行 ——
    把那段跳过逻辑删掉测试照样绿，那是一条假测试。
    """
    seed_chapters(project, 9)
    write_l1(project, 1, CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)
    l1_dir = StorageConfig.get_l1_index_dir(project)
    (l1_dir / "chapter_00009.json").write_text(
        json.dumps({"tree_data": {}, "graph_data": {"nodes": [], "edges": []}}),
        encoding="utf-8",
    )

    p = proj.build_projection(project)

    assert p.chapters == (1,)


def test_an_l1_whose_chapter_is_gone_is_not_projected(project):
    """删了正文却没删 L1 → 投影里不许还有这一章（作者真书的活标本）

    这条与账本那台 `test_an_l1_left_by_a_deletion_is_not_folded_as_fact` 是同一件事
    在第二个消费方上的形状。判据不是各处自己写的，都走 `live_l1_files` ——
    实测改造前：账本已经过滤掉了，`build_projection().chapters` 仍是 `(7, 9)`，
    挂着已删第 7 章的 7 个事件（`docs/impact-surface.md` §三 / §八 P0-a）。

    这里刻意**不**走 `ChapterStore.delete`（那条链现在会连 L1 一起清，见
    `test_deleting_a_chapter_deletes_its_part_of_the_graph`），而是低层只退正文，
    复刻历史上那条漏清理的链与"清理失败"留下的残局。
    """
    nos = seed_chapters(project, 2)
    write_l1(project, nos[0], CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)
    write_l1(project, nos[1], CHAPTER_2_EVENTS, CHAPTER_2_ENTITIES, RELATIONS)
    assert proj.build_projection(project).chapters == (1, 2)

    delete_text_only(project, nos[1])  # 正文退了册，L1 原地留着

    p = proj.build_projection(project)
    assert p.chapters == (1,), "已删章节又被投影成了一章"
    assert all(not e.event_id.startswith(f"{format_id(nos[1])}_") for e in p.events)
    assert p.relationships == ()


def test_projection_cache_does_not_serve_the_ghost_from_cache(project):
    """缓存键必须含册面切分：只按 L1 指纹会把刚被过滤掉的幽灵从缓存里端回来

    上一台测的是 `build_projection`（不经缓存），这一台测的是 `get_projection`
    —— 而删章既不写 L1 也不动它的 mtime，所以指纹前后完全相等。
    这条单独跑不出问题：少了它，"关系里还有那一章"会一直撑到下一次 L1 被重写，
    而那可能永远不来。
    """
    nos = seed_chapters(project, 2)
    write_l1(project, nos[0], CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)
    write_l1(project, nos[1], CHAPTER_2_EVENTS, CHAPTER_2_ENTITIES, RELATIONS)

    first = proj.get_projection(project)
    assert first.chapters == (1, 2)
    assert proj.get_projection(project) is first, "册面与 L1 都没动就该复用"

    delete_text_only(project, nos[1])

    after = proj.get_projection(project)
    assert after is not first
    assert after.chapters == (1,)


# ==================== 缓存与"删章即删关系" ====================


def test_projection_cache_is_invalidated_by_l1_change(project):
    seed_two_chapters(project)
    first = proj.get_projection(project)
    assert proj.get_projection(project) is first, "L1 没动就该复用，别每次请求重扫全书"

    l1 = StorageConfig.get_l1_index_dir(project) / f"{format_id(2)}.json"
    l1.unlink()

    assert proj.get_projection(project) is not first
    assert proj.get_projection(project).chapters == (1,)


def test_deleting_a_chapter_deletes_its_part_of_the_graph(project):
    """关系没有独立存储，所以"清关系"这一步不存在：删掉 L1 就是删掉了它。

    取代旧测试 test_kuzu_graph_is_cleared_when_chapter_deleted ——
    那条断言的是"记得去图库 DELETE 一次"，而漏删、删失败、删了另一部书的图
    都有机会发生，且发生时无人知晓。

    ⚠️ 这里刻意只清 L1、不走 `ChapterStore.delete`：清 L1 的入口已经搬进
    `ChapterStore.delete`（`docs/impact-surface.md` P0-a2），走那条链就同时改了册面，
    本测试要验的是"关系跟不跟着 L1 走"这一件事，别的变量得按住。
    """
    seed_two_chapters(project)
    assert proj.build_projection(project).chapters == (1, 2)

    L1IndexStore(project).delete_l1(format_id(2))

    p = proj.build_projection(project)
    assert p.chapters == (1,)
    assert p.relationships == (), "第 2 章提取出的关系边跟着 L1 一起消失"
    assert p.causalities and all(c.to_id.startswith("chapter_00001") for c in p.causalities)


def test_store_delete_takes_the_chapter_off_the_graph(project):
    """真实删章入口（`ChapterStore.delete`）删完，投影里不许再剩这一章 —— 两条链合流的那半

    上一条按住册面只验 L1，这一条走完整的删除动作：正文 + 顺序表 + L1 一起清。
    改造前它清的是"端点记得调私有函数"这一半，而「撤回任务」那条链根本没调
    （`docs/impact-surface.md` §三：作者真书 `chapters.json=[9]`，图谱 `chapters=(7,9)`）。
    """
    nos = seed_chapters(project, 2)
    write_l1(project, nos[0], CHAPTER_1_EVENTS, CHAPTER_1_ENTITIES)
    write_l1(project, nos[1], CHAPTER_2_EVENTS, CHAPTER_2_ENTITIES, RELATIONS)

    ChapterStore(project).delete(nos[1])

    assert proj.build_projection(project).chapters == (nos[0],)
    assert (StorageConfig.get_l1_index_dir(project) / f"{format_id(nos[1])}.json").exists() \
        is False, "删章没清 L1：盘上留着一份会被别的消费方读到的残留"


# ==================== 手填关系并进投影 ====================


def test_user_relationship_wins_over_extracted_one(project):
    """同一个有向对上，用户说过"师徒"比提取器猜的"敌对"更该被读到"""
    seed_two_chapters(project)
    p = proj.build_projection(project)
    extracted = p.relationships[0]
    user = proj.RelationshipEdge(
        source=extracted.source, target=extracted.target,
        relation_type="师徒", sentiment=0.0, chapter_no=0, origin="user",
    )

    merged = proj.merge_user_relationships(p, (user,))

    assert [(r.relation_type, r.origin) for r in merged.relationships] == [("师徒", "user")]

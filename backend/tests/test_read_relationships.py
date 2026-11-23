"""`read_relationships` 工具：关系图谱界面删掉之后，agent 读关系与势力的唯一入口。

为什么这个工具值得一组判据，而不是"能跑就行"：
图谱界面在的时候，"关系写对没写对"是作者一眼看得见的事；界面没了之后，模型看到的
那一份**就是**它眼里的全部关系事实。所以三件事各钉一头：

① **双向**：只建出边的话，"A 说 B 是我师父"在查 B 时会整个消失 —— 最难发现的漏答；
② **三档返回**：参数错 / 查无此人 / 人有但没关系，三种情况对下一步动作的影响完全不同
   （本仓反复付过账：`sha256sum 不在` 与 `真的没有文件` 念成同一句话）；
③ **待打标的条目不进上下文**：`adoption=pending` 是草稿，不是设定。
"""

import asyncio
import json

import pytest

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_store import ChapterStore
from app.services.graph import projection as proj
from app.services.summary.esm_graph_builder import ESMGraphBuilder
from app.services.summary.storage_config import StorageConfig
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import Character, CharacterRelationship, Organization
from app.tools.atomic import relationship_tools
from app.tools.base import DataGrade, ErrorCode


@pytest.fixture
def project(tmp_path, monkeypatch):
    proj.clear_projection_cache()
    WorldBibleManager.clear_cache()
    # 工具自己按"本次运行所属作品"取路径；这里直接钉住那一格，不伪造 RunContext
    monkeypatch.setattr(relationship_tools, "_get_project_path", lambda: tmp_path)
    yield tmp_path
    proj.clear_projection_cache()
    WorldBibleManager.clear_cache()


def call(**kwargs):
    return asyncio.run(relationship_tools.read_relationships_tool.function(**kwargs))


def add_characters(path, *specs):
    """specs: (id, name, aliases, [(target, type, desc)])"""
    wb = WorldBibleManager.get_instance(path)
    for cid, name, aliases, rels in specs:
        wb.characters.characters.append(Character(
            id=cid, name=name, aliases=list(aliases),
            relationships=[CharacterRelationship(target=t, type=k, description=d)
                           for t, k, d in rels],
        ))
    wb.save_module("characters")


def add_organization(path, org_id, name, leader="", members=(), hierarchy=()):
    wb = WorldBibleManager.get_instance(path)
    wb.worldbuilding.organizations.append(Organization(
        id=org_id, name=name, type="门派", leader=leader,
        members=list(members), hierarchy=list(hierarchy),
    ))
    wb.save_module("worldbuilding")


def write_l1_relations(path, chapter_no, relations):
    """落一章正文 + 它的 L1：关系只从**在册**章的索引里抽（投影的口径）"""
    ChapterStore(path).create(f"第{chapter_no}章", "正文。")
    l1_dir = StorageConfig.get_l1_index_dir(path)
    (l1_dir / f"{format_id(chapter_no)}.json").write_text(
        json.dumps({
            "unit_id": format_id(chapter_no),
            "graph_data": ESMGraphBuilder.build_graph({
                "events": [], "entities": [],
                "relations": [dict(r) for r in relations],
            }),
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    proj.clear_projection_cache()


# ==================== ① 人物：双向 ====================


def test_incoming_edges_are_visible_when_querying_the_target(project):
    """A 写"B 是我师父"，查 B 时必须看得见 A 这条。

    这是双向索引存在的全部理由：只遍历 `char.relationships` 建出边，
    查 B 会得到"没有任何关系"，而模型会据此认为 B 没有师承 —— 一个凭空丢掉的答案。
    """
    add_characters(
        project,
        ("c_a", "甲", [], [("乙", "师父", "")]),      # 甲 → 乙
    )

    r = call(subject="乙")

    assert r.success, r.error
    assert r.data["kind"] == "referenced", "只在关系里出现的名字应当按'未建档'读出，而不是查无此人"
    assert "还没有独立的人物/势力档案" in r.message, r.message
    assert r.data["counts"]["outgoing"] == 0
    assert r.data["counts"]["incoming"] == 1, "别人对乙的关系没被读到"
    assert any("甲 → 乙" in line and "师父" in line for line in r.data["incoming"]), r.data


def test_alias_resolves_to_the_same_person(project):
    """作者用别名查同一个人，也得命中（`Character.aliases` 是既有字段）。"""
    add_characters(
        project,
        ("c_bai", "白砚", ["阿砚"], [("陆沉", "姐姐", "")]),
        ("c_lu", "陆沉", [], []),
    )

    r = call(subject="阿砚")

    assert r.success, r.error
    assert r.data["subject"] == "白砚", "别名查出来的主体应当回正名"
    assert r.data["counts"]["outgoing"] == 1


def test_factions_are_listed_for_a_member(project):
    """势力归属：`Organization.leader/members` 是唯一产地，图谱当年根本不读它。"""
    add_characters(project, ("c_lu", "陆沉", [], []))
    add_organization(project, "o_jh", "净化司", leader="司主",
                     members=["陆沉", "白砚"], hierarchy=["司主", "执事"])

    r = call(subject="陆沉")

    assert r.success, r.error
    assert [f["name"] for f in r.data["factions"]] == ["净化司"]
    assert r.data["factions"][0]["role"] == "成员"


def test_leader_role_is_named_not_guessed(project):
    add_characters(project, ("c_si", "司主", [], []))
    add_organization(project, "o_jh", "净化司", leader="司主", members=["陆沉"])

    r = call(subject="司主")

    assert r.success, r.error
    assert r.data["factions"][0]["role"] == "首领"


# ==================== ② 势力 ====================


def test_organization_returns_roster_and_internal_relations(project):
    """势力这一侧真正想知道的是两件事：名册，以及成员**之间**的关系。"""
    add_characters(
        project,
        ("c_lu", "陆沉", [], [("白砚", "宿主", "")]),
        ("c_bai", "白砚", [], []),
    )
    add_organization(project, "o_jh", "净化司", leader="白砚",
                     members=["陆沉"], hierarchy=["首领", "成员"])

    r = call(subject="净化司")

    assert r.success, r.error
    assert r.data["kind"] == "organization"
    assert r.data["leader"] == "白砚"
    assert r.data["members"] == ["陆沉"]
    assert r.data["hierarchy"] == ["首领", "成员"]
    assert r.data["counts"]["internal"] == 1, "成员之间的关系没被算进来"


def test_organization_without_roster_is_empty_not_an_error(project):
    """名册没填 ≠ 这个势力没成员。EMPTY 让模型知道"可以说没有数据"，而不是"可以编"。"""
    add_organization(project, "o_jh", "净化司")

    r = call(subject="净化司")

    assert r.success, r.error
    assert r.grade == DataGrade.EMPTY
    assert "别据此编造成员" in r.message


# ==================== ③ 三档返回 ====================


def test_empty_subject_is_a_parameter_error_not_an_empty_result(project):
    """空不是"没查到"，是"没说要查谁" —— 两种读数对下一步动作的影响完全不同。"""
    r = call(subject="   ")

    assert not r.success
    assert r.error_code == ErrorCode.INVALID_INPUT


def test_unknown_subject_is_not_found_with_suggestions(project):
    add_characters(project, ("c_lu", "陆沉", [], []))

    r = call(subject="陆晨")

    assert not r.success
    assert r.error_code == ErrorCode.NOT_FOUND
    assert "陆沉" in r.error, f"近似名没被念出来，模型只能盲猜：{r.error}"


def test_person_without_relations_is_empty_grade(project):
    add_characters(project, ("c_lu", "陆沉", [], []))

    r = call(subject="陆沉")

    assert r.success, r.error
    assert r.grade == DataGrade.EMPTY
    assert "别据此断言" in r.message, "空结果必须自己说清两种成因，不许让模型读成'他和谁都没关系'"


def test_same_name_for_person_and_faction_is_ambiguous(project):
    """重名不许挑一个：挑错了就是替作者编了一次设定。"""
    add_characters(project, ("c_x", "净化司", [], []))
    add_organization(project, "o_x", "净化司")

    r = call(subject="净化司")

    assert not r.success
    assert r.error_code == ErrorCode.INVALID_INPUT
    assert "人物" in r.error and "势力" in r.error, r.error


def test_pending_entries_stay_out_of_context(project):
    """`adoption=pending` 是草稿，agent 读不到；但它要**被申报**，不能让模型以为盘上只有这些。"""
    wb = WorldBibleManager.get_instance(project)
    wb.characters.characters.append(Character(
        id="c_draft", name="草稿人",
        relationships=[CharacterRelationship(target="陆沉", type="旧识")],
        adoption="pending",
    ))
    wb.save_module("characters")
    add_characters(project, ("c_lu", "陆沉", [], []))

    r = call(subject="陆沉")

    assert r.success, r.error
    assert r.data["counts"]["incoming"] == 0, "待打标的草稿被当成事实读了"
    assert "待作者打标" in r.message and "1 条" in r.message, r.message


# ==================== L1 抽取关系 ====================


def test_extracted_relations_are_merged_and_user_wins(project):
    """L1 抽出的关系也进这份视图；同向对手填优先（单一合并规则的第二个消费者）。"""
    add_characters(project, ("c_lu", "陆沉", [], [("白砚", "师徒", "")]))
    write_l1_relations(project, 1, [
        {"source": "陆沉", "target": "白砚", "type": "敌对"},
        {"source": "陆沉", "target": "石棺", "type": "接触"},
    ])

    r = call(subject="陆沉")

    assert r.success, r.error
    lines = r.data["outgoing"]
    pair = [x for x in lines if "白砚" in x]
    assert len(pair) == 1 and "师徒" in pair[0], f"手填没有压过抽取：{lines}"
    assert any("石棺" in x for x in lines), "抽取出来的关系没进结果"


def test_unindexed_chapters_are_reported_as_a_gap(project):
    """有正文没提取 → 关系上是一片空白，必须说出来（不是"没有关系"）。"""
    add_characters(project, ("c_lu", "陆沉", [], [("白砚", "师徒", "")]))
    ChapterStore(project).create("第1章", "正文。")   # 只建正文，不写 L1
    proj.clear_projection_cache()

    r = call(subject="陆沉")

    assert r.success, r.error
    assert "还没提取过" in r.message, f"未提取的章节没有被申报：{r.message}"


def test_limit_is_disclosed_not_silently_dropped(project):
    """截断必须自己说 —— 模型不会数，它只会以为只有这些。"""
    rels = [(f"角色{i}", "旧识", "") for i in range(5)]
    add_characters(project, ("c_lu", "陆沉", [], rels))

    r = call(subject="陆沉", limit=2)

    assert r.success, r.error
    assert len(r.data["outgoing"]) == 2
    assert "还有 3 条没列出来" in r.message, r.message

"""L1 → 圣经候选的聚合与采纳。

锁三条不变量（app/services/world_bible/candidates.py 文件头）：
  N1 派生永不覆盖手填
  N2 候选不落盘（只有忽略名单落盘）
  N3 每条候选带 origin_chapters（不可变 chapter_no）
以及 kind → 圣经模块的字段映射：这些映射曾经整条都不存在，
所以每条都要有断言钉住，否则又会退回"提取了但面板看不见"。
"""

import asyncio
import json

import pytest

from app.api.endpoints import bible_candidates as api
from app.services.chapter.chapter_identity import format_id
from app.services.summary.storage_config import StorageConfig
from app.services.world_bible.candidates import (
    adopt_candidates,
    collect_candidates,
    ignore_candidates,
    restore_candidates,
)
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import Character, DataSource


@pytest.fixture
def project(tmp_path):
    """干净的作品目录：每例独立，且清掉世界圣经的单例缓存"""
    WorldBibleManager.clear_cache()
    yield tmp_path
    WorldBibleManager.clear_cache()


def write_l1(project, chapter_no, story_state=None, tree_data=None):
    """写一个最小可用的 L1 单元（只要 unit_id + 两个分区）"""
    l1_dir = StorageConfig.get_l1_index_dir(project)
    (l1_dir / f"{format_id(chapter_no)}.json").write_text(
        json.dumps(
            {
                "unit_id": format_id(chapter_no),
                "story_state": story_state or {},
                "tree_data": tree_data or {},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def call(coro):
    return asyncio.run(coro)


def by_name(items):
    return {i.name: i for i in items}


# ==================== 聚合 ====================


def test_character_candidate_merges_chapters_and_keeps_latest_state(project):
    """同一角色跨章归并成一条：出处章节累加，状态取最新一章"""
    write_l1(project, 1, story_state={"characters": [{"name": "陆沉", "status": "挖坟开棺", "aliases": ["小陆"]}]})
    write_l1(project, 2, story_state={"characters": [{"name": "陆沉", "status": "觉醒重写能力"}]})
    write_l1(project, 3, story_state={"characters": [{"name": "净化司员", "status": "死亡"}]})

    items = collect_candidates(project, kind="characters")

    assert by_name(items)["陆沉"].origin_chapters == [1, 2]
    assert by_name(items)["陆沉"].description == "觉醒重写能力"
    assert by_name(items)["陆沉"].aliases == ["小陆"]
    assert len(items) == 2, "不同角色不许被归并成一条"


def test_concept_candidate_keeps_category_and_importance(project):
    """设定候选保留 L1 的分类与重要性（面板的分组和排序靠它们）"""
    write_l1(project, 1, tree_data={"concepts": [
        {"name": "神序", "category": "势力组织", "description": "掌控基因改造", "importance": 10},
        {"name": "无响应体", "category": "等级体系", "description": "无反应者", "importance": 7},
    ]})

    items = by_name(collect_candidates(project, kind="concepts"))

    assert items["神序"].category == "势力组织"
    assert items["神序"].importance == 10
    assert items["无响应体"].importance == 7


def test_conflict_and_foreshadowing_candidates_from_l1_fields(project):
    """矛盾取 tree_data.conflicts.desc，伏笔取 story_state.foreshadowing.description"""
    write_l1(
        project, 4,
        story_state={"foreshadowing": [{"description": "字条背面警告", "status": "planted"}]},
        tree_data={"conflicts": [
            {"id": "chapter_00004_conflict_001", "type": "Interpersonal",
             "desc": "陆沉与净化司的对抗", "participants": ["陆沉", "净化司"], "status": "Active"},
        ]},
    )

    conflict = by_name(collect_candidates(project, kind="conflicts"))["陆沉与净化司的对抗"]
    hook = by_name(collect_candidates(project, kind="foreshadowing"))["字条背面警告"]

    assert conflict.participants == ["陆沉", "净化司"]
    assert conflict.l1_type == "Interpersonal"
    assert conflict.origin_chapters == [4]
    assert hook.description == "字条背面警告"
    assert hook.l1_status == "planted"


def test_locations_items_organizations_do_not_become_candidates(project):
    """状态跟踪不是世界观设定：它们进候选只会跟 concepts 撞车"""
    write_l1(project, 1, story_state={
        "locations": [{"name": "神序公墓", "status": "陆沉已离开"}],
        "items": [{"name": "银色芯片", "status": "被带走"}],
        "organizations": [{"name": "神序", "status": "已锁定陆沉"}],
    })

    assert collect_candidates(project) == []


# ==================== 采纳（N1）====================


def test_adopt_writes_bible_entry_with_source_and_chapters(project):
    write_l1(project, 1, tree_data={"concepts": [
        {"name": "归零计划", "category": "历史时代", "description": "神序的秘密计划", "importance": 9},
    ]})
    keys = [c.key for c in collect_candidates(project, kind="concepts")]

    result = adopt_candidates(project, "concepts", keys)

    wb = WorldBibleManager.get_instance(project)
    concept = wb.worldbuilding.concepts[0]
    assert result.created == ["归零计划"]
    assert concept.source == DataSource.L1_EXTRACTED
    assert concept.category == "历史时代"
    assert concept.importance == 9
    assert concept.origin_chapters == [1]
    saved = json.loads(
        (StorageConfig.get_project_storage_dir(project) / "world_bible" / "worldbuilding.json")
        .read_text(encoding="utf-8")
    )
    assert saved["concepts"][0]["origin_chapters"] == [1]


def test_adopt_never_overwrites_hand_filled_fields(project):
    """N1：圣经里已有同名角色时，采纳只补出处章节，手填简介一个字都不动"""
    write_l1(project, 1, story_state={"characters": [{"name": "陆沉", "status": "挖坟开棺"}]})
    wb = WorldBibleManager.get_instance(project)
    wb.characters.characters.append(
        Character(id="char_me", name="陆沉", description="我自己写的主角设定")
    )
    wb.save_module("characters")
    WorldBibleManager.clear_cache(project)

    keys = [c.key for c in collect_candidates(project, kind="characters")]
    result = adopt_candidates(project, "characters", keys)

    after = WorldBibleManager.get_instance(project).characters.characters
    assert result.merged == ["陆沉"] and result.created == []
    assert len(after) == 1, "同名条目不许变成两条"
    assert after[0].description == "我自己写的主角设定"
    assert after[0].origin_chapters == [1]


def test_adopt_marks_candidate_adopted_and_conflict_enum_mapping(project):
    write_l1(project, 1, tree_data={"conflicts": [
        {"type": "Interpersonal", "desc": "陆沉与净化司的对抗", "participants": ["陆沉"], "status": "Active"},
    ]})
    keys = [c.key for c in collect_candidates(project, kind="conflicts")]

    assert collect_candidates(project, kind="conflicts")[0].adopted is False
    adopt_candidates(project, "conflicts", keys)

    conflict = WorldBibleManager.get_instance(project).conflicts.conflicts[0]
    assert conflict.type.value == "person_vs_person", "L1 的 Interpersonal 必须落到枚举上"
    assert conflict.status.value == "ongoing"
    assert collect_candidates(project, kind="conflicts")[0].adopted is True


def test_adopt_unknown_key_reports_missing_without_writing(project):
    """索引变了对不上号时：如实报 missing，不许静默吞掉"""
    write_l1(project, 1, tree_data={"concepts": [{"name": "重写", "description": "能力", "importance": 10}]})

    result = adopt_candidates(project, "concepts", ["concepts:000000000000"])

    assert result.missing == ["concepts:000000000000"]
    assert WorldBibleManager.get_instance(project).worldbuilding.concepts == []


# ==================== 忽略 / 不落盘（N2）====================


def test_ignore_hides_candidate_and_restore_brings_it_back(project):
    write_l1(project, 1, tree_data={"concepts": [{"name": "字条", "description": "道具", "importance": 3}]})
    key = collect_candidates(project, kind="concepts")[0].key

    assert ignore_candidates(project, [key]) == 1
    assert collect_candidates(project, kind="concepts") == []

    assert restore_candidates(project, [key]) == 1
    assert [c.name for c in collect_candidates(project, kind="concepts")] == ["字条"]


def test_candidates_are_never_persisted(project):
    """N2：算完候选，圣经目录里只该有忽略名单，不许有候选文件"""
    write_l1(project, 1, story_state={"characters": [{"name": "陆沉", "status": "开棺"}]})
    ignore_candidates(project, ["characters:abc"])
    collect_candidates(project)

    files = {p.name for p in (StorageConfig.get_project_storage_dir(project) / "world_bible").iterdir()}

    assert "candidates_ignored.json" in files
    assert not [f for f in files if "candidate" in f and f != "candidates_ignored.json"]


# ==================== 接口 ====================


def test_endpoints_use_current_project(project, monkeypatch):
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "get_project_path", lambda: project)
    write_l1(project, 1, story_state={"characters": [{"name": "陆沉", "status": "开棺"}]})

    listed = call(api.list_candidates(kind="characters"))
    key = listed.data["items"][0]["key"]

    adopted = call(api.adopt(api.AdoptRequest(kind="characters", keys=[key])))
    ignored = call(api.ignore(api.IgnoreRequest(keys=["concepts:deadbeefdead"])))

    assert listed.data["total"] == 1
    assert listed.data["items"][0]["origin_chapters"] == [1]
    assert adopted.data["created"] == ["陆沉"]
    assert ignored.data["ignored"] == 1


def test_endpoint_rejects_unknown_kind(project, monkeypatch):
    from fastapi import HTTPException

    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "get_project_path", lambda: project)

    with pytest.raises(HTTPException) as exc:
        call(api.list_candidates(kind="outline"))
    assert exc.value.status_code == 400


def test_adopted_character_mentions_come_from_origin_chapters(project, monkeypatch):
    """闭环最后一环：采纳进圣经的角色，面板的"提及章节"就是它的出处章节"""
    from app.api.endpoints import characters_new as char_api
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.project.project_context import project_context

    ChapterStore(project).create("开棺", "雨夜，陆沉挖开了棺材。")
    ChapterStore(project).create("追兵", "净化司的人到了。")
    monkeypatch.setattr(project_context, "get_project_path", lambda: project)
    write_l1(project, 1, story_state={"characters": [{"name": "陆沉", "status": "开棺"}]})
    write_l1(project, 2, story_state={"characters": [{"name": "陆沉", "status": "逃亡"}]})

    key = call(api.list_candidates(kind="characters")).data["items"][0]["key"]
    call(api.adopt(api.AdoptRequest(kind="characters", keys=[key])))
    char_id = WorldBibleManager.get_instance(project).characters.characters[0].id

    data = call(char_api.get_character_chapters(char_id)).data

    assert [i["id"] for i in data["items"]] == ["chapter_00001", "chapter_00002"]
    assert data["items"][0] == {"id": "chapter_00001", "title": "开棺", "order": 1}
    assert data["total"] == 2

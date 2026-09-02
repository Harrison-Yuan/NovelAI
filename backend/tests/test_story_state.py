"""故事状态账本（story_state）的章节引用契约。

账本曾经用**章节相对路径**当引用（"chapters/chapter_01440.md"）。
文件名是标题投影，改名即漂移——伏笔的"埋设章节"会变成指向不存在文件的字符串，
而渲染给 agent 的追踪文件里全是路径噪声。现在账本只存不可变编号，
标签在渲染那一刻从章节索引现算。
"""

import json

from app.novel_services.data import story_state
from app.services.chapter.chapter_store import ChapterStore


def make_project(tmp_path, titles):
    store = ChapterStore(tmp_path)
    return [store.create(t, "正文内容。").chapter_no for t in titles]


# ==================== 写入 ====================


def test_merge_updates_stores_chapter_no_not_path(tmp_path):
    nos = make_project(tmp_path, ["开局", "深入"])

    story_state.merge_updates(
        tmp_path,
        nos[1],
        {
            "characters": [{"name": "林九", "status": "受伤"}],
            "events": [{"summary": "林九摔碎玉佩", "entities": ["林九"]}],
            "foreshadowing": [{"description": "玉佩里的残魂", "status": "planted"}],
        },
    )

    state = story_state.load_state(tmp_path)
    assert state["last_chapter"] == nos[1]
    assert state["characters"][0]["last_seen_chapter"] == nos[1]
    assert state["timeline"][0]["chapter"] == nos[1]
    assert state["foreshadowing"][0]["planted_chapter"] == nos[1]
    # 落盘的 JSON 里不该再有任何 .md 路径
    raw = json.dumps(state, ensure_ascii=False)
    assert ".md" not in raw and "chapters/" not in raw


def test_merge_updates_rejects_non_chapter_no():
    """把文件名/“第3章”这类东西塞进 chapter_no 位置必须硬失败

    静默接受 = 账本里重新长出第二种身份，正是这次要根治的病。
    """
    import pytest

    with pytest.raises(ValueError):
        story_state.merge_updates(__import__("pathlib").Path("/nonexistent"), "chapters/chapter_00001.md", {})


def test_to_chapter_no_normalizes_every_historical_shape():
    from app.services.chapter.chapter_identity import format_id

    assert story_state.to_chapter_no(35) == 35
    assert story_state.to_chapter_no(format_id(35)) == 35
    assert story_state.to_chapter_no("chapters/chapter_00035.md") == 35
    # 带标题投影的文件名（改名后的实际形态）也认得
    assert story_state.to_chapter_no("chapters/chapter_00035_开局.md") == 35
    assert story_state.to_chapter_no("chapters/unknown.md") is None
    assert story_state.to_chapter_no("") is None
    assert story_state.to_chapter_no(None) is None
    assert story_state.to_chapter_no(True) is None  # bool 不是编号


# ==================== v1 → v2 迁移 ====================


def write_v1_ledger(tmp_path, state):
    path = story_state.story_state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


def test_v1_ledger_is_migrated_on_load(tmp_path):
    make_project(tmp_path, ["开局", "遗迹", "归途"])
    write_v1_ledger(
        tmp_path,
        {
            "schema_version": 1,
            "updated_at": "2026-01-01T00:00:00",
            "last_chapter": "chapters/chapter_00002.md",
            "characters": [{"name": "林九", "current_status": "清醒",
                            "last_seen_chapter": "chapters/chapter_00002.md", "aliases": []}],
            "locations": [],
            "items": [],
            "organizations": [],
            "timeline": [{"chapter": "chapters/chapter_00001.md", "summary": "开棺", "entities": []}],
            "foreshadowing": [{"id": "fs_0001", "description": "玉佩", "status": "planted",
                               "planted_chapter": "chapters/chapter_00001.md",
                               "resolved_chapter": None}],
            "notes": "",
        },
    )

    state = story_state.load_state(tmp_path)

    assert state["schema_version"] == story_state.STORY_STATE_SCHEMA_VERSION
    assert state["last_chapter"] == 2
    assert state["characters"][0]["last_seen_chapter"] == 2
    assert state["timeline"][0]["chapter"] == 1
    assert state["foreshadowing"][0]["planted_chapter"] == 1
    assert state["foreshadowing"][0]["resolved_chapter"] is None

    # 升级结果写回盘：不写回的话每次读都要重算，且崩溃前写的旧账会永远留着
    on_disk = json.loads(story_state.story_state_path(tmp_path).read_text(encoding="utf-8"))
    assert on_disk["last_chapter"] == 2


def test_v1_chapter_that_no_longer_exists_becomes_none(tmp_path):
    """老账本指着已删除的文件时置 None，而不是编一个不存在的编号"""
    make_project(tmp_path, ["开局"])
    write_v1_ledger(
        tmp_path,
        {
            "schema_version": 1,
            "updated_at": "",
            "last_chapter": "chapters/unknown.md",
            "characters": [], "locations": [], "items": [], "organizations": [],
            "timeline": [], "foreshadowing": [], "notes": "",
        },
    )
    assert story_state.load_state(tmp_path)["last_chapter"] is None


# ==================== 渲染 ====================


def test_rename_does_not_break_ledger_reference(tmp_path):
    """改名后账本仍能说出这一章是谁——这正是存编号而不是存路径的意义"""
    nos = make_project(tmp_path, ["第一章 开棺", "第二章 遗迹"])
    story_state.merge_updates(
        tmp_path, nos[0], {"characters": [{"name": "林九", "status": "清醒"}]}
    )

    ChapterStore(tmp_path).rename(nos[0], "第一章 开棺与玉佩")

    state = story_state.load_state(tmp_path)
    assert state["characters"][0]["last_seen_chapter"] == nos[0]
    label = story_state.chapter_label(tmp_path, state["characters"][0]["last_seen_chapter"])
    # 标题自带"第一章"，就不再冠位置序号，否则会渲染成"第1章 第一章 …"
    assert label == "第一章 开棺与玉佩"


def test_chapter_label_adds_position_only_when_title_lacks_one(tmp_path):
    nos = make_project(tmp_path, ["开棺", "第二章 遗迹"])

    assert story_state.chapter_label(tmp_path, nos[0]) == "第1章 开棺"
    assert story_state.chapter_label(tmp_path, nos[1]) == "第二章 遗迹"


def test_chapter_label_for_deleted_chapter_says_so(tmp_path):
    nos = make_project(tmp_path, ["开局", "遗迹"])
    ChapterStore(tmp_path).delete(nos[1])

    assert "已删除" in story_state.chapter_label(tmp_path, nos[1])
    assert story_state.chapter_label(tmp_path, None) == "（未知章节）"


def test_rendered_tracking_files_use_labels_not_paths(tmp_path):
    from app.services.character_state_service import CharacterStateService

    nos = make_project(tmp_path, ["开局", "遗迹"])
    story_state.merge_updates(
        tmp_path,
        nos[1],
        {
            "characters": [{"name": "林九", "status": "重伤"}],
            "events": [{"summary": "林九坠崖", "entities": ["林九"]}],
            "foreshadowing": [{"description": "崖底的剑痕", "status": "planted"}],
        },
    )
    assert CharacterStateService(tmp_path).render_from_state(
        story_state.load_state(tmp_path)
    )

    tracking = tmp_path / ".novelai" / "tracking"
    chars = (tracking / "character_state.md").read_text(encoding="utf-8")
    foreshadow = (tracking / "foreshadowing.md").read_text(encoding="utf-8")

    assert "第2章 遗迹" in chars
    assert ".md" not in chars
    assert "第2章 遗迹" in foreshadow
    assert "chapter_00002.md" not in foreshadow

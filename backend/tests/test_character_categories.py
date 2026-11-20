"""角色默认分类：由后端保证的不变量 —— 至少两条默认分类，且不出现同名重复。

钉的是曾经那个"老是出现重复的主要角色/次要角色"的 bug：
前端曾在**读数据的副作用**里补种默认分类，React StrictMode 的双挂载（以及当时
"切走即卸载"的面板重挂载）各补了一对，重复被永久写进 characters.json。
现在产地收归后端，读时自愈、写入侧同名幂等 —— 这组测试锁的就是这两条。
"""

import asyncio

import pytest

from app.api.endpoints import characters_new as api
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import Character, CharacterCategory


@pytest.fixture
def project(tmp_path, monkeypatch):
    from app.services.project.project_context import project_context

    WorldBibleManager.clear_cache()
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    yield tmp_path
    WorldBibleManager.clear_cache()


def call(coro):
    return asyncio.run(coro)


def _names(path):
    wb = WorldBibleManager.get_instance(path)
    return [c.name for c in sorted(wb.characters.categories, key=lambda c: c.order)]


def _seed_categories(path, categories, characters=()):
    wb = WorldBibleManager.get_instance(path)
    wb.characters.categories = list(categories)
    wb.characters.characters.extend(characters)
    wb.save_module("characters")


# ==================== 补种：没有分类时由后端给出默认两条 ====================


def test_empty_project_is_seeded_with_two_defaults_on_first_read(project):
    data = call(api.list_categories()).data

    assert [c["name"] for c in data] == ["主要角色", "次要角色"]

    # 已经落盘：换一个管理器实例（清缓存）再读，还是那两条，不是每次现造
    WorldBibleManager.clear_cache()
    assert _names(project) == ["主要角色", "次要角色"]


def test_reading_again_is_a_no_op(project):
    first = call(api.list_categories()).data
    second = call(api.list_categories()).data

    assert [c["id"] for c in second] == [c["id"] for c in first], (
        "第二次读不该再补一份（幂等）—— 这正是 StrictMode 双挂载下曾经翻倍的地方"
    )
    assert len(_names(project)) == 2


# ==================== 自愈：同名重复被合并，角色改挂到保留的那条 ====================


def test_same_name_duplicates_are_merged_and_characters_repointed(project):
    _seed_categories(
        project,
        [
            CharacterCategory(id="cat_a", name="主要角色", order=1),
            CharacterCategory(id="cat_b", name="主要角色", order=2),
            CharacterCategory(id="cat_c", name="次要角色", order=3),
        ],
        [Character(id="char_1", name="陆沉", category_id="cat_b")],
    )

    data = call(api.list_categories()).data

    assert [(c["id"], c["name"]) for c in data] == [("cat_a", "主要角色"), ("cat_c", "次要角色")], (
        "同名只留最早的一条（cat_a）"
    )
    wb = WorldBibleManager.get_instance(project)
    assert wb.characters.characters[0].category_id == "cat_a", (
        "挂在被丢弃 id 上的角色要改挂到保留的那条，不能变成孤儿"
    )


def test_custom_categories_are_left_untouched(project):
    _seed_categories(
        project,
        [
            CharacterCategory(id="cat_x", name="反派", order=1),
            CharacterCategory(id="cat_y", name="路人", order=2),
        ],
    )

    data = call(api.list_categories()).data

    assert [c["name"] for c in data] == ["反派", "路人"], "已经有分类就不补默认、也不改名"


# ==================== 写入侧：同名创建设为幂等 ====================


def test_creating_a_same_name_category_returns_the_existing_one(project):
    call(api.list_categories())  # 先补出默认两条

    data = call(api.create_category(name="主要角色")).data

    assert data["id"] == "cat_default_1", "同名已存在时原样返回，不产生第二条"
    assert _names(project) == ["主要角色", "次要角色"]

"""json_edit_tool JSONPath 精准编辑测试

覆盖：
1. view：查看 JSONPath 匹配值
2. set：改值（原地更新）
3. add：加对象键 / 数组元素插入
4. remove：删除（逆序防索引偏移）
5. 路径安全：越界路径被拒绝
6. 写保护：派生索引、章节清单、项目外文件不许改（只可 view）
"""
import sys
import json
import asyncio

sys.path.insert(0, '.')

from app.tools.atomic import json_edit_tool
from app.tools.atomic.json_edit_tool import _json_edit_fn, _protected_write_reason


def _setup_project(tmp_path):
    """构造临时项目 + JSON 数据文件，并让工具指向它"""
    data_file = tmp_path / ".novelai" / "worldbuilding.json"
    data_file.parent.mkdir(parents=True)
    data_file.write_text(json.dumps({
        "world": {"magic": ["fire", "water"]},
        "users": [{"name": "A"}, {"name": "B"}],
    }, ensure_ascii=False), encoding="utf-8")
    return data_file


def _patch_project(monkeypatch, tmp_path):
    """让 json_edit_tool 模块内的 _get_project_path 指向临时目录"""
    monkeypatch.setattr(json_edit_tool, "_get_project_path", lambda: tmp_path)


def _run(fn, **kwargs):
    return asyncio.run(fn(**kwargs))


def test_view(monkeypatch, tmp_path):
    _setup_project(tmp_path)
    _patch_project(monkeypatch, tmp_path)

    r = _run(_json_edit_fn, operation="view", file_path=".novelai/worldbuilding.json",
             json_path="$.world.magic")
    assert r.success
    assert r.data["count"] == 1
    assert r.data["matches"][0] == ["fire", "water"]


def test_set(monkeypatch, tmp_path):
    data_file = _setup_project(tmp_path)
    _patch_project(monkeypatch, tmp_path)

    r = _run(_json_edit_fn, operation="set", file_path=".novelai/worldbuilding.json",
             json_path="$.world.magic[0]", value='"ice"')
    assert r.success
    loaded = json.loads(data_file.read_text(encoding="utf-8"))
    assert loaded["world"]["magic"] == ["ice", "water"]


def test_add_key_and_array_element(monkeypatch, tmp_path):
    data_file = _setup_project(tmp_path)
    _patch_project(monkeypatch, tmp_path)

    # 加对象键
    r = _run(_json_edit_fn, operation="add", file_path=".novelai/worldbuilding.json",
             json_path="$.newkey", value='{"level": 3}')
    assert r.success
    loaded = json.loads(data_file.read_text(encoding="utf-8"))
    assert loaded["newkey"] == {"level": 3}

    # 数组指定索引插入
    r = _run(_json_edit_fn, operation="add", file_path=".novelai/worldbuilding.json",
             json_path="$.users[1]", value='{"name": "C"}')
    assert r.success
    loaded = json.loads(data_file.read_text(encoding="utf-8"))
    assert [u["name"] for u in loaded["users"]] == ["A", "C", "B"]


def test_remove(monkeypatch, tmp_path):
    data_file = _setup_project(tmp_path)
    _patch_project(monkeypatch, tmp_path)

    r = _run(_json_edit_fn, operation="remove", file_path=".novelai/worldbuilding.json",
             json_path="$.world.magic[0]")
    assert r.success
    loaded = json.loads(data_file.read_text(encoding="utf-8"))
    assert loaded["world"]["magic"] == ["water"]


def test_no_match_returns_error(monkeypatch, tmp_path):
    _setup_project(tmp_path)
    _patch_project(monkeypatch, tmp_path)

    r = _run(_json_edit_fn, operation="set", file_path=".novelai/worldbuilding.json",
             json_path="$.not_exists", value="1")
    assert not r.success
    assert r.error_code == "NOT_FOUND"


# ==================== 写保护：派生工件与清单不可直接编辑 ====================


def _write_protected_targets(tmp_path):
    """造出两类"看着能改、其实绝不能改"的文件，返回它们的相对路径"""
    from app.services.summary.storage_config import StorageConfig

    l1 = StorageConfig.get_l1_index_file(tmp_path, "chapter_00001")
    l1.parent.mkdir(parents=True, exist_ok=True)
    l1.write_text(json.dumps({"metadata": {"chapter_title": "开局"}}), encoding="utf-8")

    manifest = StorageConfig.get_chapters_manifest_path(tmp_path)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"chapters": [{"chapter_no": 1}]}), encoding="utf-8")

    return l1.relative_to(tmp_path).as_posix(), manifest.relative_to(tmp_path).as_posix()


def test_derived_index_is_read_only(monkeypatch, tmp_path):
    """派生索引被直接改写，会在下一次重建时被静默吃掉——必须当场拒绝"""
    _setup_project(tmp_path)
    _patch_project(monkeypatch, tmp_path)
    l1_rel, _ = _write_protected_targets(tmp_path)
    before = (tmp_path / l1_rel).read_text(encoding="utf-8")

    r = _run(_json_edit_fn, operation="set", file_path=l1_rel,
             json_path="$.metadata.chapter_title", value='"偷改"')

    assert not r.success
    assert "派生索引" in r.error
    assert (tmp_path / l1_rel).read_text(encoding="utf-8") == before


def test_chapters_manifest_is_read_only(monkeypatch, tmp_path):
    """绕过 ChapterManifest 写清单可以把已用过的编号塞回去，身份前提就破了"""
    _setup_project(tmp_path)
    _patch_project(monkeypatch, tmp_path)
    _, manifest_rel = _write_protected_targets(tmp_path)
    before = (tmp_path / manifest_rel).read_text(encoding="utf-8")

    r = _run(_json_edit_fn, operation="set", file_path=manifest_rel,
             json_path="$.chapters[0].chapter_no", value="99")

    assert not r.success
    assert "chapters.json" in r.error
    assert (tmp_path / manifest_rel).read_text(encoding="utf-8") == before


def test_protected_files_are_still_viewable(monkeypatch, tmp_path):
    """拒绝的是"改"，不是"看"——排查问题时正需要读这两类文件"""
    _setup_project(tmp_path)
    _patch_project(monkeypatch, tmp_path)
    l1_rel, manifest_rel = _write_protected_targets(tmp_path)

    assert _run(_json_edit_fn, operation="view", file_path=l1_rel).success
    assert _run(_json_edit_fn, operation="view", file_path=manifest_rel).success


def test_files_outside_project_are_read_only(tmp_path):
    """refs/rules 走的是同一套路径解析：项目外的文件只读。
    写进去改的是所有作品共用的内置知识库，而且在安装目录里，用户无从恢复。"""
    inside = tmp_path / ".novelai" / "config" / "project.json"
    outside = tmp_path.parent / "elsewhere.json"

    assert _protected_write_reason(outside, tmp_path) is not None
    assert _protected_write_reason(inside, tmp_path) is None


def test_unprotected_config_still_writable(monkeypatch, tmp_path):
    """判据不能宽到把正常配置也一起锁死"""
    _setup_project(tmp_path)
    _patch_project(monkeypatch, tmp_path)

    r = _run(_json_edit_fn, operation="set", file_path=".novelai/worldbuilding.json",
             json_path="$.world.magic[1]", value='"storm"')
    assert r.success


if __name__ == "__main__":
    import tempfile
    from pathlib import Path
    import types
    for name, fn in [
        ("test_view", test_view), ("test_set", test_set),
        ("test_add_key_and_array_element", test_add_key_and_array_element),
        ("test_remove", test_remove),
        ("test_no_match_returns_error", test_no_match_returns_error),
    ]:
        with tempfile.TemporaryDirectory() as td:
            try:
                fn(types.SimpleNamespace(setattr=lambda m, a, v: setattr(m, a, v)), Path(td))
                print(f"✅ {name}")
            except AssertionError as e:
                print(f"❌ {name}: {e}")


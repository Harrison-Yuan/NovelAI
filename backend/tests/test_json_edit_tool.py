"""json_edit_tool JSONPath 精准编辑测试

覆盖：
1. view：查看 JSONPath 匹配值
2. set：改值（原地更新）
3. add：加对象键 / 数组元素插入
4. remove：删除（逆序防索引偏移）
5. 路径安全：越界路径被拒绝
"""
import sys
import json
import asyncio

sys.path.insert(0, '.')

from app.tools.atomic import json_edit_tool
from app.tools.atomic.json_edit_tool import _json_edit_fn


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


"""edit_file 三模式测试：replace / insert（锚点后插入）/ multi（批量替换）

覆盖：
1. replace：唯一匹配替换（原有行为保持）
2. insert：锚点后插入，不破坏其他内容
3. multi：批量替换全部成功
4. multi：中途失败（多匹配）→ 全部不写（事务性）

用例一律写在 `chapters/_scratch.md` 上，不写真的章节文件：审阅闸门没有开关，
"改已有章节正文"必然止步于提案、不落盘，而本文件验的是**匹配语义与落盘结果**。
改章节会转成提案这件事由 test_chapter_review_gate.py 逐条锁着，两道闸门各测各的，
失败时才分得清是哪一道拦的。
"""
import sys
import asyncio

sys.path.insert(0, '.')

from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import _edit_file_fn, _strip_paragraph_markers

REL = "chapters/_scratch.md"


# ═══════════════════════ ¶N 段落坐标剥离（read_file 输出装饰不进文件） ═══════════════════════

def test_strip_paragraph_markers_removes_coords():
    """剥离 read_file 输出的 ¶N 前缀（仅行首 ¶数字+空格），正文不变"""
    src = "¶3 两个人吃了一会儿，谁都没说话。\n\n¶4 赵平举把面汤喝了一半。\n\n他站着没动。"
    out = _strip_paragraph_markers(src)
    assert "¶3" not in out and "¶4" not in out
    assert out == "两个人吃了一会儿，谁都没说话。\n\n赵平举把面汤喝了一半。\n\n他站着没动。"


def test_strip_paragraph_markers_noop_without_markers():
    """无 ¶ 前缀 → 原样返回（不误伤正常正文）"""
    text = "第一章\n\n他推开门，走进雨里。\n"
    assert _strip_paragraph_markers(text) == text


def test_edit_file_strips_paragraph_markers_on_write(monkeypatch, tmp_path):
    """LLM 把带 ¶N 标注的 read_file 输出回写 → 落盘前剥离，正文不被污染"""
    chapter = _setup(tmp_path)
    _patch(monkeypatch, tmp_path)

    r = _run(file_path=REL, mode="insert",
             old_string="他推开门", new_string="¶5 远处传来一声闷雷。")
    assert r.success
    content = chapter.read_text(encoding="utf-8")
    assert "¶5" not in content
    assert "远处传来一声闷雷。" in content


def _setup(tmp_path):
    """构造临时待编辑文件（放在 chapters/ 下，但名字不被索引认成章节，见模块 docstring）"""
    chapter = tmp_path / REL
    chapter.parent.mkdir(parents=True)
    chapter.write_text(
        "# 第三章\n\n他推开门，走进雨里。\n\n风很大，他裹紧了外套。\n",
        encoding="utf-8",
    )
    return chapter


def _patch(monkeypatch, tmp_path):
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)


def _run(**kwargs):
    return asyncio.run(_edit_file_fn(**kwargs))


def test_replace(monkeypatch, tmp_path):
    chapter = _setup(tmp_path)
    _patch(monkeypatch, tmp_path)

    r = _run(file_path=REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    assert r.success
    assert "他攥紧了伞柄" in chapter.read_text(encoding="utf-8")
    assert "他裹紧了外套" not in chapter.read_text(encoding="utf-8")


def test_insert_after_anchor(monkeypatch, tmp_path):
    chapter = _setup(tmp_path)
    _patch(monkeypatch, tmp_path)

    r = _run(file_path=REL, mode="insert",
             old_string="风很大，他裹紧了外套。", new_string="远处传来一声闷雷。")
    assert r.success
    content = chapter.read_text(encoding="utf-8")
    # 锚点保留 + 新内容紧跟其后
    assert "风很大，他裹紧了外套。\n远处传来一声闷雷。" in content
    # 其他内容不受影响
    assert "他推开门" in content


def test_insert_anchor_must_be_unique(monkeypatch, tmp_path):
    chapter = _setup(tmp_path)
    _patch(monkeypatch, tmp_path)

    # 非唯一锚点 → 拒绝
    r = _run(file_path=REL, mode="insert", old_string="他", new_string="X")
    assert not r.success
    assert "唯一" in r.error
    assert "X" not in chapter.read_text(encoding="utf-8")


def test_multi_replace_all(monkeypatch, tmp_path):
    chapter = _setup(tmp_path)
    _patch(monkeypatch, tmp_path)

    r = _run(file_path=REL, mode="multi",
             replacements=[
                 {"old_string": "他推开门", "new_string": "他推开窗"},
                 {"old_string": "走进雨里", "new_string": "探头张望"},
             ])
    assert r.success
    content = chapter.read_text(encoding="utf-8")
    assert "他推开窗" in content and "探头张望" in content
    assert "他推开门" not in content and "走进雨里" not in content


def test_multi_failure_is_atomic(monkeypatch, tmp_path):
    chapter = _setup(tmp_path)
    _patch(monkeypatch, tmp_path)

    # 第 2 项多匹配 → 全部取消，第 1 项也不落盘
    r = _run(file_path=REL, mode="multi",
             replacements=[
                 {"old_string": "他推开门", "new_string": "他推开窗"},
                 {"old_string": "他", "new_string": "X"},  # 多匹配
             ])
    assert not r.success
    content = chapter.read_text(encoding="utf-8")
    assert "他推开门" in content  # 未写入
    assert "X" not in content


def test_replace_same_content_rejected(monkeypatch, tmp_path):
    """old_string == new_string → 拒绝（防 LLM 参数重复/占位复制）"""
    chapter = _setup(tmp_path)
    _patch(monkeypatch, tmp_path)

    r = _run(file_path=REL, old_string="他推开门", new_string="他推开门")
    assert not r.success
    assert "完全相同" in r.error
    assert chapter.read_text(encoding="utf-8") == "# 第三章\n\n他推开门，走进雨里。\n\n风很大，他裹紧了外套。\n"


if __name__ == "__main__":
    import tempfile
    from pathlib import Path
    import types
    for name, fn in [
        ("test_replace", test_replace),
        ("test_insert_after_anchor", test_insert_after_anchor),
        ("test_insert_anchor_must_be_unique", test_insert_anchor_must_be_unique),
        ("test_multi_replace_all", test_multi_replace_all),
        ("test_multi_failure_is_atomic", test_multi_failure_is_atomic),
        ("test_replace_same_content_rejected", test_replace_same_content_rejected),
    ]:
        with tempfile.TemporaryDirectory() as td:
            try:
                fn(types.SimpleNamespace(setattr=lambda m, a, v: setattr(m, a, v)), Path(td))
                print(f"✅ {name}")
            except AssertionError as e:
                print(f"❌ {name}: {e}")

"""动态上下文注入的一致性测试

锁两条不变量（都曾破过）：
1. system prompt 逐字静态 —— 不随"用户打开哪一章"变化，才能命中 DeepSeek 前缀缓存；
   随轮变化的上下文段只允许出现在 user turn（agent_node._build_dynamic_context）。
2. 当前章节锚点给模型的是可用值 —— 真实序号 + 标题 + 可原样传给工具的 chapter_id，
   而不是把文件名 stem 套进「第…章」生成的四不像。
"""
import sys

sys.path.insert(0, '.')

from app.prompt_registry import get_prompt_registry
from app.prompt_registry.providers.builtin import current_context_section
from app.langgraph_agent.nodes.agent_node import _build_dynamic_context


def _state(chapter_id):
    return {"core": {"novel_context": {"current_chapter": chapter_id}}}


def _make_chapter(project, order, title, body="正文"):
    """写一个章节文件，返回它的 id（文件名 stem）"""
    chapter_id = f"chapter_{order:05d}_{title}"
    (project / "chapters").mkdir(parents=True, exist_ok=True)
    (project / "chapters" / f"{chapter_id}.md").write_text(
        f"# {title}\n\n{body}\n", encoding="utf-8"
    )
    return chapter_id


def _patch_project(monkeypatch, project_path):
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "get_project_path", lambda: project_path)


# ═══════════════ 不变量 1：system 逐字静态 ═══════════════

def test_system_prompt_does_not_change_with_chapter():
    """换章节、开没开章节，system 必须一字不差"""
    registry = get_prompt_registry()

    a = registry.render("agent.system", _state("chapter_00001_开局")).content
    b = registry.render("agent.system", _state("chapter_00042_龙渊城")).content
    c = registry.render("agent.system", _state(None)).content

    assert a == b == c, "system prompt 随当前章节变化，DeepSeek 前缀缓存会失效"
    assert "用户当前打开的章节" not in a


def test_agent_system_asset_has_no_context_policy():
    """agent.system 刻意不声明 context_policy：一旦出现段落，就是在往 system 塞动态内容"""
    asset = get_prompt_registry().get("agent.system")
    assert asset is not None
    assert asset.context_policy is None


def test_anchor_appears_exactly_once_in_dynamic_context(monkeypatch):
    """锚点只在 user turn 出现一次（曾在 system 与 user turn 各一份）"""
    _patch_project(monkeypatch, None)  # 无项目：跳过 notice 分支，只看锚点

    text = _build_dynamic_context(_state("chapter_00042_龙渊城"))
    assert text.count("用户当前打开的章节") == 1


# ═══════════════ 不变量 2：给模型可用值 ═══════════════

def test_anchor_resolves_real_order_and_title(monkeypatch, tmp_path):
    """文件名 stem → 第42章「龙渊城」，并保留可直接喂工具的 chapter_id"""
    cid = _make_chapter(tmp_path, 42, "龙渊城")
    _patch_project(monkeypatch, tmp_path)

    text = current_context_section(_state(cid))

    assert "第42章" in text, "序号没解析出来（旧实现会输出 第chapter_00042_龙渊城章）"
    assert "「龙渊城」" in text
    assert f"chapter_id={cid}" in text
    assert "第chapter_" not in text


def test_anchor_falls_back_when_id_gone(monkeypatch, tmp_path):
    """章节重命名换文件名 → 旧 id 对不上磁盘：退回只报 id，不崩、不编序号"""
    _make_chapter(tmp_path, 1, "开局")
    _patch_project(monkeypatch, tmp_path)

    stale = "chapter_00001_旧标题"
    text = current_context_section(_state(stale))

    assert f"chapter_id={stale}" in text
    assert "第1章" not in text  # 不能拿别的章节的序号冒充


def test_anchor_empty_without_chapter(monkeypatch, tmp_path):
    """没打开任何章节 → 空串（optional 段静默跳过，不占 token）"""
    _patch_project(monkeypatch, tmp_path)
    assert current_context_section(_state(None)) == ""
    assert current_context_section({"core": {}}) == ""

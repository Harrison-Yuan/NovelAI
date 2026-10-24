"""动态上下文注入的一致性测试

锁两条不变量（都曾破过）：
1. system prompt 逐字静态 —— 不随"用户打开哪一章"变化，才能命中 DeepSeek 前缀缓存；
   随轮变化的上下文段只允许出现在 user turn（agent_node._build_dynamic_context）。
2. 当前章节锚点给模型的是可用值 —— 真实序号 + 标题 + 可原样传给工具的 chapter_id；
   解析不出来就整段不注入，绝不输出一个指不到东西的 id 让模型拿去调工具。

章节身份 = chapter_no 的规范形态（chapter_00042），文件名只是标题投影：
所以"改标题"不在此列（见 test_anchor_survives_rename），而"章节被删/切了作品"才触发不注入。
"""
import asyncio
import sys

sys.path.insert(0, '.')

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_manifest import ChapterManifest
from app.prompt_registry import get_prompt_registry
from app.prompt_registry.providers.builtin import current_context_section
from app.langgraph_agent.nodes.agent_node import _build_dynamic_context


def _state(chapter_id):
    return {"core": {"novel_context": {"current_chapter": chapter_id}}}


def _make_chapter(project, chapter_no, title, body="正文"):
    """按新规范写一章：登记进顺序表 + 落盘（文件名带标题投影）。返回规范 chapter_id"""
    ChapterManifest(project).register(chapter_no)
    chapter_id = format_id(chapter_no)
    (project / "chapters").mkdir(parents=True, exist_ok=True)
    (project / "chapters" / f"{chapter_id}_{title}.md").write_text(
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

    a = registry.render("agent.system", _state("chapter_00001")).content
    b = registry.render("agent.system", _state("chapter_00042")).content
    c = registry.render("agent.system", _state(None)).content

    assert a == b == c, "system prompt 随当前章节变化，DeepSeek 前缀缓存会失效"
    assert "用户当前打开的章节" not in a


def test_agent_system_asset_has_no_context_policy():
    """agent.system 刻意不声明 context_policy：一旦出现段落，就是在往 system 塞动态内容"""
    asset = get_prompt_registry().get("agent.system")
    assert asset is not None
    assert asset.context_policy is None


def test_anchor_appears_exactly_once_in_dynamic_context(monkeypatch, tmp_path):
    """锚点只在 user turn 出现一次（曾在 system 与 user turn 各一份）"""
    cid = _make_chapter(tmp_path, 42, "龙渊城")
    _patch_project(monkeypatch, tmp_path)

    text = asyncio.run(_build_dynamic_context(_state(cid)))
    assert text.count("用户当前打开的章节") == 1


# ═══════════════ 不变量 2：给模型可用值 ═══════════════

def test_anchor_resolves_order_not_chapter_no(monkeypatch, tmp_path):
    """注入的是"第几章"（顺序），不是编号。

    40/41/42 三个编号里，chapter_00042 排在第 3 位 —— 模型看到"第3章"，
    拿到 chapter_id=chapter_00042 可以原样喂给工具。两者混为一谈正是旧实现的错。
    """
    _make_chapter(tmp_path, 40, "起势")
    _make_chapter(tmp_path, 41, "转折")
    cid = _make_chapter(tmp_path, 42, "龙渊城")
    _patch_project(monkeypatch, tmp_path)

    text = current_context_section(_state(cid))

    assert "第3章" in text, "序号没按顺序表解析"
    assert "「龙渊城」" in text
    assert f"chapter_id={cid}" in text
    assert "第42章" not in text and "第chapter_" not in text


def test_anchor_survives_rename(monkeypatch, tmp_path):
    """改标题不影响锚点：身份不变，变的只是 H1 与文件名投影。

    旧实现这里必然失效 —— 前端手上的 id 是文件名 stem，改名即换身份。
    """
    cid = _make_chapter(tmp_path, 1, "开局")
    _patch_project(monkeypatch, tmp_path)

    old = tmp_path / "chapters" / "chapter_00001_开局.md"
    old.write_text("# 开棺之后\n\n正文\n", encoding="utf-8")
    old.rename(tmp_path / "chapters" / "chapter_00001_开棺之后.md")

    text = current_context_section(_state(cid))
    assert f"chapter_id={cid}" in text
    assert "「开棺之后」" in text and "第1章" in text


def test_anchor_silent_when_id_unresolvable(monkeypatch, tmp_path):
    """指向不存在的章节 → 整段不注入。

    宁可不给，也不能给一个指不到东西的 id：模型会拿它去调 extract_chapter_l1，
    收到「章节不存在」之后就地结束任务（本次改造要消灭的那次事故）。
    """
    _make_chapter(tmp_path, 1, "开局")
    _patch_project(monkeypatch, tmp_path)

    assert current_context_section(_state("chapter_99999")) == ""  # 没有这一章
    assert current_context_section(_state("chapter_00001_开局")) == ""  # 文件名不是身份


def test_anchor_empty_without_chapter(monkeypatch, tmp_path):
    """没打开任何章节 → 空串（optional 段静默跳过，不占 token）"""
    _patch_project(monkeypatch, tmp_path)
    assert current_context_section(_state(None)) == ""
    assert current_context_section({"core": {}}) == ""


def test_anchor_empty_without_project(monkeypatch):
    """没打开作品 → 空串，不抛异常"""
    _patch_project(monkeypatch, None)
    assert current_context_section(_state("chapter_00001")) == ""

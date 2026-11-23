"""结果不完整时，必须自我申报 —— 而且申报的方式要经得起追问。

2026-09-04 排查 spill 时发现的连带来问题：一条工具结果在进历史前被**三处**各自砍一刀，
只有最后一刀会告知模型。

| 位置 | 旧做法 | 模型看到的 |
|---|---|---|
| `tool_runner` 渲染 | 写死 `matches[:20]` / `results[:10]` | 消息说"在 50 处找到"，明细只有 20 条，**一个字都没提只列了 20 条** |
| `grep` 工具 | `max_matches` 默认 50，凑满就 break | "在 50 处找到匹配" —— 读起来像"全书共 50 处" |
| `search_chapters` | `limit` 默认 5，凑满就 break | "正文含「q」的章节：5 章" —— 同上，而且 `limit=0` 时会返回"没有任何一章包含" |

渲染层那一刀最糟：它比工具自己声明的边界收得还早，于是**后面 30 条连落盘的机会都没有**
——`bound_tool_result` 拿到的已经是砍过的文本，它能救的是"送进模型的这段"，救不了
"上游根本没渲染的那段"。这等于让 spill 那一层对最常见的列表型结果彻底失效。

所以这里的处理是：渲染层不再砍第二刀（体积由 `bound_tool_result` 一处收口，那一处可恢复），
工具层的上限则各自如实申报。申报必须**精确**：`limit=3` 而全书只有 12 章命中 1 章时，
说"还没扫完"就是假的 —— 所以那个信号由扫描者给出，不由调用方拿 `len(results) == limit` 猜。
"""

import ast
import asyncio
from pathlib import Path

import pytest

from app.langgraph_agent.tool_runner import execute_tool
from app.novel_services.query.chapter_search import ChapterSearchService
from app.services.chapter.chapter_store import ChapterStore
from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import _grep_fn
from app.tools.base import (
    Tool,
    ToolParameter,
    ParameterType,
    ok,
    ToolCategory,
    RiskLevel,
)
from app.tools.knowledge import search_tools
from app.tools.registry import get_tool_registry

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一部有 6 章、每章都含「戒指」的作品，三条读路径都指向它。"""
    from app.services.project.project_context import project_context

    (tmp_path / "chapters").mkdir(parents=True)
    store = ChapterStore(tmp_path)
    for i in range(1, 7):
        store.create(f"第{i}章", f"这一章里有一枚戒指，第{i}次出现。")

    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    return tmp_path


# ═════════════════════ 渲染层：不再砍第二刀 ═════════════════════

@pytest.fixture
def demo_tool(monkeypatch):
    """注册一个只回列表的合成工具（只为测渲染，不参与任何真实语义）。"""
    from app.tools.skills import get_skill_manager

    registry = get_tool_registry()

    async def _many_matches(count: int = 35):
        items = [{"file": f"chapters/chapter_{i:05d}.md", "line": i, "content": f"内容{i}"}
                 for i in range(count)]
        return ok(data={"matches": items, "count": len(items)}, message=f"在 {len(items)} 处找到")

    async def _many_results(count: int = 12):
        items = [{"text": f"片段{i}"} for i in range(count)]
        return ok(data={"results": items, "total": len(items)}, message=f"命中 {len(items)} 章")

    # count 必须在 parameters 里声明：registry 的 validate_and_coerce 会丢掉未声明的参数，
    # 不声明的话调用方传什么都落到默认值上，测试就成了"永远只测 35 条"。
    _count = ToolParameter(
        name="count", type=ParameterType.INTEGER, description="生成多少条", required=False
    )
    tools = [
        Tool(name="_probe_matches", description="测渲染", function=_many_matches,
             parameters=[_count], category=ToolCategory.READ, risk_level=RiskLevel.LOW),
        Tool(name="_probe_results", description="测渲染", function=_many_results,
             parameters=[_count], category=ToolCategory.SEARCH, risk_level=RiskLevel.LOW),
    ]
    for t in tools:
        registry._tools[t.name] = t
    monkeypatch.setattr(get_skill_manager(), "is_tool_enabled", lambda name: True)
    yield
    for t in tools:
        registry._tools.pop(t.name, None)


class TestRendererNoSecondCut:
    def test_all_matches_reach_the_model(self, demo_tool):
        """35 条 matches 必须一条不落地进到那段文本里。

        旧实现在这里写死 [:20]：模型看到"在 35 处找到"却只数得出 20 条，
        而它无论如何也拿不回剩下的 15 条 —— 工具重复调用不会改变渲染上限。
        """
        text = _run(execute_tool("_probe_matches", {"count": 35}))
        for i in range(35):
            assert f"内容{i}" in text, f"第 {i} 条被渲染层静默丢弃"
        assert text.count("chapters/chapter_") == 35

    def test_all_results_reach_the_model(self, demo_tool):
        text = _run(execute_tool("_probe_results", {"count": 12}))
        for i in range(12):
            assert f"片段{i}" in text

    def test_a_big_list_is_bounded_downstream_not_silently(self, demo_tool, tmp_path):
        """整条渲染之后，超体积由 bound_tool_result 收口 —— 而那一刀**可恢复**。

        这条测的是两层的接缝。旧做法是渲染层先砍到 20 条，收口层于是从来没机会看到
        这些列表型结果，spill 对它们形同虚设。
        """
        from app.langgraph_agent.message_compactor import (
            TOOL_RESULT_INLINE_CHARS,
            bound_tool_result,
        )

        text = _run(execute_tool("_probe_matches", {"count": 900}))
        assert len(text) > TOOL_RESULT_INLINE_CHARS, "夹具要够长，否则这条测不到接缝"
        assert "内容0" in text and "内容899" in text, "渲染层必须整条交下去"

        out = bound_tool_result(tmp_path, "_probe_matches", text)
        assert len(out) <= TOOL_RESULT_INLINE_CHARS
        assert "内容450" not in out, "中段不该还赖在 inline 里"
        rel = out.split("本次输出全文已存到 ", 1)[1].split("，", 1)[0]
        assert (tmp_path / rel).read_text(encoding="utf-8") == text, "中段必须能从盘上读回"


class TestGrepDisclosesItsOwnCap:
    def _grep_all(self, book, **kw):
        return _run(_grep_fn(pattern="戒指", path=".", **kw))

    def test_hitting_max_matches_is_stated_in_the_message(self, book):
        res = self._grep_all(book, max_matches=3)
        assert res.success
        assert res.data["count"] == 3
        msg = res.message
        assert "上限" in msg and "没" in msg, msg
        assert "不是全部" in msg, "只报数字不报口径，模型会把'收集到 3 条'读成'全书只有 3 处'"

    def test_no_cap_note_when_the_scan_ran_to_completion(self, book):
        res = self._grep_all(book, max_matches=50)
        assert res.success
        assert res.data["count"] == 6
        assert "上限" not in res.message, "扫完了还自曝'不完整'，是在教模型不信任正确的结果"

    @pytest.mark.parametrize("bad", [0, -5])
    def test_non_positive_max_matches_is_rejected(self, book, bad):
        """旧行为：0 会让循环在第一条命中上 break，返回 1 条 + success=True。"""
        res = self._grep_all(book, max_matches=bad)
        assert not res.success
        assert "max_matches" in res.error


class TestSearchChaptersDisclosesItsOwnCap:
    def test_stopping_early_says_so(self, book):
        res = _run(search_tools.search_chapters(query="戒指", limit=2))
        assert res.success
        assert "后面的章节没有翻开过" in res.message
        assert "不是全书的完整命中数" in res.message

    def test_completed_scan_carries_no_caveat(self, book):
        res = _run(search_tools.search_chapters(query="戒指", limit=99))
        assert res.success
        assert "翻开过" not in res.message
        assert "6 章" in res.message

    def test_absent_word_after_a_full_scan_is_a_real_negative(self, book):
        """整本翻完确实没有 ⇒ 允许断言"没有"，但不得夹带"没扫完"的自白。"""
        res = _run(search_tools.search_chapters(query="飞船", limit=99))
        assert res.success
        assert "没有任何一章的正文包含" in res.message
        assert "翻开过" not in res.message

    @pytest.mark.parametrize("bad", [0, -3])
    def test_non_positive_limit_is_rejected(self, book, bad):
        """旧行为：limit=0 在第一章节就 break ⇒ 空列表 ⇒ "没有任何一章包含「戒指」"。

        那是对着 6 章明明都写着「戒指」的书，说出的一句斩钉截铁的假话。
        """
        res = _run(search_tools.search_chapters(query="戒指", limit=bad))
        assert not res.success
        assert "limit" in res.error
        assert "没有任何一章" not in (res.error or "")

    def test_data_gains_no_new_keys(self, book):
        """申报走 message，不往接口 data 里塞东西（接口数据只留调用方要用的）。"""
        res = _run(search_tools.search_chapters(query="戒指", limit=2))
        assert set(res.data) == {"results", "total"}


class TestServiceSignalIsExact:
    def test_truncated_is_not_inferred_from_the_count(self, book):
        """limit=99 而全书只有 6 章 ⇒ 没撞上限 ⇒ 不许自报"还没扫完"。"""
        outcome = _run(ChapterSearchService(book).search_chapters("戒指", limit=99))
        assert outcome["truncated"] is False

    def test_no_hit_after_a_full_scan_is_not_truncated(self, book):
        outcome = _run(ChapterSearchService(book).search_chapters("飞船", limit=5))
        assert outcome["results"] == []
        assert outcome["truncated"] is False


class TestNoDeadSummaryAssignment:
    def test_result_summary_is_not_recomputed_then_discarded(self):
        """`result_summary = _format_result_summary(result_text)` 曾在每次工具调用后
        白算一次（下游两处各自重算）。留着它不只是浪费：它读起来像"摘要取自收口前的全文"，
        而实际推送的是收口后的那段 —— 一个误导性的死赋值比没有更糟。
        """
        src = (BACKEND_ROOT / "app/langgraph_agent/nodes/agent_node.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        assigned = {
            t.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            for t in node.targets
            if isinstance(t, ast.Name)
        }
        assert "result_summary" not in assigned
        assert src.count("_format_result_summary(result_text)") >= 1

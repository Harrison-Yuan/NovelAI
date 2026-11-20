"""理解构建主链**真的跑得通**吗（§6.5 T3 缺的那层覆盖）。

调度器测试把 `run_build` 整个换成桩（它验"何时跑几轮"，职责没错），
Ln 的两个测试验的是对账与覆盖度——于是 `GlobalIndexBuilder.build_complete_index`
这条真实执行链**一次也没有被任何测试走过**。第一个真实用户打开作品时它才第一次执行，
并且当场死在第一行：`await self.extractor.initialize()`——那个方法在 44acadd92
（图谱改成 L1 的现算投影、拆 KuzuDB）就随客户端一起删了，调用点却留在那儿。

拆副本时漏掉调用点，是这一类事故的标准形状；判据测试抓不到它，因为这里没有判据，
只有"这条链通不通"。所以这个文件不测判据，只把链跑一遍：

1. 一轮真实构建（模型给桩）从 open 走到 completed，L1 落在盘上；
2. 稳态再走一轮：全部命中新鲜度 → **一次模型都不叫**（这是 T3 的省钱承诺，
   它此前只在对账层被钉过，构建层没钉）。
"""

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.services.chapter.chapter_store import ChapterStore
from app.services.summary import understanding
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.storage_config import StorageConfig

WORK = "testwork"
BODY = "他推开门，走进雨里。\n\n石棺内侧刻着一行不该存在的字。"

# 一份"模型正常交付"的 L1 响应（与 test_l1_relation_pipeline 同一形状）
L1_PAYLOAD = {
    "events": [
        {"id": "evt_001", "summary": "季杳带裴照求医", "type": "Setup",
         "participants": ["季杳", "裴照"]},
    ],
    "entities": [
        {"name": "季杳", "type": "Person", "description": "主角"},
    ],
    "relations": [
        {"source": "季杳", "target": "裴照", "type": "帮助",
         "event_id": "evt_001", "sentiment": 0.8},
    ],
    "summary": {"core_conflict": "身份与追查", "plot_flow": "求医", "keywords": ["矿道"]},
    "open_loops": [{"id": "loop_001", "desc": "表B是什么"}],
    "conflicts": [],
    "concepts": [],
}


class _CountingLLM:
    """只记账的桩：叫了几次一目了然（稳态那一条就靠它验"零调用"）。"""

    def __init__(self, payload):
        self.calls = 0
        self._payload = json.dumps(payload, ensure_ascii=False)

    async def chat(self, **kwargs):
        self.calls += 1
        return SimpleNamespace(
            content=self._payload, tokens_used=50, prompt_tokens=30, completion_tokens=20,
        )


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一部有一章正文的作品，work_id 固定，模型换成计数器。"""
    from app.services.project.project_manager import ProjectManager

    ChapterStore(tmp_path).create("第一章 开棺", BODY)
    monkeypatch.setattr(
        ProjectManager, "get_work_id", classmethod(lambda cls, path: WORK), raising=False
    )
    stub = _CountingLLM(L1_PAYLOAD)
    monkeypatch.setattr("app.llm.factory.get_llm_provider", lambda model=None: stub)
    return {"path": tmp_path, "llm": stub}


def _run_build(path):
    asyncio.run(understanding.run_build(path))
    return understanding.build_progress.get(WORK, {})


def test_the_build_chain_actually_runs(book):
    """一次真跑：不是"判据算得对"，是"这条链从第一行走到最后一行"。

    `status` 必须是 completed——run_build 把所有异常吞成 failed + error，
    只看"没抛异常"会放过任何一步的 AttributeError，正是这次事故漏掉的东西。
    """
    state = _run_build(book["path"])

    assert state.get("error") is None or state["error"] == "", f"构建里抛了：{state}"
    assert state.get("status") == "completed", f"这一轮没有走完：{state}"
    assert book["llm"].calls >= 1, "一章都没提取，completed 是空的"

    stored = L1IndexStore(book["path"]).get_l1("chapter_00001")
    assert stored and stored["metadata"]["chapter_id"] == "chapter_00001"


def test_the_steady_state_build_calls_the_model_zero_times(book):
    """稳态那一轮必须是纯读：T3 的承诺"调度得勤也不心疼，贵的只有差集"。

    走的是构建层的"全部已索引"分支（与增量提取完全不同的代码），
    这一支同样从没被任何测试执行过。两个数都要钉：模型零调用，
    而且汇总里"本轮重新提取"必须诚实报 0——它一旦不是 0，说明对账被绕过、
    每章都白走了一遍提取器（下面那条改正文的测试是它的另一半）。
    """
    _run_build(book["path"])
    book["llm"].calls = 0

    state = _run_build(book["path"])

    assert state.get("status") == "completed", f"稳态这一轮没走完：{state}"
    assert book["llm"].calls == 0, (
        f"正文一个字没变，模型却被叫了 {book['llm'].calls} 次 —— 稳态不再是纯读，"
        "调度每开一次书就烧一遍 tokens"
    )
    stats = state["stats"]
    assert stats["l1_extracted"] == 0, f"稳态却在重新提取：{stats}"
    assert stats["l1_total"] == 1, f"盘上明明有一个 L1，汇总却说没有：{stats}"


def test_edited_body_gets_re_extracted_by_the_next_round(book):
    """作者改了正文 → 下一轮必须真的重提那一章（增量对账的另一半方向）。

    少了这条，"稳态零调用"可以由"永远不调用"达成：对账判据恒 False 也是一样的绿。
    """
    _run_build(book["path"])
    ChapterStore(book["path"]).save_content(1, "他推开门。\n\n棺盖上贴着一枚崭新的封条。")
    book["llm"].calls = 0

    state = _run_build(book["path"])

    assert state.get("status") == "completed", f"这一轮没走完：{state}"
    assert book["llm"].calls >= 1, "正文换了字，理解却还是旧的——对账没起作用"
    assert state["stats"]["l1_extracted"] == 1, f"该重提的不止一章或一章没提：{state['stats']}"
    assert "l1_count" not in state["stats"], (
        "`l1_count` 又回来了：这名字在端点那边是「已索引章节数」，"
        "在构建器这边曾是「本轮新提取数」——同一个词两处各说各话"
    )


def test_the_ln_layer_is_reconciled_by_the_same_chain(tmp_path, monkeypatch):
    """两章以上的书：同一条链要把 Ln 那一层也补齐（Phase 2 此前从没被走过一步）。"""
    from app.services.project.project_manager import ProjectManager

    for title in ["第一章", "第二章"]:
        ChapterStore(tmp_path).create(title, BODY)
    monkeypatch.setattr(
        ProjectManager, "get_work_id", classmethod(lambda cls, path: WORK), raising=False
    )
    stub = _CountingLLM(L1_PAYLOAD)
    monkeypatch.setattr("app.llm.factory.get_llm_provider", lambda model=None: stub)

    state = _run_build(tmp_path)

    assert state.get("status") == "completed", f"这一轮没有走完：{state}"
    tree_dir = StorageConfig.get_ln_index_dir(tmp_path)
    # 单元落在按层分的子目录里（ln_index/L2/L2_xxxx.json），顶层只有 layers_summary
    units = [p for p in tree_dir.rglob("*.json") if p.parent != tree_dir] if tree_dir.exists() else []
    assert units, "两章的书在盘上没有 L2 单元——Phase 2 走完却什么都没留下"
    assert state["stats"]["l1_total"] == 2, f"喂给 Ln 的 L1 不全：{state['stats']}"

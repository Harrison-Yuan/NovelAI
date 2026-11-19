"""「章节写入 → 索引跟上」这条边必须有测试走过（L0-7）。

为什么单独立一个文件：这条边曾在**产物态每次调用必然抛 TypeError**（调用方给的形参名
与 `UnifiedIndexExtractor.extract_chapter_l1` 的签名不一致），而被 `except Exception`
收成一行 warning ⇒ 作者写完一章，账本、图谱、圣经候选全都"看起来在跑"，实际永远少了这一章。

原有的两处测试都照不出它，形状各不相同：
· `test_downstream_chapter_keys.py` 直接调 extractor（签名对得上，绕过了调用方）；
· `test_understanding_scheduler.py` 把 `refresh_chapter_index` 整个 monkeypatch 掉
  （**把被测的那条边替换掉了**）。
⇒ 这里跑的是真实的一条边：`refresh_chapter_index` → `_ensure_l1` → 真 extractor → 真 L1 落盘，
只 stub 最外层的 LLM 客户端（网络与账单不在这一条判据的射程内）。
按本项目的判据：**没有测试走过的链，就等于没有那条链**。
"""

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from app.llm.base import LLMResponse
from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_store import ChapterStore
from app.services.summary.storage_config import StorageConfig

# 一份能让 `L1ExtractionResult` 校验通过的模型输出（events 至少 1 个、summary.plot_flow ≥10 字）
L1_JSON = json.dumps(
    {
        "events": [
            {
                "id": "evt_001",
                "summary": "陆沉入宗当夜发现宗门在隐瞒旧案",
                "type": "Setup",
                "participants": ["陆沉"],
                "importance": 7,
            }
        ],
        "summary": {"plot_flow": "陆沉入宗，当夜翻出旧案卷宗，察觉宗门在隐瞒"},
        "entities": [{"name": "陆沉", "type": "Person", "description": "新入宗弟子"}],
        "relations": [],
        "open_loops": [{"id": "loop_001", "desc": "旧案卷宗是谁藏起来的", "status": "Active"}],
        "conflicts": [],
        "concepts": [],
        "story_state": {
            "characters": [{"name": "陆沉", "status": "已入宗，持有旧案卷宗"}],
            "locations": [],
            "items": [{"name": "旧案卷宗", "status": "陆沉持有"}],
            "organizations": [],
            "foreshadowing": [{"description": "旧案卷宗", "status": "planted"}],
        },
    },
    ensure_ascii=False,
)


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def book(tmp_path: Path) -> Path:
    """一部真作品（`.novelai/` 目录结构齐备），章节由 ChapterStore 发号"""
    project = tmp_path / "book"
    project.mkdir()
    ChapterStore(project).create("第一章", "陆沉推开山门，雪光刺进眼睛。")
    return project


def stub_llm(monkeypatch, *, content: str = L1_JSON, boom: Exception | None = None):
    """只 stub LLM 客户端这一层：提取、构造、落盘全走真代码"""
    calls: list[int] = []

    class FakeProvider:
        async def chat(self, **kwargs):
            calls.append(1)
            if boom is not None:
                raise boom
            return LLMResponse(content=content, prompt_tokens=10, completion_tokens=20)

    # `_extract_l1_raw` 是在函数体内 import 的，所以打模块属性即可命中那一次调用
    monkeypatch.setattr("app.llm.factory.get_llm_provider", lambda *a, **k: FakeProvider())
    return calls


def l1_files(project: Path) -> list[str]:
    return sorted(p.name for p in StorageConfig.get_l1_index_dir(project).glob("*.json"))


# ==================== 这条边真的走到底 ====================


def test_chapter_write_lands_l1_through_the_real_extractor(book, monkeypatch):
    """写完一章 → 该章的 L1 真的在盘上，且带这份正文的 hash。

    签名再漂开（`chapter_num=` / `content=` 那一类）这里就红：调用必然抛 TypeError，
    `_ensure_l1` 把它吞成 None，断言拿不到东西。这正是 L0-7 那一整版本的状态。
    """
    from app.novel_services.data import story_state
    from app.services.summary.l1_index_store import L1IndexStore

    content = "陆沉翻开卷宗，第一页就写着他自己名字。"
    chapter_no = ChapterStore(book).create("第二章", content).chapter_no
    calls = stub_llm(monkeypatch)

    landed = run(story_state.refresh_chapter_index(book, chapter_no, content))

    assert landed, "这一章没能刷进索引：这条边又静默了"
    assert calls, "没有真发起提取（说明被 stub 掉了，这条测试就没走过那条链）"

    unit_id = format_id(chapter_no)
    assert f"{unit_id}.json" in l1_files(book), l1_files(book)

    stored = L1IndexStore(book).get_l1(unit_id)
    assert stored, f"盘上找不到 {unit_id} 的 L1 单元"
    assert stored["metadata"]["text_hash"] == hashlib.md5(content.encode()).hexdigest(), (
        "L1 存的不是这份正文的 hash ⇒ 索引与正文不同源，投影再算一次也不会对"
    )


def test_failure_on_this_edge_is_visible_not_a_warning(book, monkeypatch):
    """提取失败必须**看得见**：作者侧要有一条 notice，而不是只剩一行日志。

    钉的是 L0-7 第二条待办的判据——"要么让它可见，要么别声称自己在刷新"。
    没有这条，任何"必然抛"（签名漂移、缺字段、参数错）都只在日志里长得像"偶尔抛"。
    """
    from app.langgraph_agent import notices
    from app.novel_services.data import story_state

    calls = stub_llm(monkeypatch, boom=RuntimeError("provider 返回了不可解析的东西"))
    content = "第三章正文，雪停了。"
    chapter_no = ChapterStore(book).create("第三章", content).chapter_no

    assert run(story_state.refresh_chapter_index(book, chapter_no, content)) is None
    assert calls, "失败发生在没走到 LLM 之前，这条测试就没测到那一支"

    ops = [(n.get("op"), n.get("summary", "")) for n in notices.read_unconsumed_notices(book, limit=50)]
    failed = [item for item in ops if item[0] == "index_failed"]
    assert failed, f"索引刷新失败却没有通知作者（只有日志）：{ops}"
    assert "RuntimeError" in failed[0][1], (
        "通知里没带异常类型名——它是这条边唯一还能区分『没配 key』与『代码写错』的信息"
    )


def test_rewritten_chapter_gets_re_extracted_not_reused(book, monkeypatch):
    """正文改了必须重提：`text_hash` 一致才复用，不一致就再花一次提取。

    钉的是"新鲜度"这半边——缓存命中判断写成恒真时，作者改了章而索引永远停在旧正文上，
    症状与 L0-7 一模一样（看起来在跑），但走的是另一条路。
    """
    from app.novel_services.data import story_state
    from app.services.summary.l1_index_store import L1IndexStore

    chapter_no = ChapterStore(book).create("第五章", "第五章初稿。").chapter_no
    calls = stub_llm(monkeypatch)

    assert run(story_state.refresh_chapter_index(book, chapter_no, "第五章初稿。"))
    assert run(story_state.refresh_chapter_index(book, chapter_no, "第五章初稿。")), "同一份正文第二次刷不该失败"
    assert len(calls) == 1, f"同一份正文被重复提取（{len(calls)} 次）——hash 复用没生效"

    rewritten = "第五章改稿：卷宗里夹着一张阵亡名单。"
    assert run(story_state.refresh_chapter_index(book, chapter_no, rewritten))
    assert len(calls) == 2, "正文改了却没有重新提取：索引停在旧正文上"

    stored = L1IndexStore(book).get_l1(format_id(chapter_no))
    assert stored["metadata"]["text_hash"] == hashlib.md5(rewritten.encode()).hexdigest()


# ⚠️ "没配 key（index_blocked）"与"代码写错（index_failed）"这两支**不许混用**这件事，
# 判据住在 `test_desktop_egress.py` 的那两条里（一条数 blocked 恰有一句，一条要求普通失败走 failed）
# ——那个文件的主题就是凭据归因。这里不重复钉（两个判据抢同一件事，迟早各判各的）。

"""章节版本差异（R3）契约测试。

锁三件事：
1. 差异不落盘 —— 版本目录里只有全量快照 + manifest，没有第二份"差异事实"；
   read_diff 读两份快照现算，算完就是准的。
2. "没有差异"必须说清原因 —— initial / baseline_missing / unchanged /
   same_as_version 是四种不同的事实，混成一个空 diff 就是撒谎。
3. 现算的代价不设上限 —— 曾经 .patch 写死截断到 4000 字符，长章节的差异永远不完整。
"""

import json
from pathlib import Path

import pytest

from app.novel_services.data.chapter_version_manager import ChapterVersionManager

CID = "chapter_00001"
VERSIONS_SUBPATH = Path(".novelai") / "chapter_versions"


def versions_dir(project, chapter_id=CID):
    return project / VERSIONS_SUBPATH / chapter_id


# ==================== read_diff：三态 ====================


def test_first_version_reports_initial(tmp_path):
    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, "第一章 开始\n", source="user_edit")

    res = mgr.read_diff(CID, 1)

    assert res is not None
    assert res["reason"] == "initial"
    assert res["diff"] == "" and res["from_version"] is None
    assert res["stats"] == {"added": 0, "removed": 0}


def test_changed_version_returns_full_diff(tmp_path):
    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, "第一章 开始\n", source="user_edit")
    mgr.save_version(CID, "第一章 开始\n新增段落\n", source="ghostwriter_rewrite")

    res = mgr.read_diff(CID, 2)

    assert res["reason"] is None, "确有差异时 reason 必须是 None"
    assert res["from_version"] == 1
    assert "+新增段落" in res["diff"]
    assert res["stats"] == {"added": 1, "removed": 0}


def test_unknown_version_returns_none(tmp_path):
    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, "正文\n", source="user_edit")

    assert mgr.read_diff(CID, 99) is None


def test_identical_snapshots_are_unchanged_not_initial(tmp_path):
    """重复备份会产出一字不差的版本：它"没有差异"，但它不是初始版本"""
    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, "同一份正文\n", source="user_edit")
    mgr.save_version(CID, "同一份正文\n", source="pre_write_backup")

    res = mgr.read_diff(CID, 2)

    assert res["diff"] == ""
    assert res["reason"] == "unchanged"
    assert res["from_version"] == 1


def test_evicted_baseline_is_not_reported_as_initial(tmp_path):
    """FIFO 淘汰掉上一版之后只能报「无从比较」，不能谎称这是第一版"""
    mgr = ChapterVersionManager(tmp_path, max_versions=2)
    mgr.save_version(CID, "v1 正文\n", source="user_edit")
    mgr.save_version(CID, "v2 正文\n改了开头\n", source="user_edit")
    mgr.save_version(CID, "v3 正文\n又改了一次\n", source="user_edit")

    # v1 已被淘汰：v2 只剩自己，基准没了
    res = mgr.read_diff(CID, 2)
    assert res is not None, "v2 仍在 manifest 里，版本本身是存在的"
    assert res["reason"] == "baseline_missing"
    assert res["diff"] == ""

    # v3 的基准 v2 还在，照样能算
    assert mgr.read_diff(CID, 3)["reason"] is None


def test_diff_is_never_truncated(tmp_path):
    """快照差异必须完整：历史上 .patch 截断到 4000 字符，尾部改动永久看不见"""
    old = "\n".join(f"第{i}段 原来的措辞" for i in range(400))
    new = "\n".join(f"第{i}段 改写后的措辞" for i in range(400))
    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, old, source="user_edit")
    mgr.save_version(CID, new, source="user_edit")

    res = mgr.read_diff(CID, 2)

    assert len(res["diff"]) > 4000, "用例前提：差异本身要超过历史上的截断上限"
    assert "第399段 改写后的措辞" in res["diff"], "最后一处的改动必须在 diff 里"
    assert res["stats"] == {"added": 400, "removed": 400}


# ==================== 差异不落盘 / 读无副作用 ====================


def test_no_diff_artifact_on_disk(tmp_path):
    """版本目录里只允许有快照与 manifest —— 存第二份事实就迟早和真相打架"""
    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, "正文 v1\n", source="user_edit")
    mgr.save_version(CID, "正文 v2\n多了两行\n还有一行\n", source="user_edit")

    names = sorted(p.name for p in versions_dir(tmp_path).iterdir())

    assert names[0] == "manifest.json"
    assert all(n.endswith(".md") for n in names[1:]), names
    assert not any(n.endswith(".patch") for n in names), "差异不应再落成 .patch 第二份事实"

    manifest = json.loads((versions_dir(tmp_path) / "manifest.json").read_text("utf-8"))
    for v in manifest["versions"]:
        assert "patch" not in v, "manifest 里不该再有 patch 指针"


def test_reads_create_no_directories(tmp_path):
    """查一个没备份过的章节，不该在盘上凭空留下目录（读取不得有写副作用）"""
    mgr = ChapterVersionManager(tmp_path)

    assert mgr.list_versions("chapter_00777") == []
    assert mgr.read_diff("chapter_00777", 1) is None
    assert mgr.get_version_content("chapter_00777", 1) is None
    assert mgr.diff_against("chapter_00777", 1, "正文") is None

    assert not versions_dir(tmp_path, "chapter_00777").exists()


# ==================== diff_against：某一版 vs 手上这份正文 ====================


def test_diff_against_current_content(tmp_path):
    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, "第一章 开始\n", source="user_edit")

    res = mgr.diff_against(CID, 1, "第一章 开始\n作者手上新加的一段\n")

    assert res["reason"] is None
    assert res["against"] == "content"
    assert "+作者手上新加的一段" in res["diff"]
    assert res["stats"]["added"] == 1


def test_diff_against_same_text_says_so(tmp_path):
    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, "一字不改\n", source="user_edit")

    res = mgr.diff_against(CID, 1, "一字不改\n")

    assert res["diff"] == "" and res["reason"] == "same_as_version"


def test_diff_against_unknown_version(tmp_path):
    mgr = ChapterVersionManager(tmp_path)

    assert mgr.diff_against(CID, 3, "正文") is None


def test_diff_against_compares_body_not_whole_file(tmp_path):
    """快照是整份文件（含 H1），编辑器递来的 content 不含 H1：
    不把快照剥成正文，每次都会多出一条"标题行被删了"的假差异"""
    from app.services.chapter.chapter_text import render

    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, render("第一章 开局", "正文一段\n"), source="user_edit")

    same = mgr.diff_against(CID, 1, "正文一段\n")
    assert same["reason"] == "same_as_version", "内容没变，不能因为少一行 H1 就报成有改动"

    changed = mgr.diff_against(CID, 1, "正文一段\n又加了一句\n")
    assert changed["reason"] is None
    assert "第一章 开局" not in changed["diff"], "标题行不该出现在差异里"
    assert changed["stats"] == {"added": 1, "removed": 0}


# ==================== 生产端：版本来源标记 ====================


def test_manual_save_is_labelled_manual(tmp_path):
    """⌘S 手动保存必须记成 manual_save —— 它走"始终备份"的豁免，
    标成 user_edit 就等于在账上留了个假来源（前端标签也因此全错）"""
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.chapter.chapter_text import count_words

    store = ChapterStore(tmp_path)
    entry = store.create("第一章 开局", "初版正文一二三\n")
    store.save_content(entry.chapter_no, "改了正文\n", force_version=True)

    versions = ChapterVersionManager(tmp_path).list_versions(entry.chapter_id)

    assert [v["source"] for v in versions] == ["manual_save"]
    # 快照存整份文件（含 H1），字数却要和编辑器/列表同一个口径：正文去标题
    assert versions[0]["word_count"] == count_words("初版正文一二三\n")


# ==================== Agent 工具消费端 ====================


def _run_tool(project_path, chapter_id, version):
    import asyncio

    from app.langgraph_agent.run_context import AgentRunContext
    from app.tools.atomic.chapter_diff_tool import _read_chapter_version_diff_fn

    async def call():
        async with AgentRunContext(session_id="t_diff", project_path=project_path):
            return await _read_chapter_version_diff_fn(chapter_id, version)

    return asyncio.run(call())


def test_agent_tool_is_registered():
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    auto_load_tools()
    tool = get_tool_registry().get("read_chapter_version_diff")

    assert tool is not None and tool.category.value == "read"


def test_agent_tool_reports_diff_and_reason(tmp_path):
    mgr = ChapterVersionManager(tmp_path)
    mgr.save_version(CID, "正文 v1\n", source="user_edit")
    mgr.save_version(CID, "正文 v2\nAI 改写的一行\n", source="pre_write_backup")

    ok_res = _run_tool(tmp_path, CID, 2)
    assert ok_res.success and "AI 改写的一行" in ok_res.data["diff"]

    initial = _run_tool(tmp_path, CID, 1)
    assert initial.success and "第一个版本" in initial.message

    # 版本号猜错时，把可用版本告诉模型，否则它只能再猜一次
    missing = _run_tool(tmp_path, CID, 99)
    assert not missing.success and "[1, 2]" in missing.error


def test_agent_tool_rejects_non_canonical_chapter_id(tmp_path):
    """文件名 stem 不是章节标识：入口就拒，别让它变成一次无效的目录查询"""
    res = _run_tool(tmp_path, f"{CID}_开局", 1)

    assert not res.success and "chapter_00202" in res.error


@pytest.mark.parametrize(
    "contents,kwargs,expected",
    [
        (["A\n"], {}, "initial"),
        (["A\n", "A\n"], {}, "unchanged"),
        (["A\n", "B\n"], {"max_versions": 1}, "baseline_missing"),
    ],
)
def test_reason_contract_is_stable(tmp_path, contents, kwargs, expected):
    """reason 是前端与 Agent 共同消费的枚举口：取值集合不得漂"""
    mgr = ChapterVersionManager(tmp_path, **kwargs)
    for c in contents:
        mgr.save_version(CID, c, source="user_edit")

    res = mgr.read_diff(CID, 1 if expected == "initial" else 2)

    assert res["reason"] == expected
    json.dumps(res, ensure_ascii=False)

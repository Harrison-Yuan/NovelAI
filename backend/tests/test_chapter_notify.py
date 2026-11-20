"""写盘效果声明 —— 编排层靠它决定"要不要通知前端 / 跑质量审计"。

这条通路原本一个测试都没有，所以 agent_node 的判据从入参反推文件路径时，
漏掉 create_chapter 能长期无人发现：AI 说"章节已生成"，作者刷新半天也看不见，
而盘上数据全对 —— 断的只是"没人告诉前端去重拉"。

锁两件事：
1. **契约**：每一个写章工具都必须在 data 里声明 chapter_no。这是整套机制的地基，
   哪个工具哪天不回传了，通知与审计会静默消失（和用户看不见新章是同一个症状）。
2. **判据**：2026-11-10 语义翻面之后，这一条只剩一句话 —— 三个写章工具里**任何一次成功的
   调用都真的改了正文**（旧的"带着 chapter_no 却没写盘"那一档随审阅闸门一起没了，
   `data` 里也不再产 `proposal_id` 那一族键）。判据不许再为那种下落留择外分支。
"""

import ast
import asyncio
import json
from pathlib import Path

import pytest

from app.langgraph_agent.nodes.agent_node import (
    CHAPTER_WRITE_TOOLS,
    _chapter_write_effect,
    _h1_missing_for,
)
from app.services.chapter.chapter_text import render
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.summary.storage_config import StorageConfig
from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import _create_chapter_fn, _edit_file_fn, _write_file_fn

APP = Path(__file__).resolve().parents[1] / "app"


@pytest.fixture
def project(tmp_path, monkeypatch):
    """一本已有两章正文的作品（1 章供 write_file 覆盖，2 章供 edit_file 改）

    验的是**写盘契约**（工具真的改了盘并声明了 chapter_no）。翻面之后这条契约没有例外：
    覆盖已有章节、局部编辑、ghost 重建都真写盘，都留下账，也都必须回传 chapter_no。
    第 1 章走的是 ghost 重建（清单认得它、正文文件不在）——那一路另有身份闸门的规矩要护，
    所以这里把它单独留一条，而不是顺手改成"直接覆盖已有正文"。
    """
    (tmp_path / "chapters").mkdir(parents=True)
    (tmp_path / "chapters" / "chapter_00001_开局.md").write_text(
        render("开局", "他推开门，走进雨里。"), encoding="utf-8"
    )
    (tmp_path / "chapters" / "chapter_00002_信标.md").write_text(
        render("信标", "信号在第三秒回了一次。"), encoding="utf-8"
    )
    StorageConfig.get_chapters_manifest_path(tmp_path).write_text(
        json.dumps({"version": "1.0", "next_chapter_no": 3, "chapter_nos": [1, 2]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    return tmp_path


def run(coro):
    return asyncio.run(coro)


# ==================== 契约：写章工具必须声明 chapter_no ====================


def test_create_chapter_declares_chapter_no(project):
    r = run(_create_chapter_fn(title="第五章 路线", content="正文若干。"))

    assert r.success
    assert r.data["chapter_no"] == 3, "不声明就没人知道该通知前端哪一章"
    assert r.data["chapter_id"] == "chapter_00003"


def test_write_file_declares_chapter_no(project):
    """ghost 重建：清单认得第 1 章、正文文件不见了 —— 这一路照样得声明并真写盘。"""
    (project / "chapters" / "chapter_00001_开局.md").unlink()

    r = run(_write_file_fn(
        file_path="chapters/chapter_00001_开局.md",
        content="# 开局\n\n他推开门，走进雨里。\n",
    ))

    assert r.success
    assert r.data["chapter_no"] == 1
    assert "proposal_id" not in (r.data or {}), "旧语义那个「这次没落盘」的键"
    assert _chapter_write_effect("write_file", dict(r.data)) == 1
    assert "他推开门" in (project / "chapters" / "chapter_00001_开局.md").read_text(
        encoding="utf-8"
    ), "声明了却没写盘，同样是假通知"


def test_edit_file_declares_chapter_no(project):
    """改已有章节的正文：**当场落盘**，出参照样声明 chapter_no，而且留下一条未处置账。

    前身这一条钉的是反面（"改已有章节必然停在提案里，所以 `_chapter_write_effect`
    必须把它择出去"）。翻面之后那次编辑真的写了盘，于是通知与审计**每次都要跑** ——
    这里断 effect 给得出章号（跑得了），同时断账本里多了一条（作者看得见）。
    两半缺一半就是一种错位：只落盘不记账 = 静默改稿；只记账不落盘 = AI 对自己刚改的字失忆。
    """
    r = run(_edit_file_fn(
        file_path="chapters/chapter_00002_信标.md",
        old_string="信号在第三秒回了一次。",
        new_string="信号在第三秒回了两次。",
    ))

    assert r.success
    assert r.data["chapter_no"] == 2
    assert "proposal_id" not in (r.data or {}), f"data 里又出现旧语义的键：{sorted(r.data)}"
    assert _chapter_write_effect("edit_file", dict(r.data)) == 2
    assert "回了两次" in (project / "chapters" / "chapter_00002_信标.md").read_text(
        encoding="utf-8"
    ), "回执说落盘而盘上没变 = 翻面没做成"
    assert ChapterProposalStore(project).list_pending(2), "落盘了却没留账 = 作者查不到这一处"


def test_every_write_tool_declares_it():
    """名单与"会回传 chapter_no 的工具"必须同步 —— 漏了就是这次的 bug 本尊。"""
    assert CHAPTER_WRITE_TOOLS == ("write_file", "edit_file", "create_chapter")


# ==================== 判据：什么算"改了正文" ====================


def test_plain_chapter_write_returns_its_number():
    assert _chapter_write_effect("write_file", {"chapter_no": 7}) == 7


def test_there_is_no_longer_a_proposal_shaped_result_to_carve_out():
    """旧那条"带着 chapter_no 却没写盘"的回执形态**已经不产了**，判据也不许留它的择外。

    前身钉的是：审阅提案带着同一个 chapter_no，但它一个字都没写盘，
    `_chapter_write_effect` 必须把它择出去 —— 否则前端去重读一份没变的正文、
    质量审计去评**原文**并据此警告模型"你写的内容有 AI 味"、追踪账本记一次没发生的改动。

    2026-11-10 翻面之后每一次成功的写章都真的落了盘，那个择外没有东西可择。
    留着它比删掉更危险：它给"某次写章不算写盘"留了一个正当场景，而今天那种下落
    只可能是 bug。所以这里钉两面：
    ① 判据对**只有 chapter_no 的成功回执**一律给出章号；
    ② 工具层再不许往 `ToolResult.data` 里塞 `proposal_id` / `hunk_count` / `pending`
      那一族键（认 AST 上 dict 字面量的键，注释里提这些名字不算产地）。
    """
    data = {"chapter_no": 7, "chapter_id": "chapter_00007"}

    assert _chapter_write_effect("edit_file", data) == 7
    assert _chapter_write_effect("write_file", dict(data)) == 7
    assert _chapter_write_effect("create_chapter", dict(data)) == 7

    stale = ("proposal_id", "hunk_count", "pending")
    # 范围贴着命题：三个写章工具都在 `file_tools.py` 里，要封的是**它们的**回执。
    # 扫全 `tools/` 会误伤同名键（`job_tools.py` 那个 `pending` 是任务状态，与写章无关）——
    # 判据宽一寸就多一处假阳，而假阳的结局从来不是修判据，是删判据。
    receipt_source = APP / "tools" / "atomic" / "file_tools.py"
    hits = []
    unparseable = []
    for module in [receipt_source]:
        try:
            tree = ast.parse(module.read_text(encoding="utf-8"))
        except SyntaxError as e:
            unparseable.append(f"{module.relative_to(APP)}: {e}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                for key in node.keys:
                    if isinstance(key, ast.Constant) and key.value in stale:
                        hits.append(f"{module.relative_to(APP).as_posix()}:{node.lineno}")
    assert not unparseable, f"这些文件解析不了，封条量不到它们：{unparseable}"
    assert not hits, f"写章工具回执的 data 里又长出旧语义的键：{hits}"


def test_read_tools_never_count_as_writes():
    """读类工具的出参里也带 chapter_no（定位用的），但它没改任何东西。"""
    for tool in ("read_file", "extract_chapter_l1", "read_chapter_version_diff", "deslop_chapter"):
        assert _chapter_write_effect(tool, {"chapter_no": 7}) is None


def test_missing_or_non_int_chapter_no_is_not_a_write():
    """声明得不对就当没写：宁可漏通知，也不能让前端去拉一个不存在的章。"""
    assert _chapter_write_effect("write_file", {}) is None
    assert _chapter_write_effect("write_file", {"chapter_no": "7"}) is None
    assert _chapter_write_effect("write_file", {"chapter_no": None}) is None


def test_tool_result_data_is_the_only_input():
    """判据不许再看入参的 file_path：create_chapter 压根没有那个参数。

    这条就是回归的本体 —— 旧写法 chapter_no_from_path(tool_args["file_path"])
    对 create_chapter 恒为 None，于是通知与审计整块静默跳过。
    """
    assert _chapter_write_effect("create_chapter", {"chapter_no": 5}) == 5
    # 即便 args 里"看起来"有路径，也不参与判断（函数签名根本不接受 args）


# ==================== H1 护栏只管整份文件写入 ====================
##
## 这条护栏原先零覆盖，且不分工具地一律校验，于是每一次 edit_file 局部改写
## 都会注入一条假的"缺少 # 标题，请立即用 edit_file 修正"：new_string 是正文
## 中间的片段，本来就不可能以 # 开头。模型照着做，就把第二个 H1 插进段落中间。


def test_write_file_without_title_is_caught():
    assert _h1_missing_for("write_file", "整章正文都写了，就是忘了标题行。") is True
    assert _h1_missing_for("write_file", "  他推开门。") is True


def test_write_file_with_title_is_quiet():
    assert _h1_missing_for("write_file", "# 开局\n\n正文") is False
    assert _h1_missing_for("write_file", "　\n\n# 开局\n\n正文") is False  # 前导空白不骗它


def test_edit_file_fragment_never_asks_for_a_title():
    """回归本体：edit_file 递来的是正文中间的片段，问它"首行是不是标题"永远答"不是"。"""
    fragment = "他推开门，走进雨里。\n\n风很大。"

    assert _h1_missing_for("edit_file", fragment) is False, (
        "对段落片段报『缺少 # 标题』是假指令，模型会真去补出第二个 H1"
    )


def test_create_chapter_content_must_not_carry_a_title():
    """create_chapter 的 content 按契约不含 H1（标题由工具自己 render，含了会拒收）。"""
    assert _h1_missing_for("create_chapter", "新章正文。") is False


def test_h1_guard_ignores_empty_content():
    """空写入没什么可校验的，更不该催模型去补一个标题。"""
    assert _h1_missing_for("write_file", "") is False
    assert _h1_missing_for("write_file", "   \n ") is False

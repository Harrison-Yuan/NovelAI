"""写盘效果声明 —— 编排层靠它决定"要不要通知前端 / 跑质量审计"。

这条通路原本一个测试都没有，所以 agent_node 的判据从入参反推文件路径时，
漏掉 create_chapter 能长期无人发现：AI 说"章节已生成"，作者刷新半天也看不见，
而盘上数据全对 —— 断的只是"没人告诉前端去重拉"。

锁两件事：
1. **契约**：每一个写章工具都必须在 data 里声明 chapter_no。这是整套机制的地基，
   哪个工具哪天不回传了，通知与审计会静默消失（和用户看不见新章是同一个症状）。
2. **判据**：_chapter_write_effect 只认真正改了正文的那一次调用 ——
   审阅提案没改盘，读类工具没改盘，两者都不该触发。
"""

import asyncio
import json

import pytest

from app.langgraph_agent.nodes.agent_node import (
    CHAPTER_WRITE_TOOLS,
    _chapter_write_effect,
    _h1_missing_for,
)
from app.services.chapter.chapter_text import render
from app.services.summary.storage_config import StorageConfig
from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import _create_chapter_fn, _edit_file_fn, _write_file_fn


@pytest.fixture
def project(tmp_path, monkeypatch):
    """一本已有两章正文的作品（1 章供 write_file 覆盖，2 章供 edit_file 改）

    这里验的是**写盘契约**（工具真的改了盘并声明了 chapter_no）。审阅闸门没有开关，
    而它只管"已有章节的正文改动"，所以想让 write_file 真的落盘，唯一正当的形态是
    ghost 重建（清单认得这一章、正文文件没了）—— 下面就是这么做的。
    edit_file 改已有章节必然转成提案，那条契约写在 test_edit_file_declares_chapter_no。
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
    """ghost 重建：清单认得第 1 章、正文文件不见了 —— 这条路径审阅闸门不管，真写盘。"""
    (project / "chapters" / "chapter_00001_开局.md").unlink()

    r = run(_write_file_fn(
        file_path="chapters/chapter_00001_开局.md",
        content="# 开局\n\n他推开门，走进雨里。\n",
    ))

    assert r.success
    assert r.data["chapter_no"] == 1
    assert not r.data.get("proposal_id")
    assert "他推开门" in (project / "chapters" / "chapter_00001_开局.md").read_text(
        encoding="utf-8"
    ), "声明了却没写盘，同样是假通知"


def test_edit_file_declares_chapter_no(project):
    """改已有章节的正文一律先停在提案里（审阅闸门没有开关），但出参照样声明 chapter_no。

    正因为提案也带 chapter_no，`_chapter_write_effect` 不能拿它当写盘判据 ——
    那是这次通知丢失的根因，判据本身见 test_proposal_is_not_a_write。
    """
    r = run(_edit_file_fn(
        file_path="chapters/chapter_00002_信标.md",
        old_string="信号在第三秒回了一次。",
        new_string="信号在第三秒回了两次。",
    ))

    assert r.success
    assert r.data["chapter_no"] == 2
    assert r.data["proposal_id"]
    assert _chapter_write_effect("edit_file", dict(r.data)) is None
    assert "回了两次" not in (project / "chapters" / "chapter_00002_信标.md").read_text(
        encoding="utf-8"
    )


def test_every_write_tool_declares_it():
    """名单与"会回传 chapter_no 的工具"必须同步 —— 漏了就是这次的 bug 本尊。"""
    assert CHAPTER_WRITE_TOOLS == ("write_file", "edit_file", "create_chapter")


# ==================== 判据：什么算"改了正文" ====================


def test_plain_chapter_write_returns_its_number():
    assert _chapter_write_effect("write_file", {"chapter_no": 7}) == 7


def test_proposal_is_not_a_write():
    """审阅提案带着同一个 chapter_no，但它一个字都没写盘。

    把它当成写盘的话：前端会去重读一份没变的正文、质量审计会去评**原文**并据此
    警告模型"你写的内容有 AI 味"（它写的内容还没落地）、追踪账本记一次没发生的改动。
    """
    data = {"chapter_no": 7, "chapter_id": "chapter_00007", "proposal_id": "prop_x"}

    assert _chapter_write_effect("edit_file", data) is None
    assert _chapter_write_effect("write_file", data) is None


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

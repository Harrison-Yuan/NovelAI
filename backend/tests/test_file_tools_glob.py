"""glob / grep 两个读工具 —— 它们在修复前于**任何一部真实作品里都没有返回过一条结果**。

真事故（2026-09-04 的发现）：两个工具都拿整条**绝对**路径判隐藏：

    any(part.startswith('.') for part in m.parts)

而作品根目录本身就住在 `~/.novelai/projects/` 下（app/core/paths.py::PROJECTS_ROOT），
祖路径里的 `.novelai` 被一起数了进来 ⇒ 每一次查找都"命中隐藏路径" ⇒ 结果整批丢弃。
更糟的是它回 `success=True` + "找到 0 个匹配文件"：不报错就不触发工具反思，模型于是
把"我没查到"当成"作者没写过"，对一个不存在的事实下了肯定结论。

修法只有一件：判隐藏、算相对路径，基准都换成**结果所属的那个根**（作品根或后端知识库
目录），而不是绝对路径的祖级。屏蔽作品内部 `.novelai/` 记账区的意图自始至终没变。
"""

import asyncio
from pathlib import PurePosixPath, PureWindowsPath

import pytest

from app.services.chapter.chapter_text import render
from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import _glob_fn, _grep_fn, glob_tool, grep_tool

CHAPTERS = [
    ("开局", "他推开门，走进雨里。"),
    ("信标", "石棺内侧刻着一行不该存在的字。"),
]


def _machine_independent_relative(one: str) -> list:
    """这一串是不是「相对作品根的 posix 路径」？两种机器的绝对形状各问一次，与本机无关。

    旧写法 `assert not one.startswith("/")` 只认 mac 那一头的绝对形状：在 Windows 上
    `C:\\Users\\…` 与 `\\a\\b.md` 两种都从这句底下走了过去 ——
    **一句在这台机器上恒真的判据等于没有判据**（与"扫描面为空不算通过"是同一条律）。
    """
    bad = []
    if PurePosixPath(one).is_absolute():
        bad.append("posix 绝对路径")
    if PureWindowsPath(one).is_absolute():
        bad.append("Windows 绝对路径")
    if "\\" in one:
        bad.append("Windows 的分隔符")
    if one.startswith("~"):
        bad.append("家目录简写")
    return bad


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def dot_root_project(tmp_path, monkeypatch):
    """一部作品，**根目录位于一个点号目录之下** —— 这就是生产环境的真实形状。

    夹具刻意不直接用 tmp_path：那样测不出这个 bug（pytest 的 tmp_path 是
    /private/var/folders/... ，一路没有点号前缀），旧实现照样能过。回归测试必须
    长得像事故现场，否则它守不住任何东西。
    """
    root = tmp_path / ".novelai" / "projects" / "宇宙文明"
    (root / "chapters").mkdir(parents=True)
    for no, (title, body) in enumerate(CHAPTERS, start=1):
        (root / "chapters" / f"chapter_{no:05d}_{title}.md").write_text(
            render(title, body), encoding="utf-8"
        )
    # 作品内部的记账区：这一部分才真的该被屏蔽掉
    (root / ".novelai" / "chapter_versions").mkdir(parents=True)
    (root / ".novelai" / "chapter_versions" / "v001.md").write_text("旧稿", encoding="utf-8")
    (root / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
    (root / "notes.txt").write_text("作者自用备忘\n", encoding="utf-8")
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: root)
    return root


class TestGlobFindsWhatItShould:
    def test_returns_chapters_even_though_project_lives_under_a_dot_dir(self, dot_root_project):
        """本文件的主案：这条在修复前恒为 0 条。"""
        res = _run(_glob_fn(pattern="chapters/chapter_*.md"))
        assert res.success
        assert res.data["count"] == 2
        assert res.data["matches"] == [
            "chapters/chapter_00001_开局.md",
            "chapters/chapter_00002_信标.md",
        ]

    def test_recursive_pattern_from_project_root(self, dot_root_project):
        res = _run(_glob_fn(pattern="**/*.md"))
        assert res.success
        assert res.data["count"] == 2, "只该有那两章：README 之外没有别的可见 md"

    def test_path_scoped_search(self, dot_root_project):
        res = _run(_glob_fn(pattern="*.md", path="chapters"))
        assert res.success
        assert res.data["count"] == 2

    def test_message_counts_while_data_carries_the_list(self, dot_root_project):
        """message 只报数，明细只在 `data.matches` 里出现一次。

        旧写法 message 还枚举前 20 条，而 `tool_runner` 又把整个列表打了一遍：
        同一批路径在同一段文本里出现两次，第 21 条之后出现一次。grep 一直是
        "在 N 处找到" + 明细走 data，这里与它对齐。
        """
        res = _run(_glob_fn(pattern="**/*.md"))
        assert res.message == "找到 2 个匹配文件"
        for one in res.data["matches"]:
            assert one not in res.message
        assert res.data["matches"] == [
            "chapters/chapter_00001_开局.md",
            "chapters/chapter_00002_信标.md",
        ]

    def test_paths_are_relative_to_the_project_root(self, dot_root_project):
        """返回值必须能被 read_file 原样再用一次：相对作品根、且是 `/` 那个形状。

        ⚠️ 旧写法是 `assert not one.startswith("/")` + `not one.startswith(str(root))`，
        那两条**判的是这台机器的分隔符**：Windows 上返回值若是 `C:\\Users\\…` 或 `\\a\\b.md`，
        前一句恒真、后一句只在反斜杠那一头碰巧成立 ⇒ 绝对路径能带着绿灯混过去
        （第八次真跑没红在这里，是因为它本来就还没红到这条；它是**假绿**，不是通过）。
        判"绝对"的正路是把两种机器的形状各问一次，与跑在哪台无关。
        """
        res = _run(_glob_fn(pattern="**/*.md"))
        assert res.data["matches"], "扫描面为空不算通过"
        for one in res.data["matches"]:
            assert _machine_independent_relative(one) == [], f"返回值不是相对 posix 形状：{one}"
            # 这台机器的分隔符不许出现在返回值里（`\\` 是 Windows 那一头的写法）
            assert "\\" not in one, f"返回值里混进了本机分隔符：{one}"

        # 判据本体要在两台机器的形状上各判一次，否则它只是个恒真的装饰
        assert _machine_independent_relative("chapters/a.md") == []
        assert _machine_independent_relative("/Users/x/chapters/a.md"), "posix 绝对路径没被抓到"
        assert _machine_independent_relative("C:\\Users\\x\\chapters\\a.md"), "Windows 绝对路径没被抓到"
        assert _machine_independent_relative("chapters\\a.md"), "本机分隔符混进键里没被抓到"


class TestGlobStillHidesTheAccountingDir:
    """意图没变：作品**内部**的 .novelai/ 与 .gitignore 依然不可检索。"""

    def test_inner_novelai_dir_is_not_searchable(self, dot_root_project):
        res = _run(_glob_fn(pattern="**/*.md"))
        assert all(".novelai" not in one for one in res.data["matches"])

    def test_hidden_files_at_project_root_are_excluded(self, dot_root_project):
        res = _run(_glob_fn(pattern="*"))
        assert res.success
        assert res.data["matches"] == ["notes.txt"]

    def test_directories_are_not_reported_as_files(self, dot_root_project):
        res = _run(_glob_fn(pattern="*"))
        assert res.success
        assert "chapters" not in res.data["matches"]


class TestGlobSaysWhyItFoundNothing:
    """0 命中是最危险的一种返回：它会被读成"作品里没有这个东西"。"""

    def test_empty_pattern_is_rejected(self, dot_root_project):
        res = _run(_glob_fn(pattern=""))
        assert not res.success
        assert "pattern" in res.error

    def test_absolute_pattern_gets_an_actionable_message(self, dot_root_project):
        """pathlib 原话是 Non-relative patterns are unsupported，模型看了不知怎么改。"""
        res = _run(_glob_fn(pattern="/Users/harrison/**/chapter_*.md"))
        assert not res.success
        assert "path 参数" in res.error

    def test_missing_directory_is_not_reported_as_no_match(self, dot_root_project):
        res = _run(_glob_fn(pattern="*.md", path="nope"))
        assert not res.success
        assert "不存在" in res.error

    def test_zero_match_teaches_the_real_filename_shape(self, dot_root_project):
        """模型爱按章节号猜全名（chapter_5.md），而真名是 00005 + 标题。"""
        res = _run(_glob_fn(pattern="chapters/chapter_00005.md"))
        assert res.success
        msg = res.message
        assert "五位补零" in msg
        assert "不代表作品里没有相应内容" in msg

    def test_path_outside_the_project_is_refused(self, dot_root_project):
        res = _run(_glob_fn(pattern="*.md", path="../.."))
        assert not res.success
        assert "越界" in res.error


class TestGrepReadsProse:
    def test_finds_a_phrase_inside_chapters(self, dot_root_project):
        res = _run(_grep_fn(pattern="走进雨里"))
        assert res.success
        assert res.data["count"] == 1
        hit = res.data["matches"][0]
        assert hit["file"] == "chapters/chapter_00001_开局.md"
        assert hit["line"] > 0

    def test_default_glob_pattern_recurses_into_chapters(self, dot_root_project):
        """默认值曾经是 '*.md'：只搜作品根，正文一个字都读不到，却报"无匹配"。"""
        res = _run(_grep_fn(pattern="石棺"))
        assert res.success
        assert res.data["count"] == 1

    def test_zero_hit_reports_how_many_files_were_read(self, dot_root_project):
        res = _run(_grep_fn(pattern="这个词全书都没有"))
        assert res.success
        assert "已完整搜索 2 个文件" in res.message

    def test_zero_hit_because_no_file_matched_says_so(self, dot_root_project):
        """读了 0 个文件却回"无匹配"，等于让模型去断定一件它没参与的事。"""
        res = _run(_grep_fn(pattern="开局", glob_pattern="*.xyz"))
        assert res.success
        assert res.data["count"] == 0
        assert "一个字都没读" in res.message

    def test_missing_directory_is_not_reported_as_no_match(self, dot_root_project):
        res = _run(_grep_fn(pattern="开局", path="nope"))
        assert not res.success
        assert "不存在" in res.error

    def test_hidden_accounting_files_are_not_searched(self, dot_root_project):
        (dot_root_project / ".novelai" / "secret.md").write_text(
            "石棺内侧刻着一行不该存在的字。", encoding="utf-8"
        )
        res = _run(_grep_fn(pattern="石棺"))
        assert res.success
        assert [m["file"] for m in res.data["matches"]] == [
            "chapters/chapter_00002_信标.md"
        ]

    def test_invalid_regex_is_reported(self, dot_root_project):
        res = _run(_grep_fn(pattern="([Unclosed"))
        assert not res.success
        assert "正则" in res.error


class TestRefsDirectoryIsSearchable:
    """refs/ 是 read_file 白名单里的后端知识库；glob(path='refs') 不该拿到空。"""

    @pytest.fixture
    def refs(self, tmp_path, monkeypatch):
        base = tmp_path / ".backend" / "writing_references"
        base.mkdir(parents=True)
        (base / "hooks.md").write_text("章末钩子", encoding="utf-8")
        monkeypatch.setattr(file_tools, "REFS_DIRS", {"refs": base, "rules": base})
        return base

    def test_bare_refs_name_resolves_to_the_knowledge_dir(self, dot_root_project, refs):
        res = _run(_glob_fn(pattern="*.md", path="refs"))
        assert res.success
        assert res.data["count"] == 1, "旧实现落到作品下的 refs/，恒为 0"

    def test_refs_hits_survive_the_relative_path_step(self, dot_root_project, refs):
        """grep 旧实现最后一步是 relative_to(作品根)，搜 refs 时必然抛 ValueError。"""
        res = _run(_grep_fn(pattern="钩子", path="refs"))
        assert res.success
        assert res.data["count"] == 1

    def test_knowledge_base_files_are_visible_despite_a_dot_ancestor(
        self, dot_root_project, refs
    ):
        """知识库目录自身也在点号目录下：判据对它同样得按归属根起算。"""
        res = _run(_glob_fn(pattern="**/*.md", path="refs"))
        assert res.success
        assert res.data["count"] == 1


class TestToolDescriptionsMatchReality:
    """描述里的例子是模型照着抄的：它抄错了，工具改得再对也照样查不到。"""

    def test_glob_description_no_longer_advertises_an_unmatchable_name(self):
        assert "chapter_203" not in glob_tool.description
        for parameter in glob_tool.parameters:
            assert "chapter_203" not in (parameter.description or "")

    def test_glob_description_example_actually_matches_a_real_chapter(self, dot_root_project):
        res = _run(_glob_fn(pattern="chapters/chapter_*.md"))
        assert res.success and res.data["count"] == 2

    def test_grep_default_in_description_matches_the_signature(self):
        param = next(p for p in grep_tool.parameters if p.name == "glob_pattern")
        assert "**/*.md" in param.description

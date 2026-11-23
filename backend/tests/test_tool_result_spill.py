"""超长工具结果的收口：装不下时把全文溢到盘上，而不是让它凭空消失。

修复前的行为：一条 grep 命中三百处，只有头尾各 6000 字符进得了历史，中间那段
**永久不存在**。模型唯一能想到的是"再调一次这个工具"，而 grep / search_chapters /
analyze_structure 都没有分页参数 —— 它拿到同一个结果、同一刀截断，于是只能凭头尾
脑补，或者反复重试烧轮次。更坏的是它会拿被截断的样本给出"全文只有这几处"这种结论。

现在多一条路：头尾 + 一个真能续读的路径。本文件锁的就是这条路成立的四个条件：

1. **替换后整体不超过预算** —— 否则"为省空间做的截断"反而更长，直接反效果。
2. **落盘失败绝不把成功变成 error** —— 一次缓存写不进去，退回头尾截断即可。
3. **read_file 豁免** —— 它本来就能 offset/limit 续读，溢出去只会造 read→spill→read 循环。
4. **溢出的文件能被 read_file 读回，但不被 glob / grep 检索到** —— 它是模型的临时
   缓存，不是作品内容；被检索到等于把同一份文本喂两遍，还会污染"正文里有几处"的计数。
"""

import asyncio
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from app.langgraph_agent import message_compactor as mc
from app.langgraph_agent.message_compactor import (
    TOOL_RESULT_INLINE_CHARS,
    _prune_spill,
    _spill_file_name,
    bound_tool_result,
    spill_full_result,
    truncate_tool_result,
)
from app.services.summary.storage_config import StorageConfig
from app.tools.atomic import file_tools

MARKER = "石棺内侧刻着一行不该存在的字"


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def project(tmp_path, monkeypatch):
    """一部开着的作品（根目录在点号目录下 —— 生产环境的真实形状）。"""
    root = tmp_path / ".novelai" / "projects" / "深渊信号"
    (root / "chapters").mkdir(parents=True)
    (root / "chapters" / "chapter_00001_开局.md").write_text(
        "# 开局\n\n他推开门，走进雨里。\n", encoding="utf-8"
    )
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: root)
    return root


def _big(min_chars: int = 90_000) -> str:
    """确定性的超长结果：多行（read_file 按行分页）、记号埋在中段。

    刻意埋在第 ``TOOL_RESULT_INLINE_CHARS`` 字符之后、尾部 ``half`` 之前 —— 保证它
    一定落在"被丢掉的那一段"里，否则本文件所有"读回来能找到"的断言都是空过。
    """
    lines = ["HEAD 结果首行：共 3 处匹配"]
    total = len(lines[0]) + 1
    n = 0
    while total < min_chars:
        line = f"第{n}行 中段填充，主角在雨里走了很久，什么都没发生。"
        lines.append(line)
        total += len(line) + 1
        n += 1
    lines.insert(n // 2, f"第{n // 2}行 {MARKER}")
    lines.append("TAIL 结果末行")
    text = "\n".join(lines)
    half = (TOOL_RESULT_INLINE_CHARS - mc._SPILL_NOTICE_RESERVE) // 2
    assert text.index(MARKER) > half, "夹具的记号必须落在会被截掉的中段"
    assert text.index(MARKER) < len(text) - half
    return text


def _cache_root(project) -> Path:
    """缓存目录：作品根下的 `.novelai/tool_outputs/`。

    这个名字不是新造的 —— `StorageConfig.get_tool_outputs_dir` 和 docs/data-sources.md
    §九 里早就有它，只是一直没有写入方。写成函数而不是模块级 `*_DIR` 常量，是因为
    tests/test_global_paths.py 禁止模块级相对路径常量，那个判据是对的。
    """
    return project / ".novelai" / "tool_outputs"


def _spilled(project) -> list:
    d = _cache_root(project)
    return sorted(p.name for p in d.glob("*.txt")) if d.is_dir() else []


def _path_in_notice(out: str) -> str:
    """从通知文案里抠出模型会拿去续读的那个路径。"""
    return out.split("本次输出全文已存到 ", 1)[1].split("，", 1)[0]


class TestFitsInBudgetUntouched:
    def test_short_result_passes_through_verbatim(self, project):
        short = "第 3 章共 2400 字"
        assert bound_tool_result(project, "grep", short) == short
        assert _spilled(project) == []

    def test_result_exactly_at_budget_is_not_touched(self, project):
        text = "字" * TOOL_RESULT_INLINE_CHARS
        assert bound_tool_result(project, "grep", text) == text
        assert _spilled(project) == []


class TestSpillReplacesTruncation:
    def test_replacement_stays_within_budget(self, project):
        """条件 1：通知文案自己也算进预算。"""
        out = bound_tool_result(project, "grep", _big())
        assert len(out) <= TOOL_RESULT_INLINE_CHARS, (
            f"收口后 {len(out)} 字符 > 预算 {TOOL_RESULT_INLINE_CHARS}：截断反而更长"
        )

    def test_head_and_tail_are_real_slices_and_counts_are_honest(self, project):
        text = _big()
        out = bound_tool_result(project, "glob", text)
        # 通知是整段里唯一一行以 "[中间 " 开头的行；头尾本身都是多行文本
        parts = out.split("\n")
        idx = [i for i, p in enumerate(parts) if p.startswith("[中间 ")]
        assert len(idx) == 1, "通知必须恰好占一行，否则模型无从解析"
        notice = parts[idx[0]]
        head = "\n".join(parts[:idx[0]])
        tail = "\n".join(parts[idx[0] + 1:])
        assert text.startswith(head) and text.endswith(tail)
        dropped = int(notice.split("[中间 ", 1)[1].split(" 字符", 1)[0])
        total = int(notice.split("本次结果共 ", 1)[1].split(" 字符", 1)[0])
        assert total == len(text)
        assert dropped == len(text) - len(head) - len(tail) > 0

    def test_notice_claims_only_what_was_actually_written(self, project):
        """文案说"本次输出全文"，不说"结果完整全文"。

        落盘的是渲染结果的全文，而渲染由 `tool_runner` 负责：它有权不渲染某些东西
        （`data["content"]` 超 8000 字符就是它自己的头尾兜底）。`bound_tool_result`
        感知不到上游渲染了什么，所以它只能承诺"我看到的这段"。
        """
        out = bound_tool_result(project, "grep", _big())
        assert "本次输出全文已存到" in out
        assert "完整全文" not in out

    def test_notice_path_is_relative_and_reads_back_the_whole_result(self, project):
        """条件 4 的前半：路径必须**真能用** —— 相对作品根、read_file 读得回全文。

        文案写得再漂亮，路径不可用就等于骗模型多烧一轮。
        """
        text = _big()
        out = bound_tool_result(project, "grep", text)

        rel = _path_in_notice(out)
        assert rel.startswith(".novelai/tool_outputs/"), rel
        # ⚠️ 旧写法是 `assert not rel.startswith("/")`：那只认 mac 那一头的绝对形状，
        # Windows 上 `C:\…` 与 `\a\b` 都能从这句底下走过去（恒真的判据等于没有判据）。
        # 判"绝对"要两种机器的形状各问一次，与跑在哪台无关。
        assert not PurePosixPath(rel).is_absolute(), f"绝对路径会被 read_file 的越界检查拒掉：{rel}"
        assert not PureWindowsPath(rel).is_absolute(), f"Windows 那台的绝对路径混进了文案：{rel}"
        assert "\\" not in rel, f"回执里的路径带了本机分隔符：{rel}"
        assert MARKER not in out, "记号必须在被省略的中段，否则这条测不到东西"

        # 照文案续读：先读第一页，读不到才说明"往后翻"这个动作有意义
        first = _run(file_tools._read_file_fn(file_path=rel, offset=1, limit=20))
        assert first.success, first.error
        assert MARKER not in first.data["content"]

        rest = _run(file_tools._read_file_fn(file_path=rel, offset=21, limit=100000))
        assert rest.success, rest.error
        assert MARKER in rest.data["content"]
        assert (project / rel).read_text(encoding="utf-8") == text, "落盘的必须是全文原样"

    def test_cache_dir_is_not_the_user_visible_results_dir(self, project):
        """成果目录会进 index.json、在聊天里变成链接卡片，缓存不能落在那儿。"""
        assert StorageConfig.get_tool_outputs_dir(project) == _cache_root(project)
        bound_tool_result(project, "grep", _big())
        assert _spilled(project)
        assert not (project / ".novelai" / "agent" / "results").exists()


class TestNeverTurnsSuccessIntoError:
    def test_unwritable_cache_dir_falls_back_to_truncation(self, project):
        """条件 2：缓存目录被一个普通文件占了 ⇒ mkdir 抛 FileExistsError。"""
        (project / ".novelai").mkdir(parents=True)
        _cache_root(project).write_text("作者自己放的东西", encoding="utf-8")

        text = _big()
        out = bound_tool_result(project, "grep", text)  # 不许抛
        assert "已截断" in out
        assert len(out) <= TOOL_RESULT_INLINE_CHARS

    def test_no_project_open_falls_back_to_truncation(self):
        """没开作品 ⇒ 没有可写的相对根，agent_node._result_spill_root 给 None。"""
        text = _big()
        out = bound_tool_result(None, "grep", text)
        assert out == truncate_tool_result(text, TOOL_RESULT_INLINE_CHARS)

    def test_oversized_payload_is_not_written_to_disk(self, project, monkeypatch):
        """几 MB 的大概是异常堆栈，不值得为它写盘，也别把它留在作者的作品目录里。"""
        monkeypatch.setattr(mc, "_SPILL_MAX_BYTES", 2000)
        out = bound_tool_result(project, "grep", _big())
        assert "已截断" in out
        assert _spilled(project) == []


class TestTruncationRespectsItsOwnBudget:
    """截断函数说的"预算"必须把它自己插进去的那行标记也算进去。

    旧写法 `half = max_chars // 2`，然后 `text[:half] + 标记 + text[-half:]` —— 标记那
    二十几个字符全在账外，任何一次截断都恒定超预算（实测 20026 > 20000）。这条不是洁癖：
    落盘失败、超出 _SPILL_MAX_BYTES、read_file 豁免、没开作品，四条兜底路径全都退到这里，
    bound_tool_result 的第一条纪律要靠它兑现。
    """

    @pytest.mark.parametrize("max_chars", [200, 1000, 12000, 20000])
    def test_output_never_exceeds_max_chars(self, max_chars):
        text = "x" * (max_chars * 3 + 7)
        out = truncate_tool_result(text, max_chars=max_chars)
        assert len(out) <= max_chars, f"{len(out)} > {max_chars}"
        assert "已截断" in out
        assert out.startswith("x" * 50) and out.endswith("x" * 50)

    def test_dropped_count_still_matches_the_actual_slices(self):
        text = "y" * 50000
        out = truncate_tool_result(text, max_chars=20000)
        head = out[: out.index("\n... [")]
        tail = out[out.index("] ...\n") + len("] ...\n"):]
        dropped = int(out.split("[中间 ")[1].split(" 字符")[0])
        assert dropped == len(text) - len(head) - len(tail)


class TestReadFileIsExempt:
    def test_read_file_never_spills(self, project):
        """条件 3：read → spill → read 是死循环，read 的结果一律不溢。"""
        assert "read_file" in mc._SPILL_EXEMPT_TOOLS
        text = _big()
        out = bound_tool_result(project, "read_file", text)
        assert out == truncate_tool_result(text, TOOL_RESULT_INLINE_CHARS)
        assert "已存到" not in out
        assert _spilled(project) == []

    def test_same_text_under_another_tool_does_spill(self, project):
        """反向对照：同一份文本换个工具名就该溢出 —— 证明豁免真的在起作用。"""
        assert "本次输出全文已存到" in bound_tool_result(project, "search_chapters", _big())
        assert len(_spilled(project)) == 1


class TestSpillFilesAreInvisibleToSearch:
    def test_glob_does_not_list_the_cache(self, project):
        bound_tool_result(project, "grep", _big())
        assert _spilled(project), "前置条件：确实落盘了"
        res = _run(file_tools._glob_fn(pattern="**/*.txt"))
        assert res.success
        assert res.data["count"] == 0, res.data

    def test_grep_does_not_hit_the_cache(self, project):
        bound_tool_result(project, "grep", _big())
        assert _spilled(project)
        # glob_pattern 必须放宽到 **/*：默认的 **/*.md 会先把 .txt 过滤掉，
        # 那样就算可见性判据退回旧的"整条绝对路径数点号"也照样测不出来。
        res = _run(file_tools._grep_fn(pattern=MARKER, path=".", glob_pattern="**/*"))
        assert res.success
        assert res.data["count"] == 0, "缓存里的文本不该被当成作品内容检索到"
        assert "已完整搜索 1 个文件" in res.message, (
            "必须只扫到那一章，且真的扫过文件 —— 一个都没读到不算通过"
        )

    def test_chapter_content_still_searchable_after_spill(self, project):
        """反向对照：正文该照常命中，证明上面那条不是"搜索整个坏掉了"。"""
        bound_tool_result(project, "grep", _big())
        res = _run(file_tools._grep_fn(pattern="他推开门", path="."))
        assert res.success and res.data["count"] == 1
        assert res.data["matches"][0]["file"] == "chapters/chapter_00001_开局.md"


class TestCachePruning:
    def test_only_most_recent_files_are_kept(self, project):
        keep = mc._SPILL_KEEP_FILES
        out_dir = StorageConfig.get_tool_outputs_dir(project)
        made = []
        for i in range(keep + 5):
            p = out_dir / f"2026010{i:07d}_grep_{i:08x}.txt"
            p.write_text("旧内容", encoding="utf-8")
            made.append(p)

        _prune_spill(out_dir)

        left = sorted(p.name for p in out_dir.glob("*.txt"))
        assert len(left) == keep
        # 留的是最新的一批（文件名时间戳打头 ⇒ 字典序即时间序）
        assert left == sorted(p.name for p in made)[5:]
        assert made[0].name not in left

    def test_prune_never_raises_on_missing_dir(self, tmp_path):
        _prune_spill(tmp_path / "does" / "not" / "exist")

    def test_spill_prunes_as_it_writes(self, project, monkeypatch):
        keep = mc._SPILL_KEEP_FILES
        for i in range(keep + 3):
            spill_full_result(project, "grep", f"内容{i}")
        assert len(_spilled(project)) == keep


class TestFileNameIsSanitized:
    def test_path_separators_cannot_escape_the_cache_dir(self, project):
        """工具名来自注册表，但分隔符一旦混进文件名，落盘就是一次越界写。"""
        out_dir = StorageConfig.get_tool_outputs_dir(project)
        name = _spill_file_name("../../../../etc/passwd")
        assert "/" not in name and "\\" not in name, name
        assert name.endswith(".txt")
        # 点号是合法字符所以被留在段里（`.._..`），但它成不了独立的路径段
        assert (out_dir / name).resolve().parent == out_dir.resolve()

    def test_blank_tool_name_still_yields_a_usable_name(self):
        assert "tool" in _spill_file_name("")

    def test_names_start_with_a_timestamp_so_sorting_equals_time_ordering(self):
        assert re.match(r"^\d{8}-\d{6}_", _spill_file_name("grep")), _spill_file_name("grep")

    def test_names_are_unique_enough_to_survive_a_burst(self):
        """同一秒内连着溢出两次也不能互相覆盖，否则后一份把前一份顶掉。"""
        assert len({_spill_file_name("grep") for _ in range(20)}) == 20


class TestAgentWiring:
    def test_spill_root_follows_the_open_project(self, monkeypatch, tmp_path):
        from app.services.project import project_context as pc
        from app.langgraph_agent.nodes.agent_node import _result_spill_root

        monkeypatch.setattr(pc.project_context, "get_project_path", lambda: None)
        assert _result_spill_root() is None

        sentinel = tmp_path / "某作品"
        monkeypatch.setattr(pc.project_context, "get_project_path", lambda: sentinel)
        assert _result_spill_root() == sentinel

"""两套章号坐标系：「第N章」这个句式只许配 `order`。

这一族判据的由来（作者报的原话）：「我让 agent 改第 3 章，他确实找到了第三章，
但是工具查询显示读取了第 13 章」。原因不在寻址，在**念法**：

    chapter_no  身份号。`chapters.json` 单调发放、**永不复用** ⇒ 删过章的书里编号有空洞。
    order       顺序表位置 = 作者嘴里的"第几章" = 侧栏与页签显示的那个数。

两者只在"从没删过章的书"里数值相等。实测《第九条》`chapter_nos: [12, 13, 14]`，
作者的第 1/2/3 章是 `chapter_00012/13/14`。把身份号套进「第…章」，念出来的是
**这本里不存在的章号** —— 而它读起来完全正常、没有任何一处会报错，代价由作者付：
他照着一个不存在的号去找稿子，模型照着它继续说话与定位。

所以立的规矩只有一句，本文件两头都钉：

· **正向**：`app/` 下任何一处 f-string 写「第{X}章」，X 必须念得出 `order`/`ordinal`；
  X 里出现身份号的名字（`chapter_no` 那一族）直接不合格。
· **反向的一半**：念不出真序数（手上只有身份号、又没有章节索引）的地方一律走
  `chapter_identity.chapter_ref`，念成身份原样 `chapter_00013` —— 那句话里连"第"字
  都不许出现。只钉正向的话，"编一个序数"换个写法就能从缝里漏回来。

作者定形（v1.30）：**只修说辞，入参不变**。工具照旧收 `chapter_no`，靠措辞与口径
让模型走对（见 `builtin.py` 常驻段与工具描述），不给每个工具加一套 `order` 入参 ——
那会把"两套号"这件事从显示层请进 API 层，从此每一处调用都要先选一次坐标系。

判据为什么扫 AST 而不是扫文本：这一族规矩管的是**拼出来的那句话**，而源码里以文字形态
提到「第{chapter_no}章」的地方（`chapter_ref` 自己的 docstring、事故记录）恰恰是在解释
这条规矩，删掉它们才是损失。扫文本会把"说明"和"作案"混成一堆，逼着人加豁免。
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from pathlib import Path
from typing import Dict, List, Tuple

import pytest

from app.novel_services.data import story_state
from app.services.chapter.chapter_identity import (
    chapter_ref,
    format_id,
    is_valid_chapter_no,
    to_chapter_no,
)
from app.services.chapter.chapter_index import ChapterIndex
from app.services.chapter.chapter_store import ChapterStore
from app.tools.base import IDENTITY_PARAM_DESCS

APP_ROOT = Path(__file__).resolve().parents[1] / "app"

# 「第…章」这个句式：模板串里的 `第{chapter.order}章` 与 `第 {first_order}-{last_order} 章`
# 是同一句话（中间夹一次插值就算），JSX 那种写法由前端的 `chapterRef.test.ts` 钉。
PHRASE = re.compile(r"第\s*\{([^{}]*)\}\s*章")

# 念得出章位的表达式（`order` / `ordinal_of` / `ordinal_map` / `last_order` 那一族命名）
ORDINAL_TOKEN = re.compile(r"order|ordinal", re.IGNORECASE)

# 手上只有身份号的那些名字。它们出现在句式里就是事故本身，不是"待判"。
IDENTITY_TOKEN = re.compile(r"chapter_no|chapter_id|\.chapter\b|chapter_num")

# 已知合规的例外：插值里念不出 `order` 这个词，但那个值**本来就是章位**（按显示位置
# 解释的入参），且这里没有身份号可换算。名单按 `(文件, 句式)` 逐字给出 —— 多一项就红，
# 少一项也红（下面那条封条核的是集合相等，不是"有没有越界"）。
ORDINAL_ALIASES: Dict[Tuple[str, str], str] = {
    (
        "tools/knowledge/structure_analysis_tool.py",
        "第 {chapter_range} 章",
    ): "chapter_range 是作者给的显示位置区间（`_load_l1_batch` 按 order 过滤），不是身份号",
}


# ==================== 源码扫描的三件小事 ====================


def _line_starts(src: str) -> List[int]:
    starts = [0]
    for line in src.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    return starts


def _offset(starts: List[int], row: int, col: int) -> int:
    return starts[min(row, len(starts) - 1) - 1] + col


def strip_comments(src: str) -> str:
    """注释换成等长空白（长度不变 ⇒ 偏移仍然对得上 AST 的行列）。

    不剥注释的话，"以前这里直接写 `〔第{chapter}章〕`"这种**事故记录**会被判成违规，
    于是封条逼人把说明删掉 —— 判据认错对象比不判更糟。
    """
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return src
    starts = _line_starts(src)
    chars = list(src)
    for tok in tokens:
        if tok.type != tokenize.COMMENT:
            continue
        for i in range(_offset(starts, *tok.start), _offset(starts, *tok.end)):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def _segment(node: ast.AST, src: str, starts: List[int]) -> Tuple[int, int]:
    beg = _offset(starts, node.lineno, node.col_offset)  # type: ignore[attr-defined]
    end = _offset(
        starts,
        getattr(node, "end_lineno", node.lineno),  # type: ignore[attr-defined]
        getattr(node, "end_col_offset", node.col_offset),  # type: ignore[attr-defined]
    )
    return beg, end


def _docstring_spans(tree: ast.AST, src: str, starts: List[int]) -> List[Tuple[int, int]]:
    """模块/类/函数 docstring 的源码区间（那是"说明"，不是"作案"）。"""
    spans: List[Tuple[int, int]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None)
        if not body:
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                and isinstance(first.value.value, str):
            spans.append(_segment(first, src, starts))
    return spans


def fstring_phrases(src: str) -> List[Tuple[str, str]]:
    """这一个文件里 f-string 拼出的每一句「第{…}章」-> (整句, 括号里那个表达式原文)。

    先把插值换成占位符再拼整句：`ast.get_source_segment` 拿到的原文带着 `f` 前缀与引号，
    而判据要的是**句式与变量名**，不是引号形状。
    """
    out: List[Tuple[str, str]] = []
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.JoinedStr):
            continue
        parts: List[str] = []
        exprs: Dict[str, str] = {}
        for i, value in enumerate(node.values):
            if isinstance(value, ast.FormattedValue):
                marker = f"\x00{i}\x00"
                exprs[marker] = ast.get_source_segment(src, value.value) or ""
                parts.append("{" + marker + "}")
            elif isinstance(value, ast.Constant):
                parts.append(str(value.value))
        text = "".join(parts)
        for m in PHRASE.finditer(text):
            expr = exprs.get(m.group(1), m.group(1))
            # 还原成给人看的原样（占位符换回表达式），名单与失败信息都按这个形态比对
            whole = m.group(0)
            for k, v in exprs.items():
                whole = whole.replace("{" + k + "}", "{" + v + "}")
            out.append((whole, expr))
    return out


def all_sources() -> Dict[str, str]:
    files: Dict[str, str] = {}
    for path in sorted(APP_ROOT.rglob("*.py")):
        files[path.relative_to(APP_ROOT).as_posix()] = path.read_text(encoding="utf-8")
    return files


# ==================== 封条：句式 ====================


def ordinal_offenders() -> List[Tuple[str, str]]:
    """app/ 下每一处「第{X}章」里 X 念不出章位（或干脆念的是身份号）的现场。"""
    out: List[Tuple[str, str]] = []
    for rel, src in all_sources().items():
        for whole, expr in fstring_phrases(strip_comments(src)):
            if IDENTITY_TOKEN.search(expr) or not ORDINAL_TOKEN.search(expr):
                out.append((rel, whole))
    return out


def test_every_ordinal_phrase_reads_an_order_not_an_identity():
    """app/ 下每一句「第{X}章」的 X 都必须念得出章位，不许念身份号。"""
    bad = [f"{rel}: {whole}" for rel, whole in ordinal_offenders() if (rel, whole) not in ORDINAL_ALIASES]
    assert bad == [], "拿身份号（或念不出章位的东西）拼了「第N章」：\n" + "\n".join(bad)


def test_the_alias_list_is_exactly_the_set_of_unnamed_ordinals():
    """例外名单与真实现场**集合相等**：新增一处要写理由，结掉一处要回来删。

    只判"有没有越界"的封条会随时间变成一张废纸 —— 名单里那一项早就合规了却还留着，
    下一个人在同一句式上写身份号时它反而正好挡住。
    """
    assert sorted(ordinal_offenders()) == sorted(ORDINAL_ALIASES), (
        f"现场：{sorted(ordinal_offenders())}；名单：{sorted(ORDINAL_ALIASES)}"
    )


def test_no_ordinal_phrase_hides_outside_an_fstring():
    """反向的一半（判据形状）：源码里出现的「第{…}章」必须落在 f-string 或 docstring 上。

    `"第{0}章".format(no)`、`"第%s章" % no`、`"第" + str(no) + "章"` 都不经过上面那条
    AST 判据 —— 换一种拼法就能把规矩绕过去。这一条不判对错，只判"我看不见的地方有多少"：
    出现在这两种形状之外的句式，必须由人先把它挪进可判的形状。
    """
    blind: List[str] = []
    for rel, src in all_sources().items():
        scanned = strip_comments(src)
        tree = ast.parse(src)
        starts = _line_starts(scanned)
        visible = [_segment(n, scanned, starts) for n in ast.walk(tree)
                   if isinstance(n, ast.JoinedStr)]
        visible += _docstring_spans(tree, scanned, starts)
        for m in PHRASE.finditer(scanned):
            if not any(beg <= m.start() and m.end() <= end for beg, end in visible):
                blind.append(f"{rel}: {m.group(0)!r}")
    assert blind == [], "这些句式不在 AST 判据的射程里（换了拼法）：\n" + "\n".join(blind)


# ==================== 产地：归一与念法 ====================


@pytest.mark.parametrize(
    "value,expected",
    [
        (13, 13),
        ("chapter_00013", 13),
        ("chapters/chapter_00013_雨夜.md", 13),
        ("chapter_00013.md", 13),
        ("第3章", None),        # 序数不是身份引用：归一不出来就是归不出来，绝不编一个
        ("chapter_00000", None),  # 编号从 1 起
        (0, None),
        (-2, None),
        (True, None),           # bool 是 int 的子类，但不许冒充章号
        (None, None),
        ("", None),
        ("notes.md", None),
    ],
)
def test_to_chapter_only_normalizes_identity_shapes(value, expected):
    assert to_chapter_no(value) == expected


def test_chapter_ref_never_utters_an_ordinal():
    """换算不到 order 的那一支：念身份原样，句子连"第"字都不许出现。"""
    assert chapter_ref(13) == "chapter_00013"
    assert chapter_ref("chapter_00013") == "chapter_00013"
    assert "第" not in chapter_ref(13)
    assert "第" not in chapter_ref(999)
    # 归不出身份的字符串交回它自己（那已经是某种引用），脏读数念"未知"，都不是序数
    assert chapter_ref("references/项目/第三章.md") == "references/项目/第三章.md"
    assert "第" not in chapter_ref(None).replace("（未知章节）", "")
    assert is_valid_chapter_no(to_chapter_no(13))


# ==================== 产地：两套号在同删过章的书上确实错开 ====================


@pytest.fixture
def gapped(tmp_path):
    """一本删过头章的书：身份号 [2, 3]，章位 [1, 2]。

    这就是《第九条》那个形状（`chapter_nos: [12, 13, 14]` = 作者的第 1/2/3 章）的等比缩小：
    编号单调发放、永不复用，位置却随删除前移 ⇒ 两者**必然**错开。
    """
    store = ChapterStore(tmp_path)
    store.create("旧屋", "甲\n")
    store.create("四人份", "乙\n")
    store.create("雨夜", "丙\n")
    assert store.delete(1) is True
    return tmp_path


def test_the_two_coordinate_systems_are_observed_apart(gapped):
    index = ChapterIndex(gapped)
    assert [e.chapter_no for e in index.entries()] == [2, 3]
    assert [e.order for e in index.entries()] == [1, 2]
    assert index.ordinal_of(3) == 2
    assert index.ordinal_of(1) is None, "已删的章没有章位：不猜"
    assert index.ordinal_of(999) is None
    assert index.ordinal_map() == {2: 1, 3: 2}


def test_the_label_the_author_sees_is_the_ordinal(gapped):
    """给人看的那一支（有索引）念真序数；这就是 `chapter_ref` 的兄弟那一支。

    夹具里删掉的是"旧屋"（身份号 1），剩下的两章身份号仍是 2、3（永不复用），
    章位前移成 1、2 —— 作者侧栏上看到的"第1章"就是 `chapter_00002 四人份`。
    """
    assert story_state.chapter_label(gapped, 3) == "第2章 雨夜"
    assert story_state.chapter_label(gapped, 2) == "第1章 四人份"
    assert story_state.chapter_label(gapped, 1) == "chapter_00001（已删除）"
    assert story_state.chapter_label(gapped, None) == "（未知章节）"


def test_a_refusal_or_log_line_about_a_deleted_chapter_names_the_identity(gapped):
    """作者按侧栏那个数找稿子：念身份号的地方绝不能加"第…章"的外壳。"""
    assert chapter_ref(3) == format_id(3) == "chapter_00003"
    assert "第" not in chapter_ref(3)
    assert "第" not in story_state.chapter_label(gapped, 1)


# ==================== 口径：工具那两头 ====================

# v1.30 作者定形：「只修说辞，入参不变」—— 不给工具加一套 order 入参。
FORBIDDEN_ORDER_PARAMS = {"order", "chapter_order", "chapter_ordinal", "ordinal"}


def _registry_tools():
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    auto_load_tools()
    return get_tool_registry().list_tools()


def test_every_identity_shaped_tool_input_says_it_is_not_the_nth_chapter():
    """收 `chapter_no` / `chapter_id` 的每一个工具都带上那句口径，且**逐字等于产地**。

    判据走注册表而不是扫文本：新增一个收身份号的工具却忘了交代口径，扫文本的那种写法
    只认得已有的那几处，正是它最该红的时候不红。比对常量而不是比对关键词：三个消费点
    各写一遍同义不同词的那句话，等于没有产地。
    """
    drift: List[str] = []
    seen = 0
    for tool in _registry_tools():
        for param in tool.parameters or []:
            wanted = IDENTITY_PARAM_DESCS.get(param.name)
            if wanted is None:
                continue
            seen += 1
            if param.description != wanted:
                drift.append(f"{tool.name}.{param.name}: {param.description!r}")
    assert seen >= 3, f"注册表里收身份号的入参只核到 {seen} 处，这一条判据已经落空"
    assert drift == [], "这些入参的口径漂离了产地：\n" + "\n".join(drift)


def test_no_tool_takes_an_ordinal_input():
    """入参这一侧不许长出第二套坐标系（作者定形：只修说辞、入参不变）。

        给每个工具加一个 `chapter_order`，"选哪套号"这件事就从显示层请进了 API 层，
        从此每一次调用都要先判一次，而两套号在同一次调用里并存时错一次没人看得出来。
        定位靠 order 是**模型该做的换算**（先查章节清单拿 order→chapter_no），不是接口分裂的理由。
    """
    offenders = [
        f"{tool.name}.{param.name}"
        for tool in _registry_tools()
        for param in (tool.parameters or [])
        if param.name in FORBIDDEN_ORDER_PARAMS
    ]
    assert offenders == [], f"这些工具新发了一个序数入参：{offenders}"


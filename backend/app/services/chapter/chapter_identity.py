"""章节身份：chapter_no 是全系统唯一的章节主键。

## 三条真源，一句话分工

    身份  chapter_no        唯一权威。整数。
    顺序  chapters.json     唯一权威（数组位置，见 chapter_manifest）
    标题  chapter_*.md 的 H1 唯一权威
    文件名 f(chapter_no, H1) 派生投影，只为在访达/外部编辑器里可读，
                             永不当键、永不参与身份、坏了可重算

## 不变量 I1：身份不可变，且不携带任何可编辑信息

chapter_no 是正整数：创建即固定，删除后永不复用，绝不因改标题、改顺序、挪目录而改变。
它的规范字符串形态是 `chapter_00035`（format_id 产生），**所有落盘的派生工件都用这个形态**
（L1 索引、版本目录、Ln）。章节文件名带的那段标题 slug 不属于身份。

## 为什么要立这条

章节的下游工件全都以"章节标识"为键。过去这个键里混进了**标题**和**顺序**两种可变量，
于是改一次标题或插一次章，下游一次性全部失配：已有摘要被判成从未提取、版本历史成孤儿、
图谱区间查询静默查空（旧 Kuzu 库里 `start_chapter <= $chapter_id` 是字典序比较，
标识一换格式就全盘错乱）。把身份收敛成不携带任何可编辑信息的整数，
"失配"这一整类故障就没有了寄主。

## 不做兼容

本模块只认规范形态与"派生文件名"这一种输入。历史数据由一次性迁移脚本改写成型，
迁移后不留读取旧格式的旁路 —— 两条线必然漂移，那正是当前系统三套身份混用的由来。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional, Union

# 身份前缀与最小零填充宽度。宽度纯属排版（超过 99999 自然进位），解析端不依赖它。
CHAPTER_PREFIX = "chapter"
MIN_WIDTH = 5

MIN_CHAPTER_NO = 1

# 章节目录名与章节文件名模式。定义在身份模块里，索引/存储/迁移器一律 import
# 这一处 —— 各写一份字面量迟早会有一处写错，而"章节文件在哪"写错就是读不到书。
CHAPTERS_DIR_NAME = "chapters"
CHAPTER_FILE_GLOB = f"{CHAPTER_PREFIX}_*.md"

# 文件名里章节标题 slug 的最大长度：够认出一章，又不至于造出超长文件名（跨平台路径长度友好）
MAX_SLUG_LEN = 40

_STRICT_ID_RE = re.compile(rf"^{CHAPTER_PREFIX}_(0*(\d+))$")
# 派生文件名：chapter_<编号>[_<标题slug>]。slug 段允许任意字符（含数字），
# 因为标题本身就可能是"35秒之后" —— 只认第一段数字为身份，其余整体视为展示文本。
_FILE_RE = re.compile(rf"^{CHAPTER_PREFIX}_(0*(\d+))(?:_(.*))?$")

_ILLEGAL_SLUG_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

# 标题开头的章节标记：`第一章` `第3节` `第十二章、` `Chapter 5:` ……
# 投影里要剥掉它 —— 编号已经由 chapter_no 那段表达过了，留着就成了
# `chapter_00001_第一章_开棺.md` 这种自相重复的名字。
# 只剥一个前缀，正文里的"第二章"之类不动；`序章/楔子/尾声/番外` 是真标题，不剥。
_CHAPTER_PREFIX_RE = re.compile(
    r"^\s*(?:第\s*[0-9零一二三四五六七八九十百千两\s]*\s*[章节话回]\s*[::、.\-－—\s]*"
    r"|[Cc][Hh][Aa][Pp][Tt][Ee][Rr]\s*[0-9]+\s*[::、.\-－—\s]*)",
)


class InvalidChapterId(ValueError):
    """传入的东西不是一个章节标识。抛出来而不是返回 None：调用方用它做入口校验收口。"""


def is_valid_chapter_no(chapter_no: object) -> bool:
    return type(chapter_no) is int and chapter_no >= MIN_CHAPTER_NO


def format_id(chapter_no: int) -> str:
    """chapter_no -> 规范标识 `chapter_00035`。

    非法输入必须硬失败。静默兜底会让调用方把"解析失败"当成"第 0 章"，
    而第 0 章在映射表里会跟别的失败条目塌成同一个键 —— 这类静默串号比崩溃贵得多。
    """
    if not is_valid_chapter_no(chapter_no):
        raise InvalidChapterId(f"非法章节号: {chapter_no!r}（必须是 >= {MIN_CHAPTER_NO} 的整数）")
    return f"{CHAPTER_PREFIX}_{chapter_no:0{MIN_WIDTH}d}"


def parse_id(text: str) -> Optional[int]:
    """严格解析规范标识（`chapter_00035`）。带标题 slug 的文件名不是标识，返回 None。"""
    if type(text) is not str:
        return None
    m = _STRICT_ID_RE.match(text.strip())
    if not m:
        return None
    no = int(m.group(2))
    return no if no >= MIN_CHAPTER_NO else None


def starts_with_chapter_marker(title: str) -> bool:
    """标题是否自带"第N章/第N节/Chapter N"这类编号前缀

    展示层用它决定要不要再补一个"第N章"：网文 H1 通常就写着"第三章 大清洗"，
    前面再冠一个位置序号就成了"第3章 第三章 大清洗"。
    """
    return bool(_CHAPTER_PREFIX_RE.match((title or "").strip()))


def to_chapter_no(value: object) -> Optional[int]:
    """把任何形态的章节引用归一成**身份号**；归一不出来返回 None，绝不编一个。

    历史上流通过的形态就是这四种：裸 int、`chapter_00035`、`chapters/chapter_00035.md`、
    带标题 slug 的真文件名。判据住在这里（不在 `story_state`）的理由：它只用到本模块的
    两个原语（`parse_id`、`chapter_no_from_file_name`），而"章节引用长什么样"这件事
    本来就只有身份层有资格回答 —— 住在账本模块里时，任何想归一的人都得绕过账本来拿它。
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if value >= MIN_CHAPTER_NO else None
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    chapter_no = parse_id(text)
    if chapter_no is not None:
        return chapter_no
    return chapter_no_from_file_name(Path(text).name)


def chapter_ref(value: object) -> str:
    """把一个章节引用念成**身份原样**：`chapter_00013`。念不出来就交回它自己，绝不编号。

    为什么需要"念法"这一个口，而不是各处直接写 `f"第{chapter_no}章"`：

    这一层有两套号。`chapter_no`（以及它的字符串形态 `chapter_00013`）是**身份号**，
    由 `chapters.json` 单调发放、**永不复用**，所以删过章的书里编号有空洞；而"第N章"
    在作者那里是**顺序**（`order`，顺序表里的位置），也就是侧栏与页签上显示的那个数。
    两者只在"从没删过章的书"里数值相等 —— 实测《第九条》`chapter_nos: [12, 13, 14]`，
    作者嘴里的"第3章"是 `chapter_00014`。拿身份号套"第…章"这个句式，报出来的是一个
    **这本里不存在的章号**，而它读起来完全正常、没有任何一处会报错，代价由付钱的人拿：
    作者照着一个不存在的号去找稿子，模型照着它继续说话与定位。
    规矩本身由 `tests/test_chapter_numbering.py` 钉住：「第N章」这个句式只许配 `order`；
    手上只有身份号的地方（纯格式化层、拿不到章节索引）一律走这里念成身份原样。

    `story_state.chapter_label` 是它的兄弟：那一支**有**索引，所以能念真序数与标题。
    """
    chapter_no = to_chapter_no(value)
    if chapter_no is not None:
        return format_id(chapter_no)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return "（未知章节）"


def slugify_title(title: str) -> str:
    """标题 -> 文件名里那段可读 slug（纯函数，同一输入永远得到同一输出）。

    这是"派生投影"的含义：任何一处对不上，用 repair_projections 重命名即可修复，
    不需要迁移、不需要兼容读、不会让任何下游失配。
    """
    text = _CHAPTER_PREFIX_RE.sub("", (title or "").strip(), count=1)
    text = _ILLEGAL_SLUG_RE.sub("", text)
    text = re.sub(r"\s+", "_", text.strip())
    # 首尾的点与空格在 Windows 上会被静默吞掉，留着就是一颗雷
    # 文件名永远以 `chapter_<编号>_` 打头，不可能撞上 Windows 保留设备名，无需额外前缀
    return text[:MAX_SLUG_LEN].strip("._ ")


def display_file_name(chapter_no: int, title: str = "") -> str:
    """派生章节文件名：`chapter_00035_开局.md`；标题为空或净化后为空时退化为 `chapter_00035.md`。

    编号唯一 ⇒ 文件名必然唯一，slug 撞不撞都无所谓，所以这里不需要去重逻辑。
    """
    slug = slugify_title(title)
    base = format_id(chapter_no)
    return f"{base}_{slug}.md" if slug else f"{base}.md"


def chapter_no_from_file_name(name: Union[str, Path]) -> Optional[int]:
    """从章节文件名（含历史带 slug 的形态）取回 chapter_no。

    全系统只允许这一处从文件名反解身份。它是"投影 -> 真值"的还原函数，
    不是第二套身份来源：拿到整数之后，任何路径拼接一律走 format_id，
    绝不允许把文件名里的 slug 继续往下游传。
    """
    stem = name.stem if isinstance(name, Path) else Path(str(name)).name
    if stem.endswith(".md"):
        stem = stem[: -len(".md")]
    m = _FILE_RE.match(stem.strip())
    if not m:
        return None
    no = int(m.group(2))
    return no if no >= MIN_CHAPTER_NO else None


def is_chapter_shaped(path: Union[str, Path]) -> bool:
    """路径是不是"会被索引当成章节文件的那一批"（chapters/ 直接子项里的 chapter_*.md）。

    与 chapter_no_from_path 唯一的差别：这里不问编号解不解得出来。
    ChapterIndex 按 CHAPTER_FILE_GLOB 抓文件，凡被抓到又解析不出编号的，
    就永远落在扫描结果之外 —— 写进去的内容等于没写。
    所以"像章节"与"是章节"必须是两个判据，写入侧靠前者拦名字，读取侧靠后者认身份。
    """
    p = Path(str(path))
    return (
        p.suffix == ".md"
        and p.parent.name == CHAPTERS_DIR_NAME
        and p.name.startswith(f"{CHAPTER_PREFIX}_")
    )


def chapter_no_from_path(path: Union[str, Path]) -> Optional[int]:
    """判断一个（相对或绝对）路径是不是某一章的正文文件，是则给出 chapter_no。

    判据是"直接位于 chapters/ 目录下的 chapter_*.md"，不是字符串包含 ——
    `"chapters/chapter_" in str(p)` 会把 mychapters/chapter_x.md、
    chapters/chapter_backup/notes.md、refs/项目/chapters/chapter_00001.md 全认成章节，
    于是给非章节文件加段落号、往顺序表里登记不存在的章。
    """
    p = Path(str(path))
    if not is_chapter_shaped(p):
        return None
    return chapter_no_from_file_name(p.name)

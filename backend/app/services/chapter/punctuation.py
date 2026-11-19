"""标点的形状：谁改、怎么改 —— 一条规则分成两家。

作者定形（2026-11-11）：「**我更希望 agent 不要用来处理标点符号这种浪费资源的事情，
标点符号的格式交给编辑器来**」。

这不是偏好，是成本与确定性的对账。取证（真书《第九条》，
`session_1_20261102172646804913` 第 11 轮）：agent 先按自己的书写习惯把新插入的对话写成中文
弯引号（15:15:59），十六秒后自己发现不一致 —— 它的 reasoning 原文：「插入段落用的引号是中文
弯引号 “”，而原文用的是英文直引号 …… 这是不一致的 —— 原文全章用半角 `"`。需要统一」——
于是又发一次 `edit_file` 把那 10 行改回直引号（15:16:38）。两次落盘、一次 grep 数引号、
一大段推理，换回的是一件一次确定性遍历就能做完的事；代价是账本上留下 10 处「只差引号」的
未处置改动，作者逐处点，点的还是他根本不关心的字形。

所以这一层拆成两家，各住一头：

· **判据**（`change_is_punctuation_only`）住在闸门：整次改动只是标点形状 ⇒ 拒写。
  它只回答"这次是不是纯标点"，不回答"该怎么写才对"。
· **算法**（`normalize_quotes`）住在编辑器：成对才转，**判不准就不动并回报**。

三条边界，免得这一刀被读成"标点从此没人管"：

1. **只做半角双引号 → 中文弯引号**。`:` 与 `.` 在这一族文本里合法地出现在时点与数字里
   （那本书正文里就有 `04:37 收到指令`），无判据转全角会把对的东西改错；`'` 的套用形状
   在不同流派里不一样。这两族要不要做，等"引号已经稳定"之后再按同一只闸门另开一刀。
2. **混合改动照落**。一次调用里既有文字改动又顺带换了引号 ⇒ 闸门放行，那几处引号照常记账。
   闸门不许去"替模型把标点还原" —— 那是机器替作者决定模型写了什么，而"落盘的差异精确等于
   它盖掉的那几段"这条不变量也会跟着烂掉（见 `chapter_proposal.record_landed_change` 的
   记账单位）。
3. **判不准就不动**。见 `_normalize_block` 里那四种"这一对我不转"的情形。宁可留着一个不统一的
   引号，也不要一次把对话改成语义错误的静默覆盖 —— 后者正是这本账一直在防的那类事。
"""

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple
import unicodedata

from app.services.chapter.chapter_text import split_paragraphs

#: 要规范化的字符：半角双引号（U+0022）。
STRAIGHT_QUOTE = '"'
#: 目标形状：中文弯引号（左 U+201C / 右 U+201D）。
CURLY_OPEN = "\u201c"
CURLY_CLOSE = "\u201d"

#: 闸门拒写时念的那句话。**唯一产地**（`file_tools` 两处闸门都引它，
#: agent 的核心准则与判据也对它逐字核对）—— 一个规矩在两处各写一遍，
#: 迟早变成"回执说交给编辑器、准则说你自己别改"两种口径。
PUNCTUATION_ONLY_REFUSAL = (
    "这一次改动只是标点形状（半角引号与中文弯引号之间来回），文字一个字没变 —— "
    "标点的形状不归 agent 处理，交给编辑器里那个确定性动作（作者侧的命令面板「统一标点（整本书）」）。"
    "你不需要为它做任何事：内容该改的照改，引号保持稿子上原本的样子就行。"
    "同一次调用里只要还有真的文字改动，闸门就照常放行 —— 被拒的只有「整次都在换标点」这一种。"
)


# ==================== 判据：这一次是不是只差标点 ====================


def _is_punctuation_or_space(ch: str) -> bool:
    """剥标点的尺子：Unicode 标点类（P*）+ 一切空白，其余都算"字"。

    为什么不含 S*（symbol）：`+` `=` `<` 这类是符号不是标点，把它们当可忽略的字符，
    会把"把一个词换成了一个符号"这种真改动判成"只差标点"而拒掉一次合法改写。
    为什么单列 Z*：全角空格（U+3000）落在 Zs，而正文里它确实只是空白。
    """
    category = unicodedata.category(ch)
    return category[0] == "P" or category[0] == "Z" or ch.isspace()


def strip_punctuation(text: str) -> str:
    """只留字与数字（剥掉标点与空白）—— 判"两段是不是只差标点"用的尺子。"""
    return "".join(ch for ch in text if not _is_punctuation_or_space(ch))


def _run_is_punctuation_only(old_run: Sequence[str], new_run: Sequence[str]) -> bool:
    """一组对应段落之间**只差标点**吗？

    段落数不等 ⇒ 不是：那是段落被合并或拆开，属于内容结构，不是字形。
    """
    if len(old_run) != len(new_run):
        return False
    return all(strip_punctuation(o) == strip_punctuation(n) for o, n in zip(old_run, new_run))


def change_is_punctuation_only(prev_body: str, landed_body: str) -> bool:
    """`prev_body` → `landed_body` 这一整次改动是不是**纯粹在换标点形状**。

    判据本体（闸门只问它，别处不许再拼一遍同样的话）：

    · 必须**真的有改动**。一字未变不是"纯标点改动"，那是空转，交给原有的空转收敛
      （`record_landed_change` 里 hunks 为空 ⇒ 不记账）。
    · **每一处**都只差标点。有一处改了字 ⇒ 整次算内容改动，闸门放行（边界 2）。
    · 一处都不许含段落增删（边界同上）。

    ⚠️ 这里直接用 `compute_hunks` 的正向顺序（改前 → 改后）。账本那一侧
    （`record_landed_change`）传的是反的，因为它的 hunk 语义是"退回"。两边都各自正确，
    但**参数顺序不一样**这件事必须在调用点写清楚，否则下一个改这里的人会以为有一处写反了。
    """
    from app.services.chapter.chapter_proposal import compute_hunks

    if prev_body == landed_body:
        return False
    hunks = compute_hunks(prev_body, landed_body)
    if not hunks:
        return False
    return all(_run_is_punctuation_only(h.old, h.new) for h in hunks)


# ==================== 算法：成对才转，判不准就不动 ====================


@dataclass
class QuoteReport:
    """一次规范化的读数 —— 作者要的从来不是"成功"，是"哪些我没敢动"。"""

    #: 转掉的对数（一对 = 一个开引号 + 一个闭引号）。
    converted: int = 0
    #: 因"数出来是奇数"而整段没动的段数（多半是上一段漏了一个闭引号，跨段了）。
    odd_runs: int = 0
    #: 因"同一章里已经混用了弯引号"而整段没动的段数。
    mixed: int = 0
    #: 因"这一对里面没有字（空对），或者引号两侧像是一开一闭的反了"而没动的对数。
    suspicious: int = 0
    #: 因"这一对里全是非中文内容"而没动的对数（英文书名、代码里的引号不该变弯）。
    no_cjk: int = 0
    #: 没动的地方各在哪一段（¶N，1-based）；上限是为了回执不被自己撑爆。
    spots: List[str] = field(default_factory=list)

    def touched_anything(self) -> bool:
        return self.converted > 0

    def uncertain_count(self) -> int:
        """判不准的地方一共多少处（段与对混着数 —— 回执要说的是"有几处要你亲自看"）。

        这一格是这一刀的关键读数：规范化**没有做全**才是真话，做全了却不说也是假话。
        """
        return self.odd_runs + self.mixed + self.suspicious + self.no_cjk

    def summary(self) -> str:
        """给回执与界面念的那一句人话。"""
        bits = [f"转了 {self.converted} 对引号"] if self.converted else ["一个字没转"]
        if self.odd_runs:
            bits.append(f"{self.odd_runs} 段的引号数不成对，没动（多半是跨段漏了半边）")
        if self.mixed:
            bits.append(f"{self.mixed} 段已经混用弯引号，没动")
        if self.suspicious:
            bits.append(f"{self.suspicious} 对形状可疑，没动")
        if self.no_cjk:
            bits.append(f"{self.no_cjk} 对里面没有中文（像是英文书名或代码），没动")
        if self.spots:
            bits.append("位置：" + "、".join(self.spots[:8]))
        return "；".join(bits)


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _normalize_block(block: str, para_no: int, report: QuoteReport) -> str:
    """把一个段落块里的半角双引号转成中文弯引号；判不准就原样交回。

    四道"不动"的判据，都在 `QuoteReport` 上留名字，不静默：

    1. **同一块里既有半角又有弯引号** ⇒ 整块不动。作者在这一段两种都用过，
       机器猜哪一处是"想要的"就是在替他改稿；这一处该由他决定（或者先手动清一清）。
    2. **半角双引号数为奇数** ⇒ 整块不动。中文对话的引号在一整段里必然成对，
       数出单数说明它跨段了（上一段末尾少了一个闭引号），按奇偶交替去配对会
       **把闭引号转成开引号** —— 那比不统一糟得多。
    3. **某一对内部没有字**（`""` 或只有空白）⇒ 那一对不动。空的引号对是残缺现场，
       不是引文。
    4. **某一对内部不含中文** ⇒ 那一对不动。英文书名、`04:37` 之类的引用里出现
       半角引号是正常的，把它们变弯是把 ASCII 语境搬进中文标点。
    """
    if STRAIGHT_QUOTE not in block:
        return block
    if CURLY_OPEN in block or CURLY_CLOSE in block:
        report.mixed += 1
        report.spots.append(f"¶{para_no}（混用）")
        return block

    positions = [i for i, ch in enumerate(block) if ch == STRAIGHT_QUOTE]
    if len(positions) % 2 == 1:
        report.odd_runs += 1
        report.spots.append(f"¶{para_no}（引号 {len(positions)} 个，不成对）")
        return block

    out: List[str] = []
    cursor = 0
    converted_here = 0
    for k in range(0, len(positions), 2):
        open_at, close_at = positions[k], positions[k + 1]
        inner = block[open_at + 1:close_at]
        out.append(block[cursor:open_at])
        if not strip_punctuation(inner):
            report.suspicious += 1
            report.spots.append(f"¶{para_no}（空引号对）")
            out.append(STRAIGHT_QUOTE)
            out.append(inner)
            out.append(STRAIGHT_QUOTE)
            cursor = close_at + 1
            continue
        if not _has_cjk(inner):
            report.no_cjk += 1
            report.spots.append(f"¶{para_no}（对内无中文）")
            out.append(STRAIGHT_QUOTE)
            out.append(inner)
            out.append(STRAIGHT_QUOTE)
            cursor = close_at + 1
            continue
        out.append(CURLY_OPEN)
        out.append(inner)
        out.append(CURLY_CLOSE)
        cursor = close_at + 1
        converted_here += 1
    out.append(block[cursor:])

    if converted_here:
        report.converted += converted_here
    return "".join(out)


def normalize_quotes(body: str) -> Tuple[str, QuoteReport]:
    """整份正文的引号规范化：只动段落内部，段落边界与空行一个字节都不碰。

    为什么逐块切片再拼回去，而不是 `body.replace(...)`：引号的开闭**必须由位置决定**，
    而"这一段里第 3 个引号是开还是闭"只有在这一段之内才判得出来。
    为什么不重排空行/换行：`chapter_text.replace_title` 那条警告同样适用 ——
    字形之外的任何"顺手整理"都会让 `text_hash` 变，索引随之判 stale，
    而作者看到的是一次他只做了一件事的改动。
    """
    report = QuoteReport()
    paragraphs = split_paragraphs(body)
    if not paragraphs:
        return body, report

    pieces: List[str] = []
    cursor = 0
    for idx, (start, end, text) in enumerate(paragraphs, start=1):
        pieces.append(body[cursor:start])
        pieces.append(_normalize_block(text, idx, report))
        cursor = end
    pieces.append(body[cursor:])
    return "".join(pieces), report


# ==================== 读侧的小工具（界面与判据共用一把尺） ====================


def count_straight_quotes(text: str) -> int:
    """这一份稿子里还有几个半角双引号 —— 界面上"这本书还剩多少没统一"的读数。"""
    return text.count(STRAIGHT_QUOTE)


def quote_shape_of(text: str) -> Tuple[int, int]:
    """(半角双引号数, 弯引号对数)。两个都 > 0 就是这一份稿子内部混用。

    给判据用（`test_punctuation_boundary` 里"规范化之后再跑一次应当一字不动"那条），
    不给闸门用 —— 闸门问的是"这次改动是不是纯标点"，不问"这本书统一了没有"。
    """
    pairs = 0
    pending_open = False
    for ch in text:
        if ch == CURLY_OPEN:
            pending_open = True
        elif ch == CURLY_CLOSE and pending_open:
            pending_open = False
            pairs += 1
    return text.count(STRAIGHT_QUOTE), pairs


def manuscript_scope(path_str: str) -> Optional[str]:
    """这个路径是不是**正文手稿**（闸门只管这一族）。

    范围刻意收在 `chapters/`：资产层那五份 JSON 早在 v1.27 就被条目级通路接管，
    而 `world_bible/*.md` 那一层今天仍是"条目级通路不存在"的那条路（见 §6.9 边界）。
    交回 `None` 表示"不在这一刀的射程内"。
    """
    normalized = path_str.replace("\\", "/")
    if "chapters/" in normalized and normalized.endswith(".md"):
        return "chapter"
    return None

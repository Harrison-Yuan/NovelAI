"""章节正文的纯函数：标题、字数、段落切分、¶N 寻址。

标题的唯一权威是 .md 的 H1；字数是纯派生量。这两件事此前散落在五处各算各的
（registry 存 len(content)、章节列表接口存 len(content.strip())、版本 manifest 又算一遍、
"fresh" 元数据函数第三次算），同名不同义，对不上是常态。收敛到这里。

段落切分同样只此一份：read_file 的 ¶N 坐标与改动提案的 diff 单元都必须出自同一个
定义，否则模型看到的段号和审阅界面认定的段会错位。

¶N 的尺子也在这一块（`addressable_paragraphs` 与引文判据 `paragraphs_holding_quote`）：
 **段号数的是正文，不是文件**。标题不是可编辑的正文段，把它算成 ¶1 会让"第 N 段"在
 寻址侧与审阅侧各差一格，还给模型开了一条用坐标改标题的旁路（改标题有它自己的版本语义，走 rename）。

不做缓存：都是纯函数，成本是内存里的字符串操作。
"""

from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

def body_of(text: str) -> str:
    """取正文（不含 H1 标题行与其后的空行）—— render() 的逆运算。

    编辑器与接口传的 content 一直是"不含标题的正文"，写回时再拼上 H1。
    这个切/拼的成对规则只允许存在于此处的 render 与 body_of 两个函数里。
    """
    if not text:
        return ""
    lines = text.split("\n")
    if lines and lines[0].startswith("# "):
        return "\n".join(lines[2:]) if len(lines) > 2 else ""
    return text


# 字数口径：正文（不含 H1 标题行）去掉首尾空白后的字符数。
# 沿用侧栏一直显示的算法，改定义会让作者看到的历史字数集体跳变 —— 那属于产品决策，
# 不该混在结构改造里顺手做。要换口径（例如只计 CJK），改这一个函数即可，全系统同步生效。
def count_words(text: str) -> int:
    return len(body_of(text).strip())


def extract_title(text: str) -> Optional[str]:
    """取 H1 作为章节标题；没有 H1 返回 None（由调用方决定兜底文案）。

    只认第一行非空内容，且必须是 `# ` 开头 —— 正文中间出现的 `# ` 是 markdown 小节，
    不是章节标题。
    """
    if not text:
        return None
    first_line = text.splitlines()[0].strip()
    if first_line.startswith("# "):
        title = first_line[2:].strip()
        return title or None
    return None


def render(title: str, body: str) -> str:
    """生成规范的章节文件内容：`# 标题` + 空行 + 正文。"""
    body = (body or "").lstrip("\n")
    return f"# {title}\n\n{body}" if body else f"# {title}\n"


def replace_title(text: str, title: str) -> str:
    """改写 H1 标题行，正文一字不动（没有 H1 时在顶部插入）。

    改标题必须只做这一件事：任何"顺手重排空行/规范化换行"都会让字数与 text_hash 变化，
    于是索引被判 stale，一次改名引发全量重提取。
    """
    new_head = f"# {title}"
    if not text:
        return f"{new_head}\n"
    lines = text.split("\n")
    if lines and lines[0].startswith("# "):
        lines[0] = new_head
        return "\n".join(lines)
    return f"{new_head}\n\n{text}"


def split_paragraphs(text: str) -> List[Tuple[int, int, str]]:
    """切分段落（空行分隔的连续非空行块，标题块也算一段）。

    Returns:
        [(start_char, end_char, para_text)] —— 全文中的字符区间 + 段落原文，
        段落号即 ¶N（1-based，等于列表下标 + 1）。para_text 不含首尾空行。

    为什么在这里而不是 file_tools：read_file 的 ¶N 坐标与改动提案的 diff 单元
    必须出自同一个定义。两套切法就会有两套段号，模型按 ¶7 定位、界面却显示成第 6 段，
    这种错位比报错更难发现。
    """
    paras: List[Tuple[int, int, str]] = []
    block_start = None
    block_lines: List[str] = []
    offset = 0
    for line in text.split("\n"):
        line_len = len(line) + 1  # + '\n'
        if line.strip():
            if block_start is None:
                block_start = offset
                block_lines = []
            block_lines.append(line)
        elif block_start is not None:
            body = "\n".join(block_lines)
            paras.append((block_start, block_start + len(body), body))
            block_start = None
        offset += line_len
    if block_start is not None:
        body = "\n".join(block_lines)
        paras.append((block_start, block_start + len(body), body))
    return paras


# ─────────────────────────────────────────────
# ¶N 寻址：坐标数的是正文，证据是段内引文
# 坐标只回答"第几段"，它对自己指的是什么毫无证据；前文插删一段，¶7 就换了内容。
# 所以每个坐标都要配一句"我读到的时候这段里有这句话"—— 引文才是判据，坐标只是加速器。
# （提案层早就这么办了：Hunk 的定位靠段文本与邻段原文，不靠序号。）
# ─────────────────────────────────────────────

_WS_RUN = re.compile(r"\s+")


def collapse_ws(text: str) -> str:
    """折叠一切空白 —— 全仓"两段/两句是不是同一句话"的唯一尺子。

    模型给的文本里空格、全角空格、换行与磁盘不一致是常态（读时被截断、凭记忆复述），
    严格相等会把大量真实存在的段落判成"找不到"。
    """
    return _WS_RUN.sub("", text or "")


def split_title(text: str) -> Tuple[str, str]:
    """(标题块原文, 正文) —— `body_of` 的配对，`head + body == text` 恒成立。

    正文一直是 `text` 的字面后缀（`body_of` 只做"从第 3 行起join"这一件事），
    所以头块可以用长度差算出来，不必第二套"H1 到哪儿为止"的规则。按正文改完再拼回
    头块，标题行与它后面的空行原样不动 —— 段号寻址因此结构上就碰不到标题。
    """
    body = body_of(text)
    return text[: len(text) - len(body)], body


def addressable_paragraphs(text: str) -> List[Tuple[int, int, str]]:
    """可寻址的段落序列（¶N 的尺子）：**正文**的段落块，区间偏移相对正文。

    与 `compute_hunks` 用同一段文本、同一把尺子，所以模型眼里的 ¶N 与审阅界面
    认定的第 N 段是同一个 N。标题块不算段（¶1 = 正文第一段）。
    """
    return split_paragraphs(body_of(text))


def paragraphs_holding_quote(paragraphs: Sequence[str], quote: str) -> List[int]:
    """这句引文出现在哪几段（¶N，1-based；空引文返回空表 —— 空引文不是证据）。

    命中两处以上时**不裁决**该算哪一段 —— 一句在全章出现两遍的话不能同时当两处用，
    猜一个就是把静默错改重新请回来。调用方据长度分流：0 处 = 找不到，1 处 = 证据，
    多处 = 证据不足；"¶N 是否也在其中"由同一个表回答，不必再写一份单段版判据。
    """
    if not quote:
        return []
    want = collapse_ws(quote)
    return [i for i, para in enumerate(paragraphs, start=1) if want in collapse_ws(para)]


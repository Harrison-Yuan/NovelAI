"""章节正文的两处纯函数：标题与字数。

标题的唯一权威是 .md 的 H1；字数是纯派生量。这两件事此前散落在五处各算各的
（registry 存 len(content)、章节列表接口存 len(content.strip())、版本 manifest 又算一遍、
"fresh" 元数据函数第三次算），同名不同义，对不上是常态。收敛到这里。

不做缓存：都是纯函数，成本是内存里的字符串操作。
"""

from __future__ import annotations

from typing import Optional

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

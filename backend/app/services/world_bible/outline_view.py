"""大纲的**读侧投影** —— 盘上那一份不管长什么样，都在这里被如实读出一次。

为什么要有这只模块（作者报的现象：「我现在没有编辑大纲和查看大纲的入口」）：
同一份 `outline.json` 今天在三处得到三种说法，而其中两处直接骗人——

1. `storage._read_partition`：12 处必填对不上 ⇒ 抛 `AuthorAssetUnreadable`（**这半是对的**）；
2. `manager._load`：接住那个异常 ⇒ 交回**一份空模型**（只落一行 warning）⇒
   `GET /api/outline` 实答 `volumes: []` ⇒ 面板演成「点击『新建篇章』开始规划」；
3. `builtin.outline_context_section`：**绕过模型**自己 `json.loads` 再按
   `volumes → arcs → plot_points` 三层走 ⇒ 盘上那份没有 `arcs` ⇒ 渲染 **0 字符**，
   而 `foundation_section` 里紧挨着写了一句「内容见「创作大纲」那一节，这里不重复」
   （`builtin.py:147-149`）⇒ **模型先被承诺有一节，再去那一节，那一节是空的**。

⇒ 三处各写一遍"这份大纲是什么"，就必然有三种答案。本模块是这件事的**唯一产地**：
读得出的都交出来，读不出的**指名是哪一格读不出**，一条都不静默丢。

⚠️ 三条自我约束，每条都对应一种会被造出来的谎：

· **不重新解释**。盘上那份是 agent 自创的形状（`he_wants` / `end_bet` / `reveal_ladder` …），
  本模块不许把它"翻译"成四问（接/因/写/果/递）—— 那等于替作者重排他写的字，
  而且是不可逆的（原件被投影覆盖之后没人知道少了什么）。认不出的键一律落到
  `dropped_keys`，由消费者明说"这些内容系统里没有对应的格"。
· **不许整份演空**。这是本模块存在的理由。一份读不懂的文件 ≠ 一份空文件：
  能认出的那 6 卷照样要交出去。所以这里**不做 schema 校验**，只做"能读多少读多少"。
· **一个消费者都不许自己再解析一遍**。判据
  `tests/test_project_structure.py::test_the_outline_lives_in_exactly_one_place` 盯着这件事
  （那条量的是"谁手里还攥着 `outline.json` 这个文件名"——本模块上线那天，`builtin.py`
  从名单上撤下、本模块补上，集合大小没变，这正是它要的形态）。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

# ═══════════════════════════════════════════════════════════
# 认法：哪些键能当"一格内容"读
# ═══════════════════════════════════════════════════════════
#
# ⚠️ 这几张表**不是模型**，也不参与任何写入。它们只是"读一份来历不明的 dict 时，
# 什么形状算一行、什么键能当标题"的口径。写侧的形状（四问那五格）是另一件事，
# 由作者定形之后另立产地 —— 那时这张表要一起搬过去，不许两处各留一份。

#: 一行里当标题用的键，按优先级（读得出的第一个）。
#: ⚠️ 不含 `id`：把身份拼进标题会念出「采季 p1」这种半人多一半机器名的东西（实测）。
_TITLE_KEYS: Tuple[str, ...] = ("chapter", "title", "name", "what")
#: 一行里当正文用的键，按优先级。
_TEXT_KEYS: Tuple[str, ...] = ("function", "what_happens", "description", "payoff", "text")
#: 区间那一格（"第1—12章"这种）。在**组**那一层单独抽出来当 `part.span`；
#: 在**行**那一层它就是普通的一格，照原样进 `slots`（它写的就是"这一章/这一条覆盖哪几章"，
#: 是内容不是外壳）。⚠️ 不许把它当引用解析：那是作者当时写下的一句话，全仓没有能解开它的产地。
_SPAN_KEYS: Tuple[str, ...] = ("chapters", "chapter_range", "span", "range")
#: 外壳与记账键：念出来是噪音，且不参与"这格有没有内容"的判断。
#: ⚠️ 不含 `status` —— 章行里「已写 / 待写」是作者真正在记的东西，不是外壳。
_SHELL_KEYS: Tuple[str, ...] = (
    "id", "order", "version", "updated_at", "updated_by", "created_at", "source",
    "volume_id", "arc_id",
)


def _as_text(value: Any) -> str:
    """把一格值压成一行可念的话。**只认今天真实存在的形态**，不为假想情况加分支。"""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        # 列表里是散文字段（如 rules: ["……", "……"]）⇒ 用顿号接起来；
        # 是 dict/list ⇒ 交给 _shape_of 计数，不在这里递归展开（那会把面板撑爆）。
        texts = [_as_text(v) for v in value]
        return "、".join(t for t in texts if t)
    return ""


def _first_text(item: Mapping[str, Any], keys: Tuple[str, ...]) -> str:
    for k in keys:
        if k in item:
            text = _as_text(item[k])
            if text:
                return text
    return ""


@dataclass(frozen=True)
class OutlineRow:
    """序列上的一行：一章、一个情节点、一条伏笔。"""

    heading: str
    text: str
    #: 正文从盘上哪一格读来的。报出来，不装作它是模型的字段。
    source_key: str
    #: 这一行里没被读成标题/正文、但确实有内容的键（面板按"另有 N 格"收起来）。
    extra_keys: Tuple[str, ...] = ()
    #: 这一行**来自顶层哪个键**（`volumes` / `chapters` / `foreshadowing` …）。
    #: 面板就按它分组 —— 来历就是分组，不必再造一层"这算卷还是算行"的判断。
    from_key: str = ""
    #: 除标题与正文之外那些"各说自己一件事"的格（`he_wants` / `he_loses` / `status` …）。
    #: 它们必须逐格留着：压成一句就回到了今天那个 `description` 一格装三件事的毛病。
    slots: Tuple[Tuple[str, str], ...] = ()


@dataclass(frozen=True)
class OutlinePart:
    """一组：一卷、一个顶层列表。`rows` 可以是空的（那它就是一段散文式的内容）。"""

    title: str
    span: str = ""
    rows: List[OutlineRow] = field(default_factory=list)
    #: 这一组里的散文字段（他要 / 他以为 / 卷末赌注升级 …），逐格留着。
    notes: List[Tuple[str, str]] = field(default_factory=list)
    #: 盘上原本嵌了几层。视图是**扁平的一条队列**（下一刀的本体形状就是这个），
    #: `depth` 只用来把层级画成缩进 —— 层级不是结构，画出来就够。
    depth: int = 0
    #: 这一组**最初来自顶层哪个键**（`volumes` / `acts` …），嵌套再深也不换。
    #: 与 `OutlineRow.from_key` 同一件事的另一半：行靠来历分组，组也要有来历。
    #: 没有它，"顶层每个键都要有下落"这句话对套三层的形状就是空的
    #: （那条判据在模型自己那份三层上第一次跑就当场红了：`volumes` 谁也没认领）。
    origin: str = ""


@dataclass(frozen=True)
class OutlineView:
    """一份大纲的完整读数。`parts` 空**不等于**"作者没写大纲"，看 `raw_top_keys`。"""

    #: 盘上有没有这个文件。没有才是真的没有。
    exists: bool = False
    #: 合法 JSON 且顶层是对象。读不出来 ⇒ 只有这一格能解释为什么全空。
    parsable: bool = False
    parse_error: str = ""
    parts: List[OutlinePart] = field(default_factory=list)
    #: 顶层认成"行"的那些（大纲直接把章节列表放在顶层的情形）。
    top_rows: List[OutlineRow] = field(default_factory=list)
    #: 顶层有内容但本模块读不成行的键 ⇒ **必须被消费者念出来**，不许静默。
    dropped_keys: List[Tuple[str, str]] = field(default_factory=list)
    #: 顶层那些散文（书名、一句话、主题、目标手感…）—— 这份文件的**自述**。
    #: 它单独立一格而不是混进 `parts`：混进去以后，一份只填了 `version` 的空大纲
    #: 会被算成"有内容"，正是 `readiness` 纪律 2 要避免的那种空壳（实测踩过一次）。
    meta: List[Tuple[str, str]] = field(default_factory=list)
    raw_top_keys: Tuple[str, ...] = ()

    @property
    def row_count(self) -> int:
        return len(self.top_rows) + sum(len(p.rows) for p in self.parts)

    @property
    def part_count(self) -> int:
        return len(self.parts)

    @property
    def has_anything(self) -> bool:
        """读得出**任何一格大纲内容**才算有。自述（`meta`）不算 —— 外壳不算内容。"""
        return bool(self.parts or self.top_rows or self.dropped_keys)

    def to_api(self) -> Dict[str, Any]:
        """交出面（`GET /api/outline` 的 `data`）。

        ⚠️ 这里交的是**投影读数**，不是模型 `.dict()`。今天这个端点交的是
        `wb.outline.dict()`，而 `manager._load` 在读不懂时给的是**空模型** ⇒
        面板收到 `volumes: []`，把"我们没读进来"演成"作者没写"（作者真书实测）。
        投影多带三格让界面能说真话：`exists / parsable / dropped_keys` ——
        面板画不出"这些内容我放不进任何格子"，就等于没说。
        """
        return {
            "exists": self.exists,
            "parsable": self.parsable,
            "parse_error": self.parse_error,
            "parts": [
                {
                    "title": p.title,
                    "span": p.span,
                    "depth": p.depth,
                    "origin": p.origin,
                    "notes": [{"key": k, "text": v} for k, v in p.notes],
                    "rows": [_row_to_dict(r) for r in p.rows],
                }
                for p in self.parts
            ],
            "top_rows": [_row_to_dict(r) for r in self.top_rows],
            "meta": [{"key": k, "text": v} for k, v in self.meta],
            "dropped_keys": [{"key": k, "shape": s} for k, s in self.dropped_keys],
            "row_count": self.row_count,
            "part_count": self.part_count,
        }


# ═══════════════════════════════════════════════════════════
# 投影本体（纯函数，不碰盘）
# ═══════════════════════════════════════════════════════════


def _shape_of(value: Any) -> str:
    """一个读不成行的值，怎么向作者说清它在那里。"""
    if isinstance(value, dict):
        return f"一份对象（{len(value)} 个键）"
    if isinstance(value, list):
        return f"{len(value)} 条"
    return f"{type(value).__name__}"


def _rows_from(items: List[Any], source: str) -> Tuple[List[OutlineRow], List[Tuple[str, str]]]:
    """一个 list（元素都不是容器）→ 行 + 读不成行的那些元素**与行内读不成的格**。

    `source` 是那个 list 在盘上的键名，**必须带上**：第一版只报「一条对象」，
    作者看到的是"有 6 处读不出"而不知道是 `volumes` 还是 `foreshadowing` 里的 ——
    那等于把"指名是哪一格"这半句说了个空头。同一格理由，每行都带 `from_key`，
    面板据此分组：**来历就是分组**，不再另判"这算一节还算一行"。
    """
    rows: List[OutlineRow] = []
    dropped: List[Tuple[str, str]] = []
    for i, item in enumerate(items):
        where = f"{source} 第 {i + 1} 条"
        if isinstance(item, dict):
            row, unnamed = _row_of(item, source)
            if row is not None:
                rows.append(row)
            dropped.extend((f"{where} › {k}", shape) for k, shape in unnamed)
            if row is None and not unnamed:
                dropped.append((where, _shape_of(item)))
        elif isinstance(item, str) and item.strip():
            rows.append(OutlineRow(
                heading="", text=item.strip(), source_key="(整条是散文)", from_key=source
            ))
        elif item is not None:
            dropped.append((where, _shape_of(item)))
    return rows, dropped


def _row_of(item: Mapping[str, Any], source: str) -> Tuple[Optional[OutlineRow], List[Tuple[str, str]]]:
    """一个 dict → 一行 + 这一行里**读不成一格**的那些键。

    ⚠️ 第二半是这个函数存在的理由，也是它差点没有的东西：第一版只交一行出来，
    `slots` 那一层把 `dict` 值和列表值一并滤掉了 —— 于是行内的 `hard_numbers`
    这类格子**当场蒸发，连一条 dropped_keys 都不留**。顶层那一层我盯得死死的
    （每个键要么读出来要么指名），同一件事往下走一层就没人管了。
    "一格都不许静默丢"若只在一层成立，它就在那一层以下不成立。
    """
    if _is_container(item):
        return None, []
    text_key, text = _pick_text(item)
    heading = _heading_of(item, text_key)
    slots: List[Tuple[str, str]] = []
    unnamed: List[Tuple[str, str]] = []
    for k, v in item.items():
        if k in _TITLE_KEYS or k in _SHELL_KEYS or k == text_key:
            continue
        if isinstance(v, (dict, list)) and _has_structure(v):
            unnamed.append((k, _shape_of(v)))
            continue
        text_value = _as_text(v)
        if text_value:
            slots.append((k, text_value))
    if not heading and not text and not slots and not unnamed:
        return None, []
    return OutlineRow(
        heading=heading, text=text, source_key=text_key,
        extra_keys=tuple(k for k, _ in slots), from_key=source, slots=tuple(slots),
    ), unnamed


def _has_structure(value: Any) -> bool:
    """这格下面还嵌着东西（dict，或装了 dict/list 的 list）⇒ 一行念不下。"""
    if isinstance(value, dict):
        return bool(value)
    if isinstance(value, list):
        return any(isinstance(x, (dict, list)) for x in value)
    return False


def _title_keys_present(item: Mapping[str, Any]) -> List[str]:
    return [k for k in _TITLE_KEYS if k in item and _as_text(item[k])]


def _heading_of(item: Mapping[str, Any], text_key: str) -> str:
    """标题 = 所有"标题类"格拼起来（正文那一格除外）。

    实测教训：章行是 `{chapter:"第1章", title:"采季", function:"…"}`，
    只取第一个命中的键会把「采季」吞掉 —— 面板上只剩"第1章"，作者认不出哪章是哪章。
    """
    parts = [_as_text(item[k]) for k in _TITLE_KEYS if k in item and _as_text(item[k])]
    parts = [p for p in parts if p != item.get(text_key)]
    return " ".join(parts)


def _pick_text(item: Mapping[str, Any]) -> Tuple[str, str]:
    """正文取**第一个非空**的候选键；命中即返回键名（面板要能报"这行来自哪一格"）。"""
    for k in _TEXT_KEYS:
        if k in item:
            text = _as_text(item[k])
            if text:
                return k, text
    return "", ""


def _nest_keys(item: Mapping[str, Any]) -> List[str]:
    """这个 dict 里"装着下一层"的那些键：值是 list，且元素里有 dict。

    判的是**结构事实**，不是键名 —— 按 `volumes` / `arcs` 这种名字认就是第二套口径，
    而那份文件的名字是它的主人起的。
    """
    return [
        k for k, v in item.items()
        if isinstance(v, list) and v and any(isinstance(x, dict) for x in v)
    ]


def _is_container(item: Mapping[str, Any]) -> bool:
    """只有"嵌着一列对象"才算容器。

    ⚠️ 这里曾经判过第二种容器：「除标题与正文外还有 ≥2 格散文 ⇒ 一段规划卡」，
    理由是卷有 `he_wants/he_believes/he_loses/end_bet` 五个槽。实测两连败：
    先按"≥3 格散文"把 12 个章行读成 12 张匿名空标题卡，改成"≥2 个并列槽"之后，
    带 `status` + `content` 的章行又掉了进去。**盘上不存在能区分"卷的卡"与"章的行"的外观**
    —— 那个区别是语义的，只有作者能给。所以现在不做这个判断：扁平 dict 一律成行，
    多出来的格逐格留在 `slots` 里，一行都不合并、一格都不丢。
    """
    return bool(_nest_keys(item))


def _collect_part(title: str, item: Mapping[str, Any], depth: int,
                  origin: str, path: str) -> Tuple[
    List[OutlinePart], List[Tuple[str, str]]
]:
    """一个"容器"dict → 它自己 + 它下面那些容器（扁平交回来，靠 `depth` 表示层级）。

    扁平而不是递归嵌套，是为了下一刀：本体要落成**一条队列 + 一张平表**，
    投影先按那个形状交出来，界面就不必先学一套树渲染。

    两个来历参数各管一件事，别合成一个：
    · `origin` 是这一串嵌套**最初来自顶层哪个键**，一路往下传、永不改；
    · `path` 是**指名读不出的那一格时用的前缀**（`volumes › 第 1 条 › arcs 第 2 条`），
      越往深处越具体，作者才能回到文件里改那一格。
    指名时不用 `title`：`title` 是作者起的名字（"第一卷"），念给他听他不知道那是
    `volumes` 里第几条，也没法据此改文件。（与 `_rows_from` 里那半句同一个口径。）
    """
    part = OutlinePart(title=title, span=_first_text(item, _SPAN_KEYS),
                       depth=depth, origin=origin)
    dropped: List[Tuple[str, str]] = []
    children: List[OutlinePart] = []
    here = path or title

    for key, value in item.items():
        if key in _SPAN_KEYS:
            continue
        if isinstance(value, list):
            if not value:
                continue
            for i, elem in enumerate(value):
                where = f"{here} › {key} 第 {i + 1} 条"
                if isinstance(elem, dict) and _is_container(elem):
                    sub_title = _first_text(elem, _TITLE_KEYS) or f"{key} 第 {i + 1} 组"
                    sub_parts, sub_dropped = _collect_part(sub_title, elem, depth + 1,
                                                           origin, where)
                    children.extend(sub_parts)
                    dropped.extend(sub_dropped)
                else:
                    row, unnamed = _row_of(elem, key) if isinstance(elem, dict) else (None, [])
                    if row is not None:
                        part.rows.append(row)
                    dropped.extend((f"{where} › {k}", shape) for k, shape in unnamed)
                    if isinstance(elem, str) and elem.strip():
                        part.rows.append(OutlineRow(
                            heading="", text=elem.strip(),
                            source_key="(整条是散文)", from_key=key,
                        ))
                    elif elem is not None and not isinstance(elem, (dict, str)):
                        dropped.append((where, _shape_of(elem)))
        elif isinstance(value, dict):
            if value:
                dropped.append((f"{here} › {key}", _shape_of(value)))
        else:
            text = _as_text(value)
            if text and key not in _SHELL_KEYS and not _is_title_of(title, key, item):
                part.notes.append((key, text))

    return [part, *children], dropped


def _is_title_of(title: str, key: str, item: Mapping[str, Any]) -> bool:
    """已经当过这组标题的那一格，不再重复成一条 note。"""
    return key in _TITLE_KEYS and _first_text(item, _TITLE_KEYS) == title and bool(title)


def project_outline(raw: Any) -> OutlineView:
    """盘上那一份（任意形状）→ 读数。不校验、不翻译、不丢内容。"""
    if not isinstance(raw, dict):
        return OutlineView(
            exists=True,
            parsable=False,
            parse_error=f"顶层应该是一个对象，实际是 {type(raw).__name__}",
        )

    view = OutlineView(exists=True, parsable=True, raw_top_keys=tuple(raw.keys()))
    meta_notes: List[Tuple[str, str]] = []

    for key, value in raw.items():
        if isinstance(value, list):
            if not value:
                continue
            if any(isinstance(v, dict) and _is_container(v) for v in value):
                for i, elem in enumerate(value):
                    if isinstance(elem, dict) and _is_container(elem):
                        sub_title = _first_text(elem, _TITLE_KEYS) or f"{key} 第 {i + 1} 组"
                        parts, dropped = _collect_part(sub_title, elem, 0, key, key)
                        view.parts.extend(parts)
                        view.dropped_keys.extend(dropped)
                    else:
                        view.dropped_keys.append((f"{key} 第 {i + 1} 条", _shape_of(elem)))
                continue
            rows, dropped = _rows_from(value, key)
            view.top_rows.extend(rows)
            view.dropped_keys.extend(dropped)
            if not rows and not dropped:
                view.dropped_keys.append((key, "空列表"))
            continue

        if isinstance(value, dict):
            # 顶层一个对象（`hard_numbers` / `protagonist_arc`）：是内容，但没有序列可读
            view.dropped_keys.append((key, _shape_of(value)))
            continue

        text = _as_text(value)
        if text and key not in _SHELL_KEYS:
            meta_notes.append((key, text))

    if meta_notes:
        # 顶层那些散文字段是**这份文件的自述**（书名、一句话、主题、目标手感…）。
        # 单立一格，不塞进 parts：塞进去以后，一份只写了 `version` 的空大纲会被读成
        # "有一组内容"，而 `has_anything` 就成了假阳性（`readiness` 纪律 2 说的空壳）。
        view.meta.extend(meta_notes)
    return view


# ═══════════════════════════════════════════════════════════
# 出口一：进 prompt 的那一段（原来 `outline_context_section` 那套自己的解析搬进这里）
# ═══════════════════════════════════════════════════════════


def _row_to_dict(r: OutlineRow) -> Dict[str, Any]:
    return {
        "heading": r.heading,
        "text": r.text,
        "source_key": r.source_key,
        "from": r.from_key,
        "extra": list(r.extra_keys),
        "slots": [{"key": k, "text": v} for k, v in r.slots],
    }


def render_for_prompt(view: OutlineView, budget: int = 1200) -> str:
    """大纲 → 念给模型的一段话。**读不懂与读得出但放不下，都在这里各说一句**。

    预算按行累加，超了就停下并**报出还差几条** —— 不说差额，模型会把"这里列了 3 条"
    当成"这本书只有 3 条"（与 `foundation_section` 那句"这里只列了 N 条"同一条纪律）。
    """
    if not view.exists:
        return ""
    if not view.parsable:
        # 这一句比沉默有用：模型至少知道自己看不见的不是"作者没写"
        return f"## 创作大纲\n（盘上有这份大纲，但读不出来：{view.parse_error}）"

    lines: List[str] = ["## 创作大纲"]
    used = len(lines[0])
    rows_listed = 0
    total = view.row_count
    stopped = False

    def emit(text: str) -> bool:
        """加一行；放不下就回 False。**分组头/槽这些说明行不计入 `rows_listed`** ——
        差额那句要报的是"几行大纲没念到"，不是"几物理行"，两个数混一次就成假数。
        """
        nonlocal used
        if used + len(text) + 1 > budget:
            return False
        lines.append(text)
        used += len(text) + 1
        return True

    def note_line(key: str, text: str) -> str:
        return f"{key}：{text[:60]}{'…' if len(text) > 60 else ''}"

    def clip(text: str, limit: int) -> str:
        return f"{text[:limit]}…" if len(text) > limit else text

    def row_lines(row: OutlineRow, pad: str) -> List[str]:
        """一行 = 标题 + 正文 + **逐格**的其余槽。

        槽必须念出来：卷那 6 行的内容**全在槽里**（`he_wants` / `he_believes` /
        `he_loses` / `end_bet`），只念 `text` 就等于把作者的规划读成一句话摘要。
        """
        out: List[str] = []
        label = f"{row.heading} — " if row.heading else ""
        if row.heading or row.text:
            out.append(f"{pad}· {label}{clip(row.text, 80)}")
        for key, value in row.slots:
            out.append(f"{pad}  {note_line(key, value)}")
        return out

    def emit_row(row: OutlineRow, pad: str) -> bool:
        """整行要么全念、要么整行不念。

        留下一半（念了 `he_wants` 没念 `end_bet`）比不念更坏：模型会以为这一卷的赌注
        就是它看到的那样，而实际上那一格被预算切掉了。差额因此是**真·行数**。
        """
        nonlocal rows_listed
        body = row_lines(row, pad)
        if used + sum(len(line) + 1 for line in body) > budget:
            return False
        for line in body:
            emit(line)
        rows_listed += 1
        return True

    # 自述先念（书名 / 一句话 / 主题 / 目标手感这几格是模型每轮都想要的口径），
    # 但它**不算大纲的行数**：只填了这几格的书，大纲仍然是空的（与 `has_anything` 同一条判据）。
    if view.meta:
        if not emit("（这份文件的自述）"):
            stopped = True
        for key, value in view.meta:
            if not emit(f"  {note_line(key, value)}"):
                stopped = True
                break

    for part in view.parts:
        pad = "  " * (part.depth + 1)
        # ⚠️ 这里不许 `.strip()`：第一版顺手 strip 过，结果 depth 那一整列白算，
        # 卷与篇章念成同级，模型分不清"这一行属于哪一卷"。
        head = f"{pad}· {part.title}" + (f"（{part.span}）" if part.span else "")
        if part.title and not emit(head):
            stopped = True
            break
        for key, note in part.notes:
            if not emit(f"{pad}  {note_line(key, note)}"):
                stopped = True
                break
        for row in part.rows:
            if not emit_row(row, pad + "  "):
                stopped = True
                break
        if stopped:
            break

    # 顶层那些行按**来历键**分组念：`volumes`（6 行）与 `volume_1_chapters`（12 行）
    # 是两种东西，混成一串点就没人知道哪串是卷、哪串是章。
    if not stopped:
        seen: List[str] = []
        for row in view.top_rows:
            if row.from_key not in seen:
                seen.append(row.from_key)
        for key in seen:
            if not emit(f"· 来自「{key}」（{sum(1 for r in view.top_rows if r.from_key == key)} 行）"):
                stopped = True
                break
            for row in view.top_rows:
                if row.from_key != key:
                    continue
                if not emit_row(row, "  "):
                    stopped = True
                    break
            if stopped:
                break

    if stopped:
        lines.append(
            f"  …（预算到这里；这份大纲认得出 {total} 行，上面**整行念全**的有 {rows_listed} 行。"
            "别把念到的条数当成全部——要其余就 read_file 这份大纲）"
        )
    if view.dropped_keys:
        names = "、".join(k for k, _ in view.dropped_keys[:6])
        lines.append(
            f"  ⚠️ 这份大纲里另有 {len(view.dropped_keys)} 处内容系统里没有格子放"
            f"（{names}{'等' if len(view.dropped_keys) > 6 else ''}），上面一条都没念到它们；"
            "那些字确实写在盘上，要它们得 read_file 原文——**别按上面看到的推断这本书只有这些**。"
        )
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════
# 出口二：IO（路径权威只有一个产地：`StorageConfig.get_world_bible_dir`）
# ═══════════════════════════════════════════════════════════


def read_outline_view(project_path: Path) -> OutlineView:
    """读一份大纲的盘上现场 → 投影。**只读，不建目录**（`create=False`）。"""
    from app.services.summary.storage_config import StorageConfig

    path = StorageConfig.get_world_bible_dir(Path(project_path), create=False) / "outline.json"
    if not path.exists():
        return OutlineView(exists=False)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return OutlineView(
            exists=True, parsable=False,
            parse_error=f"不是合法的 JSON（第 {e.lineno} 行：{e.msg}）",
        )
    except OSError as e:
        return OutlineView(
            exists=True, parsable=False,
            parse_error=f"读不出来（{e.strerror or e.__class__.__name__}）",
        )
    return project_outline(raw)

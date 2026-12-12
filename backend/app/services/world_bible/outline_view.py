"""大纲的读侧 —— 按**本体的 schema** 读一次，读不懂就把"哪一条缺哪一格"指名到行。

2026-11-03 这一只模块换过一次心脏。上一刀（同日 N47）立它的时候，盘上那份是 agent 自创的
形状（`he_wants` / `reveal_ladder` / `volume_1_chapters` …），而写侧模型是三层树，
两边谁也不认谁 ⇒ 那时它背着一张"任意形状都尽力读出"的认法表（`_TITLE_KEYS`/`_TEXT_KEYS`/
`_SPAN_KEYS`/`_SHELL_KEYS` 四张），目的是**不许把读不懂演成没有**。
作者随后定了四条：卷表先做两格、不要软上限、**旧大纲清理丢弃不做兼容**、撤掉"先不开大纲"的禁令。
本体落成「一条事件队列 + 一张卷的平表」之后，那四张认法表就成了纯粹的**兼容层**——它服务的
那个对象（那份没人认领的形状）已经不存在了，于是整条撤掉。

⚠️ 撤兼容层**不等于**回到上一刀治的那个病。「读不懂 ≠ 没有」这一半原样留着，而且换了个
更硬的做法：以前是"能读多少读多少"，现在是"读不懂就**指名是哪一条缺哪一格**"
（`missing_cells` 逐条列出来，面板与注入段都念它）。两种做法都不许把一份盘上真有字的
文件说成"这本书还没写大纲"——那是本模块存在的理由，与形状无关。

三条约束（与上一刀同，各防一种谎）：
· **不重新解释**。这一层不替作者把五格补全、不猜"这句大概是递"，报错时也不给内容建议。
  空着就是空着，界面上明写"这格还没填"。
· **不静默丢**。盘上有、模型里没有的键一律进 `unknown_keys` 逐格指名（`extra='allow'`
  只是把它们保住，"保住"与"有人看见"是两件事）。
· **一个消费者都不许自己再解析一遍**。判据
  `tests/test_project_structure.py::test_the_outline_lives_in_exactly_one_place` 盯着这件事。

两面分开交，这一刀顺手把 N39 那条不对称收平：
· `to_api()` = **作者面**：全部条目都交，带 `adoption`，待打标的照看得见（他要照着它批）。
· `render_for_prompt()` = **agent 面**：只念已采纳的条目，待打标那几条**整条不念并申报数量**；
  内容格全空的**空壳**同样折成一句汇总（§十二 缺 2）—— 作者面照旧逐格给 `blank`。
  判据只有一个产地（`models.is_adopted`），两面共用它 —— 以前这一格是"大纲内容进上下文
  **不过** `is_adopted`"，于是 `edit_world_bible` 说"agent 读不到自己刚建的那条"，
  常驻段却把它原样念给模型看，两句相反的话同时在场。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pydantic import ValidationError

from .models import (
    PROPOSED_EDIT_FIELD,
    AdoptionState,
    Edge,
    Outline,
    ProposedEdit,
    is_adopted,
    pending_edit_on,
    proposal_to_api,
)

# ═══════════════════════════════════════════════════════════
# 九格 + 分组两格（目标 · 押）+ 线：显示名的唯一产地
# ═══════════════════════════════════════════════════════════
#
# ⚠️ 中文名住在这儿、由后端随读数一起交出（每一格带 `label`），**前端不许再拼一份**——
# 那等于给同一个名字两个家，改一处忘一处，作者看到的和模型看到的早晚分叉。
# 顺序就是这一行的阅读顺序：写 → 冲突形态 → 选择代价 → 信息差 → 进钩 → 出钩 → 情绪落点
# → 设定校验 → 伏笔标记（写是唯一必填，其余七样围绕它）。
#
# 第三栏 `hint` 是**这一格在填什么**的一句人话（2026-12-02：画布上「押」「出钩」这种两三个字的
# 牌匾新人读不出是什么意思）。它只有两个读者：抽屉里格名下面那一行小字、卡上格名的悬停提示。
# ⚠️ 它**不进 agent 面**（`render_for_prompt` 一个字的 hint 都不念）：模型已经付过两份学费
# ——`models.py` 每格自带的中文说明 + `bible_edit_tool` 那九条 —— 再念一遍就是每轮白涨料。
# 那句人话的**口径**在 [docs/outline-canvas-guide.md](../../../docs/outline-canvas-guide.md) §四/§五，
# 由 `test_a_hint_exists_for_every_cell_and_says_what_the_guide_says` 逐格对账（漂了当场红）。

#: 一条事件的九格：(模型字段, 对作者说话的名字, 这一格在填什么)。
EVENT_CELLS: Tuple[Tuple[str, str, str], ...] = (
    ("happen", "写", "这一场实际发生了什么，一句话就够（唯一必填）"),
    ("conflict_shape", "冲突形态", "什么在挡着他、怎么挡——阻力长在哪儿"),
    ("choice_cost", "选择代价", "他为了往前走，交出了什么"),
    ("info_gap", "信息差", "谁知道、谁不知道——读者手里比哪个角色多一张牌"),
    ("hook_in", "进钩", "这一场凭什么把读者接住——接的是上一场留下的哪个问题"),
    ("hook_out", "出钩", "读者带着哪个没答的问题离开这一场——他就是靠这个往下翻"),
    ("emotion_beat", "情绪落点", "读完这一场读者该是什么感觉：爽 / 紧张 / 憋屈 / 期待，一个词"),
    ("setting_check", "设定校验", "这一场用到或守住了哪条设定——有没有跟自己前面写的打架"),
    ("foreshadow", "伏笔标记", "这一场挖的坑或填的坑——写明是哪一条，别只写「伏笔」"),
)

#: 一条事件的**身份格**：卡片名。作者可以改；空着就是空着（界面给"未命名"占位，不拿 id 顶替）。
#: ⚠️ 它**不进** `EVENT_CELLS` —— 那份名单是「九格内容」，名字是身份，不是内容。
#: 与分组的 `GROUP_NAME_CELL` 同一个道理（名字要能显示、也能改，所以也得占一格）。
EVENT_NAME_CELL: Tuple[str, str, str] = ("label", "卡片名", "这张卡在你自己眼里叫什么——空着界面上显示「未命名」")

#: 投影交给前端的那一行事件：**身份格在前，九格内容在后**。
EVENT_ROW_CELLS: Tuple[Tuple[str, str, str], ...] = (EVENT_NAME_CELL,) + EVENT_CELLS

#: 分组的**内容格**：目标（方向）＋ 押（这一段读者在等什么）。核心矛盾 / 情绪弧线 / 人物弧线
#: 都搬去 `Thread`（线）了 —— 它们是跨节点的轨迹，不再是分组的格子。
#: 「爆」「果」刻意不加格（能现算的都是投影，别当事实存）；理由写在 `models.Group` 的类注释里，
#: 这一格名单与那份模型字段由 `test_the_four_tables_are_what_the_author_settled` 钉成**同一个集合**。
GROUP_CELLS: Tuple[Tuple[str, str, str], ...] = (
    ("goal", "目标", "这一段要把故事推到哪儿、这一卷凭什么存在"),
    ("bet", "押", "这一段读者在等什么——你欠下的一次兑现；兑现它的那场就是「爆」"),
)

#: 分组的**身份格**：名字既要显示、又要能改，所以投影里也得占一格。
#: ⚠️ 它**不进** `GROUP_CELLS` —— `name` 是身份，`goal` 才是内容。
GROUP_NAME_CELL: Tuple[str, str, str] = ("name", "分组名", "这一卷 / 这一段叫什么——你自己认得出的那个名字")

#: 投影交给前端的那一行：**身份格在前，内容格在后**。
GROUP_ROW_CELLS: Tuple[Tuple[str, str, str], ...] = (GROUP_NAME_CELL,) + GROUP_CELLS

#: 线的**身份格**（线只有名字 + 颜色，没有内容格）。
THREAD_NAME_CELL: Tuple[str, str, str] = ("name", "线名", "这条线跟踪的变化叫什么——人物弧 / 矛盾 / 伏笔")


def _text(value: Any) -> str:
    """把一格值压成一句话。**只认真实存在的形态**，不为假想情况加分支。"""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "、".join(t for t in (_text(v) for v in value) if t)
    return ""


# ═══════════════════════════════════════════════════════════
# 读数
# ═══════════════════════════════════════════════════════════


@dataclass(frozen=True)
class OutlineRow:
    """队列里的一行，或卷表里的一行。`cells` 是**有序**的 (字段, 显示名, 文本)。

    空着的那格留在 `cells` 里（文本为空）而不是滤掉：滤掉以后界面上就看不出
    "这一行有五个格子、只填了两个"，而作者要的正是知道还缺哪一格。

    `adoption` 存的是**枚举成员或 None**，不是字符串 —— 因为可见性判据 `is_adopted`
    用的是身份比较（`is not AdoptionState.PENDING`）。存成 `"pending"` 的话，
    `"pending" is not AdoptionState.PENDING` 为真 ⇒ 一条待打标的会被当成已采纳念给模型，
    而这个洞在任何"顺手 == 比一下"的写法里都看不见。这一格宁可是枚举。
    """

    id: str
    label: str                                     # 作者起的显示名；空着就是空着（**不拿 id 顶替**）
    cells: Tuple[Tuple[str, str, str], ...]
    adoption: Optional[AdoptionState] = None       # None=没记过（视作已采纳）
    chapters: Tuple[str, ...] = ()                 # 只有事件带：写进哪几章（规范章身份，标签式）
    groups: Tuple[str, ...] = ()                   # 只有事件带：属于哪几个分组（标签式）
    threads: Tuple[str, ...] = ()                  # 只有事件带：落在哪几条线上（标签式）
    #: 这一行上挂着的**待采纳改法**（v1.28）。名字与条目里那一格**同名**，
    #: 所以 `models.pending_edit_on` 这一条判据在条目上、在读数上给的是同一个答案 ——
    #: 在读数上另起一个名字（`has_proposal` 之类），就会长出"面板看得见、注入段数不出"那种裂缝。
    proposed_edit: Optional[ProposedEdit] = None

    @property
    def visible_to_agent(self) -> bool:
        """这一条进不进模型的眼。**唯一判据**：`models.is_adopted`（这一层不再判一遍）。"""
        return is_adopted(self)

    @property
    def blanks(self) -> List[str]:
        return [name for _, name, text in self.cells if not text]


@dataclass(frozen=True)
class OutlineView:
    """一份大纲的读数。`exists and not parsable` 与 `not exists` 是**两件不同的事**。"""

    exists: bool = False
    parsable: bool = False
    parse_error: str = ""
    #: 读不懂时的逐条下落：("events 第 2 条", "缺这一格：happen")。面板与注入段都念它。
    missing_cells: List[Tuple[str, str]] = field(default_factory=list)
    events: List[OutlineRow] = field(default_factory=list)
    edges: List[Edge] = field(default_factory=list)          # 因果边（from_id → to_id，main 主线）
    groups: List[OutlineRow] = field(default_factory=list)   # 分组（name + goal）
    threads: List[OutlineRow] = field(default_factory=list)  # 线（name + color）
    #: 盘上有、模型里没有的键 ⇒ **必须被消费者念出来**，不许静默。
    unknown_keys: List[Tuple[str, str]] = field(default_factory=list)
    #: 章身份 → 显示名（`第3章「清场夜」`）。由 `read_outline_view` 现算交进来；
    #: 投影本体（`project_outline`）不碰章节存储，所以纯投影里这一格是空的。
    chapter_labels: Dict[str, str] = field(default_factory=dict)

    @property
    def event_count(self) -> int:
        return len(self.events)

    @property
    def group_count(self) -> int:
        return len(self.groups)

    @property
    def thread_count(self) -> int:
        return len(self.threads)

    @property
    def pending_rows(self) -> List[OutlineRow]:
        return [r for r in (*self.events, *self.groups, *self.threads) if not r.visible_to_agent]

    @property
    def proposal_rows(self) -> List[OutlineRow]:
        """挂着**待采纳改法**的那些行（判据同一条：`models.pending_edit_on`）。

        与 `pending_rows` 是两个集合、两种等待：这里是"作者已定的条目，但他填的某几格
        有人想改"，行本身照常进模型的眼。
        """
        return [r for r in (*self.events, *self.groups, *self.threads)
                if pending_edit_on(r) is not None]

    @property
    def visible_events(self) -> List[OutlineRow]:
        return [r for r in self.events if r.visible_to_agent]

    def main_chains(self, visible_only: bool = True) -> List[List[str]]:
        """`main` 边连出来的**主线链**（派生的视图，不落盘）。

        为什么是"链列表"而不是一条链：写侧有校验（`graph_rules`），但盘上的文件可能被手改。
        读到多条起点时，如实交出每一条，比替作者挑一条再假装其余不存在要好。
        坏的环也在这里被截断成一条 —— 渲染那一层不必自己再判一次。
        """
        rows = self.visible_events if visible_only else self.events
        ids = [r.id for r in rows]
        known = set(ids)
        nxt: Dict[str, str] = {}
        prev: Dict[str, str] = {}
        for edge in self.edges:
            if not edge.main or edge.from_id not in known or edge.to_id not in known:
                continue
            nxt.setdefault(edge.from_id, edge.to_id)
            prev.setdefault(edge.to_id, edge.from_id)

        chains: List[List[str]] = []
        seen: set = set()
        for start in ids:
            # 起点的判据：**有主线后继、没有主线前驱**。既无前驱也无后继的孤立场
            # 不属于主线（它归「主线之外」），不许在这里被当成一条只有自己的链。
            if start in prev or start in seen or start not in nxt:
                continue
            chain: List[str] = []
            cur = start
            while cur in known and cur not in seen:
                chain.append(cur)
                seen.add(cur)
                cur = nxt.get(cur)
            chains.append(chain)
        # 没走到的只剩"指向坏环"的那几条（有主线前驱、却从任何起点都走不到）：
        # 各起一条，别把它们藏起来。既无主线前驱也无主线后继的孤立场**不属于主线**。
        for start in ids:
            if start in seen or start not in prev:
                continue
            chain = []
            cur = start
            while cur in known and cur not in seen:
                chain.append(cur)
                seen.add(cur)
                cur = nxt.get(cur)
            if chain:
                chains.append(chain)
        return chains

    def by_chapter(self, chapter_id: str, visible_only: bool = True) -> List[OutlineRow]:
        """哪几场戏写进了这一章（按主线先后，主线外的按盘上顺序）。"""
        rows = [
            r for r in self.events
            if chapter_id in r.chapters and (r.visible_to_agent or not visible_only)
        ]
        if not rows:
            return []
        position: Dict[str, int] = {}
        for chain in self.main_chains(visible_only):
            for index, event_id in enumerate(chain):
                position.setdefault(event_id, index)
        file_order = {r.id: i for i, r in enumerate(self.events)}
        return sorted(
            rows,
            key=lambda r: (
                r.id not in position,
                position.get(r.id, 0),
                file_order.get(r.id, 0),
            ),
        )

    def chapter_display(self, chapter_id: str) -> str:
        """章身份的显示话。**有映射却查不到 = 这一章已经不在书里**，不是"没标章"。"""
        if not self.chapter_labels:
            return chapter_id
        return self.chapter_labels.get(chapter_id) or f"{chapter_id}（已不在书里）"

    @property
    def has_content(self) -> bool:
        """读得出**任何一条大纲内容**才算有。外壳（version 那几格）不算。"""
        return bool(self.events or self.edges or self.groups or self.threads)

    @property
    def has_anything(self) -> bool:
        """盘上这一格有没有字。含"有字但系统没格子放"那一档 ⇒ 不演空。"""
        return bool(self.events or self.edges or self.groups or self.threads or self.unknown_keys)

    def to_api(self) -> Dict[str, Any]:
        """**作者面**：全部条目都交，带采纳态（他要照着这一份决定批哪一条）。"""
        return {
            "exists": self.exists,
            "parsable": self.parsable,
            "parse_error": self.parse_error,
            "missing_cells": [{"where": w, "what": c} for w, c in self.missing_cells],
            "events": [_row_to_dict(r) for r in self.events],
            "edges": [{"id": e.id, "from_id": e.from_id, "to_id": e.to_id, "main": e.main}
                      for e in self.edges],
            "groups": [_row_to_dict(r) for r in self.groups],
            "threads": [_row_to_dict(r) for r in self.threads],
            "unknown_keys": [{"key": k, "shape": s} for k, s in self.unknown_keys],
            "chapter_labels": dict(self.chapter_labels),
            "event_count": self.event_count,
            "group_count": self.group_count,
            "thread_count": self.thread_count,
            "pending_count": len(self.pending_rows),
            "proposal_count": len(self.proposal_rows),
            "cell_labels": {
                "events": [{"key": k, "label": n, "hint": h} for k, n, h in EVENT_ROW_CELLS],
                "groups": [{"key": k, "label": n, "hint": h} for k, n, h in GROUP_ROW_CELLS],
                "threads": [{"key": k, "label": n, "hint": h} for k, n, h in (THREAD_NAME_CELL,)],
            },
        }


def _row_to_dict(r: OutlineRow) -> Dict[str, Any]:
    return {
        "id": r.id,
        "label": r.label,
        "cells": [{"key": k, "label": n, "text": t, "blank": not t} for k, n, t in r.cells],
        "adoption": r.adoption.value if r.adoption else None,
        "chapters": list(r.chapters),
        "groups": list(r.groups),
        "threads": list(r.threads),
        PROPOSED_EDIT_FIELD: proposal_to_api(r, {k: n for k, n, _t in r.cells}),
    }


# ═══════════════════════════════════════════════════════════
# 投影（纯函数，不碰盘）
# ═══════════════════════════════════════════════════════════


def _shape(value: Any) -> str:
    if isinstance(value, dict):
        return f"一份对象（{len(value)} 个键）"
    if isinstance(value, list):
        return f"{len(value)} 条"
    return _text(value)[:40] or type(value).__name__


def _collect_unknown(extra: Dict[str, Any], prefix: str,
                     out: List[Tuple[str, str]]) -> None:
    """`model_extra` 里剩下的就是"模型没这一格"的那些（pydantic 已经替我们滤过一遍）。"""
    for key, value in extra.items():
        out.append((f"{prefix} › {key}", _shape(value)))


def _cells_of(entry: Any, spec: Tuple[Tuple[str, str, str], ...]) -> Tuple[Tuple[str, str, str], ...]:
    # 第三栏 hint 不进 `OutlineRow.cells`：那一份是**这一行的数据**（键、名、值），
    # 而 hint 是格子的静态说明，随 `cell_labels` 交一次就够（两处各带一份就会漂）。
    return tuple((key, name, _text(getattr(entry, key, ""))) for key, name, _hint in spec)


# ═══════════════════════════════════════════════════════════
# 空壳（spec §十二 缺 2）：只有身份、没有内容的行
# ═══════════════════════════════════════════════════════════
#
# 「空壳」的判据只有一条，而且它就写在本模块已有的那组注释里：
# **身份格（事件 `label`、分组 `name`）不是内容格**（见 `EVENT_NAME_CELL` /
# `GROUP_NAME_CELL`）。所以「作者起了个名、内容格一格没填」与「连名都还没起」
# 是同一件事——这一行没有承载任何作者写下的剧情。
#
# 为什么只折注入侧、不拦写侧：「先占个位、回头再补」是正当意图，拦 `happen=""`
# 等于惩罚作者的正常动作。真正该改的是它凭什么占用模型的注意力（§十二 原话）。
# 作者面（`to_api`）**一个字都不动**：卡片照常画、`blank: true` 照给——他要补的就是它。


def _content_is_blank(row: OutlineRow, name_key: str) -> bool:
    """除身份格以外，这一行的内容格是不是**一格都没写**。"""
    return not any(text for key, _name, text in row.cells if key != name_key)


def event_is_shell(row: OutlineRow) -> bool:
    """一场戏是不是空壳：九格内容全空（卡片名填没填都算——名字是身份，不是内容）。"""
    return _content_is_blank(row, EVENT_NAME_CELL[0])


def group_is_shell(row: OutlineRow) -> bool:
    """一个分组是不是空壳：内容格（`goal`，P3 之后再加 `bet`）全空。"""
    return _content_is_blank(row, GROUP_NAME_CELL[0])


def project_outline(raw: Any, chapter_labels: Optional[Dict[str, str]] = None) -> OutlineView:
    """盘上那一份（合法 JSON 的对象）→ 读数。

    两条下落，都不许演空：
    · 对得上 schema ⇒ 交出全部条目（含待打标那些，作者面要看得见）+ 模型外键逐格指名。
    · 对不上 ⇒ `parsable=False`，并把"哪一条缺哪一格"**逐条列出来**，不再笼统一句"读不懂"。
      也不"尽力读出能读的"：那会让人以为一份缺 `happen` 的文件"读出 3 步"是真的，
      而那 3 步其实是被猜出来的。

    ⚠️ 顶层那些模型外的键（旧那本的 `logline`/`theme`/`hard_numbers`…）在这里仍然要指名 ——
    这一层不认它们是内容，但**绝不假装它们不在**。
    """
    if not isinstance(raw, dict):
        return OutlineView(
            exists=True,
            parsable=False,
            parse_error=f"顶层应该是一个对象，实际是 {type(raw).__name__}",
        )

    unknown: List[Tuple[str, str]] = []
    _collect_unknown({k: v for k, v in raw.items() if k not in Outline.model_fields},
                     "顶层", unknown)

    try:
        outline = Outline(**raw)
    except ValidationError as e:
        return OutlineView(
            exists=True,
            parsable=False,
            parse_error=_error_head(e),
            missing_cells=_error_where(e),
            unknown_keys=unknown,
        )

    events = [
        OutlineRow(
            id=_text(ev.id),
            # 卡片名空着就是空着：**不回落成 id**（`ev_003` 只有代码用，作者拿它做不了任何事）。
            # 界面上空名字由前端给一句"未命名"占位。
            label=_text(ev.label),
            cells=_cells_of(ev, EVENT_ROW_CELLS),
            adoption=ev.adoption,
            chapters=tuple(_text(v) for v in ev.chapters if _text(v)),
            groups=tuple(_text(v) for v in ev.groups if _text(v)),
            threads=tuple(_text(v) for v in ev.threads if _text(v)),
            proposed_edit=ev.proposed_edit,
        )
        for ev in outline.events
    ]
    groups = [
        OutlineRow(
            id=_text(g.id), label=_text(g.name),
            cells=_cells_of(g, GROUP_ROW_CELLS),
            adoption=g.adoption,
            proposed_edit=g.proposed_edit,
        )
        for g in outline.groups
    ]
    threads = [
        OutlineRow(
            id=_text(t.id), label=_text(t.name),
            cells=_cells_of(t, (THREAD_NAME_CELL,)),
            adoption=t.adoption,
            proposed_edit=t.proposed_edit,
        )
        for t in outline.threads
    ]

    # 行内的模型外键也要指名（顶层指名过一遍不代表行内那格有人看见）。
    for index, ev in enumerate(outline.events):
        _collect_unknown(dict(ev.model_extra or {}), f"events 第 {index + 1} 条", unknown)
    for index, g in enumerate(outline.groups):
        _collect_unknown(dict(g.model_extra or {}), f"groups 第 {index + 1} 条", unknown)
    for index, t in enumerate(outline.threads):
        _collect_unknown(dict(t.model_extra or {}), f"threads 第 {index + 1} 条", unknown)

    return OutlineView(exists=True, parsable=True, events=events,
                       edges=list(outline.edges), groups=groups, threads=threads,
                       unknown_keys=unknown, chapter_labels=dict(chapter_labels or {}))


def _error_head(error: ValidationError) -> str:
    """那句要念给面板与模型的第一行（不带逐条清单）。"""
    return f"这份文件对不上大纲的形状（{len(error.errors())} 处对不上）"


def _error_where(error: ValidationError) -> List[Tuple[str, str]]:
    """pydantic 的 `loc` 链 → 作者能回去改的位置 + 缺哪一格。

    ⚠️ 措辞只许说**结构事实**（哪一格缺、哪一格类型不对），不许顺手补一句
    "这里应该写发生什么"那种内容建议 —— 那等于这一层开始替作者写大纲。
    """
    out: List[Tuple[str, str]] = []
    for err in error.errors()[:12]:
        loc = list(err.get("loc", ()))
        strs = [str(p) for p in loc]
        index = next((i for i, p in enumerate(loc) if isinstance(p, int)), None)
        if index is not None:
            tail = f" › {' › '.join(strs[index + 1:])}" if len(strs) > index + 1 else ""
            where = f"{strs[0]} 第 {loc[index] + 1} 条{tail}"
        else:
            where = " › ".join(strs) or "顶层"
        kind = str(err.get("type", ""))
        leaf = strs[-1] if strs else ""
        if kind.endswith("missing"):
            what = f"缺这一格：{leaf}"
        elif kind.endswith("type"):
            what = f"{leaf} 这一格类型不对（{err.get('msg')}）"
        else:
            what = err.get("msg") or kind
        out.append((where, what))
    return out


# ═══════════════════════════════════════════════════════════
# 出口一：念给模型的那一段（**只念已采纳的**，见模块头那条不对称）
# ═══════════════════════════════════════════════════════════


def render_for_prompt(
    view: OutlineView,
    budget: int = 2000,
    current_chapter: Optional[str] = None,
) -> str:
    """大纲 → 一段话。**没有 / 读不懂 / 有但没格子放**三种"看不见"各说一句。

    `current_chapter` 给的是规范章身份（`chapter_00012`）。给了就把**这一章对应的那几场**
    九格全念、并标出主线上的前后继；其余场只念一行索引 —— 写这一章真正需要的就这些，
    而索引让"整张图有多少场、怎么排"在预算内始终看得见。

    **空壳折成一句汇总**（spec §十二 缺 2；判据见上面的「空壳」小节）：内容格全空的场、
    只起了名的分组、没有一场挂上的线，都不再逐行占预算，只在尾巴上报一个数。
    两件事不受影响，各有各的判据钉着：
    · 作者面（`to_api`）一个字不少 —— 面板要照着空壳补，`blank: true` 必须照给；
    · 凡是**写过字的格子**照原样念 —— 折的是"这行没内容"，不是"这行的内容"。
    """
    if not view.exists:
        return ""
    if not view.parsable:
        detail = "；".join(f"{w}：{c}" for w, c in view.missing_cells[:4])
        return (
            "## 创作大纲\n（盘上有这份大纲，但系统读不懂："
            f"{view.parse_error}{('，具体是 ' + detail) if detail else ''}。"
            "内容没被改动也没被删——是我们对不上它的形状。"
            "别据此说作者没写大纲，要原文就 read_file 这份。）"
        )

    #: 读得懂、却一句话都没得念（两条列表都空、没待打标、也没模型外的键）⇒ **整段不出**。
    #: 留一个光秃秃的 `## 创作大纲` 在每轮都付的上下文里，正是这一格被治过的那个形状：
    #: 模型被承诺有一节，翻过去是空的（N47 现场）。"这本书还没有一条大纲"那句话由
    #: `foundation_section` 的 `empty` 那一支说（那里有别的四格并排、有计数），
    #: 不在这里说第二遍 —— 一条事实一个家。
    if not view.has_content and not view.unknown_keys and not view.pending_rows:
        return ""

    readable_events = view.visible_events
    by_id = {r.id: r for r in readable_events}
    _HOOK_IN = next(key for key, _name, _hint in EVENT_CELLS if _name == "进钩")
    _HOOK_OUT = next(key for key, _name, _hint in EVENT_CELLS if _name == "出钩")

    def name_of(row: OutlineRow) -> str:
        return f"《{row.label}》" if row.label else "（未命名）"

    def chapter_marks(row: OutlineRow) -> str:
        return "、".join(view.chapter_display(c) for c in row.chapters)

    def cells_of(row: OutlineRow) -> Dict[str, str]:
        return {key: text for key, _name, text in row.cells}

    def compact(row: OutlineRow) -> str:
        """索引那一行：**只念这一场是什么**。九格细节留给当前章与 read_file。"""
        head = f"· {row.id}{name_of(row)}"
        marks = chapter_marks(row)
        if marks:
            head += f"（{marks}）"
        if current_chapter and current_chapter in row.chapters:
            head += " ← 当前章"
        happen = cells_of(row).get(EVENT_CELLS[0][0], "")
        return head + (f" 写：{happen}" if happen else "（「写」这一格还空着）")

    def full_block(row: OutlineRow) -> List[str]:
        """当前章那一场：九格全念，外加主线前后与因果边（改起来要知道接哪儿）。"""
        head = f"· {row.id}{name_of(row)}"
        marks = chapter_marks(row)
        if marks:
            head += f"（{marks}）"
        out = [head]
        for key, name, text in row.cells:
            if key == EVENT_NAME_CELL[0]:
                continue
            if text:
                out.append(f"  {name}：{text}")
        blanks = [name for key, name, text in row.cells
                  if not text and key != EVENT_NAME_CELL[0]]
        if blanks:
            out.append(f"  还缺：{'、'.join(blanks)}")

        prev_id = next((e.from_id for e in view.edges
                        if e.main and e.to_id == row.id and e.from_id in by_id), None)
        next_id = next((e.to_id for e in view.edges
                        if e.main and e.from_id == row.id and e.to_id in by_id), None)
        if prev_id:
            prev = by_id[prev_id]
            hook = cells_of(prev).get(_HOOK_OUT, "")
            out.append(f"  上一场：{prev_id}{name_of(prev)}" + (f" 出钩：{hook}" if hook else ""))
        if next_id:
            nxt = by_id[next_id]
            hook = cells_of(nxt).get(_HOOK_IN, "")
            out.append(f"  下一场：{next_id}{name_of(nxt)}" + (f" 进钩：{hook}" if hook else ""))
        around = [e for e in view.edges
                  if (e.from_id == row.id or e.to_id == row.id)
                  and e.from_id in by_id and e.to_id in by_id]
        if around:
            out.append("  因果：" + "；".join(
                f"{e.from_id} → {e.to_id}（{'主线' if e.main else '支线'}）" for e in around))
        if row.groups:
            out.append("  分组：" + "、".join(group_names.get(g, g) for g in row.groups))
        if row.threads:
            out.append("  线：" + "、".join(thread_names.get(t, t) for t in row.threads))
        return out

    def group_block(row: OutlineRow, first: bool) -> List[str]:
        out = ["【分组】", f"· 《{row.label}》｜{row.id}"] if first \
            else [f"· 《{row.label}》｜{row.id}"]
        for key, name, text in row.cells:
            if key == GROUP_NAME_CELL[0]:
                # 名字已经念在上一行的《》里了 —— 同一句话在一段里念两遍是纯噪音
                continue
            out.append(f"  {name}：{text or '（还没填）'}")
        return out

    readable_groups = [r for r in view.groups if r.visible_to_agent]
    readable_threads = [r for r in view.threads if r.visible_to_agent]
    group_names = {r.id: f"《{r.label}》" if r.label else r.id for r in readable_groups}
    thread_names = {r.id: f"《{r.label}》" if r.label else r.id for r in readable_threads}

    # ── 空壳分流（§十二 缺 2）：内容格全空的行不再逐条占行，只报一个数 ──
    # 一条线的"内容"不在它自己身上（`Thread` 只有名字 + 颜色），在它经过的场
    # ——所以"这条线有没有场挂着"才是它的空壳判据。挂没挂认**全部事件**（含待打标那些）：
    # 那是作者写在盘上的结构事实，而"读不到"那句话由下面的待采纳申报另说。
    attached_threads = {t for r in view.events for t in r.threads}
    shell_events = [r for r in readable_events if event_is_shell(r)]
    listed_events = [r for r in readable_events if not event_is_shell(r)]
    shell_groups = [r for r in readable_groups if group_is_shell(r)]
    listed_groups = [r for r in readable_groups if not group_is_shell(r)]
    shell_threads = [r for r in readable_threads if r.id not in attached_threads]
    listed_threads = [r for r in readable_threads if r.id in attached_threads]

    chains = view.main_chains(visible_only=True)
    main_ids = [event_id for chain in chains for event_id in chain]
    main_set = set(main_ids)
    listed_ids = {r.id for r in listed_events}
    # 主线一块要有**真能念的场**才立标题：一条链上全是空壳时，那句【主线】后面是空的。
    has_main_listing = bool(chains) and any(i in listed_ids for i in main_ids)
    current_all = [r for r in readable_events
                   if current_chapter and current_chapter in r.chapters]
    current_rows = [r for r in current_all if not event_is_shell(r)]
    shell_current = len(current_all) - len(current_rows)
    hidden_current = [
        r for r in view.events
        if current_chapter and current_chapter in r.chapters and not r.visible_to_agent
    ]

    #: 预算申报数的分母是**此刻逐条念得出**的行数——空壳已经折成一句汇总，
    #: 拿 `readable_*` 的全量当分母就会报出一个"还差 N 条"，而那 N 条根本不该逐条念。
    total = len(listed_events) + len(listed_groups) + len(listed_threads)
    listed: set = set()
    stopped = False

    header = f"## 创作大纲（已采纳 {len(readable_events)} 场；主线 {len(main_set)} 场）"
    lines: List[str] = [header]
    used = len(header)

    def emit(block: List[str], key: Optional[tuple] = None) -> bool:
        """整块要么全念、要么整块不念。**截断只许发生在块边界**。"""
        nonlocal used
        cost = sum(len(line) + 1 for line in block)
        if used + cost > budget:
            return False
        lines.extend(block)
        used += cost
        if key:
            listed.add(key)
        return True

    if current_chapter:
        where = view.chapter_display(current_chapter)
        label = where if where == current_chapter else f"{where}（{current_chapter}）"
        lines.append(f"当前章：{label}")
        if current_rows:
            if not emit(["【当前章这一场】"]):
                stopped = True
            for row in current_rows:
                if stopped or not emit(full_block(row), ("e", row.id)):
                    stopped = True
                    break
        elif hidden_current:
            lines.append(
                f"  （这一章标着 {len(hidden_current)} 场，但它们还没被作者采纳，你现在读不到）")
        elif shell_current:
            # 全是空壳也要说一句：模型据此知道"这一章在大纲上是有位置的，只是还没写内容"，
            # 而不是"这一章没排进大纲"。折的是逐行 id，不是这件事本身。
            lines.append(
                f"  （这一章标着 {shell_current} 场，可它们都还是空壳：只有占位、没写内容）")
        else:
            lines.append("  （这一章还没有哪一场标了它；空 = 没有记录，不等于还没写）")

    if not stopped and listed_events:
        if has_main_listing:
            if len(chains) > 1:
                lines.append(f"⚠️ 主线不唯一（读到 {len(chains)} 条起点）；下面按各条链依次列出。")
            title = "【主线】" if len(chains) == 1 else "【主线（分条）】"
        else:
            title = "【事件（盘上顺序；还没有主线边）】"
        if not emit([title]):
            stopped = True
        order = main_ids if has_main_listing else [r.id for r in listed_events]
        # 逐行只走**非空壳**那些：`by_id` 留着全量是给"上一场/下一场"当引用用的
        # （引用一张空卡是结构事实，占一行才是浪费）。
        listed_by_id = {r.id: r for r in listed_events}
        for event_id in order:
            if stopped:
                break
            row = listed_by_id.get(event_id)
            if row is None:
                continue
            key = ("e", row.id)
            if key in listed:
                # 当前章那一场已经在上面念全了；这里只留一个占位，保住主线顺序可读
                if not emit([f"· {row.id}{name_of(row)}（当前章，详见上）"]):
                    stopped = True
                continue
            if not emit([compact(row)], key):
                stopped = True

    if not stopped and has_main_listing:
        outside = [r for r in listed_events if r.id not in main_set]
        if outside:
            if not emit(["【主线之外】"]):
                stopped = True
            for row in outside:
                if stopped:
                    break
                key = ("e", row.id)
                if key in listed:
                    if not emit([f"· {row.id}{name_of(row)}（当前章，详见上）"]):
                        stopped = True
                    continue
                if not emit([compact(row)], key):
                    stopped = True
                    break

    if not stopped:
        for index, row in enumerate(listed_groups):
            if not emit(group_block(row, first=index == 0), ("g", row.id)):
                stopped = True
                break

    if not stopped and listed_threads:
        if not emit(["【线】"]):
            stopped = True
        for row in listed_threads:
            if stopped or not emit([f"· 《{row.label}》｜{row.id}"], ("t", row.id)):
                stopped = True
                break

    branches = [e for e in view.edges
                if not e.main and e.from_id in by_id and e.to_id in by_id]
    if not stopped and branches:
        lines.append("【支线因果】" + "；".join(
            f"{e.from_id} → {e.to_id}" for e in branches))

    if stopped:
        lines.append(
            f"  …（预算到这里；这份大纲此刻能念的有 {total} 条，上面**整条念全**的有 {len(listed)} 条，"
            f"还差 {total - len(listed)} 条。别把念到的条数当成全部——要其余就 read_file 这份大纲）"
        )
    # ── 空壳汇总：**一句**，不是 N 句；报的是数量，逐行 id 不念（§十二 缺 2） ──
    # 这一行与下面的【未标章】同为**申报**，不受预算切摆——折掉申报就等于把
    # "这本书的大纲此刻是空的"这件事藏起来，而那正是要治的病反过来长一遍。
    shells: List[str] = []
    if shell_events:
        shells.append(f"{len(shell_events)} 场只有占位没写内容")
    if shell_groups:
        shells.append(f"{len(shell_groups)} 个分组只起了名")
    if shell_threads:
        shells.append(f"{len(shell_threads)} 条线没有一场挂上")
    if shells:
        lines.append(
            "【空壳】" + "；".join(shells) + "（要原文 read_file 这份大纲）")

    unbound = [r for r in readable_events if not r.chapters]
    if unbound:
        lines.append(
            f"【未标章】{len(unbound)} 场（空 = 没有记录，**不等于还没写**）")
    pending = len(view.pending_rows)
    if pending:
        lines.append(
            f"  ⚠️ 另有 {pending} 条**还没被作者采纳**，上面一条都没念到它们"
            "（不是没有，是你现在读不到）；要作者打标后才进得来。"
        )
    proposals = len(view.proposal_rows)
    if proposals:
        lines.append(
            f"  ⚠️ 另有 {proposals} 条**待采纳的改法**挂在上面的条目上：上面念到的字"
            "**就是作者自己那一版**（改法没生效，别照着它写，也别以为自己已经改过了）。"
            "要再改作者填过的格子，用 edit_world_bible 的 action=propose。"
        )
    if view.unknown_keys:
        names = "、".join(k for k, _ in view.unknown_keys[:6])
        lines.append(
            f"  ⚠️ 这份大纲里另有 {len(view.unknown_keys)} 处内容系统里没有格子放"
            f"（{names}{'等' if len(view.unknown_keys) > 6 else ''}），上面一条都没念到它们；"
            "那些字确实写在盘上，要它们得 read_file 原文——**别按上面看到的推断这本书只有这些**。"
        )
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════
# 出口二：IO（路径权威只有一个产地：`StorageConfig.get_world_bible_dir`）
# ═══════════════════════════════════════════════════════════


def read_outline_view(project_path: Path) -> OutlineView:
    """读一份大纲的盘上现场 → 读数。**只读，不建目录**（`create=False`）。

    ⚠️ 这是**作者面**的读数：它不过 `is_adopted`，待打标的条目照样在里面（他要照着它批）。
    agent 面在 `render_for_prompt` 那一侧收口，两面共用同一个判据，没有第二处再判一遍。
    """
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
    return project_outline(raw, _chapter_labels(Path(project_path)))


def _chapter_labels(project_path: Path) -> Dict[str, str]:
    """章身份 → `第N章「标题」`。读不出来就交空映射，**不许因此让大纲读失败**。

    "第N章"的 N 是 `chapters.json` 的顺序（`order`），不是身份号；两者的区别
    由 `chapter_identity.chapter_ref` 那段注释与 `test_chapter_numbering` 钉着。
    """
    try:
        from app.novel_services import chapter_utils

        return {
            entry.chapter_id: f"第{entry.order}章「{entry.title}」"
            for entry in chapter_utils.list_chapters(project_path)
        }
    except Exception as e:  # noqa: BLE001 —— 章节索引读不出来只影响显示名，不影响大纲本身
        from app.core.logging_config import get_logger

        get_logger(__name__).debug(f"章节显示名读不出来，大纲里退成身份号: {e}")
        return {}

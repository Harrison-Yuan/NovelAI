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
· `render_for_prompt()` = **agent 面**：只念已采纳的条目，待打标那几条**整条不念并申报数量**。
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

from .models import AdoptionState, Outline, is_adopted

# ═══════════════════════════════════════════════════════════
# 九格与四格：显示名的唯一产地
# ═══════════════════════════════════════════════════════════
#
# ⚠️ 中文名住在这儿、由后端随读数一起交出（每一格带 `label`），**前端不许再拼一份**——
# 那等于给同一个名字两个家，改一处忘一处，作者看到的和模型看到的早晚分叉。
# 顺序就是这一行的阅读顺序：写 → 冲突形态 → 选择代价 → 信息差 → 进钩 → 出钩 → 情绪落点
# → 设定校验 → 伏笔标记（写是唯一必填，其余七样围绕它）。

#: 一条事件的九格：(模型字段, 对作者说话的名字)。「写」+ 七样（进/出钩拆两格）。
EVENT_CELLS: Tuple[Tuple[str, str], ...] = (
    ("happen", "写"),
    ("conflict_shape", "冲突形态"),
    ("choice_cost", "选择代价"),
    ("info_gap", "信息差"),
    ("hook_in", "进钩"),
    ("hook_out", "出钩"),
    ("emotion_beat", "情绪落点"),
    ("setting_check", "设定校验"),
    ("foreshadow", "伏笔标记"),
)

#: 卷平表的四格（作者 2026-11-04 从「卷表先做两格」扩成四格：方向 + 拐点）。
VOLUME_CELLS: Tuple[Tuple[str, str], ...] = (
    ("goal", "目标"),
    ("core_conflict", "核心矛盾"),
    ("emotion_arc", "情绪弧线"),
    ("character_arc", "人物弧线"),
)

#: 卷的**身份格**：名字既要在画布上显示、又要能改，所以投影里也得占一格。
#: ⚠️ 它**不进** `VOLUME_CELLS` —— 那份名单是「内容四格」（作者定形），而 `name` 是身份；
#: 上面那条判据量的是**模型字段**，把身份混进内容名单会让"卷表先做四格"这句话当场失真。
VOLUME_NAME_CELL: Tuple[str, str] = ("name", "卷名")

#: 投影交给前端的那一行：**身份格在前，内容四格在后**。
#: 画布按 `cell_labels` 渲染、按格名回报补丁 ⇒ 卷名从此可显示、可改、可被找到。
VOLUME_ROW_CELLS: Tuple[Tuple[str, str], ...] = (VOLUME_NAME_CELL,) + VOLUME_CELLS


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
    label: str                                     # 事件用 id 当显示名；卷用 name
    cells: Tuple[Tuple[str, str, str], ...]
    adoption: Optional[AdoptionState] = None       # None=没记过（视作已采纳）
    in_volumes: Tuple[str, ...] = ()               # 只有事件带这个：标签式归属，不设上限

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
    volumes: List[OutlineRow] = field(default_factory=list)
    #: 盘上有、模型里没有的键 ⇒ **必须被消费者念出来**，不许静默。
    unknown_keys: List[Tuple[str, str]] = field(default_factory=list)

    @property
    def event_count(self) -> int:
        return len(self.events)

    @property
    def volume_count(self) -> int:
        return len(self.volumes)

    @property
    def pending_rows(self) -> List[OutlineRow]:
        return [r for r in (*self.events, *self.volumes) if not r.visible_to_agent]

    @property
    def has_content(self) -> bool:
        """读得出**任何一条大纲内容**才算有。外壳（version 那几格）不算。"""
        return bool(self.events or self.volumes)

    @property
    def has_anything(self) -> bool:
        """盘上这一格有没有字。含"有字但系统没格子放"那一档 ⇒ 不演空。"""
        return bool(self.events or self.volumes or self.unknown_keys)

    def to_api(self) -> Dict[str, Any]:
        """**作者面**：全部条目都交，带采纳态（他要照着这一份决定批哪一条）。"""
        return {
            "exists": self.exists,
            "parsable": self.parsable,
            "parse_error": self.parse_error,
            "missing_cells": [{"where": w, "what": c} for w, c in self.missing_cells],
            "events": [_row_to_dict(r) for r in self.events],
            "volumes": [_row_to_dict(r) for r in self.volumes],
            "unknown_keys": [{"key": k, "shape": s} for k, s in self.unknown_keys],
            "event_count": self.event_count,
            "volume_count": self.volume_count,
            "pending_count": len(self.pending_rows),
            "cell_labels": {
                "events": [{"key": k, "label": n} for k, n in EVENT_CELLS],
                "volumes": [{"key": k, "label": n} for k, n in VOLUME_ROW_CELLS],
            },
        }


def _row_to_dict(r: OutlineRow) -> Dict[str, Any]:
    return {
        "id": r.id,
        "label": r.label,
        "cells": [{"key": k, "label": n, "text": t, "blank": not t} for k, n, t in r.cells],
        "adoption": r.adoption.value if r.adoption else None,
        "in_volumes": list(r.in_volumes),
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


def _cells_of(entry: Any, spec: Tuple[Tuple[str, str], ...]) -> Tuple[Tuple[str, str, str], ...]:
    return tuple((key, name, _text(getattr(entry, key, ""))) for key, name in spec)


def project_outline(raw: Any) -> OutlineView:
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
            id=_text(ev.id), label=_text(ev.id),
            cells=_cells_of(ev, EVENT_CELLS),
            adoption=ev.adoption,
            in_volumes=tuple(_text(v) for v in ev.in_volumes if _text(v)),
        )
        for ev in outline.events
    ]
    volumes = [
        OutlineRow(
            id=_text(v.id), label=_text(v.name),
            cells=_cells_of(v, VOLUME_ROW_CELLS),
            adoption=v.adoption,
        )
        for v in outline.volumes
    ]

    # 行内的模型外键也要指名（顶层指名过一遍不代表行内那格有人看见）。
    for index, ev in enumerate(outline.events):
        _collect_unknown(dict(ev.model_extra or {}), f"events 第 {index + 1} 条", unknown)
    for index, v in enumerate(outline.volumes):
        _collect_unknown(dict(v.model_extra or {}), f"volumes 第 {index + 1} 条", unknown)

    return OutlineView(exists=True, parsable=True, events=events, volumes=volumes,
                       unknown_keys=unknown)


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


def render_for_prompt(view: OutlineView, budget: int = 1200) -> str:
    """大纲 → 一段话。**没有 / 读不懂 / 有但没格子放**三种"看不见"各说一句。"""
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

    def event_block(row: OutlineRow) -> List[str]:
        parts = [f"{name}：{text}" for _, name, text in row.cells if text]
        blanks = row.blanks
        line = f"· [{row.id}] " + (" ／ ".join(parts) if parts else "（这些格子都还空着）")
        if row.in_volumes:
            line += f"（落在 {'、'.join(row.in_volumes)}）"
        if blanks:
            line += f"（还缺：{'、'.join(blanks)}）"
        return [line]

    def volume_block(row: OutlineRow, first: bool) -> List[str]:
        out = ["【卷的平表】", f"· 《{row.label}》｜{row.id}"] if first \
            else [f"· 《{row.label}》｜{row.id}"]
        for key, name, text in row.cells:
            if key == VOLUME_NAME_CELL[0]:
                # 名字已经念在上一行的《》里了 —— 同一句话在一段里念两遍是纯噪音
                continue
            out.append(f"  {name}：{text or '（还没填）'}")
        return out

    lines: List[str] = ["## 创作大纲"]
    used = len(lines[0])
    stopped = False

    def emit(block: List[str]) -> bool:
        """整块要么全念、要么整块不念。**截断只许发生在块边界**。"""
        nonlocal used
        cost = sum(len(line) + 1 for line in block)
        if used + cost > budget:
            return False
        lines.extend(block)
        used += cost
        return True

    # 卷表先念：它说"这一趟要兑现什么"，事件队列说"怎么走"，倒过来读起来像流水账。
    listed = 0
    readable = [r for r in view.events if r.visible_to_agent]
    total = len(view.volumes) + len(readable)
    skipped = 0                       # 因为这一块放不下而没念到的条数

    for index, row in enumerate(view.volumes):
        block = volume_block(row, first=index == 0)
        if not emit(block):
            skipped = total - listed
            stopped = True
            break
        listed += 1

    if not stopped and readable:
        if emit(["【事件队列（列表顺序就是叙事顺序）】"]):
            for row in readable:
                block = event_block(row)
                if not emit(block):
                    skipped = total - listed
                    stopped = True
                    break
                listed += 1
        else:
            skipped = total - listed
            stopped = True

    if stopped:
        lines.append(
            f"  …（预算到这里；这份大纲此刻能念的有 {total} 条，上面**整条念全**的有 {listed} 条，"
            f"还差 {skipped} 条。别把念到的条数当成全部——要其余就 read_file 这份大纲）"
        )
    pending = len(view.pending_rows)
    if pending:
        lines.append(
            f"  ⚠️ 另有 {pending} 条**还没被作者采纳**，上面一条都没念到它们"
            "（不是没有，是你现在读不到）；要作者打标后才进得来。"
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
    return project_outline(raw)

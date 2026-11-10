"""大纲的**作者面**条目级动作 —— 判据本体（唯一产地）。

为什么要有这一层：作者要的那一屏是**画布**（2026-11-03 定形「用可视化形式展示我们的大纲结构」），
画布上的每一个动作（改一格文字、插一条事件、把一条拖进某一卷、删掉一条、重排）都必须
落到 `outline.json` 里的**那一条那一格**。而现有的两条写路都不对：

· 整份 `PUT /api/outline` —— 一次改一格要交回整份文档，而那份文档得由前端从**投影**
  （`outline_view.to_api()`：`cells` 数组、带中文名、不带 `source`）倒推回模型形状，
  于是"大纲的形状"在浏览器里有了第二个家；倒推错一格，作者盘上就多一处 `unknown_keys`。
· `edit_world_bible`（agent 面，`fill.py`）—— 它的判据是「**只补空格**」，
  作者改自己填过的值会被整次拒。那条判据是给 agent 的，不是给作者的。

⚠️ **本文件与 `fill.py` 是"相反的覆盖判据、相同的三条自律"**，别读成同一套逻辑的两份拷贝：

| | `fill.py`（agent 面） | 本文件（作者面） |
| --- | --- | --- |
| 改作者填过的值 | **整次拒绝**并报出是哪几个字段 | 合法 —— 作者是他资产里唯一的权威 |
| 新建条目的采纳态 | 强制 `pending`（他得先批） | 留空（`None` 读侧算已采纳 —— **他自己写的，不需要他批**） |
| 删除 | 只能删自己建的（`source=agent`） | 什么都可以删 |
| 模型外的格 | 当场拒 | **同样当场拒** —— 与"谁在写"无关 |
| `source` / `adoption` / 时间戳 | 传了不算（静默忽略 + 回执说一句） | **同样不认**，而且是**报错** |

为什么后两条对作者也不放松：

1. **画布最容易顺手把展示层存进本体**。节点坐标、折叠状态、缩放比看着都"是该条目的一个属性"，
   而 `extra='allow'` 会把它们照收（第 0 刀付过账的那个 allow），下一次 `GET` 把它们列进
   `unknown_keys` 当众念出来。所以这一层**只认模型里声明过的那几格** —— 展示层的家在前端。
   这一条就是台账第 30 格那句「别把投影当事实存」的**写侧闸门**。
2. **`adoption` 只有一个交付通道** —— `POST /api/bible/entry/adoption`（`bible_adoption.py`）。
   这条编辑通路若也接受那一格，"作者批没批"就有了两个家：画布上一个误操作就能把某条 agent
   建议悄悄转正，而面板上那枚「待批」徽标还背着。agent 面那条越权由 `fill.SYSTEM_FIELDS` 与
   `assets.adoption_flip_reason` 两道堵着（刀 2），作者面这里同形：认出来就报错，指路去那一扇门。

三道防线（读不懂 409 / 陈旧副本 409 / 覆盖前落基线）**一份都不在这里实现** ——
落盘由调用方走 `manager.save_module`，与 `bible_adoption.py` 完全同形。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel, ValidationError

from .fill import SYSTEM_FIELDS, entry_collections, schema_text
from .graph_rules import edge_problem
from .models import PROPOSED_EDIT_FIELD, DataSource

#: 这一层只服务大纲那一格。其余四格的作者面写路各有自己的家（`characters_new` /
#: `conflicts_new` / `foreshadowing` / `worldbuilding` 那几个端点），在这里再开一条跨格通用
#: 写入口等于给那四格造出第二个家 —— 那是本仓反复批过的"一句话几个家"。
OUTLINE_MODULE = "outline"

#: 作者能做的三种动作。**顺序不是一种动作**：v3 的叙事顺序由边（`edges` 的 `main` 标记）决定，
#: 换主线顺序 = 删旧 `main` 边 + 加新 `main` 边（两条边动作），不是"挪事件列表位置"。
ENTRY_ACTIONS: Tuple[str, ...] = ("create", "update", "delete")

#: 条目身份字段。`name`（卷）既是内容也参与防撞名，但**归属标签引的是 id**，
#: 所以改卷名不会牵动任何一条事件的 `in_volumes`（判据钉这一条，免得日后有人以为标签认名字）。
_ID_FIELD = "id"

#: 每格的前缀短名。**编号的家在这一层**（前端不许自己排 —— 两处排号迟早排出两个 `ev_004`）。
_ID_PREFIX = {"events": "ev_", "edges": "e_", "groups": "g_", "threads": "t_"}

#: 补零的位数（盘上现存的 `ev_001` 就是三位）。比它长的现存号会把宽度带大，绝不往回缩 ——
#: 缩了就会出现 `ev_999` 之后接着排 `ev_1000` 与 `ev_999` 两种宽度混在一份文件里。
_ID_WIDTH = 3


class OutlineEditError(ValueError):
    """这一次写不进，而理由必须说得出是**哪一格哪一条哪个字段**。"""

    def __init__(self, reason: str, fields: Optional[List[str]] = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.fields = list(fields or [])


class OutlineEditReport:
    """这一次动了什么。**回执要说得出没做成的那几件**（与 `fill.EditReport` 同一立场）。"""

    def __init__(self) -> None:
        self.collection = ""
        self.action = ""
        #: create 之后系统给这条起的 id；其余动作是回显作者点的那一条
        self.entry_id: str = ""
        self.written: List[str] = []
        #: 删卷时从哪些事件身上摘掉了标签（悬空标签不叫"归属为空"，叫账对不上）
        self.unlinked: List[str] = []
        #: 这一条**在列表里的位置** —— 列表位置就是叙事顺序，所以它是回执的一部分
        self.index: Optional[int] = None
        #: 挪动之后比它靠后那几条各自的新位置（前端要按这份重画，不能自己猜）
        self.shifted: Dict[str, int] = {}
        self.applied = False

    def summary(self) -> str:
        bits: List[str] = []
        if self.action == "create":
            bits.append(f"新建一条{self._noun()}（{self.entry_id}，第 {self.index} 位）")
        if self.written and self.action == "update":
            bits.append("改了 " + "、".join(self.written))
        if self.action == "delete":
            bits.append(f"删掉 {self.entry_id}")
            if self.unlinked:
                bits.append(f"顺带从 {len(self.unlinked)} 条事件身上摘掉这个卷的标签")
        if self.action == "move":
            bits.append(f"挪到第 {self.index} 位")
        return "；".join(bits) if bits else "一个字都没动"

    def _noun(self) -> str:
        return {"events": "事件", "edges": "边", "groups": "分组", "threads": "线"}.get(
            self.collection, self.collection
        )


def collections() -> Dict[str, Type[BaseModel]]:
    """大纲里有哪几格条目列表 —— **从 `fill.entry_collections` 现推，不手写第二张表**。

    本体那天换成两条平列时，凡是手抄的地方都漏改过一处；`fill.py` 那段"从类型标注现推"
    的理由在这里一字不差地成立。
    """
    return entry_collections(OUTLINE_MODULE)


def editable_fields(collection: str) -> Tuple[str, ...]:
    """这一格里**作者能写的那些格** = 模型字段 − 系统登记的 − 身份字段。

    这里只管**能不能写**，不管它显示成什么 —— 中文名住 `outline_view`，两处各判一遍就会漂。
    """
    entry_cls = _entry_cls(collection)
    return tuple(
        name for name in entry_cls.model_fields
        if name not in SYSTEM_FIELDS and name != _ID_FIELD
    )


def next_entry_id(collection: str, existing: List[str]) -> str:
    """给新建那条起一个 id，取现存最大号 + 1（`ev_004` / `vol_002` 那种短名）。

    ⚠️ 一句如实：**删掉最后一条之后再新建，会拿回同一个号** —— 这一层没有"历史上出现过
    哪些号"的账，而开一份那样的账要多一格存储（那本身就是一个"投影当事实存"的候选）。
    为什么可以接受：现跑过，**事件 id 没有任何下游坐标读它** —— `in_volumes` 引的是**卷** id，
    采纳链认的是条目本身，`.history` 按文件名不按 id。而章侧那条「编号永不复用」（台账第 8 行）
    之所以是硬规矩，是因为章号被 L1、图谱、账本逐处引着。**同一个结论要不同的强度，
    得先问有没有人拿它当坐标** —— 判据
    `test_nothing_downstream_uses_the_event_id_as_a_coordinate` 钉的就是这个前提，前提一变它就红。
    """
    prefix = _ID_PREFIX.get(collection, "en_")
    top, width = 0, _ID_WIDTH
    for ident in existing:
        if isinstance(ident, str) and ident.startswith(prefix):
            tail = ident[len(prefix):]
            if tail.isdigit():
                top = max(top, int(tail))
                width = max(width, len(tail))
    return f"{prefix}{top + 1:0{width}d}"


def apply_outline_edit(
    world_bible: Any,
    collection: str,
    action: str,
    *,
    entry_id: Optional[str] = None,
    fields: Optional[Dict[str, Any]] = None,
    to_index: Optional[int] = None,
) -> OutlineEditReport:
    """在**已加载的那份圣经实例**上做一条作者面动作；落盘由调用方走 `save_module`。

    ⚠️ 只改内存里那一份并交回执 —— 陈旧副本 409、读不懂 409、覆盖前落基线这三道都住在
    `save_module` 里，这一层一份都不许自己实现（那会长出第二条绕过防线的写通路）。
    """
    if action not in ENTRY_ACTIONS:
        raise OutlineEditError(f"未知的动作：{action}（可用：{'、'.join(ENTRY_ACTIONS)}）")
    entry_cls = _entry_cls(collection)
    payload = dict(fields or {})
    report = OutlineEditReport()
    report.collection, report.action = collection, action

    container = getattr(world_bible, OUTLINE_MODULE)
    items: List[BaseModel] = list(getattr(container, collection))
    ids = [str(getattr(item, _ID_FIELD, "")) for item in items]

    if action == "create":
        _reject_system_fields(payload)
        _reject_invented(collection, payload)
        new_id = next_entry_id(collection, ids)
        try:
            # `adoption` **不给**（作者自己写的一行不是"待他批的建议"），`source` 落 USER
            # —— 这一对就是它与 agent 面那条的分界，判据各钉一头。
            item = entry_cls(**payload, id=new_id, source=DataSource.USER)
        except ValidationError as e:
            raise OutlineEditError(schema_text(e, entry_cls)) from e
        if collection == "edges":
            _guard_edge(container, item)
        at = len(items) if to_index is None else _clamp(to_index, len(items))
        items.insert(at, item)
        _store(container, collection, items)
        report.entry_id, report.index = new_id, at
        report.written = [name for name in payload if name != _ID_FIELD]
        report.applied = True
        return report

    if not entry_id or not str(entry_id).strip():
        raise OutlineEditError("这一种动作要点名是哪一条（entry_id）")
    index = _find_index(ids, entry_id, collection)
    report.entry_id, report.index = str(entry_id), index

    if action == "delete":
        items.pop(index)
        if collection == "groups":
            # 分组没了，事件身上那条 groups 标签必须一起摘 —— 留着就是指向不存在分组的引用。
            events: List[BaseModel] = list(getattr(container, "events"))
            report.unlinked = [
                str(getattr(event, _ID_FIELD))
                for event in events
                if str(entry_id) in (getattr(event, "groups", None) or [])
            ]
            _store(container, "events",
                   [_drop_ref(event, str(entry_id), "groups") for event in events])
        elif collection == "threads":
            # 线没了，事件身上那条 threads 标签必须一起摘。
            events: List[BaseModel] = list(getattr(container, "events"))
            report.unlinked = [
                str(getattr(event, _ID_FIELD))
                for event in events
                if str(entry_id) in (getattr(event, "threads", None) or [])
            ]
            _store(container, "events",
                   [_drop_ref(event, str(entry_id), "threads") for event in events])
        elif collection == "events":
            # 事件没了，引用它的边必须一起删 —— 否则就是一条指向不存在节点的边。
            edges: List[BaseModel] = list(getattr(container, "edges"))
            edges = [e for e in edges
                     if str(getattr(e, "from_id", "")) != str(entry_id)
                     and str(getattr(e, "to_id", "")) != str(entry_id)]
            _store(container, "edges", edges)
        _store(container, collection, items)
        report.applied = True
        return report

    # （move 已从 v3 移除：叙事顺序由边决定，换主线顺序 = 删旧 main 边 + 加新 main 边。）

    # update：作者可以覆盖任何**内容格**（这正是他与 agent 的分界），但格名仍只能在模型里
    _reject_system_fields(payload)
    _reject_invented(collection, payload)
    if not payload:
        raise OutlineEditError("这一次没说要改哪一格（fields 是空的）")
    merged = dict(items[index].model_dump())
    merged.update(payload)
    try:
        candidate = entry_cls(**merged)
    except ValidationError as e:
        raise OutlineEditError(schema_text(e, entry_cls)) from e
    if collection == "edges":
        _guard_edge(container, candidate, skip_id=str(entry_id))
    items[index] = candidate
    _store(container, collection, items)
    report.written = sorted(payload)
    report.applied = True
    return report


def _guard_edge(container: Any, edge: BaseModel, *, skip_id: Optional[str] = None) -> None:
    """加 / 改一条边之前过一遍图的不变量（成环、主线单一路径）。

    ⚠️ 与 agent 面共用 `graph_rules.edge_problem` 那一份判断：两条写通路各写一遍，
    迟早出现"作者连得上、agent 连不上"或反过来。
    """
    events = getattr(container, "events", []) or []
    edges = getattr(container, "edges", []) or []
    reason = edge_problem(
        [getattr(event, "id", "") for event in events],
        edges,
        str(getattr(edge, "from_id", "")),
        str(getattr(edge, "to_id", "")),
        bool(getattr(edge, "main", False)),
        skip_id=skip_id,
    )
    if reason:
        raise OutlineEditError(reason)


def _entry_cls(collection: str) -> Type[BaseModel]:
    table = collections()
    if collection not in table:
        raise OutlineEditError(
            f"大纲里没有 {collection} 这一格；可写的条目格：" + "、".join(sorted(table))
        )
    return table[collection]


def _reject_invented(collection: str, fields: Dict[str, Any]) -> None:
    """模型里没声明的格**当场拒**，并把这一格能写的与必填的一起端出去。

    ⚠️ 与 `fill._reject_invented_keys` 同一个立场、同一句理由（那里写了为什么这不算跟
    `extra='allow'` 打架：保住盘上已有的列外键，与拒收新交上来的列外键，是相反的方向）。
    差别只在射程：那里对照的是**模型字段**，这里对照的是 `editable_fields` ——
    于是身份与系统那几格也一并落在"不许写"里，画布想顺手存坐标都存不进来。
    """
    allowed = editable_fields(collection)
    entry_cls = _entry_cls(collection)
    invented = sorted(set(fields) - set(allowed))
    if not invented:
        return
    required = [n for n, f in entry_cls.model_fields.items() if f.is_required() and n != _ID_FIELD]
    raise OutlineEditError(
        f"{entry_cls.__name__} 没有这些格子，不能写：{'、'.join(invented)}\n"
        f"  {collection} 这一格能写的只有：{'、'.join(allowed)}\n"
        f"  其中必填：{'、'.join(required)}\n"
        "  ⚠️ 节点坐标、折叠状态、缩放这类**展示层的东西不属于这份文件**（它没有格子放）："
        "写进 JSON 就是把投影当事实存，下一次读侧会把它列进 unknown_keys 当众念出来。"
        "要留住画布上的布局，请留在前端。",
        fields=invented,
    )


def _reject_system_fields(fields: Dict[str, Any]) -> None:
    """`source` / `adoption` / 时间戳：认出来就**报错**，不静默忽略。

    agent 面那边静默忽略就够了（模型学会"我传了没算"这件事不重要）；这一条路的对面是人，
    误按一枚按钮就该看见一句实话 —— 否则画布上一个顺手就把某条建议悄悄转正了。
    """
    hit = sorted(set(fields) & set(SYSTEM_FIELDS))
    if not hit:
        return
    if "adoption" in hit:
        raise OutlineEditError(
            "`adoption`（作者采纳态）不归这条通路改：那条「待批」只能由作者点"
            "`POST /api/bible/entry/adoption` 那枚按钮翻。两处都能改，"
            "面板上的徽标与盘上的态就各说一套。",
            fields=hit,
        )
    if PROPOSED_EDIT_FIELD in hit:
        raise OutlineEditError(
            f"`{PROPOSED_EDIT_FIELD}`（待采纳的改法）不归这条通路改：它由作者点"
            "`POST /api/bible/entry/proposal` 那两枚按钮定夺（采纳 = 套用改法，"
            "丢弃 = 原文留着）。界面这一侧写它，等于替 agent 点了一次采纳。",
            fields=hit,
        )
    raise OutlineEditError(f"这几个字段由系统登记、不能由界面写：{'、'.join(hit)}", fields=hit)


def _drop_ref(item: BaseModel, ref_id: str, attr: str) -> BaseModel:
    """从一条事件的某个标签集（`groups` / `threads`）里摘掉某一个 id；没这条标签的原样返回。"""
    labels = [str(x) for x in (getattr(item, attr, None) or [])]
    if ref_id not in labels:
        return item
    merged = item.model_dump()
    merged[attr] = [x for x in labels if x != ref_id]
    return type(item)(**merged)


def _find_index(ids: List[str], entry_id: str, collection: str) -> int:
    for position, ident in enumerate(ids):
        if ident == str(entry_id):
            return position
    raise OutlineEditError(
        f"{collection} 里没有 id 为「{entry_id}」的那一条"
        "（它可能已经被删掉了 —— 先刷新画布，别按这里点）"
    )


def _clamp(index: int, bound: int) -> int:
    return max(0, min(int(index), bound))


def _store(container: Any, collection: str, items: List[BaseModel]) -> None:
    setattr(container, collection, items)

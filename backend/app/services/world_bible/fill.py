"""作者资产的「只补空格」—— agent 写入口的判据本体（**唯一产地**）。

三条作者定形（2026-10-29，逐条原话，别在我的措辞里丢掉它们的形状）：

· **「字段级：只补空格，不盖作者填过的值」** —— 一次写入只能把"空"变成"非空"。
  已经非空的字段，agent 一个字都不许改。
  ~~要改得由作者在面板上动手。~~ **v1.28 加了一条既守法又不靠作者重新打字的路**：
  `action=propose` 提一条**待采纳的改法**（`ProposedEdit` 寄存在条目上）。它不改条目本身，
  所以"作者填过的值"在这一刻仍然一个字没变；只有作者点采纳，`patch` 才套进去。
  作者的定形是「ai 可以改设定，前提是作者采纳了才真正可以生效即 agent 后续读取。
  作者不采纳就是无效设定」—— 这一格就是那句话的数据形状。
· **「允许删 agent 自己建的（source=AGENT）」** —— 反过来：作者建的、采纳链建的，
  agent 删不掉。**改名不在这一条里**（面板、出处记录、忽略名单的 key 都以名字/ID 为身份，
  agent 改一个名字会让作者书里那些记录集体错位，见 N35），所以这里根本没有改名这个动作。
· ~~**outline 那一格先不开**（作者定形「卷只作为作者维护的概念，代码不维护」，
  而 `Outline.volumes` / 三层树要**整格退出**）。先给一个要拆的形状开写入口 = 把它固化。~~
  **2026-11-03 这条禁令由作者本人撤掉**（「先不开大纲的禁令去掉」），前提是那句"要拆的形状"
  已经拆完了：大纲现在的形状（一条事件队列 + 一张卷的平表）就是那天说"要先退出"换来的那一个。
  ⚠️ 这两句都留着划掉与不划掉的部分，是因为**禁令的理由从来不是"大纲不重要"**，
  而是"不要把一个临时形状固化"。下次要为一格开写入口，先问它的形状定了没有，
  再问作者要不要 —— 顺序反过来，就会长出 `he_wants`/`reveal_ladder` 那种没人认领的键。

为什么判据住在这里而不是工具里：`json_edit` / `edit_file` 也能写这几格（有意不封），
而"只补空格"若长在某个工具里，换一条路就绕过它了 —— 与射程判据不许在三个写盘点各写一遍
是同一条纪律（契约 40，`assets.py` 那份先例）。

⚠️ **这条判据是保守方向的，代价要说清**：模型默认值与非空真值在盘上**分不出来**。
`Conflict.intensity` / `Foreshadowing.importance` 的默认值是 `5`（`candidates.py` 的兜底也写 5），
于是"作者真选了 5"与"谁都没填过、是默认值"长得一模一样，而这里一律当**作者填过**处理。
结果就是 agent 改不动这些格子。这是**故意的**：宁可少补一格，不许拿默认值冒充作者的设计决策
（契约 30），也不许 agent 悄悄把作者选的强度换掉。

⚠️ 另一条同一族的账：**"补"与"改"对列表是同一件事的两难**。`aliases: []` 是空格子，
agent 可以整份填上；`aliases: ["季杳"]` 非空，那么"再加一个别名"在这里算**改**，会被拒。
不做逐项追加的判据（那需要回答"哪个别名是作者排的序"，是一把没有产地的新尺子）。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel, ValidationError

from .models import (
    ADOPTION_FIELD,
    AdoptionState,
    Character,
    Characters,
    Conflicts,
    DataSource,
    ForeshadowingCollection,
    Outline,
    PROPOSED_EDIT_FIELD,
    PROTAGONIST_ROLE,
    ProposedEdit,
    Worldbuilding,
    is_adopted,
    protagonist_overload,
    relationship_defects,
)
from .graph_rules import edge_problem

#: **能写的格**。`meta` 不在这里（那是系统自己的账，不是作者的素材）。
#: ⚠️ `outline` 2026-11-03 进来了。原先这一行缺它是作者 2026-10-29 的定形
#: （「卷只作为作者维护的概念，代码不维护」⇒ 先给一个要拆的形状开写入口 = 把它固化），
#: 那天到今天的说法是「**先不开大纲的禁令去掉**」——而这一条**必须**跟着本体换形同刀落地：
#: 形状没定就开门，agent 交上来的还是它自己编的那套键（`he_wants`/`reveal_ladder`），
#: `_reject_invented_keys` 是唯一能把这件事拦在门外的地方，而它只在条目进了射程之后才工作。
#: 现在这五格都能写；`entry_collections("outline")` 从模型现推出**两格**
#: （`events` 与 `volumes`），所以 agent 必须点名往哪一格放——这与 `worldbuilding`
#: 那四类列表是同一套机制，没有为大纲另开一条口。
WRITABLE_MODULES: Tuple[str, ...] = (
    "characters",
    "conflicts",
    "foreshadowing",
    "worldbuilding",
    "outline",
)

#: 模块 → 容器模型。**这张表只许有这一个产地**：`manager.py` 的 `savers`、
#: `storage.py` 的 `save_*` 各自还有一张，那张表的键必须**覆盖**这里每一个模块
#: （由 `test_the_container_table_agrees_with_the_savers` 对账，漏一格当场红）。
_CONTAINERS: Dict[str, Type[BaseModel]] = {
    "characters": Characters,
    "conflicts": Conflicts,
    "foreshadowing": ForeshadowingCollection,
    "worldbuilding": Worldbuilding,
    "outline": Outline,
}

#: 条目身份字段。找条目、防撞名都只认这一个名字；`candidates.py` 里那张 `_TARGETS`
#: 第三元也是它 —— **不许有第二张**
#: （`tests/test_asset_fill.py::test_the_identity_judgement_has_exactly_one_home` 对账）。
#: ⚠️ 顺位是 `name → title → id`，所以**大纲的事件类刻意没有 `title`**：
#: 一行事件若能给短标题，作者那本书里「清场夜」被用过两次以上这种重名就会让
#: `by_id` 索引串条、防撞名误判（N46 在章侧刚治过同一形状）。事件的身份就是 `id`。
#: 而卷那一格反过来——`name` 必填且认 name 当身份，因为**同名两卷是错**，该拒。
#: 同一个顺位、两种落法，差别在内容的唯一性由谁负责，不在这里可以统一掉。
_IDENTITY_CANDIDATES: Tuple[str, ...] = ("name", "title", "id")

#: 系统登记的字段：agent 传什么都不算（`source` 由动作决定，`adoption` 由作者决定，时间戳由 `save_*` 刷）。
#: ⚠️ 这里**不静默吃掉**，而是在回执里说一句"这几个字段由系统登记"——
#: 静默改模型给的值，正是契约 30 那条病的镜像面。
#:
#: ⚠️ **`adoption` 必须在这个名单里，否则刀 1 那个入口就是自批的后门**：
#: `create` 时 agent 只要写 `"adoption":"approved"`，它新建的条目当场变成"作者已采纳"，
#: 而作者根本还不知道。作者定形说的是"采纳后才允许 agent 读"，不是"agent 可以自己宣布已采纳"。
#:
#: ⚠️ `proposed_edit` 进这个名单是**同一件事的另一半**（v1.28）：那一格是"等作者点头的改法"，
#: 它能被条目级入口直接写 = agent 可以自己摆一个"采纳"按钮在面板上；更糟的是**作者一点，
#: 改法就落进条目**，于是自批改走了一条看起来完全合法的路。
#: 而 `json_edit` 那扇门今天仍开着（它是不改条目内容的非条目字段唯一通路），
#: 所以那一格的**出口**也有一道同源的判断：作者点采纳时，`patch` 里这些字段一律被套用不了
#: （见 `apply_proposal`）。
SYSTEM_FIELDS: Tuple[str, ...] = (
    "source", "created_at", "updated_at", ADOPTION_FIELD, PROPOSED_EDIT_FIELD,
)


#: `propose` 那一格之外的第二个键：给作者看的那句话。它**不是**条目的字段，
#: 所以只在"这一格压根没有叫 `note` 的字段"时才当注释用 —— 有的话它就是被改的那一格，
#: 不猜（宁可不收这句注释，也不悄悄把作者的一格吃掉）。
PROPOSAL_NOTE_KEY = "note"


def proposable_fields(entry_cls: Type[BaseModel], id_field: str) -> set:
    """这一格里 agent **能提改法**的字段：模型认的、不是身份的、不是系统登记的。"""
    blocked = set(SYSTEM_FIELDS) | {id_field, "id"}
    return {name for name in entry_cls.model_fields if name not in blocked}


class EntryEditError(ValueError):
    """这一次写不进 Reasons 说得出是**哪一格哪一条哪个字段**。

    它与 `AuthorAssetOutOfDate` / `unreadable_refusal` 是**不同的事实**，不许混：
    那两个说"盘上的现状不支持这次写入"，这一个说"作者定形不许 agent 这么写"。
    """

    def __init__(self, reason: str, conflicts: Optional[List[str]] = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.conflicts = list(conflicts or [])


def normalize_name(text: Any) -> str:
    """条目名字的归一（防撞名、找同一条目都走这里）。

    从 `candidates.py::_norm` 搬过来当**唯一产地**：采纳链认"同名"与本模块认"同一条目"
    必须是同一个判据，否则会出现"adopt 说不是同一条、fill 说是同一条"那种两边各判一遍。
    """
    return "".join(str(text or "").split()).casefold()


def is_blank(value: Any) -> bool:
    """这一格**是不是作者没填过的空位**。唯一定义，别处不许再判一遍。

    空 = `None` / 空字符串（含只有空白）/ 空列表 / 空字典。
    ⚠️ **`0` 与 `False` 不是空** —— 那是有人写进去的值。把它们当"没填"，
    agent 就能"好心"把作者的 `intensity=0` 改掉，而那正是这一条要避免的形状。
    """
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def identity_field(entry_cls: Type[BaseModel]) -> str:
    """这一格的条目靠哪个字段认身份（`name` → `title` → `id` 顺位）。"""
    fields = entry_cls.model_fields
    for candidate in _IDENTITY_CANDIDATES:
        if candidate in fields:
            return candidate
    raise EntryEditError(f"{entry_cls.__name__} 没有任何可当身份的字段"
                         f"（找过 {'/'.join(_IDENTITY_CANDIDATES)}）")


def entry_collections(module: str) -> Dict[str, Type[BaseModel]]:
    """这一格里**agent 能写的条目列表** —— 从容器模型的类型标注现推，不手写第二张表。

    `worldbuilding` 不是一维的（`concepts` / `power_systems` / `locations` / `organizations`
    各是一个列表），所以 agent 入口必须点名往哪一格放。手抄一张表的话，
    以后加一类设定就会**在这里静默少一格**（`read_file` 看得到、这个入口写不进），
    而那种漏法没有任何一条测试会红。

    ⚠️ **只收声明了 `source: DataSource` 的那几类**。那个字段就是"这一条是谁建的"，
    而作者定形的删除判据（「允许删 agent 自己建的」）整个吊在它上面 ——
    没有它的条目类根本没法参与这套动作。现场是 `CharacterCategory`（角色分类）：
    它没有 `source`，放开就等于 ① 让 agent 替作者定"我的角色怎么分类"（那是作者的分拣法），
    ② 还要往一个不认这个字段的模型里塞 `source`，**造出第 0 刀刚治过的那种寄生键**。
    筛选条件由类型标注现推，所以以后给某个条目类补上 `source` 字段，
    它就自动进射程，不需要回来改这张表。
    """
    container = _CONTAINERS.get(module)
    if container is None:
        raise EntryEditError(f"这一格不在 agent 可写范围里: {module}")
    out: Dict[str, Type[BaseModel]] = {}
    for field_name, field in container.model_fields.items():
        entry_cls = _list_item_type(field.annotation)
        if entry_cls is None or not isinstance(entry_cls, type) \
                or not issubclass(entry_cls, BaseModel):
            continue
        declared = entry_cls.model_fields.get("source")
        if declared is None or declared.annotation is not DataSource:
            continue
        out[field_name] = entry_cls
    if not out:
        raise EntryEditError(f"{module} 的容器模型里推不出任何条目列表")
    return out


def _list_item_type(annotation: Any) -> Any:
    """`List[Foo]` → `Foo`，其余 → None。"""
    origin = getattr(annotation, "__origin__", None)
    if origin is not list:
        return None
    args = getattr(annotation, "__metadata__", None) or getattr(annotation, "__args__", None)
    if not args:
        return None
    first = args[0]
    return None if first is Ellipsis else first


def fill_blank_only(current: Dict[str, Any], incoming: Dict[str, Any],
                    path: str = "") -> Tuple[Dict[str, Any], List[str], List[str]]:
    """把 `incoming` 里那些**当前为空**的位置填上，非空的一律不动。

    返回 `(合并后的 dict, 填上的字段路径, 冲突的字段路径)`。
    **它自己不拒** —— 要不要因为冲突整次不落盘是调用方（`apply_entry_edit`）的决定，
    这样"部分能补"这一档在测试里才看得见，不会被一句异常糊掉。

    三条递归规则（都在这里，别处不再判）：
    · 当前**没有**这个键 ⇒ 允许新增（作者没写过这格，谈不上覆盖）。
    · 当前有且**为空** ⇒ 取 `incoming` 的值（`incoming` 也空则不动，不制造空壳）。
    · 当前有且**非空** ⇒ 字典继续往里递归；同值算无感；其余全部记成冲突。
    · 当前有而 `incoming` 没提的键 ⇒ **原样保留**（与第 0 刀那条"读不懂的键不许吃掉"同一条）。
    """
    merged: Dict[str, Any] = dict(current)
    filled: List[str] = []
    conflicts: List[str] = []
    for key, want in incoming.items():
        here = f"{path}{key}"
        if key not in current:
            if not is_blank(want):
                merged[key] = want
                filled.append(here)
            continue
        have = current[key]
        if is_blank(have):
            if is_blank(want):
                continue
            merged[key] = want
            filled.append(here)
            continue
        if isinstance(have, dict) and isinstance(want, dict):
            sub, sub_filled, sub_conflicts = fill_blank_only(have, want, f"{here}.")
            merged[key] = sub
            filled.extend(sub_filled)
            conflicts.extend(sub_conflicts)
            continue
        if _same(have, want):
            continue
        conflicts.append(here)
    return merged, filled, conflicts


def _same(a: Any, b: Any) -> bool:
    """同值判据（幂等重放不算冲突：作者没填、agent 补过一次、再补一次是同一件事）。"""
    if isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
        return _plain(a) == _plain(b)
    return a == b


def _plain(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.dict()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


class EditReport:
    """这一次动了几条、每一条的下落。**回执要说得出没做成的那几件**。"""

    def __init__(self) -> None:
        self.module = ""
        self.collection = ""
        self.created: List[str] = []
        self.filled: List[Tuple[str, List[str]]] = []
        self.deleted: List[str] = []
        self.proposed: List[Tuple[str, List[str]]] = []   # 待采纳的改法（v1.28）
        self.superseded: List[str] = []                   # 覆盖了上一版还没被点头的改法
        self.unchanged: List[str] = []                    # 想改的那几格本来就是这个值
        self.missing: List[str] = []          # 找不到这一条（fill / delete）
        self.conflicts: List[Tuple[str, List[str]]] = []   # 作者填过、agent 想改
        self.not_agent: List[str] = []        # 想删但不是 agent 建的
        self.system_fields: List[str] = []    # agent 传了系统登记的字段，已按定形忽略
        #: 这一次**真的改了**内存里的那份吗。整次拒绝时它是 False ——
        #: 而逐条攒下来的 `filled` / `created` 在拒绝那一支会被清空（见 `apply_entry_edit` 末尾）。
        #: 这一格曾经说谎：撤掉总闸的变异（m-d7）打进来时，回执同时讲"拒了"与"补了 1 处"，
        #: 两句都对不上盘上那个"一个字都没动"。一份事实两个家，早晚有人念错的那一个。
        self.applied = False
        self.refused = False

    @property
    def touched(self) -> bool:
        return self.applied

    def rejection_reason(self) -> Optional[str]:
        """有冲突 / 有删不动的就返回那一句实话（整次不落盘）。"""
        if self.conflicts:
            who, paths = self.conflicts[0]
            return (f"作者已经填过这些字段，`fill` 不许改：{who} 的 "
                    + "、".join(paths[:8])
                    + (f" 等 {len(paths)} 处" if len(paths) > 8 else "")
                    + "。要改作者填过的格子，用 action=propose 提一条**待采纳的改法**"
                      "（原文照旧生效，作者点头才替换；他不点头就等于没提过）")
        if self.not_agent:
            return ("只能删 agent 自己建的条目（source=agent），这些不是："
                    + "、".join(self.not_agent[:8]))
        return None

    def summary(self) -> str:
        bits = []
        if self.created:
            bits.append(
                f"新建 {len(self.created)} 条（{'、'.join(self.created[:5])}）"
                "**待作者打标，采纳之前你自己也读不到它们**")
        if self.filled:
            n = sum(len(p) for _, p in self.filled)
            bits.append(f"补空格子 {n} 处（{len(self.filled)} 条）")
        if self.proposed:
            n = sum(len(p) for _, p in self.proposed)
            bits.append(
                f"提出 {len(self.proposed)} 条待采纳的改法（{n} 格）"
                "**作者点头之前条目内容一个字都没变，你读到的仍是作者那一版**")
        if self.superseded:
            bits.append(f"覆盖了上一版还没被点头的改法：{'、'.join(self.superseded[:5])}")
        if self.unchanged:
            bits.append(f"这些条目想改的格子本来就是这个值：{'、'.join(self.unchanged[:5])}")
        if self.deleted:
            bits.append(f"删掉 agent 自己建的 {len(self.deleted)} 条")
        if self.missing:
            bits.append(f"没找到 {len(self.missing)} 条（{'、'.join(self.missing[:5])}）")
        if self.system_fields:
            bits.append(f"这几个字段由系统登记、你传的没算：{'、'.join(self.system_fields)}")
        return "；".join(bits) if bits else "一个字都没动"


def _reject_invented_keys(entry_cls: Type[BaseModel], row: Dict[str, Any]) -> None:
    """**agent 不许发明形状**。

    ⚠️ 这一条与第 0 刀那条 `extra='allow'` 不矛盾，两者管的是相反的方向：
    · 盘上**已有**的模型外键（作者那份 `properties` / `synced_from_l1`）必须原样保住 —— 那是 0a；
    · agent **新交上来**的模型外键必须当场拒 —— 因为 allow 之后 pydantic 不再报错，
      它会静静收下 `he_wants`、`reveal_ladder` 这类键，而 N34 那份 12 处读不懂的大纲
      正是这么长出来的。换句话说：**0a 把"吃掉作者的东西"治好了，同时把"收下列外的东西"
      变得无声**，这个入口必须把后半截拦在门外，否则等于给那本坏书开了一个正门。

    报错要把必填字段一起端出去：只说"这个键不认"，模型下一轮只会换个键名再猜。
    """
    unknown = sorted(set(row) - set(entry_cls.model_fields))
    if not unknown:
        return
    required = [n for n, f in entry_cls.model_fields.items() if f.is_required()]
    raise EntryEditError(
        f"{entry_cls.__name__} 没有这些字段，不能收：{'、'.join(unknown)}\n"
        f"  这一格的合法字段：{'、'.join(sorted(entry_cls.model_fields))}\n"
        f"  其中必填：{'、'.join(required)}\n"
        "  作者资产是**读得回来才算写成功**的：写一个系统不认的键，作者看到的就是一份读不懂的文件。"
    )


def _relationship_refusal(item: Character) -> str:
    """这条角色的关系表不合格时要回给 agent 的那句话；合格 → 空串。

    agent 的两条写口（`apply_entry_edit` 的 create/fill 与作者采纳改法时的
    `apply_proposal`）共用这一句 —— 判据在 `models.relationship_defects`，
    话在这里只拼一次，两条路各写一遍迟早漂移。
    """
    defects = relationship_defects(item, item.relationships)
    if not defects:
        return ""
    return (
        f"「{item.name}」的关系表不成形：" + "；".join(defects) +
        "。一条关系要写满两格：对方是谁、一个关系词（师徒 / 姐姐 / 宿敌）；"
        "对方还没建档也可以只写名字。"
    )


def apply_entry_edit(world_bible: Any, module: str, collection: str, action: str,
                     entries: List[Dict[str, Any]], *,
                     attribution: "Optional[Tuple[Optional[str], Optional[int]]]" = None,
                     ) -> EditReport:
    """在一次已加载的圣经实例上做条目级动作（作者写的通路 `adopt_candidates` 同形）。

    ⚠️ 只改**内存里那份**并返回回执；落盘由调用方走 `save_module(module, origin=agent_write)`
    —— 陈旧副本 409、读不懂 409、覆盖前落基线，这三道都住在 `save_module` 里，
    这一层一份都不许自己实现（那会长出第二条绕过防线的写通路）。

    `attribution` 只有 `propose` 会用到（把改法记成"哪条会话的第几轮提的"）。它由**调用方**
    交进来而不是在这里问 `run_context`：这一层是服务层，不该倒过来依赖 langgraph 的运行上下文；
    而拿不到归属时也不折成 0/1 —— `ProposedEdit` 那两格留 None 是真话（`current_attribution`
    文件头讲的正是这件事）。
    """
    report = EditReport()
    report.module, report.collection = module, collection

    collections = entry_collections(module)
    if collection not in collections:
        raise EntryEditError(
            f"{module} 里没有 {collection} 这一格；可写的条目格：" + "、".join(sorted(collections))
        )
    entry_cls = collections[collection]
    id_field = identity_field(entry_cls)
    container = getattr(world_bible, module)
    items: List[BaseModel] = getattr(container, collection)

    # `known` 认**全量**（含待采纳那几条）：否则 agent 每轮都"没找到同名条目"⇒ 再建一条，
    # 作者一开面板看到的是他自己书里冒出三份重复建议 —— 那正是 N1 防撞名要挡的形状。
    known = {normalize_name(getattr(e, id_field, "")) for e in items}
    # `by_id` 只索引**作者已采纳**的那些（agent 视角，判据只有一个产地：`models.is_adopted`）。
    # ⇒ fill / delete 找不到的那一条会落进 `missing`，回执说的是实话而不是"作者没填"。
    by_id: Dict[str, int] = {}
    for index, item in enumerate(items):
        key = normalize_name(getattr(item, id_field, ""))
        if is_adopted(item):
            by_id.setdefault(key, index)

    payload: List[BaseModel] = []
    replaces: Dict[int, BaseModel] = {}
    drops: List[int] = []
    #: 这一批里**真的重写了关系表**的那些条目下标（fill 只填空格，所以填到
    #: `relationships` 就意味着这一格是 agent 写的）。下面那道闸只判这些，
    #: 判全量会把这条规矩立起来之前就写着旧形状的条目一起锁死。
    rewrote: Dict[int, str] = {}

    for raw in entries:
        if not isinstance(raw, dict):
            raise EntryEditError(f"entries 的每一项必须是对象，收到 {type(raw).__name__}")
        row = dict(raw)
        named = str(row.get(id_field) or row.get("id") or "?").strip()

        if action == "create":
            if normalize_name(named) in known:
                raise EntryEditError(
                    f"已经有一条叫「{named}」的{collection}条目；agent 不许替作者合并或覆盖，"
                    f"要补它的空格就用 action=fill。"
                    f"（也可能那一条是**你自己之前提的、作者还没打标** —— 那种条目你读不到，"
                    f"要作者先在面板上采纳它，别反复新建。）")
            stripped = [f for f in SYSTEM_FIELDS if f in row]
            for field in stripped:
                row.pop(field, None)
                if field not in report.system_fields:
                    report.system_fields.append(field)
            _reject_invented_keys(entry_cls, row)
            try:
                # `adoption` 由这一层赋，**不是**由调用方交上来的值决定（见 SYSTEM_FIELDS 那段：
                # 让它穿过就是自批后门）。作者定形：agent 建的要先打标才允许它自己再读到。
                item = entry_cls(**row, source=DataSource.AGENT, adoption=AdoptionState.PENDING)
            except ValidationError as e:
                raise EntryEditError(schema_text(e, entry_cls)) from e
            if module == "outline" and collection == "edges":
                # 与作者面共用同一份图不变量（成环 / 主线单一路径）：两条写通路各判一遍就会漂。
                reason = edge_problem(
                    [getattr(e, "id", "") for e in (getattr(container, "events", []) or [])],
                    [*(getattr(container, "edges", []) or []), *payload],
                    item.from_id, item.to_id, item.main,
                )
                if reason:
                    raise EntryEditError(reason)
            payload.append(item)
            known.add(normalize_name(getattr(item, id_field)))
            report.created.append(str(getattr(item, id_field)))
            continue

        index = by_id.get(normalize_name(named))
        if index is None:
            report.missing.append(named)
            continue
        current = items[index]

        if action == "delete":
            if getattr(current, "source", None) != DataSource.AGENT:
                report.not_agent.append(named)
                continue
            drops.append(index)
            report.deleted.append(named)
            continue

        if action == "propose":
            note = ""
            patch = dict(row)
            if PROPOSAL_NOTE_KEY not in entry_cls.model_fields:
                note = str(patch.pop(PROPOSAL_NOTE_KEY, "") or "").strip()
            patch.pop(id_field, None)
            patch.pop("id", None)
            stripped = [f for f in SYSTEM_FIELDS if f in patch]
            for field in stripped:
                patch.pop(field, None)
                if field not in report.system_fields:
                    report.system_fields.append(field)
            if not patch:
                can = "、".join(sorted(proposable_fields(entry_cls, id_field)))
                raise EntryEditError(
                    f"{named}：propose 要带**要改哪几格、改成什么**（身份字段与系统登记的格子不算）。"
                    f"这一格能改的字段：{can}")
            _reject_invented_keys(entry_cls, patch)   # 改法也得认识 schema，否则作者采纳时落不进去
            have = _plain(current)
            blank = [k for k, v in patch.items()
                     if k not in have or (is_blank(have[k]) and not is_blank(v))]
            if blank:
                raise EntryEditError(
                    f"{named} 的 {'、'.join(sorted(blank))} 现在**是空的** —— 空格子走 action=fill，"
                    "它写下去就落进条目，不必占作者一次「采纳」。propose 只用于作者已经填过的格子。")
            same = [k for k, v in patch.items() if _same(have.get(k), v)]
            for key in same:
                patch.pop(key)
            if not patch:
                report.unchanged.append(named)
                continue
            previous = getattr(current, PROPOSED_EDIT_FIELD, None)
            merged = dict(have)
            session_id, turn_seq = (attribution or (None, None))
            merged[PROPOSED_EDIT_FIELD] = ProposedEdit(
                patch=patch, note=note, by="agent",
                session_id=session_id, turn_seq=turn_seq,
            )
            try:
                replaces[index] = entry_cls(**merged)
            except ValidationError as e:
                raise EntryEditError(schema_text(e, entry_cls)) from e
            report.proposed.append((named, sorted(patch)))
            if previous and previous.patch:
                report.superseded.append(named)
            continue

        if action != "fill":
            raise EntryEditError(
                f"未知的 action: {action}（可用：create / fill / propose / delete）")

        stripped = [f for f in SYSTEM_FIELDS if f in row]
        for field in stripped:
            row.pop(field, None)
            if field not in report.system_fields:
                report.system_fields.append(field)
        _reject_invented_keys(entry_cls, row)      # 只看模型**交上来的**键，盘上那份的 extras 合法
        merged, filled, conflicts = fill_blank_only(_plain(current), row)
        if conflicts:
            report.conflicts.append((named, conflicts))
            continue
        if not filled:
            report.missing.append(f"{named}（没有可补的空格）")
            continue
        try:
            replaces[index] = entry_cls(**merged)
        except ValidationError as e:
            raise EntryEditError(schema_text(e, entry_cls)) from e
        if any(p == "relationships" or p.startswith("relationships.") for p in filled):
            rewrote[index] = named
        report.filled.append((named, filled))

    if report.conflicts or report.not_agent:
        # 整次不落盘（作者定形「整次拒绝，报出冲突字段」）。
        # 回执也必须改成"什么都没做" —— 否则它一边说拒了、一边列着"补了 2 处"，
        # 而调用方（工具、呈现层）读的是这两份里的哪一份，全看谁排在前面。
        report.refused = True
        report.created.clear()
        report.filled.clear()
        report.deleted.clear()
        report.proposed.clear()
        return report

    # 「一部书至多一个主角」这条不变量在**这一层**兜住 agent 的两条写口。规则以前只写在
    # 作者面的端点里（那边是"换成 ta 就把旧的降成主要"），于是 agent 连 fill 两条
    # `role=主角` 就落下两个主角：面板同时亮两枚徽标，"与主角的关系"那一行随机挑一个。
    # 整批一次检查而不是逐行 —— "新建一个主角"加"把另一个也标成主角"要**合起来**看
    # 才是那个坏状态。判据与话的产地在 `models.protagonist_overload`。
    if issubclass(entry_cls, Character):
        dropped = set(drops)
        prospective = [replaces.get(i, items[i]) for i in range(len(items)) if i not in dropped]
        overload = protagonist_overload([*prospective, *payload])
        # 书里**本来**就摆着两个主角（这条规矩立起来之前落下的）时不拦：那不是这一批的错，
        # 拦下来只会让 agent 永远改不动角色，而作者并不会因此知道该清一次。
        already = sum(1 for item in items if getattr(item, "role", "") == PROTAGONIST_ROLE)
        if overload and already < 2:
            raise EntryEditError(overload)

        # 关系表那四条判据同样要有这一道（判据本体 `models.relationship_defects`）：
        # 作者面那一支一直有，agent 这一支没有，于是 `edit_world_bible` 能落下
        # `type=""`（读的时候会补成"关系"那个我们替它编的词）、`target` 写成这个人
        # 自己的别名（图上是一条指向自己的线），而作者永远不会知道是谁写的。
        # 只判这一批**真的重写了关系表**的那些 —— 旧书里躺着的旧形状不该锁死这个角色。
        for item in [*payload, *(replaces[i] for i in rewrote)]:
            reason = _relationship_refusal(item)
            if reason:
                raise EntryEditError(reason)

    if replaces:
        for index, item in replaces.items():
            items[index] = item
    if drops:
        keep = {i for i in range(len(items)) if i not in set(drops)}
        setattr(container, collection, [items[i] for i in sorted(keep)])
    if payload:
        items.extend(payload)
    report.applied = bool(replaces or drops or payload)
    return report


def apply_proposal(entry_cls: Type[BaseModel], current: BaseModel, *, accept: bool
                   ) -> Tuple[BaseModel, List[str], List[str]]:
    """作者对一条**待采纳的改法**定夺：采纳 = 把 patch 套进条目并清空那一格；拒绝 = 只清空。

    返回 `(新的那一条, 套用的字段, 被丢掉的字段)`。

    ⚠️ 出口这一侧**重新过一遍同一条白名单**，不是"写进去时判过了就算数"：
    `json_edit` 那扇门今天仍开着，它能把任意形状写进 `proposed_edit` —— 包括一条带着
    `"adoption": "approved"` 的改法。作者点一下采纳就照单全收，等于**我们替他自批**，
    而那条防线（`assets.adoption_flip_reason`）只管三个通用写盘口的**原文**。
    身份字段与模型不认的键同样在这儿丢掉：后者是 N34 那种寄生键的正门。
    """
    proposal = getattr(current, PROPOSED_EDIT_FIELD, None)
    id_field = identity_field(entry_cls)
    blocked = set(SYSTEM_FIELDS) | {id_field, "id"}

    merged = _plain(current)
    merged[PROPOSED_EDIT_FIELD] = None
    applied: List[str] = []
    dropped: List[str] = []
    if accept and proposal is not None:
        allowed = proposable_fields(entry_cls, id_field)
        for key, want in dict(proposal.patch or {}).items():
            if key in blocked or key not in allowed:
                dropped.append(key)
                continue
            merged[key] = want
            applied.append(key)
    try:
        replaced = entry_cls(**merged)
    except ValidationError as e:
        raise EntryEditError(schema_text(e, entry_cls)) from e
    if accept and issubclass(entry_cls, Character) and "relationships" in applied:
        # 采纳 = 把 agent 写的那份关系表落进条目，所以它是这张表的**第三条**写通路
        # （另外两条：`apply_entry_edit` 的 create/fill、作者面的 PUT）。
        # 只在前两条设闸，作者点一下"采纳"就把不合格的形状换成了自己的设定。
        reason = _relationship_refusal(replaced)
        if reason:
            raise EntryEditError(reason + " 这一条改法因此没有采纳，盘上那一份一个字没动。")
    return replaced, sorted(applied), sorted(dropped)


def schema_text(error: ValidationError, entry_cls: Type[BaseModel]) -> str:
    """把 pydantic 的话翻成人话，并把**这一格要求的字段**端给模型。

    N34 记的正是这一步缺失的后果：模型手上没有一个把 schema 端给它的入口，
    于是自己编一套形状、编完自己读不回来。

    ⚠️ 2026-11-03 起作者面那条通路（`outline_edit.py`）也调这一只 —— 报错的形状
    是一件事实，两条写路各写一遍就会漂（契约 40）。
    """
    lines = [f"{entry_cls.__name__} 的形状不对："]
    for err in error.errors()[:8]:
        where = ".".join(str(p) for p in err.get("loc", ())) or "?"
        lines.append(f"  - {where}: {err.get('msg')}")
    required = [n for n, f in entry_cls.model_fields.items() if f.is_required()]
    lines.append("  必填字段：" + "、".join(required))
    return "\n".join(lines)

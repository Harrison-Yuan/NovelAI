"""作者地基的现状 —— 创作流程层的第一块判据（`launch-checklist.md` 的 L1-12 阶段 1）。

要回答的问题很窄，而且**只有这么宽**：**盘上这几份地基文件此刻是什么下落。**
它不回答"能不能动笔"、不回答"该先做哪一样"、也不给完成度分数 —— 见下面第三条纪律。

为什么需要这一格（作者 2026-10-22 提的新需求）：今天 agent 是个写手，不是引导者。
它甚至不知道有这几份文件（`agent_system.json` 的 `[数据文件]` 清单只列了 `tracking/*.md`
与 `outline.json`），于是它既说不出作者缺什么，也会去问作者要**盘上已经有了的东西**。

三条纪律，每条都是本轮实测或既有判据换来的：

1. **"读不懂"优先于"缺不缺"**（`v5.7` 那一族）。文件在、模型读不懂时，条目数我们**根本不知道**，
   任何"你还没有大纲"都是假警报 —— 而假警报会让整套引导被无视。真实作品 `372bf698` 就是这一格：
   6 卷大纲躺在盘上，模型抛 12 处对不上，面板显示空态。
2. **空壳不算内容**。那部书 `characters` 有 2 个分类、**0 个角色**：把外壳当内容，
   判据就会说"作者有人物了"，而面板上一个人也没有。所以"算不算内容"由 `CONTENT_FIELDS`
   逐模块点名，其余计数（分类数）只用来把话说清楚。
3. **一句话的射程不许超过手上的数据能作证的范围**——对引导文案同样成立。地基三者按作者的话是
   **并行、互相依赖**的，不是 Phase1→2→3；所以这里只出**事实 + 缺哪几格**，
   不出顺序、不出闸门、不出"可以开始写作了吗"。动笔的依据是作者的念头与本轮指令，
   **不在盘上**：在这里造一个布尔闸门，等于把刚删掉的 `detect_gaps` 换件衣服请回来。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

#: 四种下落。**互斥且穷尽**——一格只落一个态。
STATE_ABSENT = "absent"          # 盘上没这份文件（真的没有）
STATE_UNREADABLE = "unreadable"  # 文件在，模型读不懂（≠ 没有；v5.7 的那个事实）
STATE_EMPTY = "empty"            # 读得出来，但一条内容都没有（可能只有外壳）
STATE_FILLED = "filled"          # 读得出来，且至少有一条内容

#: 地基四格，取自作者的原话：「根据作者的念头拆成设定，人物，矛盾，三者是相互依赖并行设计。
#: 然后在根据设定，人物，矛盾，设计大纲」。
#: ⚠️ **伏笔不在这张表里，是有意为之不是漏**：它是写作过程中登记的账
#: （`Foreshadowing.planted_at` 是必填章号），不是开书前的地基。把它算进"缺什么"，
#: 就会在一本还没开写的书上说"你缺伏笔"——与刚删掉的 `detect_gaps` 同一类假警报。
#: 这个顺序只是**呈现顺序**（沿用作者说话的顺序），不是执行顺序，更不是依赖顺序。
FOUNDATION_MODULES: Tuple[str, ...] = (
    "worldbuilding",
    "characters",
    "conflicts",
    "outline",
)

#: 每个分区里"算内容"的字段。没列进来的字段（如 `categories`）算外壳，见模块头的纪律 2。
CONTENT_FIELDS: Dict[str, Tuple[str, ...]] = {
    "worldbuilding": ("concepts", "power_systems", "locations", "organizations"),
    "characters": ("characters",),
    "conflicts": ("conflicts",),
    "outline": ("volumes",),
}


@dataclass(frozen=True)
class Partition:
    """一格的现状。`counts` 是**全部**列表字段的条目数（含外壳），
    判态只看 `CONTENT_FIELDS` 点名的那几个；`content` 是那些字段的**条目本体**
    （阶段 2 起要给上下文用），读不懂 / 没有 / 空 三态下它都是空 dict。"""

    module: str
    label: str
    state: str
    counts: Optional[Mapping[str, int]] = None
    reason: str = ""
    path: str = ""
    content: Mapping[str, List[Any]] = field(default_factory=dict)

    @property
    def content_count(self) -> int:
        # 走那一个纯函数本体，不在这里再求一次和：两处求和迟早对"什么算内容"给出两个答案
        return content_count_of(self.module, self.counts)

    @property
    def shells(self) -> Dict[str, int]:
        """外壳计数（分类、幕等）——只为把话说清楚，不参与判态。"""
        if not self.counts:
            return {}
        content = CONTENT_FIELDS[self.module]
        return {k: v for k, v in sorted(self.counts.items()) if k not in content and v}


@dataclass(frozen=True)
class Foundations:
    """四格现状的集合。`missing` 是要向作者收集的，`blocked` 是要先修的（**两种动作不同**）。"""

    partitions: List[Partition] = field(default_factory=list)

    def of(self, module: str) -> Partition:
        return next(p for p in self.partitions if p.module == module)

    @property
    def missing(self) -> List[Partition]:
        return [p for p in self.partitions if p.state in (STATE_ABSENT, STATE_EMPTY)]

    @property
    def blocked(self) -> List[Partition]:
        return [p for p in self.partitions if p.state == STATE_UNREADABLE]

    @property
    def filled(self) -> List[Partition]:
        return [p for p in self.partitions if p.state == STATE_FILLED]


def content_count_of(module: str, counts: Optional[Mapping[str, int]]) -> int:
    """纯函数：这些条目数里，算内容的有几个。"""
    if not counts:
        return 0
    return sum(counts.get(name, 0) for name in CONTENT_FIELDS[module])


def partition_state(
    module: str,
    counts: Optional[Mapping[str, int]],
    unreadable_reason: Optional[str] = None,
) -> str:
    """判态。**唯一的判据本体**，IO 只负责把 `counts / unreadable_reason` 喂进来。

    先问读不读得懂，再问有没有：`unreadable` 排第一，因为那时候条目数是**未知**而不是零。
    `counts is None` 且没有 reason 才是"真的没有这份文件"。
    """
    if unreadable_reason:
        return STATE_UNREADABLE
    if counts is None:
        return STATE_ABSENT
    return STATE_FILLED if content_count_of(module, counts) > 0 else STATE_EMPTY


def read_foundations(project_path: Path) -> Foundations:
    """读四格的现状。**只读**：一次查询之后作品目录里必须一个字节都没多（有测试实扫盘面）。

    路径、存不存在、读不读得懂，三件都问存储层（`WorldBibleStorage`），这里一处都不自己判：
    "文件在不在"问 `fingerprint()`（它就是 `stat`，不存在时为 `None`），
    "读不读得懂"问 `read_error()` —— **不在这里 catch `AuthorAssetUnreadable`**。
    `v5.7` 立的那条下落判据只有一个产地，这一格是它的第二个消费者；
    同一个事实两处各判一遍，迟早一边拦着保存、一边告诉模型"作者还没写"。
    """
    from .assets import ASSET_LABELS
    from .storage import WorldBibleStorage

    storage = WorldBibleStorage(project_path)
    partitions: List[Partition] = []
    for module in FOUNDATION_MODULES:
        label = ASSET_LABELS.get(module, module)
        # 四个态**全部由 `partition_state` 这一个本体产出**。这里曾经自己写过
        # `Partition(..., STATE_ABSENT)` —— 判据就有了第二个家：IO 改一处、纯函数没改，
        # 两边对"没有"与"空"的界线可以安静地不一致（变异 w03 实测过这个形状）。
        if storage.fingerprint(module) is None:
            partitions.append(
                Partition(module, label, partition_state(module, None))
            )
            continue

        unreadable = storage.read_error(module)
        if unreadable is not None:
            partitions.append(
                Partition(
                    module, label, partition_state(module, None, unreadable.reason),
                    reason=unreadable.reason, path=unreadable.path,
                )
            )
            continue

        model = getattr(storage, f"load_{module}")()
        counts = {
            name: len(getattr(model, name))
            for name in type(model).model_fields
            if isinstance(getattr(model, name), list)
        }
        # 条目本体只带 `CONTENT_FIELDS` 点名的那几个（外壳不进上下文）；
        # 与 `counts` 同一次 `load_*` 里取，**不再读第二遍盘**。
        content = {
            name: list(getattr(model, name) or [])
            for name in CONTENT_FIELDS[module]
            if hasattr(model, name)
        }
        partitions.append(
            Partition(module, label, partition_state(module, counts),
                      counts=counts, content=content)
        )
    return Foundations(partitions)


# ==================== 内容投影：哪一栏算"作者写的设计"（L1-12 阶段 2 的 B） ====================
#
# 判态回答"这一格有没有东西"，这一节回答"这一格里哪些话是作者的设计、可以进常驻上下文"。
# 三条判据全部出自 2026-10-23 的四把只读探测（真实作品两部：`372bf698` 与《吞噬星空》1443 章；
# `/tmp/probe_foundation_sizes.py`、`_render.py`、`_rank.py`、`_leaf_census.py`、`_source_values.py`）：
#
# ① **作者界面上没有写入口的栏，不算作者的设计**。`Character.description` 实测 5/5 与状态账本的
#    `current_status` **字面完全相同**，连章号都一样（`current_state.last_appearance=1443` vs
#    账本 `last_seen_chapter=1443`）—— 因为采纳圣经候选那条路（`candidates.py::_to_character`）
#    把 `story_state` 的状态原句搬进了资产；而 `CharacterEditPanel.tsx` 里**没有任何控件写它**
#    （面板给作者的格子是 背景 / 性格 / 外貌 / 其他 / 与主角的关系 / 当前状态）。
#    这句话在上下文里**已经有一个家**（`character_state_section`，那一份还按最近出场章筛过、每章刷新）
#    ⇒ 两个家不许抢同一件事，所以这一栏在这里闭嘴。`current_state.*` 整组同理：它的语义就是"状态"。
# ② **默认值不是作者的事实**。`importance` 实测 27/27 **全是 5**（`_to_concept` 里那句 `or 5`），
#    `intensity` 的默认也是 5。所以它们既不印出来，**更不能拿来排序或截断** —— 拿一个全同的字段
#    筛掉一半内容再写"此处只列重要的"，是说谎（本仓对假警报的立场：判据宁缺勿假）。
# ③ **空壳字段整条不进文案**。`basic_info / personality / background / current_state` 是嵌套模型，
#    对象本身永远不等于 None/""/[]/{}（上一轮探测正是把 `BasicInfo(age=None, gender=None, race=None,
#    occupation=None)` 记成"有值 5/5"）。所以取值必须取到**叶子**，全空就一个标签也不印 ——
#    与上面判态那条"空壳不算内容"是同一条纪律，只是这次发生在字段层。
#
# 另一件由读数逼出来的事：`origin_chapters` 人物 5/5、矛盾 1/1 有真章号，但**设定 0/27 全空**
# —— 所以"按当前章筛相关子集"（`character_state_section` 那套）对设定这一格走不通，
# 截断只能按盘上原有顺序取前几条，并把"没列出的还有几条"如实说出来。


@dataclass(frozen=True)
class DesignSpec:
    """一列条目怎么念成一行。

    `subject`  这一条叫什么（行首）；
    `qualifier` 跟在名字括号里的限定（设定的 category）；
    `note`     冒号后面那句（description，与名字同字面时不印两遍）；
    `extras`   (取值路径, 标签)。**路径能点名的都是面板上作者真能写的格子**。
    """

    subject: str
    note: str = ""
    qualifier: str = ""
    extras: Tuple[Tuple[str, str], ...] = ()


#: 格 → 列 → 怎么念。⚠️ **`characters` 那一条里没有 `description`**，那是上面判据 ① 的结论，
#: 不是漏写字段 —— 把它加回来之前，先去看 `character_state_section` 是不是还在念同一句话。
DESIGN_SPECS: Dict[str, Dict[str, DesignSpec]] = {
    "worldbuilding": {
        "concepts": DesignSpec("name", note="description", qualifier="category"),
        "power_systems": DesignSpec("name", qualifier="type", extras=(("levels", "等级"),)),
        "locations": DesignSpec(
            "name",
            note="description",
            qualifier="type",
            extras=(
                ("geography.region", "地区"),
                ("geography.climate", "气候"),
                ("geography.terrain", "地形"),
                ("population", "人口"),
                ("notable_places", "著名地点"),
            ),
        ),
        "organizations": DesignSpec(
            "name",
            note="description",
            qualifier="type",
            extras=(("leader", "首领"), ("members", "成员"), ("hierarchy", "层级")),
        ),
    },
    "characters": {
        "characters": DesignSpec(
            "name",
            extras=(
                ("aliases", "别名"),
                ("background.summary", "背景"),
                ("personality.description", "性格"),
                ("personality.traits", "性格特征"),
                ("appearance", "外貌"),
                ("other", "其他"),
                ("relationship", "与主角关系"),
                ("relationships", "关系"),
            ),
        ),
    },
    "conflicts": {
        "conflicts": DesignSpec(
            "name",
            note="description",
            extras=(("participants", "参与"), ("status", "状态"), ("timeline", "时间线")),
        ),
    },
}

def _text(value: Any) -> str:
    """叶子值 → 印出来的字。枚举取 `.value`（`str(ConflictStatus.ONGOING)` 会印成
    `ConflictStatus.ONGOING` 那种带类名的形态，模型不需要我们的类名）。"""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, Enum):
        return str(value.value).strip()
    if isinstance(value, (list, tuple, dict)):
        return ""
    return str(value).strip()


def _participant_text(p: Any) -> str:
    return _text(getattr(p, "entity", ""))


def _relationship_text(r: Any) -> str:
    target = _text(getattr(r, "target", ""))
    if not target:
        return ""
    kind = _text(getattr(r, "type", ""))
    return f"{target}（{kind}）" if kind else target


def _level_text(lv: Any) -> str:
    return _text(getattr(lv, "name", ""))


def _timeline_text(t: Any) -> str:
    chapter = _text(getattr(t, "chapter", ""))
    event = _text(getattr(t, "event", ""))
    if chapter and event:
        return f"第{chapter}章{event}"
    return event or chapter


#: 列表型格子的元素怎么念（只在这些列被 `extras` 点名时才有意义）。
_LIST_ITEM_TEXT: Dict[str, Callable[[Any], str]] = {
    "participants": _participant_text,
    "relationships": _relationship_text,
    "levels": _level_text,
    "timeline": _timeline_text,
}


def _field_text(item: Any, path: str) -> str:
    """按点分路径取到**叶子**再转字。取不到 / 全空 → 空串（判据 ③：空壳不印）。"""
    obj = item
    for seg in path.split(".")[:-1]:
        obj = getattr(obj, seg, None)
        if obj is None:
            return ""
    value = getattr(obj, path.split(".")[-1], None)
    if isinstance(value, (list, tuple)):
        projector = _LIST_ITEM_TEXT.get(path.split(".")[-1])
        parts = []
        for element in value:
            text = projector(element) if projector else _text(element)
            if text:
                parts.append(text)
        return "、".join(parts)
    return _text(value)


def design_line(module: str, list_field: str, item: Any) -> str:
    """一条条目 → 一行（纯函数，不碰盘、不 import 存储层）。凑不出有效内容 → 空串。"""
    spec = DESIGN_SPECS.get(module, {}).get(list_field)
    if spec is None:
        return ""
    subject = _field_text(item, spec.subject)
    if not subject:
        return ""
    paren = []
    if spec.qualifier:
        text = _field_text(item, spec.qualifier)
        if text:
            paren.append(text)
    for path, label in spec.extras:
        text = _field_text(item, path)
        if text:
            paren.append(f"{label}：{text}")
    note = _field_text(item, spec.note) if spec.note else ""
    if note == subject:  # 实测：采纳候选写进来的矛盾 name==description 1/1，印两遍是噪声
        note = ""
    line = f"- {subject}" + (f"（{'；'.join(paren)}）" if paren else "")
    return f"{line}：{note}" if note else line


def design_lines(partition: Partition) -> List[str]:
    """一格的全部条目 → 若干行。**顺序＝盘上原有顺序**（判据 ②：我们没有一个作者真填过的
    "重要性"坐标，所以不假装这里列的是"重要的那些"）。

    ⚠️ 行数**可以少于条目数**：一条连名字都没有的条目拼不出行。所以"少了几条"这件事
    只能由调用方按「条目数 − 列出的行数」算 —— 那个差里既有预算放下的，也有拼不出行的，
    两种都得如实披露（悄悄少念作者的设计，模型就会去问作者要已经有了的东西）。
    """
    specs = DESIGN_SPECS.get(partition.module, {})
    lines: List[str] = []
    for list_field in specs:
        for item in partition.content.get(list_field) or []:
            line = design_line(partition.module, list_field, item)
            if line:
                lines.append(line)
    return lines


def take_within_budget(lines: Sequence[str], budget: int) -> List[str]:
    """纯函数：按字符预算取前几条，返回**留下的行**。

    "少了几条"不由这里报 —— 调用方拿"条目数 − 列出的行数"去算（见 `design_lines` 那条注释：
    两者对不上有两种原因，预算只是其中一种）。这里再返回一个 dropped 就成了第二个数，
    两处迟早对"少了几条"给出两个答案。
    """
    kept: List[str] = []
    used = 0
    for line in lines:
        if used + len(line) > budget:
            break
        kept.append(line)
        used += len(line) + 1
    return kept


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
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Tuple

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
    判态只看 `CONTENT_FIELDS` 点名的那几个。"""

    module: str
    label: str
    state: str
    counts: Optional[Mapping[str, int]] = None
    reason: str = ""
    path: str = ""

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
        partitions.append(
            Partition(module, label, partition_state(module, counts), counts=counts)
        )
    return Foundations(partitions)

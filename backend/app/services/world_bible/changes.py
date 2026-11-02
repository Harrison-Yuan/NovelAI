"""作者资产改动卡 —— 一轮任务里 AI 改了哪几份作者资产（现算投影，零新增存储）。

为什么需要这一格（`docs/launch-checklist.md` 的 L0-8）：作者让 AI 重设大纲和设定，
 返回之后**看不出改了什么、新的是什么**。刀 1 已经让每一次覆盖都留下可复原的基线，
 但"能复原"不等于"看得见"：基线名字躺在事件流里，界面上没有一处把它摊开。这一格就是
 那个读者 —— 也是 `nonchapter/write` 那条事件里 `baseline` 字段**唯一的生产读者**
 （没有它，刀 1 落下的坐标就是一个只有测试在读的字段）。

事实源与派生的分工（照章侧 `change_task.py` 的同一条纪律）：
· 原料是**已有的两份事实**：`nonchapter/write` 事件（谁、第几步、改了哪个相对路径、
  改前那份落在哪个文件）+ 盘上的两份快照（基线与当前）。这里**不落任何新东西** ——
  一次查询之后作品目录里必须一个字节都没多（有封条实扫盘面）。
· 射程判据**不在这里写第二遍**：用的是 `world_bible/assets.py::target_from_relative_path`
  （认的是**落点**：五个 json + 那一层的 `.md` 手稿）。
  投影（`counts.asset_writes`）、这张卡、刀 1 的写侧防线三处认的是同一条判据；
  各处再拼一遍"什么算大纲文件"，迟早有一处认得而另一处不认得。
  ⚠️ 三处必须都走 target 而不是旧的 `module_from_relative_path`：只让写侧认手稿、
  卡和计数不认，就会出"AI 改了一整份手稿而这张卡对它无话可说"（v5.4 只读终验登记的那格）；
  反过来只让计数认、清单不认，就会出"卡出现了、点开却没有那一行"——空卡比没卡更坏。
· diff 不在这里算。这张卡只回答"这一轮动了哪几份资产、各自动了几次、净改动从哪一版起算"；
  逐行差异是**点开那一格**才现算的（`WorldBibleStorage.baseline_diff`），
  与章侧"撤回计划（by-task）/ 净改动内容（flow）分两个口、点开才查"同族。

与章侧改动卡的三点不同，是事实不同，不是偷懒：
1. **没有"待审/采纳/拒绝"**：非章节写入今天不进闸门（先记不拦，§6.6 R5），
   照搬 `prop_/rej_` 台账就是在数据还没证明需求之前把护栏焊死。
2. **没有"整体撤回"**：这一格只读不写。回退一次作者资产覆盖是一次新的覆盖，
   它得连"回退谁、覆盖什么、算不算作者的本意"一起定形 —— 那是刀 3（护栏/提案级）的事。
3. 落点判据同源不同码：章侧取"最早同标快照"，这里取"本轮**第一次**写入时那条 `baseline`"，
   两者都是"本轮动手之前那一版"；共用一份实现只会让章语义的分支（新建章=删整章）
   漏进资产侧（大纲没有"整资产删除"这个对称物）。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.core.logging_config import get_logger

from .assets import asset_label, target_from_relative_path

logger = get_logger(__name__)

#: 净改动的三种下落。后两种都不是"改动的一种"，是"没有改前可比"这件事本身，
#: 而**这件事有两种成因**（v5.4 只读终验在作者真实作品上抓出来的，见 `_coordinate_of`）：
#: 分开命名，界面上才不会把"新建"与"说不出改前是哪一版"画成同一句话。
#:
#: ⚠️ `no_before` 这个值**刻意不叫 `"created"`**：那条字面量在章侧已经有主
#: （`ChapterVersionManager.VERSION_SOURCES` 里的"本章是本任务新建的"，
#: 由 `test_attribution_has_exactly_one_reader` 封着它只许住在那张注册表里）。
#: 一个词服务两种判定，正是那条封条要防的病 —— 而两侧的修法不同：
#: 章侧"created"意味着撤回=删整章，资产侧"没有改前"连撤回的对象都不存在。
NET_MODIFIED = "modified"
NET_NO_BEFORE = "no_before"
NET_UNRECORDED = "unrecorded"


@dataclass(frozen=True)
class AssetChange:
    """一份作者资产在这一轮里的下落。

    字段清单就是那张卡的字段清单：**没有一个字段是没有读者的**。所以这里没有 `tool`——
    `write_file` / `json_edit` 这种代码名上屏属于③那一刀要清掉的那一族（作者看的是
    "大纲被改了两次"，不是"哪个工具干的"），而过程记录本来就已经在时间线的工具格里了。
    """

    module: str
    label: str          # 对作者说话的名字（唯一产地：`assets.py::ASSET_LABELS`）
    path: str           # 作品内相对路径 —— 原始事实，卡上以次要文字给出真实落点
    writes: int         # 这一轮对它写了几次（覆盖与局部改都算）
    baseline: Optional[str]   # 本轮第一次落下的那份 = 净改动的基准；None = 拿不到改前
    net: str            # NET_MODIFIED / NET_NO_BEFORE / NET_UNRECORDED（成因不同，见 `_coordinate_of`）

    def to_dict(self) -> Dict[str, Any]:
        return {
            "module": self.module,
            "label": self.label,
            "path": self.path,
            "writes": self.writes,
            "baseline": self.baseline,
            "net": self.net,
        }


@dataclass(frozen=True)
class AssetChangeReport:
    session_id: str
    turns: List[int]
    generated_at: str
    changes: List[AssetChange]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "turns": list(self.turns),
            "generated_at": self.generated_at,
            "changes": [c.to_dict() for c in self.changes],
        }


def _turn_of(data: Dict[str, Any]) -> Optional[int]:
    turn = data.get("turn")
    return int(turn) if isinstance(turn, int) and turn > 0 else None


def _coordinate_of(data: Dict[str, Any]) -> Tuple[Optional[str], str]:
    """这一笔写入留下的"动手前那一版"在哪 —— 以及它属于三种下落的哪一种。

    `baseline` 这个键**在而值空** 与 **整条事件没有这个键**，是两件不同的事实。
    写侧的承诺只覆盖前者（`record_nonchapter_write`：空串 = 不是作者资产 / 是新建，
    而"基线存不下"那种覆盖根本不会有事件）。但事件流是**盘上的历史**，它不会跟着
    新版本一起重写：v5.4 的只读终验在作者真实作品上数到 8/8 条资产写入都没有这个键
    （它们落下来那天还没有留档机制）。

    把第三种并进 `no_before`，界面上就是一句「大纲 · 本轮新建」——替 AI 在一份
    早就存在的大纲上宣称它是这次新写的。这一格存在的理由正是"作者分不清哪份是新东西"，
    所以它说错一次，整格就变成误导的来源（判据宁缺勿假）。
    """
    if "baseline" not in data:
        return None, NET_UNRECORDED
    name = str(data.get("baseline") or "")
    return (name, NET_MODIFIED) if name else (None, NET_NO_BEFORE)


def describe_asset_changes(
    project_path: Path, session_id: str, turns: Iterable[int]
) -> AssetChangeReport:
    """这一轮的作者资产改动清单（纯读，不落盘）。

    `turns` 必须非空：没有轮次就没有"哪一版算改前"，宁可拒绝也不能把整条会话的改动
    混成一张卡（章侧 `/changes/by-task` 同一条边界）。

    事件里 `turn` 为 None 的那些（不在任何轮次之内的写入）**不进任何一张卡**：
    它们仍然在事实源里、统计侧照样读得到，只是无法归属到某一轮 —— 猜一个轮号
    等于把一次写入记到别人那轮头上（`note_nonchapter_write` 的"不许伪造归属"同理）。
    """
    wanted = {int(t) for t in turns if isinstance(t, int) and t > 0}
    if not wanted:
        raise ValueError("必须给 turn 或 turns：没有轮次就没有改前的那一版")

    from app.langgraph_agent.event_log import EventType, read_session_events

    rows: Dict[str, AssetChange] = {}
    order: List[str] = []
    for event in read_session_events(project_path, session_id):
        if event.get("type") != EventType.NONCHAPTER_WRITE:
            continue
        data = event.get("data")
        if not isinstance(data, dict):
            continue
        if _turn_of(data) not in wanted:
            continue
        path = str(data.get("path") or "")
        target = target_from_relative_path(path)
        if target is None:
            continue        # 账本、配置、索引：不是作者资产，这张卡不承诺能看见它们
        # 键取**去掉后缀的落点名**：五个 json 它就是原来的模块名（一个字节都没变），
        # 手稿它是文件名去掉 `.md`。两张不同的手稿必须各成一行 —— 合并成一行的话，
        # 作者看到"大纲改过 3 次"，而那 3 次里两次改的是另一份文件。
        module = Path(target).stem

        baseline, net = _coordinate_of(data)
        row = rows.get(module)
        if row is None:
            rows[module] = AssetChange(
                module=module,
                label=asset_label(target),
                path=path,
                writes=1,
                baseline=baseline,
                net=net,
            )
            order.append(module)
            continue
        # 同一个文件被写第二次：净基准与它那一档下落**都不跟着换**（作者要看的是
        # "这一轮动手之前那一版"到"现在"的差，不是最后两次之间的差）。
        rows[module] = AssetChange(
            module=row.module, label=row.label, path=row.path, writes=row.writes + 1,
            baseline=row.baseline, net=row.net,
        )

    return AssetChangeReport(
        session_id=session_id,
        turns=sorted(wanted),
        generated_at=datetime.now().isoformat(timespec="seconds"),
        changes=[rows[m] for m in order],
    )


__all__ = [
    "AssetChange",
    "AssetChangeReport",
    "NET_NO_BEFORE",
    "NET_MODIFIED",
    "NET_UNRECORDED",
    "describe_asset_changes",
]

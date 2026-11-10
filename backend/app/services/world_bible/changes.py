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

本模块现在有**两份读法**，共用同一批事件与同一把射程判据，都不落新东西：
· `describe_asset_changes` —— 按 session + turn 的那张卡（"这一轮改了什么"）；
· `describe_recent_asset_changes` —— 按时间窗、跨会话的"最近动过哪几份地基文件"
  （左侧栏那本常驻的「稿件改动」账里只读的一栏；它的取舍与成本上界写在函数头上）。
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


# ═══════════════════════════════════════════════════════════
# 第二份读法：跨轮回看（"最近这些天，AI 动过地基的哪几份文件"）
# ═══════════════════════════════════════════════════════════
##
## 上面那张卡答的是"**这一轮**改了什么"（按 session + turn 过滤），于是这些改动只在
## 那一轮的资产改动卡里出现一次，往上滚就没了。这一份答的是另一个问题：按**时间窗**、
## 跨所有会话，把最近动过的地基文件摊成一栏，接进左侧栏那本常驻的「稿件改动」账。
## 它买到的只有"跨轮回看"这一件事，三件相邻的事刻意**不做**（作者的定形，不是漏做）：
## 不拦（这些是结构化 json，AI 在一轮里要反复读它，扣着不写会让它读到旧设定）、
## 不记已读未读（红点式提示已被证明会变成没人看的噪声，所以也不许有角标）、
## 不整体撤回（退一条设定会牵出"要不要连带退掉基于它写的正文"这个未定形的问题）。
##
## ⚠️ **射程只算资产**：只统计 `assets.py::target_from_relative_path` 认得出的那些落点。
## `tracking/**`、`state`、派生索引这类 **Agent 自己的记账文件不进这一栏** ——
## 作者要看到的是"AI 动了我的作品地基"，不是"AI 翻了它自己的笔记本"。
## 这不是把统计做窄了，是这一栏能不能被读完的前提：那些账本每轮都在长，混进来就会
## 让这一栏天天有几十行、其中没有一行是作者能处置的，从此没人点开（`decisions.py`
## 那份统计把它们各归一格是**给人算账**用的，那张桶表有"派生索引/记账与事件流"两格；
## 这一栏是给作者**回看作品**用的，两格的读者不同，判据也就不同）。
## 判据本身仍不在这重写一遍：与那张卡、与刀 1 的写侧防线同一条（律一）。


@dataclass(frozen=True)
class RecentAssetChange:
    """一份作者资产在窗口内的汇总：被 AI 改了几处、最后一次是什么时候。

    与 `AssetChange` 的字段刻意不同名不同义：那张卡按**轮**说话，所以它有
    `module` / `baseline` / `net`（净改动从哪一版起算）；这一栏按**时间**说话，
    而"改前那一版"在跨轮的窗口里根本没有唯一答案（一轮一份基准，八轮就是八份），
    所以这里一格都不带 —— 带上就是在假装有得回退，而这一栏不回退任何东西。
    """

    path: str           # 作品内相对路径（原始事实，界面只当次要文字给出来）
    label: str          # 对作者说话的名字（唯一产地：`assets.py`）
    writes: int         # 窗口内对它写了几处（与 `AssetChange.writes` 同一个意思）
    last_at: str        # 窗口内最后一次写入那条事件的 `ts`（原样给，不在这里格式化）

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "label": self.label,
            "writes": self.writes,
            "last_at": self.last_at,
        }


def aggregate_recent_asset_changes(
    events: Iterable[Dict[str, Any]], *, cutoff: datetime
) -> List[RecentAssetChange]:
    """事件清单 → 窗口内的按文件聚合（**纯判据**：喂数据就能算，不碰盘、不落盘）。

    两道筛，缺一不可，各挡一种错：
    · **窗口**（时刻的换算走 `clock.parse_stamp`：裸时刻按本机读、不猜 UTC，读不懂就当没动过）：
      一条会话流可以活很多天，文件 mtime 新不代表里面每条都新 ——
      只按文件筛会把八天前那次改动也算进"最近"。
    · **射程**（`target_from_relative_path`）：认不出的落点整条跳过，见上面那段。

    排序按最后一次改动倒序，同一刻按名字正序（结果必须与读盘顺序无关，
    否则作者每次展开看到的先后都不一样，那一栏就没法比对）。
    """
    from app.core.clock import parse_stamp
    from app.langgraph_agent.event_log import EventType

    counts: Dict[str, int] = {}
    latest: Dict[str, Tuple[datetime, str, str]] = {}     # 落点 → (时刻, 原串, 相对路径)
    for event in events:
        if event.get("type") != EventType.NONCHAPTER_WRITE:
            continue
        data = event.get("data")
        if not isinstance(data, dict):
            continue
        raw_ts = event.get("ts")
        at = parse_stamp(raw_ts)
        if at is None or at < cutoff:
            continue
        path = str(data.get("path") or "")
        target = target_from_relative_path(path)
        if target is None:
            continue
        counts[target] = counts.get(target, 0) + 1
        seen = latest.get(target)
        if seen is None or at > seen[0]:
            latest[target] = (at, str(raw_ts), path)

    return [
        RecentAssetChange(
            path=trip[2], label=asset_label(target),
            writes=counts[target], last_at=trip[1],
        )
        for target, trip in sorted(
            latest.items(), key=lambda kv: (-kv[1][0].timestamp(), asset_label(kv[0]))
        )
    ]


def describe_recent_asset_changes(
    project_path: Path, *, cutoff: datetime
) -> List[RecentAssetChange]:
    """最近这段窗口里 AI 动过哪几份**作者资产**（跨会话；纯读，零新增存储）。

    原料是已有的 `nonchapter/write` 事件，`cutoff` 由调用方（`GET /chapters/changes`）
    算好传进来 —— 窗口只有一个产地，这一栏不许自己再取一次"现在"、再自己写一个天数。

    **成本上界**（这一栏是提示，不是权威账本，所以它不该让"展开一次面板"变贵）：
    · 调用时机只有前端那几次显式取数（`ManuscriptChangesPanel` 的 `load()`：展开面板、
      换作品、换章、本章处置数变化），**没有常驻轮询、没有后台刷新**；
    · 会话流是按会话一个文件，先按**文件 mtime** 整条筛（见
      `event_log.session_event_files_modified_after`：append-only 的流，最后写入时刻
      早于窗口起点就不可能有窗口内的事件），于是打开的文件数只与"窗口内被写过的会话数"
      有关，与这本书攒过多少条历史会话无关；
    · 每个被打开的文件仍是**整份**只读解析（`read_session_events`：不修复、不建目录、
      坏行跳过）。这是这一栏剩下那条成本，如实写着：一个又长又活跃的会话文件本身可以
      到 MB 量级，展开一次面板就要顺序读它一次。今天接受它，因为触发只在此刻展开、
      且读的是本地盘；真要封顶，该封的是"整份读"这一条（尾部窗口），不是再加一层缓存。

    **读不到就整块不显示**：目录不存在、某条流炸了、名字不像会话流 —— 都只让这一栏
    少一行或全空，**绝不许把正文那本账一起带崩**（崩的那本才是作者能逐处处置的权威账本；
    兜底在调用侧 `_recent_asset_changes_column`，它把这层的任何异常都换成空清单）。
    空清单说的就是一句人话：最近 AI 没动过地基文件。它不是错误态，界面也不许给它
    配一个角标或按钮 —— 这一栏没有任何可处置的东西。
    """
    from app.langgraph_agent.event_log import (
        is_valid_session_id,
        read_session_events,
        session_event_files_modified_after,
    )

    events: List[Dict[str, Any]] = []
    for path in session_event_files_modified_after(project_path, after=cutoff):
        session_id = path.stem
        if not is_valid_session_id(session_id):
            continue        # 名字不成会话流（脏文件、别人放的），不是这一栏的原料
        events.extend(read_session_events(project_path, session_id))
    return aggregate_recent_asset_changes(events, cutoff=cutoff)


__all__ = [
    "AssetChange",
    "AssetChangeReport",
    "NET_NO_BEFORE",
    "NET_MODIFIED",
    "NET_UNRECORDED",
    "RecentAssetChange",
    "aggregate_recent_asset_changes",
    "describe_asset_changes",
    "describe_recent_asset_changes",
]

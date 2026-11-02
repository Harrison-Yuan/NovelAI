"""故事状态账本（Story State）— L1 的只读投影，**不另存一份**

事实源只有一个：``{project}/.novelai/indexes/l1_index/*.json`` 里的 ``story_state``
区块（模型定义见 ``summary/extraction_models.py``），存量老 L1 没有该区块时回退到
``graph_data`` 的节点派生（见 ``updates_from_l1``）。账本是这份数据的一次 fold，
随取随算，删掉不丢任何东西。

为什么不再落盘（与 ``services/graph/projection.py`` 是同一条理由、同一个手法）：
  1. **同一份事实存了两处，而两处之间没有对账。** 曾经盘上是
     ``.novelai/state/story_state.json``，由 ``merge_updates`` 就地增量合并。
     于是"回退一章""删一章""重跑一次导入"三件事各需要一次手工对账，
     漏任何一件，账本就永久与正文不符 —— 而 AI 下一章是**读账本**写的，
     它会照着一条从没发生过的剧情往下推。这不是难受，是静默错误。
  2. **不幂等、顺序相关。** 时间线无条件 append（重跑一次记两遍）、
     ``last_chapter`` 记"最后合并的哪章"而不是"算到第几章"（回退后游标倒退）、
     伏笔 id 按当前条数生成（重算一次，回收引用全部指向另一条）。
     一份需要"按正确顺序、只喂一次"才正确的派生数据，等于一份定时炸弹。
  3. **它有第二个写入方。** ``update_story_state`` 工具让模型手写账本。
     派生数据被直接写，下一次重算就把作者的修改抹掉。

现在账本满足三条：**可重算 / 幂等且顺序无关 / 不被直接写**。
"回退之后要不要重建账本"这个问题不再存在 —— 正文退回 → L1 按 ``text_hash`` 重提 →
账本现算即对，中间不需要任何通知动作。

⚠️ 一个诚实的边界：投影只看得见**已有 L1** 的章节。某一章从来没被提取过，
它就不在账里 —— 这与今天的行为一致（今天是不会被记进去），区别在于今天分不清
"没账"是"没提过"还是"提过后来脏了"，而投影版只有前者一种解释。
缺口由 ``indexes/l1_coverage`` 那套对账负责暴露（单一真源），不由账本自己猜。

Schema（``STORY_STATE_SCHEMA_VERSION``）:
{
  "schema_version": 3,
  "computed_from_chapters": [已折叠的章节号...],
  "last_chapter": 1440,
  "updated_at": "账本里最新那一章的提取时间（派生值，不是写盘时间）",
  "characters":  [{"name", "aliases", "current_status", "last_seen_chapter"}],
  "locations":   [{"name", "status", "last_seen_chapter"}],
  "items":       [{"name", "status", "last_seen_chapter"}],
  "organizations":[{"name", "status", "last_seen_chapter"}],
  "timeline":    [{"chapter", "summary", "entities"}],
  "foreshadowing":[{"id", "description", "status": "planted|open|resolved",
                     "planted_chapter", "resolved_chapter"}],
}

v3 删掉了 ``notes``（一个全仓零读零写的死字段）与盘上的 ``schema_version=2`` 老账本：
所有章节引用一直是不可变 ``chapter_no``（v1 存路径的那次迁移早已完成），
而账本本身不再有成形的文件可迁。

所有 *_chapter / chapter 字段存的都是**不可变章节编号**（chapter_no，整数）：
编号是身份，文件名与显示序号都是投影，只在校验的那一刻用。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging_config import get_logger
from app.core.model_config import MissingModelKey
from app.services.chapter.chapter_identity import parse_id

logger = get_logger(__name__)

# 账本结构版本：3 = L1 的投影，盘上没有这份文件
STORY_STATE_SCHEMA_VERSION = 3

# 参与一致性追踪的实体类型
ENTITY_KEYS = ["characters", "locations", "items", "organizations"]

# 伏笔状态
_FS_PLANTED = "planted"
_FS_OPEN = "open"
_FS_RESOLVED = "resolved"

# L1 实体节点 label → 账本实体类别（graph_data 回退路径用）
_TYPE_TO_ENTITY_KEY = {
    "Person": "characters",
    "Item": "items",
    "Location": "locations",
    "Organization": "organizations",
}


# ═══════════════════════════════════════════════════════════
# 章节引用与名称归一
# ═══════════════════════════════════════════════════════════

def to_chapter_no(value: Any) -> Optional[int]:
    """把章节引用归一成不可变编号；归一不出来就返回 None，绝不编一个"""
    from app.services.chapter.chapter_identity import (
        chapter_no_from_file_name,
    )

    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if value >= 1 else None
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None
    chapter_no = parse_id(text)
    if chapter_no is not None:
        return chapter_no
    return chapter_no_from_file_name(Path(text).name)


def _norm(name: str) -> str:
    """归一化名称：去除首尾空白/全角空格，用于身份匹配"""
    import re

    return re.sub(r"[\s　]", "", str(name or "")).strip()


def _fs_id(description: str) -> str:
    """伏笔身份 = 描述的哈希，不是位置。

    曾经是 ``fs_{当前条数+1}``：那意味着"重算一次账本"就会把所有回收引用指错，
    而投影版每次都是重算 —— 位置派生的 id 与"可重算"在定义上互斥。
    与 hunk id 同一条路（见 ``chapter_proposal.py`` 的内容指纹）。

    ⚠️ 措辞相近但不同文本的两条伏笔会被算成两条。这是**故意的**：
    宁可作者看见重复、自己合一条，也不能系统凭子串相似度悄悄少一条。
    后者是静默错误，前者一眼就能看出来。
    """
    return "fs_" + hashlib.sha256(_norm(description).encode("utf-8")).hexdigest()[:12]


# ═══════════════════════════════════════════════════════════
# 空账本
# ═══════════════════════════════════════════════════════════

def empty_state() -> Dict[str, Any]:
    """空账本（fold 的起点）"""
    return {
        "schema_version": STORY_STATE_SCHEMA_VERSION,
        "computed_from_chapters": [],
        "last_chapter": None,
        "updated_at": "",
        "characters": [],
        "locations": [],
        "items": [],
        "organizations": [],
        "timeline": [],
        "foreshadowing": [],
    }


# ═══════════════════════════════════════════════════════════
# 单章提取结果 → updates
# ═══════════════════════════════════════════════════════════

def updates_from_l1(l1_data: Dict[str, Any]) -> Dict[str, Any]:
    """从 L1 原子单元组装这一章的状态变化（一次提取多处消费）

    优先消费 L1 的 story_state 区块（精确的状态变化）；
    存量 L1 无该区块时，回退从 graph_data.entities / State / Event / open_loops 派生。

    这是账本的**唯一输入**：不吃盘上已有的账本、不做跨章去重、不看章节顺序。
    投影成立的前提就在这里 —— 同一份 L1 必然算出同一份 updates。
    """
    updates: Dict[str, Any] = {key: [] for key in ENTITY_KEYS}
    updates["events"] = []
    updates["foreshadowing"] = []

    if not isinstance(l1_data, dict):
        return updates

    # ── 1. 优先消费 story_state 区块 ──
    ss = l1_data.get("story_state")
    if isinstance(ss, str):
        try:
            ss = json.loads(ss)
        except json.JSONDecodeError:
            ss = None
    if isinstance(ss, dict):
        for key in ENTITY_KEYS:
            items = ss.get(key)
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    continue
                name = str(it.get("name", "")).strip()
                if not name:
                    continue
                updates[key].append(
                    {
                        "name": name,
                        "aliases": (
                            [a for a in it.get("aliases", []) if isinstance(a, str) and a]
                            if key == "characters"
                            else []
                        ),
                        "status": str(it.get("status", "")).strip(),
                    }
                )
        fs_items = ss.get("foreshadowing")
        if isinstance(fs_items, list):
            for f in fs_items:
                if not isinstance(f, dict):
                    continue
                desc = str(f.get("description", "")).strip()
                if not desc:
                    continue
                updates["foreshadowing"].append(
                    {"description": desc, "status": str(f.get("status", "planted")).lower()}
                )

    # ── 2. 回退/补充：从 graph_data（nodes/edges 图结构）派生 ──
    graph = l1_data.get("graph_data", {})
    tree = l1_data.get("tree_data", {})
    nodes = graph.get("nodes", []) if isinstance(graph, dict) else []

    def _push_entity(key: str, name: str, status: str) -> None:
        """实体去重追加（status 非空且目标为空时才写入状态）"""
        if not any(_norm(e.get("name", "")) == _norm(name) for e in updates[key]):
            updates[key].append({"name": name, "aliases": [], "status": status[:200]})

    # 2a. 实体节点（label = 实体类型）
    for node in nodes:
        if not isinstance(node, dict):
            continue
        key = _TYPE_TO_ENTITY_KEY.get(str(node.get("label", "")))
        if not key:
            continue
        props = node.get("properties", {})
        if not isinstance(props, dict):
            continue
        name = str(props.get("name", "")).strip()
        if name:
            _push_entity(key, name, str(props.get("description", "")))

    # 2b. 状态节点（State：entity + attribute/value，比综合描述更接近"当前状态"）
    #     只回填那些还没有描述的实体：Person 自带 description 时以它为准
    for node in nodes:
        if not isinstance(node, dict) or str(node.get("label", "")) != "State":
            continue
        props = node.get("properties", {})
        if not isinstance(props, dict):
            continue
        entity = str(props.get("entity", "")).strip()
        value = str(props.get("value", "")).strip()
        if not entity or not value:
            continue
        attr = str(props.get("attribute", "")).strip()
        for key in ENTITY_KEYS:
            for ent in updates[key]:
                if _norm(ent.get("name", "")) == _norm(entity) and not str(
                    ent.get("status", "")
                ).strip():
                    ent["status"] = f"{attr}: {value}" if attr and attr != value else value

    # 2c. 事件（Event 节点）
    seen_events = {e.get("summary", "") for e in updates["events"]}
    for node in nodes:
        if not isinstance(node, dict) or str(node.get("label", "")) != "Event":
            continue
        props = node.get("properties", {})
        if not isinstance(props, dict):
            continue
        summary = str(props.get("summary", "")).strip()
        if not summary or summary in seen_events:
            continue
        updates["events"].append(
            {
                "summary": summary,
                "entities": [p for p in props.get("persons", []) if isinstance(p, str)],
            }
        )
        seen_events.add(summary)

    # 2d. 伏笔（open_loops：tree_data 或顶层）
    if not updates["foreshadowing"]:
        for loop in (tree.get("open_loops") or l1_data.get("open_loops") or []):
            if not isinstance(loop, dict):
                continue
            desc = str(loop.get("desc", "")).strip()
            if not desc:
                continue
            status = _FS_RESOLVED if str(loop.get("status", "")).lower() == _FS_RESOLVED else _FS_PLANTED
            updates["foreshadowing"].append({"description": desc, "status": status})

    return updates


# ═══════════════════════════════════════════════════════════
# fold：一堆 (章号, updates) → 账本
# ═══════════════════════════════════════════════════════════

def fold_updates(units: List[Tuple[int, Dict[str, Any]]]) -> Dict[str, Any]:
    """把各章的提取结果折叠成一份账本

    **输入顺序不影响输出**：进来先按章号排序，之后所有规则都以"章号"而不是"到达顺序"
    作判据。这是投影能安全重算的前提，也是这条链以前最容易坏的地方 ——
    旧实现按调用顺序就地合并，于是"从第 1 章往后重跑"和"只补第 30 章"
    会算出两本不同的账，而两者都自称正确。

    重复喂同一章也不改变结果（幂等）：事件按 (章号, summary) 去重，
    伏笔按描述哈希归并，实体状态是按章号覆盖而非追加。
    """
    state = empty_state()
    # 先剔非法章号再排序：留着 None/字符串去和整数比会当场 TypeError，
    # 而"某一章的引用形态不对"绝不该让整本账算不出来
    ordered = sorted(
        (
            (no, up) for no, up in units
            if isinstance(no, int) and not isinstance(no, bool) and no >= 1
        ),
        key=lambda u: u[0],
    )
    skipped = len(units) - len(ordered)
    if skipped:
        logger.warning(f"⚠️ 折叠时跳过 {skipped} 条章号非法的 updates（不进账，其余照常）")

    # 实体索引：norm 名称/别名 → 列表里的那一条
    seen_ent: Dict[Tuple[str, str], Dict[str, Any]] = {}
    # 伏笔索引：描述哈希 → 累积记录
    seen_fs: Dict[str, Dict[str, Any]] = {}
    seen_events: set = set()

    for chapter_no, updates in ordered:
        updates = updates or {}

        # ── 实体：状态按章号前进，出场章号取最大值 ──
        for key in ENTITY_KEYS:
            for ent in updates.get(key) or []:
                if not isinstance(ent, dict):
                    continue
                name = str(ent.get("name", "")).strip()
                if not name:
                    continue
                status = str(ent.get("status", "")).strip()
                aliases = [a for a in (ent.get("aliases") or []) if isinstance(a, str) and a]

                target = seen_ent.get((key, _norm(name)))
                if target is None:
                    status_key = "current_status" if key == "characters" else "status"
                    record: Dict[str, Any] = {
                        "name": name,
                        status_key: status,
                        "last_seen_chapter": chapter_no,
                    }
                    if key == "characters":
                        record["aliases"] = list(aliases)
                    state[key].append(record)
                    target = record
                    seen_ent[(key, _norm(name))] = target
                else:
                    status_key = "current_status" if key == "characters" else "status"
                    # 空状态表示"这一章没提到该实体的状态"，不是"把状态清空"：
                    # 清空会把后面章节已经写下的事实擦掉
                    if status:
                        target[status_key] = status
                    target["last_seen_chapter"] = max(
                        int(target.get("last_seen_chapter") or 0), chapter_no
                    )

                # 名字与别名一起进索引：下一章用别名提到同一个人时不该多出第二条
                names = [name] + list(aliases) + list(target.get("aliases", []) or [])
                for n in names:
                    if _norm(n):
                        seen_ent.setdefault((key, _norm(n)), target)
                if key == "characters":
                    merged = list(target.get("aliases", []))
                    for a in aliases:
                        if a not in merged and _norm(a) != _norm(target["name"]):
                            merged.append(a)
                    target["aliases"] = merged

        # ── 事件：按 (章, summary) 去重，重跑同一章不翻倍 ──
        for ev in updates.get("events") or []:
            if not isinstance(ev, dict):
                continue
            summary = str(ev.get("summary", "")).strip()
            if not summary or (chapter_no, summary) in seen_events:
                continue
            seen_events.add((chapter_no, summary))
            state["timeline"].append({
                "chapter": chapter_no,
                "summary": summary,
                "entities": [
                    e for e in (ev.get("entities") or []) if isinstance(e, str) and e
                ],
            })

        # ── 伏笔：按描述哈希归并；埋设章取最小、回收章取最小 ──
        for fs in updates.get("foreshadowing") or []:
            if not isinstance(fs, dict):
                continue
            desc = str(fs.get("description", "")).strip()
            if not desc:
                continue
            status = str(fs.get("status", _FS_PLANTED)).lower()
            fs_id = _fs_id(desc)
            rec = seen_fs.get(fs_id)
            if rec is None:
                rec = {
                    "id": fs_id,
                    "description": desc,
                    "status": status if status in (_FS_PLANTED, _FS_OPEN) else _FS_PLANTED,
                    "planted_chapter": chapter_no,
                    "resolved_chapter": None,
                }
                seen_fs[fs_id] = rec
                state["foreshadowing"].append(rec)
            else:
                rec["planted_chapter"] = min(int(rec["planted_chapter"] or chapter_no), chapter_no)
            if status == _FS_RESOLVED:
                rec["status"] = _FS_RESOLVED
                prev = rec["resolved_chapter"]
                rec["resolved_chapter"] = chapter_no if prev is None else min(int(prev), chapter_no)

    # 时间线的顺序由上面的 `ordered` 保证（按章号升序折叠），不再额外 sort：
    # 曾经这里有一句 `.sort(key=lambda e: (e["chapter"], e["summary"]))`，
    # 章号那一维是冗余的（fold 已经有序），而 summary 那一维**有害** ——
    # 它会把同一章内的事件按字面重排，抹掉 L1 里的叙事顺序。
    # 变异验证抓的正是这种"写了但观察不到"的代码：删掉它测试全绿，说明它没在做事。

    # 去重：投影只折叠"哪些章进了账"，同一章喂两遍不该在名单上出现两次。
    # 不去重的话单这一条字段就足以让"重算幂等"判据永远不成立
    folded_nos = sorted({no for no, _ in ordered})
    state["computed_from_chapters"] = folded_nos
    if folded_nos:
        state["last_chapter"] = folded_nos[-1]
    return state


# ═══════════════════════════════════════════════════════════
# 投影入口
# ═══════════════════════════════════════════════════════════

def _l1_files(project_path: Path) -> List[Path]:
    """盘上全部 L1 文件 —— 只用于**缓存的键**（选料走 `live_l1_files`）。

    这里数全体而不是在册的那批，是为了让"某一章从在册变成孤儿"必定改动键的下半截
    （`get_state` 的册面那一维）可被独立观察：两个性质各自有各自的输入，
    才不会互相遮掩。glob 这个动作本身只住在 `l1_coverage.all_l1_files` 一处。
    """
    from app.services.summary.l1_coverage import all_l1_files

    return all_l1_files(project_path)


def live_chapter_nos(project_path: Path) -> Optional[set]:
    """在册章编号集合 —— 账本的**准入名单**。读不到册面时返回 `None`（不是空集）。

    为什么投影需要它：L1 是"以章为键"的派生数据，而 `indexes/l1_index/` 里的一份文件
    不会因为对应正文被删掉就自己消失。删除动作少清一次，那一份就永久留在账里被 fold 成
    事实 —— 而 AI 下一章是**读账本**写的（本文件头那条静默错误，`docs/impact-surface.md` §三
    记了它在作者真书上的活标本：`chapters.json` 只剩 `[9]`，账本里 `computed_from_chapters`
    是 `[7, 9]`，已删第 7 章的 7 条事件排在"最近事件"首位）。

    本函数是**读侧的兜底**，不替代替写侧清理：删章仍要清 L1（`ChapterStore.delete` 里
    `_purge_derived` 那一步；否则孤儿文件会喂给图谱、圣经候选这些别的消费方）。
    两条都要有 —— 只修写侧，历史上已经漏掉的那条链（撤回任务）会把幽灵再请回来；
    只修读侧，盘上那份垃圾还留着，而作者这本书现在就带着它。

    ⚠️ `None` 与"空集"的分岔**不在这里判**，在 `chapter_utils.live_chapter_ids`
    （改造前六处数 L1 的地方共用同一条规则，见那里的理由）。这里只把 id 换成编号。
    """
    from app.novel_services import chapter_utils

    ids = chapter_utils.live_chapter_ids(project_path)
    if ids is None:
        return None
    return {no for i in ids if (no := to_chapter_no(i)) is not None}


def _fingerprint(files: List[Path]) -> Tuple[Tuple[str, int, int], ...]:
    """投影缓存的键：文件名 + 大小 + 修改时间，与 ChapterIndex / 图谱投影同一套路。
    不比对内容哈希是因为便宜 —— 提取器重写 L1 一定动 mtime。"""
    stamp = []
    for f in files:
        try:
            st = f.stat()
            stamp.append((f.name, st.st_size, st.st_mtime_ns))
        except OSError:
            continue
    return tuple(stamp)


def compute_state(project_path: Path) -> Dict[str, Any]:
    """扫全部 L1 现算账本（**不经缓存**，测试与重建脚本用它）

    这是账本唯一的真相来源。盘上那份 story_state.json 已经不读了 ——
    留一个"读不到投影时的兜底"就等于把旧数据重新变成权威，
    而那正是本模块要根治的病。

    ⚠️ **只折叠在册章**，且"在册/孤儿"这条判据**不在这里写**（在
    `l1_coverage.live_l1_files`，改造前六处数 `indexes/l1_index/` 的地方共用它）：
    L1 文件不在册正文删掉之后不会自己消失，而 fold 只看目录里有什么 ——
    于是"删掉一章"在账里什么都没删。被跳过的编号进 `orphan_l1_chapters` 报出去，
    **不静默**：静默的过滤会让模型把"账里没有"读成"书里没有"，
    而那正是本文件拒绝的另一种假话。
    """
    from app.services.summary.l1_coverage import live_l1_files

    path = Path(project_path)
    units: List[Tuple[int, Dict[str, Any]]] = []
    newest_extracted_at = ""
    live_files, orphans = live_l1_files(path)

    for f in live_files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            logger.warning(f"⚠️ L1 文件读取失败，跳过: {f.name} ({e})")
            continue
        if not isinstance(data, dict):
            logger.warning(f"⚠️ L1 文件不是对象，跳过: {f.name}")
            continue
        chapter_no = to_chapter_no(data.get("unit_id")) or to_chapter_no(
            (data.get("metadata") or {}).get("chapter_id")
        )
        if chapter_no is None:
            logger.warning(f"⚠️ L1 单元缺少规范 unit_id，跳过: {f.name}")
            continue
        units.append((chapter_no, updates_from_l1(data)))
        newest_extracted_at = max(
            newest_extracted_at, str((data.get("metadata") or {}).get("extracted_at") or "")
        )

    state = fold_updates(units)
    # updated_at 是派生值（最新那一章什么时候提的），不是"这次算的时间"：
    # 后者会让"两次重算结果相等"这条幂等判据永远不成立
    state["updated_at"] = newest_extracted_at
    state["orphan_l1_chapters"] = sorted({o["chapter_no"] for o in orphans if o["chapter_no"]})
    return state


# project_path → (指纹, 账本)
_cache: Dict[str, Tuple[Tuple, Dict[str, Any]]] = {}


def get_state(project_path: Path) -> Dict[str, Any]:
    """取账本：L1 没动就直接用上一次现算的结果。

    返回的是**副本** —— 调用方（``read_story_state`` 会截断时间线、
    渲染服务会读改）随手一改就会把缓存污染成第二份真相。

    ⚠️ 缓存键**必须同时含在册章名单**，只有 L1 指纹是不够的：删掉一章时若没清 L1
    （撤回任务那条链今天就是这样，见 `docs/impact-surface.md` §三），L1 一个字节没动、
    mtime 也没动，而账本已经该变了 —— 于是这一格会把刚被过滤掉的幽灵**从缓存里原样端回去**，
    读侧那道过滤在进程内等于没生效。这是"派生缓存的键必须覆盖它的全部输入"，
    与本文件头那条"不比对内容哈希是因为提取器重写 L1 一定动 mtime"是同一段推理的另一半：
    L1 那侧成立，册面这一侧不成立（删章既不写 L1 也不动它）。
    """
    import copy

    path = Path(project_path)
    key = str(path)
    live = live_chapter_nos(path)
    stamp = (
        _fingerprint(_l1_files(path)),
        None if live is None else tuple(sorted(live)),
    )

    cached = _cache.get(key)
    if cached is not None and cached[0] == stamp:
        return copy.deepcopy(cached[1])

    state = compute_state(path)
    _cache[key] = (stamp, state)
    return copy.deepcopy(state)


def clear_state_cache(project_path: Optional[Path] = None) -> int:
    """丢掉缓存（测试隔离、或外部批量改动了 L1 文件时用）"""
    if project_path is None:
        n = len(_cache)
        _cache.clear()
        return n
    return 1 if _cache.pop(str(Path(project_path)), None) is not None else 0


# ═══════════════════════════════════════════════════════════
# 渲染：账本 → 给人/模型看的文本与追踪文件
# ═══════════════════════════════════════════════════════════

def chapter_label(project_path: Path, chapter_no: Any) -> str:
    """把账本里的章节编号渲染成章节标签（见 ChapterEntry.display_label）

    编号是身份，标签是投影：只在给人/LLM 看的那一刻算，账本里不存标签。
    章节已被删除时明说，不拿一个空标题冒充。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_identity import format_id

    no = to_chapter_no(chapter_no)
    if no is None:
        return "（未知章节）"
    entry = chapter_utils.get_chapter(project_path, no)
    if entry is None:
        return f"{format_id(no)}（已删除）"
    return entry.display_label


# ═══════════════════════════════════════════════════════════
# 保持 L1 新鲜：正文一落盘就重提那一章的索引
# ═══════════════════════════════════════════════════════════
#
# 账本改成投影之后，这条链的职责收缩成**一件**：让 L1 跟上新正文。
# 以前它还兼任"就地合并账本"，于是每章写完都要读账本、改账本、写回账本 ——
# 那三步全是可陈旧的状态。现在账本没有状态可维护，L1 写完了账本就是对的。

async def _ensure_l1(
    project_path: Path, chapter_no: int, chapter_content: str
) -> Optional[Dict[str, Any]]:
    """确保 L1 索引存在且新鲜（text_hash 一致），返回 L1 原子单元；失败返回 None

    与检索链路共用同一提取器：一次 LLM 提取，L1 索引 / 账本 / 图谱 / 圣经候选多处消费。
    标题与显示序号都从章节索引现取 —— 以前这里把 chapter_no 当 order 用，
    给提取器塞了个 f"第{chapter_no}章" 当标题，删过章的书会把章节标题写错。
    """
    import hashlib

    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_identity import format_id
    from app.services.summary.l1_index_store import L1IndexStore

    chapter_id = format_id(chapter_no)
    store = L1IndexStore(project_path)
    existing = store.get_l1(chapter_id)
    digest = hashlib.md5(chapter_content.encode("utf-8")).hexdigest()
    if existing and existing.get("metadata", {}).get("text_hash") == digest:
        return existing

    try:
        from app.services.summary.unified_index_extractor import UnifiedIndexExtractor

        entry = chapter_utils.get_chapter(project_path, chapter_no)
        extractor = UnifiedIndexExtractor(project_path, max_concurrency=1)
        return await extractor.extract_chapter_l1(
            chapter_id=chapter_id,
            chapter_text=chapter_content,
            chapter_title=(entry.display_label if entry else format_id(chapter_no)),
            chapter_order=chapter_no,
        )
    except MissingModelKey as e:
        # 这不是"暂时失败"：本机还没配这个 provider 的 key，重试也不会好。只留一行 warning 的话，
        # 界面上那句"后台正在补齐"就成了假承诺——它永远补不齐。notice 是这条链唯一能让
        # 作者和模型看见的出口（jobs 那条有自己的"终态→notice"联动，这里没有）。
        # 文案里给的是 chapter_id 而不是"第 N 章"：编号不是显示序号（上面那段注释刚踩过）。
        logger.error(f"🚫 L1 提取没有可用的模型 key，chapter_id={chapter_id}: {e}")
        from app.langgraph_agent.notices import append_notice

        append_notice(
            project_path,
            op="index_blocked",
            relpath="chapters/",
            summary=(
                f"{chapter_id} 的索引没能刷新：本机没有可用的模型 key"
                "（配好 key 之后重新保存一次这一章，索引就会跟上）。"
            ),
        )
        return None
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ L1 提取失败 chapter_no={chapter_no}: {e}")
        # 失败也要看得见，理由与上面 MissingModelKey 那一支相同：这条边"没跟上"只有作者看得见才算数。
        # L0-7 那条 TypeError 就是这样静默了一整个版本——调用方给的形参名与提取器签名不一致，
        # **每次调用必然抛**，而日志里"必然抛"与"偶尔抛"长得一模一样（L0-1 的教训）。
        # 带上异常类型名：它是这条边唯一还能区分"没配 key"与"代码写错"的信息。
        from app.langgraph_agent.notices import append_notice

        append_notice(
            project_path,
            op="index_failed",
            relpath="chapters/",
            summary=(
                f"{chapter_id} 的索引刷新失败（{type(e).__name__}）："
                "账本与图谱还没跟上这一章的正文。"
            ),
        )
        return None


async def refresh_chapter_index(
    project_path: Path, chapter_no: int, chapter_content: str
) -> Optional[Dict[str, Any]]:
    """正文变了就重提那一章的 L1；账本与图谱随之自动是新的（它们是投影）

    章节写入后后台调用。失败返回 None 交由调用方如实上报 ——
    以前这里连失败带跳过统统 ``except`` 成一行 warning，作者不会知道账没跟上；
    而投影版"没跟上"是**看得见**的（``computed_from_chapters`` 里没有这一章）。

    Args:
        chapter_no: 章节不可变编号（整数）。这里不接受路径/文件名形态 ——
                    容忍字符串只会让"路径当身份"从这条边路重新渗进来。
    """
    from app.services.chapter.chapter_identity import is_valid_chapter_no

    if not is_valid_chapter_no(chapter_no):
        logger.warning(f"⚠️ 索引刷新的章节引用不是编号，已跳过: {chapter_no!r}")
        return None

    l1 = await _ensure_l1(project_path, chapter_no, chapter_content)
    if not l1:
        logger.warning(f"⚠️ L1 不可用，本章未进入索引: chapter_no={chapter_no}")
        return None

    logger.info(f"📒 索引已刷新 chapter_no={chapter_no}（账本与图谱现算即对）")

    # 追踪文件是账本的渲染视图：渲染保留（作者会直接看那几个 md），
    # 但没人再**读**它们当状态 —— 见 tracking_state.build_context_summary
    try:
        from app.services.character_state_service import CharacterStateService

        CharacterStateService(project_path).render_from_state(get_state(project_path))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ 角色状态渲染失败（不影响索引）: {e}")

    return l1


# ── 调度：同章节连续写入只处理最新内容 ──

import asyncio

# 待刷新内容（key=f"{project}:{chapter_no}" → 最新正文）；消费时置 None
_pending: Dict[str, Optional[str]] = {}
# 是否已有消费任务在跑
_pending_task: Dict[str, bool] = {}
# 上次实际刷新的内容 hash（避免对同一份正文重复提取）
_recorded_hash: Dict[str, str] = {}


def _pending_key(project_path: Path, chapter_no: int) -> str:
    return f"{project_path}:{chapter_no}"


def _content_hash(content: str) -> str:
    return hashlib.md5(content.encode("utf-8")).hexdigest()


async def _consume_pending(key: str) -> None:
    try:
        while True:
            content = _pending.get(key)
            if not content:
                break
            _pending[key] = None
            project_str, chapter_ref = key.rsplit(":", 1)
            digest = _content_hash(content)
            if _recorded_hash.get(key) == digest:
                continue  # 内容未变化，跳过
            # 这一条正文带着**它自己入队那一刻**的状态跑（以前这里还要重绑一份凭据快照）。
            # 消费循环可能比排它的那次请求活得久，也可能整个循环是外部编辑器/重启后的补跑起的。
            landed = await refresh_chapter_index(
                Path(project_str), int(chapter_ref), content
            )
            # 只把**真的刷上了**的那次记成"这个内容已经处理过"。以前无论成败都记，
            # 于是没配 key 而失败的那一轮会把正文 hash 留下：作者配好 key 后再存同一份正文，
            # 这里判"内容未变化"直接跳过——"配好 key 再保存一次就能跟上"那句话就成了假的。
            if landed:
                _recorded_hash[key] = digest
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ 索引刷新消费任务异常: {e}")
    finally:
        _pending_task[key] = False


def schedule_auto_update(project_path: Path, chapter_no: int, content: str) -> None:
    """章节写入后调度一次 L1 刷新（不阻塞写文件）

    名字沿用 ``schedule_auto_update``：调用方有 6 处（file_tools 三处写章、
    watcher、保存端点、采纳端点、回退端点），改名的收益只是语义上更准，
    代价是这 6 处一起动 —— 不值。**"update 的是索引，不是账本"** 由本函数体说明。

    同章节连续写入时只保留最新内容，由单个后台任务串行消费。

    chapter_no 必须是不可变编号：写入方手里都有编号，这里不再接受路径或文件名。
    """
    if not content:
        return
    from app.services.chapter.chapter_identity import is_valid_chapter_no

    if not is_valid_chapter_no(chapter_no):
        logger.warning(f"⚠️ 索引调度的章节引用不是编号，已跳过: {chapter_no!r}")
        return

    key = _pending_key(project_path, chapter_no)
    # 只留正文：以前这里还顺手取了一份"当前执行段的凭据快照"，BYOK 之后出网要的是
    # 本机配的模型 key，与"谁排的这次刷新"无关（外部编辑器改动因此也不再是天生没凭据的那条链）。
    _pending[key] = content

    # 树对账（L2/Ln）跟着每次写入排一轮：T3 的调度器带去抖与单飞，
    # 连续保存会合并成一轮，不在这里另造第二套节流。L1 即时刷（下面）与树对账
    # （这里）是两个时钟：前者快而便宜，每章一次；后者贵半档但增量，等写完再算。
    from app.services.summary import understanding

    understanding.ensure_understanding(project_path, reason=f"chapter_write:{chapter_no}")

    if _pending_task.get(key):
        return

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    _pending_task[key] = True
    loop.create_task(_consume_pending(key))

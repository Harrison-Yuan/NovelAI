"""
L1 索引覆盖度（单一真源）

索引"好了没有"这件事，系统里曾有 5 套口径（文件存在 / text_hash 对账 / mtime 新鲜度 /
registry 快照 / 前端 API 字段），导致"UI 显示已索引、构建链路判定要重提"。
本模块把判定收敛到一处：以 text_hash 对账为准，与 needs_reindex、全局索引构建链路同一口径。

消费方三个，全部从这里取数，不再各算各的：
- HTTP：GET /api/global-index/coverage（侧栏"待索引 N"徽标与清单）
- agent：index_status 工具（模型自查）
- prompt：index_coverage_section（仅在有缺口时注入）

性能：mtime 快路径免哈希。章节**严格**早于 L1 → 直接判定已索引（保存 L1 必然晚于其源章节写入）；
其余情况（章节比索引新，或两边**相等**）读全文算哈希。
⚠️ 相等不能当成"早于"：时间戳的分辨率是这台机器的钟，Windows runner 的 tick ≈15.6 ms，
改写完紧接着查就会撞在同一个 tick 里——那时判"已索引"等于凭空抹掉一个缺口（v1.0.8 的 Windows 红）。
一部 2000 章的书，稳态下这里仍然只是 2000 次 stat。
"""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import parse_id
from app.services.chapter.chapter_index import ChapterIndex
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)

# 缺口原因：missing = 从未提取；stale = 章节改写过，索引内容与正文不一致
REASON_MISSING = "missing"
REASON_STALE = "stale"


@dataclass
class L1Coverage:
    """L1 索引覆盖度"""

    total: int = 0
    indexed: int = 0
    # 每项：{"chapter_no", "chapter_id", "order", "title", "reason": missing|stale}
    pending: List[Dict] = field(default_factory=list)
    # 反方向的差：盘上有 `chapter_NNNNN.json`，书里已经没有这一章了。
    # 每项：{"chapter_no", "chapter_id", "file"}
    orphans: List[Dict] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """**只管一个方向**："该提取的章都提齐了没有"。

        ⚠️ 这里故意不把 `orphans` 算进来 —— 不是漏了，是两个事实不该并进同一个布尔：
        "没有待补的章"与"索引里没有多余的章"是两回事，合成一个 `complete` 之后，
        下游想区分也分不出来（而 `index_coverage_section` 每轮只读这一个值）。
        孤儿由消费方**各自明说**：`index_status` 单独报一行，账本读侧
        （`read_story_state`）另有那一格 `orphan_l1_chapters`。
        """
        return self.total > 0 and not self.pending

    @property
    def stale_count(self) -> int:
        return sum(1 for p in self.pending if p["reason"] == REASON_STALE)


def list_chapter_files(project_path: Union[str, Path]) -> List[Dict]:
    """枚举真实章节清单 -> [{"id", "chapter_no", "order", "title", "path"}]

    id 是规范章节标识 chapter_identity.format_id(chapter_no)，不是文件名 stem：
    文件名带标题投影（chapter_00035_开局.md），而 L1 索引文件按身份命名
    （l1_index/chapter_00035.json）。用 stem 当身份，改一次标题就会把已存在的
    摘要判成"从未提取"，这是本次改造消灭的那条裂缝。
    标题取自文件 H1（经 ChapterIndex 的指纹缓存，稳态下全书只有一次 stat）。
    """
    return [
        {
            "id": e.chapter_id,
            "chapter_no": e.chapter_no,
            "order": e.order,
            "title": e.title,
            "path": e.path,
        }
        for e in ChapterIndex(project_path).entries()
    ]


def all_l1_files(project_path: Union[str, Path]) -> List[Path]:
    """盘上**全部** L1 文件 —— 整个系统里唯一准出现的 `glob("chapter_*.json")`。

    单独分这一个口是因为"缓存的键"要看全体（在册的 + 孤儿的），而"投影的输入"
    只看在册的：两者若各自 glob，就又会 drift 回"六处各数一遍"。
    """
    index_dir = StorageConfig.get_l1_index_dir(Path(project_path), create=False)
    if not index_dir.exists():
        return []
    return sorted(index_dir.glob("chapter_*.json"))


def live_l1_files(project_path: Union[str, Path]) -> Tuple[List[Path], List[Dict]]:
    """把盘上的 L1 分成（在册的，孤儿的）—— **谁要数这个目录，只能经这里。**

    为什么要有这一个函数而不是各处自己 glob 完各自判断：改造前 `app/` 里有
    **6 处** `glob("chapter_*.json")`（`git show HEAD` 数出来的，分属 5 个文件 ——
    账本、图谱、圣经候选、跨章统计，`L1IndexStore` 一个文件就占两处），
    于是"删一章之后那一章还算不算数"这件事有六个各自的答案。
    实测作者真书：账本已经过滤掉了，图谱 `build_projection().chapters` 仍是 `(7, 9)`，
    挂着已删第 7 章的 7 个事件。**判据只有一个产地，消费方才可能一致。**

    册面读不出来时（`live_chapter_ids` 回 `None`）**返回全部、孤儿为空**：
    宁可带着可疑的派生继续算，也不许把一次目录读抖动演成"这本书是空的"
    （那条分岔规则住在 `chapter_utils.live_chapter_ids`，不在这里重复判一遍）。
    """
    from app.novel_services.chapter_utils import live_chapter_ids

    path = Path(project_path)
    files = all_l1_files(path)

    live_ids = live_chapter_ids(path)
    if live_ids is None:
        return files, []

    live: List[Path] = []
    orphans: List[Dict] = []
    for f in files:
        if f.stem in live_ids:
            live.append(f)
            continue
        orphans.append({
            "chapter_no": parse_id(f.stem),
            "chapter_id": f.stem,
            "file": f.name,
        })
    return live, orphans


def classify_orphans(
    project_path: Union[str, Path], orphans: Optional[List[Dict]] = None
) -> Tuple[List[Dict], List[Dict]]:
    """把"孤儿 L1"分成（**真残留**，**ghost**）—— 这个切分只有一个产地。

    为什么要分：`live_l1_files` 说的"不在册"是**磁盘上没有该编号的正文**，
    而正文不见有两种完全不同的原因 ——
    · 作者删了那一章（清单也不再登记）⇒ 那份 L1 是删除没清干净的**残留**，该清；
    · 那一章还在清单上，只是文件暂时不见了（改名中途、外部工具挪走、半故障）⇒ 那是
      **ghost**，作者还认这一章。清了它，作者把正文放回去之后剧情要一次 LLM 重提才回得来。

    实测这条不是假想：`ChapterIndex.entries()` 明确跳过"清单有、磁盘没有"的条目
    （那份由 `chapter_problems()["ghost"]` 报），所以 ghost 章的 L1 **确实**会被
    `live_l1_files` 判成孤儿 —— 若"册面没有它就删"，一次文件失踪就会变成一次索引损失。

    返回的两份都带着补上的 `kind` 字段（`residue` / `ghost`），
    消费方**按 kind 说不同的话**：对 ghost 说"这一章还在清单上、正文暂时不见了"，
    对残留才说"这一章已不在书里"。混着说就是把两种事实演成一种。
    """
    from app.services.chapter.chapter_manifest import ChapterManifest

    path = Path(project_path)
    if orphans is None:
        _, orphans = live_l1_files(path)
    if not orphans:
        return [], []

    registered = set(ChapterManifest(path).chapter_nos())
    residue: List[Dict] = []
    ghost: List[Dict] = []
    for orphan in orphans:
        no = orphan["chapter_no"]
        if no is None:
            # 连编号都解析不出（文件名不是规范的 chapter_NNNNN.json）⇒ 身份不明，按 ghost 供着
            ghost.append({**orphan, "kind": "ghost", "why": "文件名解析不出编号"})
            continue
        if no in registered:
            ghost.append({**orphan, "kind": "ghost", "why": "清单仍登记，只是正文文件不见了"})
            continue
        residue.append({**orphan, "kind": "residue"})
    return residue, ghost


def purge_orphan_l1(project_path: Union[str, Path]) -> Dict:
    """清掉盘上的 L1 **残留**，返回这一次清理的账（调用方负责把账说出来）。

    作者定形（2026-10-28）：「残留应该是系统自动清理，而不是让我手动清」。
    但**"册面没有它就删"这条不许当判据** —— 清扫器比读侧过滤危险得多：读侧错了是
    "少看一章"，写侧错了是把**还活着的章**的索引删了，而删掉的 L1 要一次真金白银的
    LLM 提取才回得来。成立的条件：

    ① **册面确定读到了**。这一条的**执行者不是这里**，是 `live_l1_files` 的 `None` 分岔
       （读不出时它把全部文件算作在册、孤儿为空 ⇒ 本函数一个都拿不到，天然不会删）。
       这里显式问一次只为了**申报**："这一轮没清是因为读不出册面"与"这一轮没清是因为
       真没残留"是两句不同的话，都写成后者就是在说谎（契约 34 同一条律）。
    ② 这份 L1 不在册（`live_l1_files` 的孤儿那一半）；
    ③ 而且清单也不登记它 —— 这条由 `classify_orphans` 持有，ghost 一律不删。

    ⚠️ 返回的是账，不是布尔：**不许静默批删**。清掉几份、是哪几章、为什么保留了哪几份，
    必须由调用方落日志（与 `index_status` 的措辞同源），只做前半件等于作者从不知道
    系统动过他的书。
    """
    from app.novel_services.chapter_utils import live_chapter_ids

    path = Path(project_path)
    account: Dict = {"purged": [], "kept_ghost": [], "unreadable": False, "failed": []}

    if live_chapter_ids(path) is None:
        account["unreadable"] = True
        return account

    residue, ghost = classify_orphans(path)
    account["kept_ghost"] = ghost
    if not residue:
        return account

    index_dir = StorageConfig.get_l1_index_dir(path, create=False)
    for orphan in residue:
        target = index_dir / orphan["file"]
        try:
            target.unlink(missing_ok=True)
            account["purged"].append(orphan)
        except Exception as e:  # noqa: BLE001
            # 单份失败不阻断其余（契约 33：清理的各步、各份互不阻断）
            account["failed"].append({**orphan, "error": str(e)})
            logger.warning(f"⚠️ L1 残留清理失败（不影响其余）: {orphan['file']}, {e}")

    if account["purged"]:
        logger.info(
            f"🧹 清掉 {len(account['purged'])} 份 L1 残留（章节已不在书里、清单也不再登记）: "
            f"{[o['file'] for o in account['purged']]}"
        )
    if account["kept_ghost"]:
        logger.warning(
            f"⚠️ {len(account['kept_ghost'])} 份 L1 看着像残留但**没清**（清单仍登记着那一章）: "
            f"{[o['file'] for o in account['kept_ghost']]}"
        )
    return account


def compute_l1_coverage(project_path: Union[str, Path]) -> L1Coverage:
    """计算当前作品的 L1 索引覆盖度（唯一判定入口）

    ⚠️ 两个方向都要算。这里曾经只有正向（在册章 → 有没有 L1），
    于是"盘上多出来的 L1"结构上不可能进视野 —— 实测作者真书：`chapters.json` 只剩
    `[9]`、`indexes/l1_index/` 里还有 `chapter_00007.json`，而本函数当时报
    「1/1 全部可用，无缺口」（见 `docs/impact-surface.md` §三）。
    删章没清 L1 时，图谱、圣经候选、账本三个消费方都读得到那一份，只有覆盖度看不见它。
    """
    result = L1Coverage()

    path = Path(project_path)
    chapters = list_chapter_files(path)
    result.total = len(chapters)

    # 反方向的差先算：零章的书也可能有孤儿 L1（那是"整本删空了而索引还在"，最该报的一格）
    # 带 kind 再交出去：残留与 ghost 是两种事实，措辞不能共用一句（见 classify_orphans）
    residue, ghost = classify_orphans(path)
    result.orphans = [*residue, *ghost]

    if not chapters:
        return result

    # 懒建：全部命中 mtime 快路径时不读任何 L1，稳态下这里只是一次 glob + N 次 stat
    store: Optional[L1IndexStore] = None

    for ch in chapters:
        l1_path = StorageConfig.get_l1_index_file(path, ch["id"])

        if not l1_path.exists():
            result.pending.append(_gap(ch, REASON_MISSING))
            continue

        # 快路径：章节**严格**比索引旧 → 索引必然来自当前正文，免读全文。
        # ⚠️ 这里原来是 `<=`，而"相等"在这一判据里不是"旧"，是**不知道**：文件时间戳的分辨率
        # 是这台机器的钟，不是 0。Windows runner 的系统 tick ≈15.6 ms，改标题那次写盘与紧接着的
        # 一次查覆盖度会落在同一个 tick 里 ⇒ 两个 st_mtime 相等 ⇒ `<=` 判成已索引 ⇒ 摘要缺口
        # 凭空消失（v1.0.8 那一发的 Windows 门禁就是被这个形状点名的，本机 mac 复现不出来）。
        # 同一件事在本仓已记过一次：`project_context._config_raw` 头上那段。
        # 代价说清楚：相等的那一章要多读一次全文算哈希——那正是"不靠钟"的价格，而稳态下几乎不发生
        # （只有连续操作之间才会撞同一个 tick），2000 章的书稳态下仍然是 N 次 stat。
        try:
            if ch["path"].stat().st_mtime < l1_path.stat().st_mtime:
                result.indexed += 1
                continue
        except OSError:
            pass  # stat 失败则退回哈希对账

        content = _read_text(ch["path"])
        if content is None:
            result.pending.append(_gap(ch, REASON_MISSING))
            continue

        if store is None:
            store = L1IndexStore(path)
        text_hash = hashlib.md5(content.encode("utf-8")).hexdigest()
        if store.needs_reindex(ch["id"], text_hash):
            result.pending.append(_gap(ch, REASON_STALE))
        else:
            result.indexed += 1

    return result


def _gap(chapter: Dict, reason: str) -> Dict:
    return {
        "chapter_no": chapter["chapter_no"],
        "chapter_id": chapter["id"],
        "order": chapter["order"],
        "title": chapter["title"],
        "reason": reason,
    }


def _read_text(file_path: Path) -> Optional[str]:
    try:
        return file_path.read_text(encoding="utf-8")
    except Exception as e:
        logger.warning(f"读取章节文件失败（视为缺索引）: {file_path}, {e}")
        return None

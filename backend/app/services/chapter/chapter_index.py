"""章节索引 —— 扫描出来的派生缓存，取代 ChapterRegistry 的读地位。

## 与 ChapterRegistry 的三条区别

1. **没有 add / update / delete 接口**。派生缓存不接受"手工登记"，写入点因此不可能忘记登记。
   上一轮 agent 任务中断的结构性成因正是这个手工登记：write_file 拿只更新不创建的
   update_chapter 去登记新章，新章永远进不了表，随后所有按 order 取章节的工具一律报
   「章节不存在: order=N」，任务在那一轮静默结束。
2. **每次读都拿 (size, mtime_ns) 指纹对账**，指纹不符就重读文件。所以这份缓存不可能说谎，
   而不是"通常不会说谎"。对应 JetBrains VFS 的 modStamp 思路，不是"事实源快照"。
3. **顺序来自 chapters.json**，不来自 sorted(文件名)。
   build_from_filesystem 按 sorted 位置从 1 开始重新编号，只要删过一章或存在断号，
   重建一次就让编号型身份整体错位。

## 内容不落盘

真源只有 .md 正文与 chapters.json。这里全是进程内的派生结果，删掉、重启、换进程
都不需要重建任何东西 —— 也就不存在"版本升级后索引格式不认"这一类故障。

## 指纹缓存为什么可以留（而 manifest 的内存副本为什么必须删）

manifest 存的是真数据，缓存它就是"两份真相"，必然漂移；这里存的是**可从文件重算的派生值**，
且每次命中都要 (size, mtime_ns) 完全相等才复用。二者语义不同，别混为一谈。
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import (
    CHAPTERS_DIR_NAME,
    CHAPTER_FILE_GLOB,
    MIN_CHAPTER_NO,
    chapter_no_from_file_name,
    display_file_name,
    format_id,
    is_valid_chapter_no,
    parse_id,
    starts_with_chapter_marker,
)
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.chapter.chapter_text import count_words, extract_title

logger = get_logger(__name__)


@dataclass(frozen=True)
class ChapterEntry:
    """一章在某一时刻的派生视图（不是事实源，可随时重算）"""

    chapter_no: int
    order: int  # 1-based，来自 chapters.json 的数组位置
    title: str
    word_count: int
    path: Path
    updated_at: str = ""  # 文件 mtime 的 ISO8601（UTC, Z 结尾）；侧栏"多久以前"就取这个
    registered: bool = True  # False = 磁盘上有但清单里还没登记（临时态，reconcile 后转正）

    @property
    def chapter_id(self) -> str:
        """规范标识。所有下游工件（L1、版本目录、图谱、向量）只认这个，不认文件名。"""
        return format_id(self.chapter_no)

    @property
    def expected_file_name(self) -> str:
        """应有的文件名（标题投影）。与 path.name 不等 ⇒ 投影漂移，可重算修复。"""
        return display_file_name(self.chapter_no, self.title)

    @property
    def display_label(self) -> str:
        """给人和 LLM 看的章节标签。

        作者自己写了"第N章 …"就照原样用，不再冠一个位置序号（否则成了
        "第3章 第三章 大清洗"）；没写才补"第{order}章 {title}"。
        这是一次投影，不是事实：随时可由 order + title 重算，所以不进任何持久化结构。
        """
        if starts_with_chapter_marker(self.title):
            return self.title
        return f"第{self.order}章 {self.title}".strip()

    def public(self) -> Dict:
        """给接口/工具的精简视图：只暴露身份、顺序、标题、字数，不暴露绝对路径。"""
        return {
            "id": self.chapter_id,
            "chapter_no": self.chapter_no,
            "order": self.order,
            "title": self.title,
            "word_count": self.word_count,
            "updated_at": self.updated_at,
        }


# str(绝对路径) -> (size, mtime_ns, title, word_count)
# 全局共享而非挂在实例上：同一次请求里往往会有多个入口各自构造 ChapterIndex，
# 每换一个实例就重扫一遍的话，指纹缓存等于没有。
_fingerprint_memo: Dict[str, Tuple[int, int, Optional[str], int]] = {}
_memo_lock = threading.Lock()


def clear_memo(project_path: Optional[Path] = None) -> int:
    """丢弃指纹缓存（章节文件被外部批量改动、或测试隔离时用）。

    注意：这不是"失效通知"，正确性不依赖它 —— 命中缓存前一定会比指纹，
    文件变了指纹必然变。这里只是省下一次 stat 之后的重读。
    """
    with _memo_lock:
        if project_path is None:
            n = len(_fingerprint_memo)
            _fingerprint_memo.clear()
            return n
        prefix = str(Path(project_path).resolve())
        keys = [k for k in _fingerprint_memo if k.startswith(prefix)]
        for k in keys:
            del _fingerprint_memo[k]
        return len(keys)


# 已经告过警的"认不出编号"文件（绝对路径）。扫描挂在每次读路径上，不去重的话
# 一个来历不明的文件会让日志按请求刷同一条告警 —— 刷屏的告警等于没有告警。
# 这里只压日志：这些文件名照样从 _scan 返回、照样进 problems()，一条都不少报。
_warned_unresolved: set = set()


def _first_sighting(path: Path) -> bool:
    """这个文件是否第一次被报告（进程内）。True = 该打这条日志。"""
    key = str(path)
    with _memo_lock:
        if key in _warned_unresolved:
            return False
        _warned_unresolved.add(key)
        return True


class ChapterIndex:
    """按 chapters.json 的顺序，把磁盘上的章节文件呈现为一组带元数据的条目。"""

    def __init__(self, project_path: Path, manifest: Optional[ChapterManifest] = None):
        self.project_path = Path(project_path)
        self.chapters_dir = self.project_path / CHAPTERS_DIR_NAME
        self.manifest = manifest or ChapterManifest(self.project_path)

    # ==================== 扫描 ====================

    def _title_projection_matches(self, chapter_no: int, path: Path) -> Optional[bool]:
        """这份文件的文件名是否恰是它自己标题的投影。读不出内容时返回 None（未知）。"""
        try:
            title = extract_title(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        return path.name == display_file_name(chapter_no, title)

    def _settle_conflict(self, chapter_no: int, kept: Path, incoming: Path) -> Tuple[Path, str]:
        """撞号时定一个赢家，并说清凭什么。

        判据是投影，不是字典序。旧做法是排序后先到先得，而 `.`(0x2E) 恰好排在 `_`(0x5F)
        前面 —— 于是 `chapter_00002.md` 永远赢过 `chapter_00002_清场夜.md`。带标题投影的
        那份才是 create_chapter 发号写出来的正主，裸名通常是写入方自己拼路径造出来的孪生：
        **稳定地挑错那一份**，比随机更糟，因为界面上看不出任何异常。
        """
        kept_ok = self._title_projection_matches(chapter_no, kept)
        if kept_ok is False and self._title_projection_matches(chapter_no, incoming):
            return incoming, f"它的文件名就是本章标题的投影，而 `{kept.name}` 不是"
        if kept_ok:
            return kept, f"`{kept.name}` 与标题投影相符"
        # 两份都对得上、或都对不上：不猜。留前者保证可复现，把这一编号记进 conflicts
        # 让 index_status 与作者有机会处置（投影修复会因目标名已占用而拒绝改名）。
        return kept, "两份分不出高下（都不匹配标题投影，或标题相同）"

    def _scan(self) -> Tuple[Dict[int, Path], Dict[int, List[str]], List[str]]:
        """扫描章节目录 -> ({chapter_no: 路径}, {chapter_no: [重复文件名]}, [名字像章节却认不出的文件])

        编号唯一是硬前提：同一个 chapter_no 出现两个文件（例如手工复制了一份）
        会让 L1/版本目录的归属变成随机事，必须当场报出来而不是按 glob 顺序挑一个。

        第三个返回值不是噪音：`chapter_00000.md`、`chapter_notes.md` 这种名字被 glob 抓到、
        又解析不出编号的文件，会静默停在所有读路径之外 —— 内容写了但哪儿都看不见。
        跳过它是对的（不能凭猜给它一个身份），但必须让调用方有机会报出来。
        """
        paths: Dict[int, Path] = {}
        conflicts: Dict[int, List[str]] = {}
        unresolved: List[str] = []
        if not self.chapters_dir.is_dir():
            return paths, conflicts, unresolved

        # 排序后再扫：撞号时留下的那个必须可复现，不能取决于文件系统的返回顺序。
        # 但"可复现"不等于"有依据"——赢家由 _settle_conflict 按标题投影判，见那里。
        for ch_file in sorted(self.chapters_dir.glob(CHAPTER_FILE_GLOB)):
            if not ch_file.is_file():
                continue
            no = chapter_no_from_file_name(ch_file.name)
            if no is None:
                unresolved.append(ch_file.name)
                if _first_sighting(ch_file):
                    logger.warning(
                        f"⚠️ {ch_file.name} 名字像章节但解析不出编号"
                        f"（chapter_ 后面必须是 >= {MIN_CHAPTER_NO} 的整数），已跳过："
                        f"这一篇在章节列表/检索/L1/图谱里全都看不见。"
                        f"要留住它的内容就用 create_chapter 重建（编号由 chapters.json 发放），"
                        f"它本就不是章节就换个不以 chapter_ 开头的名字"
                    )
                continue
            if no in paths:
                kept = paths[no]
                winner, reason = self._settle_conflict(no, kept, ch_file)
                paths[no] = winner
                loser = ch_file if winner is kept else kept
                conflicts.setdefault(no, [kept.name]).append(ch_file.name)
                logger.warning(
                    f"⚠️ 同一章节编号存在多个文件（{format_id(no)}）：认 `{winner.name}`，"
                    f"不认 `{loser.name}`。判据：{reason}。两份正文不同步，请用 index_status "
                    f"复核后手工处置多余的那份。"
                )
                continue
            paths[no] = ch_file

        return paths, conflicts, unresolved

    def _meta(self, path: Path, size: int, mtime_ns: int) -> Tuple[Optional[str], int]:
        """带指纹校验地取 (H1 标题, 字数)。"""
        key = str(path)
        with _memo_lock:
            hit = _fingerprint_memo.get(key)
            if hit and hit[0] == size and hit[1] == mtime_ns:
                return hit[2], hit[3]

        try:
            text = path.read_text(encoding="utf-8")
        except Exception as e:
            logger.warning(f"⚠️ 章节文件读取失败（标题置空、字数记 0）: {path.name}, {e}")
            return None, 0

        meta = (extract_title(text), count_words(text))
        with _memo_lock:
            _fingerprint_memo[key] = (size, mtime_ns, meta[0], meta[1])
        return meta

    # ==================== 查询 ====================

    def _order_map(self, paths: Dict[int, Path], nos: List[int]) -> Dict[int, int]:
        """编号 -> 显示序号（1-based）。清单里的是权威顺序；未登记的追加在末尾。

        有 ghost（清单里有、文件没了）时序号会出现空洞（第1章、第3章）——
        这是诚实的表现：顺序属于那一章本身，不该因为隔壁文件不见了就全体前移，
        否则文件一恢复，所有章节的显示序号集体跳号。
        """
        orders = {no: i + 1 for i, no in enumerate(nos)}
        nxt = len(nos) + 1
        for no in sorted(set(paths) - set(nos)):
            orders[no] = nxt
            nxt += 1
        return orders

    def entries(self) -> List[ChapterEntry]:
        """按显示顺序返回全部章节。

        清单里有、磁盘上没有的条目不出现（改由 problems() 报 ghost）；
        磁盘上有、清单里没登记的会追加在末尾并标记 registered=False ——
        用户真实写出来的内容绝不能不显示，而丢失的文件必须显式报告而非擅自删登记。
        """
        paths, _, _ = self._scan()
        nos = self.manifest.chapter_nos()
        orders = self._order_map(paths, nos)
        registered_nos = set(nos)

        result: List[ChapterEntry] = []
        for no in nos + sorted(set(paths) - registered_nos):
            path = paths.get(no)
            if path is None:
                continue
            entry = self._make_entry(no, orders[no], path, registered=no in registered_nos)
            if entry:
                result.append(entry)
        return result

    def _make_entry(
        self, chapter_no: int, order: int, path: Optional[Path], registered: bool = True
    ) -> Optional[ChapterEntry]:
        if path is None:
            return None
        try:
            st = path.stat()
        except OSError as e:
            logger.warning(f"⚠️ 章节文件 stat 失败，视为不可见: {path.name}, {e}")
            return None
        title, word_count = self._meta(path, st.st_size, st.st_mtime_ns)
        return ChapterEntry(
            chapter_no=chapter_no,
            order=order,
            title=title or f"第{order}章",
            word_count=word_count,
            path=path,
            updated_at=datetime.fromtimestamp(st.st_mtime, tz=timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z"),
            registered=registered,
        )

    def by_no(self, chapter_no: int) -> Optional[ChapterEntry]:
        """按身份取章。只 glob + 读这一章，不为查一章把全书读一遍。"""
        if not is_valid_chapter_no(chapter_no):
            return None
        paths, _, _ = self._scan()
        path = paths.get(chapter_no)
        if path is None:
            return None
        nos = self.manifest.chapter_nos()
        orders = self._order_map(paths, nos)
        return self._make_entry(chapter_no, orders[chapter_no], path, registered=chapter_no in set(nos))

    def by_order(self, order: int) -> Optional[ChapterEntry]:
        no = self.manifest.chapter_no_at(order)
        return self.by_no(no) if no else None

    def resolve(self, chapter_id: str) -> Optional[ChapterEntry]:
        """按规范标识取章节。入参必须过 parse_id，不接受文件名等派生形态 ——
        否则又把"文件名当身份"这件事请回来了。"""
        no = parse_id(chapter_id) if type(chapter_id) is str else None
        return self.by_no(no) if no else None

    def total(self) -> int:
        paths, _, _ = self._scan()
        return len(paths)

    def ordinal_of(self, chapter_no: int) -> Optional[int]:
        """身份号 → 作者眼里的"第几章"（顺序表位置）。查不到返回 None，**不猜**。

        为什么要专门留这一个口：`chapter_no` 与 `order` 是两套号，而删过章的书里它们
        **必然错开**（编号单调发放、永不复用，位置却随删除前移）。实测《第九条》
        （`chapters.json` 的 `chapter_nos: [12, 13, 14]`）：作者嘴里的"第3章"是
        `chapter_00014`。任何一处自己写"第{chapter_no}章"，念出来的就是这本里不存在的章号。
        """
        entry = self.by_no(chapter_no)
        return entry.order if entry else None

    def ordinal_map(self) -> Dict[int, int]:
        """`{身份号: 顺序}` 整本一份 —— 要逐条换算的人用它，别每条扫一遍书。

        `ordinal_of` 一次一章（走 `by_no`，那里"只读这一章"是对的）；把整本摊平的
        消费方（常驻段一次列八个角色、改动卡一次列几十处）各拿一次 `by_no` 就是把全书
        重扫 N 遍。两个口都只认这一份顺序表，判据不分叉。
        """
        return {e.chapter_no: e.order for e in self.entries()}

    def chapter_nos(self) -> List[int]:
        return [e.chapter_no for e in self.entries()]

    # ==================== 一致性与维护 ====================

    def problems(self) -> Dict:
        """一次性把所有对不上的地方报齐：ghost / orphan / conflicts / drift / unresolved。"""
        paths, conflicts, unresolved = self._scan()
        nos = self.manifest.chapter_nos()
        listed = self.entries()
        return {
            "ghost": sorted(set(nos) - set(paths)),  # 清单有、文件无
            "orphan": sorted(set(paths) - set(nos)),  # 文件有、清单无
            "conflicts": conflicts,  # 同一编号多个文件
            # 名字像章节（chapters/chapter_*.md）却认不出编号：它不在上面任何一类里，
            # 因为它连身份都没有，等于对全系统隐身。没有这一项，这类文件只能靠日志被发现。
            "unresolved": unresolved,
            "drift": [
                {
                    "chapter_no": e.chapter_no,
                    "actual": e.path.name,
                    "expected": e.expected_file_name,
                }
                for e in listed
                if e.path.name != e.expected_file_name
            ],  # 文件名与标题投影不一致（可安全重命名修复）
        }

    def reconcile(self) -> Dict:
        """把磁盘上未登记的章节正式纳入顺序表（追加到末尾）。

        只补不删：文件暂时读不到不等于用户删了它，自动删登记会连带打乱顺序。
        unresolved 不在补齐范围内 —— 它们没有编号，补进去就是伪造身份。
        """
        paths, _, _ = self._scan()
        return self.manifest.reconcile(paths.keys())

    def repair_projections(self, dry_run: bool = True) -> List[Dict]:
        """把漂移的文件名重命名回应有的样子（投影修复）。

        投影设计的全部意义就在这里：文件名与标题对不上时，改的是文件名这一个动作，
        L1、版本目录、图谱、向量全都按 chapter_no 寻址，一个都不用动。
        """
        fixed: List[Dict] = []
        for e in self.entries():
            expected = e.expected_file_name
            if e.path.name == expected:
                continue
            target = e.path.with_name(expected)
            if target.exists():
                logger.warning(f"⚠️ 投影修复跳过（目标名已占用）: {e.path.name} -> {expected}")
                continue
            if not dry_run:
                e.path.rename(target)
            fixed.append({"chapter_no": e.chapter_no, "from": e.path.name, "to": expected})
        if not dry_run and fixed:
            clear_memo(self.project_path)
        return fixed

    # ==================== 序列化 ====================

    def public_list(self) -> List[Dict]:
        return [e.public() for e in self.entries()]


"""章节清单 chapters.json —— 顺序的唯一权威。

## 这里只放两样东西

    chapter_nos      数组，位置即显示顺序（下标 0 = 第 1 章）
    next_chapter_no  下一个可分配的编号（单调递增，删章不回退 ⇒ 编号永不复用）

标题不在这里（唯一权威是 .md 的 H1），字数/L1 状态不在这里（一律现场派生），
文件路径也不在这里（由 chapter_identity 派生）。少存一样，就少一处会撒谎的地方。

## 为什么顺序用数组位置而不是 order 字段

数组位置**本身就是**顺序，不需要维护。再存一个整数 order，就得有人负责
"插一章后面全体 +1、删一章后面全体 -1、移动时两边都改对"，
而负责这件事的代码一旦漏改，就出现重复 order、断号 order、order 与磁盘不符 ——
ChapterRegistry 的 reorder_chapters 与 build_from_filesystem 按 sorted 位置重新编号，
正是这一类 bug 的温床（重建一次就把编号型身份整体错位）。

## 为什么这里不留内存副本

每次操作都是 load → 改 → save。文件很小（2000 章约 20KB），一次读的成本可以忽略，
换来的是彻底消灭"进程内快照与磁盘不一致"。ChapterRegistry 的 _cache / _registry_cache /
clear_cache 三件套是本次一系列"agent 看不见用户改动"故障的共同结构根源，不再复刻。

## 编号与顺序是两件事

chapter_no 是身份（不可变、不连续、不复用），顺序是展示（连续、可插可挪）。
"第 3 章"的文件可能叫 chapter_00041.md —— 这是刻意的：插入一章时只挪数组位置，
不动任何身份，因此不触碰任何下游工件。
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import MIN_CHAPTER_NO, is_valid_chapter_no
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)

VERSION = "1.0"


class ChapterManifestError(RuntimeError):
    """chapters.json 损坏或格式不认识。

    必须炸，不能静默当作空表：静默的后果是下一次保存把用户的章节顺序抹平，
    而顺序会退化成"按文件名排序"——那是真实的数据损失，且没有任何提示。
    修复走显式的 rebuild_from()。
    """


class ChapterManifest:
    """章节顺序清单（无内存副本，读写直达磁盘）"""

    # 同进程内多线程（请求处理 + watch 线程 + 记账线程）会并发写同一作品目录
    _write_locks: Dict[str, threading.Lock] = {}
    _locks_guard = threading.Lock()

    def __init__(self, project_path: Path):
        self.project_path = Path(project_path)
        self.path = StorageConfig.get_chapters_manifest_path(self.project_path)

    # ==================== 读写 ====================

    def load(self) -> Dict:
        """读取清单原文。文件不存在时返回空表结构（新作品属正常状态）。"""
        if not self.path.exists():
            return {"version": VERSION, "next_chapter_no": MIN_CHAPTER_NO, "chapter_nos": []}

        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as e:
            raise ChapterManifestError(f"章节清单解析失败: {self.path}, {e}") from e

        if not isinstance(raw, dict) or not isinstance(raw.get("chapter_nos"), list):
            raise ChapterManifestError(f"章节清单结构不认识: {self.path}")

        nos = raw["chapter_nos"]
        if any(not is_valid_chapter_no(n) for n in nos):
            raise ChapterManifestError(f"章节清单含非法编号: {self.path}")
        if len(set(nos)) != len(nos):
            raise ChapterManifestError(f"章节清单编号重复: {self.path}")

        # next_chapter_no 只做单调性修复，不算数据损失（取不到更大的值时它本就该被推出）
        expected_next = max(nos) + 1 if nos else MIN_CHAPTER_NO
        next_no = raw.get("next_chapter_no")
        if not isinstance(next_no, int) or next_no < expected_next:
            logger.warning(f"⚠️ 章节清单 next_chapter_no 落后于最大编号，已修复: {self.path}")
            next_no = expected_next

        return {"version": VERSION, "next_chapter_no": next_no, "chapter_nos": list(nos)}

    def _save(self, data: Dict) -> None:
        """原子写：先写临时文件再 rename。

        非原子写一次崩溃就会留下半截 JSON，然后 load 永久报错、作品打不开。
        """
        data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(f".json.tmp.{os.getpid()}")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def _mutate(self, fn):
        """load → 改 → save 的唯一路径，全程持锁，避免并发写互相覆盖。

        返回 (清单原文, 是否发生变化)：fn 的返回值就是"有没有真的改动"，
        调用方据此判断幂等（重复登记、挪到原位都不该产生写入）。
        """
        with self._lock_for():
            data = self.load()
            changed = bool(fn(data))
            if changed:
                self._save(data)
            return data, changed

    def _lock_for(self) -> threading.Lock:
        key = str(self.path)
        with ChapterManifest._locks_guard:
            lock = ChapterManifest._write_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                ChapterManifest._write_locks[key] = lock
            return lock

    # ==================== 查询 ====================

    def chapter_nos(self) -> List[int]:
        """按显示顺序返回全部章节编号"""
        return self.load()["chapter_nos"]

    def total(self) -> int:
        return len(self.chapter_nos())

    def order_of(self, chapter_no: int) -> Optional[int]:
        """编号 -> 第几章（1-based）；未登记返回 None"""
        nos = self.chapter_nos()
        try:
            return nos.index(chapter_no) + 1
        except ValueError:
            return None

    def chapter_no_at(self, order: int) -> Optional[int]:
        """第几章（1-based）-> 编号；越界返回 None"""
        nos = self.chapter_nos()
        if not isinstance(order, int) or order < 1 or order > len(nos):
            return None
        return nos[order - 1]

    # ==================== 变更 ====================

    def allocate(self, order: Optional[int] = None) -> int:
        """新建一章：领一个永不复用的编号。

        order 为 None 时追加到显示顺序末尾；给了就把新编号插到那个位置（1-based，
        越界按首/尾夹取）。插章只移动其它章的数组位置，不改任何编号。
        """
        result: Dict = {}

        def _do(data: Dict) -> bool:
            no = data["next_chapter_no"]
            data["next_chapter_no"] = no + 1
            nos = data["chapter_nos"]
            if order is None:
                nos.append(no)
            else:
                nos.insert(min(max(int(order) - 1, 0), len(nos)), no)
            result["chapter_no"] = no
            return True

        self._mutate(_do)
        return result["chapter_no"]

    def allocate_many(self, count: int) -> List[int]:
        """一次性领 count 个连续编号并全部登记到末尾（批量导入用）。

        逐章 allocate() 会把整张表重写 N 次：导入一部 2000 章的书就是 2000 次全量
        写 + 2000 次加锁，属于自己造的 O(N²)。
        """
        if not isinstance(count, int) or count < 0:
            raise ValueError(f"count 必须是非负整数: {count!r}")
        allocated: List[int] = []

        def _do(data: Dict) -> bool:
            if count == 0:
                return False
            start = data["next_chapter_no"]
            allocated.extend(range(start, start + count))
            data["next_chapter_no"] = start + count
            data["chapter_nos"].extend(allocated)
            return True

        self._mutate(_do)
        return allocated

    def register(self, chapter_no: int, order: Optional[int] = None) -> bool:
        """登记一个已有编号（迁移、或扫描到磁盘上有而未登记的文件）。

        order 为 None 时追加到末尾。已存在则不动位置（幂等 —— 位置是真数据，
        一次误覆盖就会打乱用户的章节顺序）。
        """
        if not is_valid_chapter_no(chapter_no):
            raise ValueError(f"非法章节编号: {chapter_no!r}")

        def _do(data: Dict) -> bool:
            nos = data["chapter_nos"]
            if chapter_no in nos:
                return False
            if order is None:
                nos.append(chapter_no)
            else:
                pos = min(max(int(order) - 1, 0), len(nos))
                nos.insert(pos, chapter_no)
            # 登记历史编号时必须保住"永不复用"：next 至少要是 max+1
            if chapter_no >= data["next_chapter_no"]:
                data["next_chapter_no"] = chapter_no + 1
            return True

        _, changed = self._mutate(_do)
        return changed

    def move(self, chapter_no: int, target_order: int) -> bool:
        """挪动某一章到新的显示位置（1-based）。只动数组位置，绝不动任何编号。"""

        def _do(data: Dict) -> bool:
            nos = data["chapter_nos"]
            if chapter_no not in nos:
                return False
            before = list(nos)
            nos.remove(chapter_no)
            pos = min(max(int(target_order) - 1, 0), len(nos))
            nos.insert(pos, chapter_no)
            return nos != before  # 挪回原位不产生写入

        _, changed = self._mutate(_do)
        return changed

    def remove(self, chapter_no: int) -> bool:
        """从顺序表移除（配合删章文件使用）。不回退 next_chapter_no —— 编号永不复用。"""
        def _do(data: Dict) -> bool:
            nos = data["chapter_nos"]
            if chapter_no not in nos:
                return False
            nos.remove(chapter_no)
            return True

        _, changed = self._mutate(_do)
        return changed

    def reconcile(self, found_chapter_nos) -> Dict[str, List[int]]:
        """用磁盘上真实存在的编号补齐清单。

        只补不删：文件暂时读不到（外部工具占用、同步盘还没下来、用户刚在访达里挪走）
        不等于用户删了这一章，自动删除会造成顺序与历史的双损失。
        缺文件的条目以 ghost 报告出去，由调用方决定怎么提示。

        Returns:
            {"added": [补登记的编号，按编号升序], "ghost": [清单里有、磁盘上没有的编号]}
        """
        found = {n for n in found_chapter_nos if is_valid_chapter_no(n)}
        added: List[int] = []

        def _do(data: Dict) -> bool:
            nos = data["chapter_nos"]
            missing = sorted(found - set(nos))
            for no in missing:
                nos.append(no)
                if no >= data["next_chapter_no"]:
                    data["next_chapter_no"] = no + 1
            added.extend(missing)
            return bool(missing)

        data, _ = self._mutate(_do)
        return {"added": added, "ghost": sorted(set(data["chapter_nos"]) - found)}

    def replace_with(self, chapter_nos) -> List[int]:
        """整表替换，**保留调用方给的顺序**。

        这是唯一允许一次性写入未知顺序的入口：调用方必须自己保证
        "数组位置 = 用户希望的阅读顺序"。迁移器用它把旧 registry 里排好的
        顺序原样搬过来；除此之外没人该调它。
        """
        nos: List[int] = []
        seen = set()
        for n in chapter_nos:
            if not is_valid_chapter_no(n):
                raise ValueError(f"非法章节编号: {n!r}")
            if n in seen:
                raise ValueError(f"章节编号重复: {n}")
            seen.add(n)
            nos.append(n)

        self._save(
            {
                "version": VERSION,
                "next_chapter_no": (max(nos) + 1 if nos else MIN_CHAPTER_NO),
                "chapter_nos": nos,
            }
        )
        return nos

    def rebuild_from(self, found_chapter_nos) -> List[int]:
        """显式重建：清单损坏时按编号升序铺一份新表（磁盘扫描无从得知真实顺序）。

        顺序信息会丢失（这正是清单里唯一的真数据），所以只允许调用方在
        load() 抛 ChapterManifestError 之后主动发起，绝不在读路径里自动执行。
        """
        return self.replace_with(
            sorted({n for n in found_chapter_nos if is_valid_chapter_no(n)})
        )

"""章节写路径 —— 唯一允许改动 chapters/ 与 chapters.json 的地方。

## 每个操作动几样东西

    create  领编号 → 写文件（投影命名） → 编号进顺序表
    save    备份旧版本 → 写正文（保留 H1）        ← 旧版没保住就不写正文（VersionBackupFailed）
    rename  备份旧版本 → 改 H1 → 按新标题重命名投影文件   ← 到此为止，下游一个都不动
    delete  删文件 → 编号移出顺序表 → 清掉这一章的提案记录（编号永不复用）
    move    只改顺序表的数组位置                   ← 连文件都不碰

改名/挪序之所以这么便宜，是因为身份（chapter_no）不携带标题也不携带顺序：
L1 索引、版本目录、图谱、向量全都按 chapter_id 寻址，改标题改顺序不会让它们失配。
旧实现里改名要连着搬文件名、改 H1、换映射表条目、换 L1 文件名、换版本目录、
换前端本地键（实测一次改名就把已提取的摘要判成"从未提取"），那套补丁就是本模块
要消灭的东西。

## 不做什么

不写"同步映射表"：映射表已经没了，字数/标题/时间戳都是读的时候从文件现算的派生值。
顺序表登记的也不是磁盘上已有的事实（磁盘上没有任何地方存着"第几章"），所以它必须显式维护。
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import (
    CHAPTERS_DIR_NAME,
    display_file_name,
    format_id,
    is_valid_chapter_no,
)
from app.services.chapter.chapter_index import ChapterEntry, ChapterIndex
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.chapter.chapter_text import extract_title, render, replace_title

logger = get_logger(__name__)


class ChapterNotFound(KeyError):
    """按 chapter_no 找不到章节（文件不在磁盘上，或从未登记过）"""


class InvalidChapterNo(ValueError):
    """传入的编号本身就不合法（<=0 或非整数）"""


class ChapterNameCollision(RuntimeError):
    """目标文件名被别的编号占用。编号唯一 ⇒ 这只可能是外部塞进来的同名文件。"""


class VersionBackupFailed(RuntimeError):
    """旧版没能存进版本库 ⇒ 这次覆盖**当场作废**，盘上正文一字未动。

    单独一个类型（而不是让它混在 Exception 里被上层转成 500，也不是靠字符串猜）是
    为了让接口层能原样回一句人话 —— 与 `PinnedLimitReached` 同一条理由。

    为什么不许"warning 一声继续写"：那条日志之后 `_atomic_write` 照旧执行，作者看到
    的是"已保存"，而先前那一版永久蒸发。静默丢稿不可回撤，而拒绝保存付得出代价：
    新稿还在编辑器里，作者腾出空间/修好目录后再存一次，两边都不丢。
    """

    def __init__(self, chapter_id: str, cause: Exception):
        super().__init__(f"版本备份失败，已拒绝覆盖正文: {chapter_id}（{cause}）")
        self.chapter_id = chapter_id
        # 真因留着而不只是塞进 `__cause__`：接口层要按**两种被拒**分别说人话
        # （见 `endpoints/project._backup_refusal_text`）——盘满与撞号的下一步动作不同，
        # 共用一句就会把作者支去做错的那件事。
        self.cause = cause


class ChapterStore:
    """章节写操作集合。每次调用都直达磁盘，不留任何进程内状态。"""

    def __init__(self, project_path: Path):
        self.project_path = Path(project_path)
        self.chapters_dir = self.project_path / CHAPTERS_DIR_NAME
        self.manifest = ChapterManifest(self.project_path)
        self.index = ChapterIndex(self.project_path, self.manifest)

    # ==================== 内部 ====================

    def _entry_or_raise(self, chapter_no: int) -> ChapterEntry:
        if not is_valid_chapter_no(chapter_no):
            raise InvalidChapterNo(f"非法章节编号: {chapter_no!r}")
        entry = self.index.by_no(chapter_no)
        if entry is None:
            raise ChapterNotFound(f"章节不存在: {format_id(chapter_no)}")
        return entry

    def _atomic_write(self, path: Path, text: str) -> None:
        """先写临时文件再 replace：写一半崩溃不会留下半截正文。"""
        import os
        import tempfile

        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    # ==================== 操作 ====================

    def create(
        self,
        title: str,
        content: str = "",
        at_order: Optional[int] = None,
        created_attribution: Optional[Tuple[Optional[str], Optional[int]]] = None,
    ) -> ChapterEntry:
        """新建一章：领一个永不复用的编号，落盘并进入顺序表。

        at_order 为 None 时追加到末尾；给了就把编号插到那个显示位置。
        插章不改任何其它章的编号 —— 它们只是数组位置后移。

        Args:
            created_attribution: 这一章是**哪条会话的第几轮 AI 任务**建出来的。
                只在这一次创建确实出自 Agent 任务时给（作者手建、批量导入都不给）。

        ⚠️ 为什么创建要留一条版本记录：撤回"这轮 AI 建的章"= 删掉它，而这个事实
        今天**没有任何地方承载** —— 新建不产生提案（没有基线可 diff），也不产生
        覆盖前快照（没有东西被覆盖），于是任务卡查不出这一章，作者点了撤回还剩在那儿。
        这属于"点了但没退"那一类，比报错糟。
        版本库是事实源的历史，创建本来就是它的第一个条目，归属记在这里最顺 ——
        而**不能**记进 chapters.json：那个模块的立身之本是"只放编号和顺序，
        少存一样就少一处会撒谎的地方"（见其文件头）。

        🔴 但这一条快照与其余所有快照**语义相反**：
        别的快照存的是"这次写入要覆盖掉的那一版"（回退 = 恢复它），
        `created` 存的是"创建出来的那一版"（回退 = **删掉整章**，不是恢复它）。
        拿 `created` 当回退落点会把 AI 的稿子原样写回去，还自称退干净了。
        分支判据只有一处，见 `change_task._analyze`。
        """
        chapter_no = self.manifest.allocate(order=at_order)
        target = self.chapters_dir / display_file_name(chapter_no, title)
        if target.exists():
            # 编号唯一 ⇒ 正常不会撞。撞了说明盘上有来历不明的同名文件，硬失败比改名安全
            self.manifest.remove(chapter_no)
            raise ChapterNameCollision(f"目标文件已存在: {target.name}")

        text = render(title, content)
        self._atomic_write(target, text)

        session_id, turn_seq = created_attribution or (None, None)
        if session_id or turn_seq is not None:
            self._record_creation(
                self._entry_or_raise(chapter_no).chapter_id, text, session_id, turn_seq
            )

        logger.info(f"✅ 章节已创建: {target.name} (chapter_no={chapter_no})")
        return self._entry_or_raise(chapter_no)

    def create_many(self, items) -> List[ChapterEntry]:
        """批量建章（导入整本用）。一次领号、一次登记、逐章落盘。

        先校验所有目标文件名再动手：导入到一半才发现撞名，会留下半本书。
        items 是可迭代的 (title, content)。
        """
        plan = list(items)
        if not plan:
            return []

        chapter_nos = self.manifest.allocate_many(len(plan))
        targets = [
            self.chapters_dir / display_file_name(no, title)
            for no, (title, _) in zip(chapter_nos, plan)
        ]
        taken = [t for t in targets if t.exists()]
        if taken:
            for no in chapter_nos:
                self.manifest.remove(no)
            raise ChapterNameCollision(
                f"导入目标已被占用（{len(taken)} 个），例: {[t.name for t in taken[:3]]}"
            )

        for no, (title, content), target in zip(chapter_nos, plan, targets):
            self._atomic_write(target, render(title, content))

        logger.info(f"✅ 批量建章完成: {len(plan)} 章（{format_id(chapter_nos[0])} 起）")
        return [self._entry_or_raise(no) for no in chapter_nos]

    def save_content(
        self,
        chapter_no: int,
        content: str,
        force_version: bool = False,
        version_source: str = "",
        version_attribution: Optional[Tuple[Optional[str], Optional[int]]] = None,
    ) -> ChapterEntry:
        """保存正文。content 是不含 H1 的正文（与 body_of/read 返回的形态一致）。

        标题从现有 H1 取回并保留：前端保存正文时不携带标题，
        若这里不保留，一次自动保存就会把标题行抹掉。

        Args:
            force_version: 覆盖之前一定先存一版（⌘S 走这一条）
            version_source: 显式指定那一版的来源标记，非空即隐含 force_version。
                给的是"这一版凭什么值得留"的语义：退回某一版之前存下的当前稿标
                pre_rollback，而不是混进"手动保存"里 —— 作者翻历史时要能认出
                "我退回之前那一版长什么样"。
            version_attribution: 这一版所属的 (session_id, turn_seq)，即"是哪一轮
                AI 任务要覆盖掉它"。默认 None = 无归属（作者手改、改标题都是这种）。
                由**调用方**传入而不是在这里现读：本方法是所有写盘路径的汇流点，
                其中采纳提案那条根本不在 Agent 运行之内，现读只会读到别人的轮次。

        Raises:
            VersionBackupFailed: 要被覆盖掉的那一版没能存进版本库。此时**正文一字未动**，
                作者手上那一稿仍在编辑器里，重试即可；绝不"先覆盖再想办法"。
        """
        entry = self._entry_or_raise(chapter_no)
        chapter_id = entry.chapter_id

        old_text = entry.path.read_text(encoding="utf-8") if entry.path.exists() else ""
        if old_text.strip():
            session_id, turn_seq = version_attribution or (None, None)
            self._backup(
                chapter_id, old_text, force_version, version_source, session_id, turn_seq
            )

        # 标题以现有 H1 为准；老文件没有 H1 时用顺序表算出的兜底名
        title = extract_title(old_text) or entry.title
        self._atomic_write(entry.path, render(title, content))

        # 文件名不跟着正文动：投影只由 (编号, 标题) 决定
        return self._entry_or_raise(chapter_no)

    def rename(self, chapter_no: int, title: str) -> ChapterEntry:
        """改标题：改 H1 + 按新标题重命名投影文件。到此为止。

        L1 索引、版本目录、图谱、向量都按 chapter_id 寻址，一个都不用迁移；
        顺序表也不动（它只存编号）。旧实现把标题编进了身份，改名要连带换
        L1 文件名、换版本目录名、换前端本地键，漏一处就是"摘要凭空消失"。

        Raises:
            VersionBackupFailed: 改名前那一版没存下来 ⇒ 不改（同 save_content）。
                改名看着无害，但它要重写 H1 —— 版本库进不去时，"改名"和"覆盖"
                丢的是同一份东西，没有理由对它更宽松。
        """
        entry = self._entry_or_raise(chapter_no)

        old_text = entry.path.read_text(encoding="utf-8")
        # 改名不动正文，存下来的是"改名前那一版"：它属于里程碑档，不该和作者敲键盘
        # 产生的快照共用一条衰减曲线（标 manual_save 时它会被当成一次普通手改挤掉）
        self._backup(
            entry.chapter_id, old_text, force_version=True, version_source="rename"
        )
        self._atomic_write(entry.path, replace_title(old_text, title))

        target = self.chapters_dir / display_file_name(chapter_no, title)
        if target != entry.path:
            if target.exists():
                raise ChapterNameCollision(f"目标文件名已占用: {target.name}")
            entry.path.rename(target)
            logger.info(f"✅ 章节已改名: {entry.path.name} -> {target.name}（身份不变）")

        return self._entry_or_raise(chapter_no)

    def delete(self, chapter_no: int) -> bool:
        """删除章节：正文文件 + 顺序表 + 提案 + **以这一章为键的全部可再生派生工件**。
        编号不回退，永不复用。**这是"删一章"的唯一入口。**

        ⚠️ 派生清理为什么必须住在这里，而不是让每个调用方自己记得：
        它以前住在 HTTP 端点的一个私有函数里（`_purge_chapter_derived`），于是第二条
        删章链——「撤回这次任务的改动」（`change_task.py` 的 `action == "delete"` 那一支）
        **只调了 `store.delete`，一个派生都没清**。后果不是"盘上有垃圾"这么温和：
        账本是 `glob("chapter_*.json")` 的投影，那份没人删的 L1 会被继续折成事实，
        而 AI 下一章是**读账本**写的。实测作者真书此刻就是这个形状
        （`chapters.json` 只剩 `[9]`、`l1_index/` 里还有 `chapter_00007.json`、
        账本里挂着已删第 7 章的 7 条事件，而 `index_status` 报「1/1 全部可用」）——
        见 `docs/impact-surface.md` §三。
        **"一件事有几个来做的人"不由调用方决定，这条清理才成立。**

        版本目录保留：删章是用户动作，但历史快照留一手比立即销毁更可挽回，
        且编号不复用 ⇒ 它不可能被冒名成新章。
        ⚠️ 但**别把这句读成"反悔有路"**：`POST /chapters/rollback` 第一步就要求
        这一章还在（`_require_chapter_no` 对已删章直接 404），所以今天从快照捞回
        已删章节**没有任何入口**。那句"唯一能捞回来的东西"是反话，登记为 D4。

        提案目录**必须**跟着清：那一章从此再没有任何界面能打开它，留在盘上的记录
        会被 `count_pending_by_chapter` 数成一个"再也无人可处理的待审计数"——
        侧栏角标挂着、点进去是空的。与保留版本快照的取向不冲突：版本是**作者写过的字**，
        提案是**等待作者表态的请求**，作者已经不在这条链上时，后者就是纯粹的垃圾。

        ⚠️ 清的是**可再生的**那一半。圣经条目里 `origin_chapters` 那个出处章号**不删** ——
        它是作者亲手采纳过的资产，不是派生缓存（口径见 `docs/impact-surface.md` D1：
        派生的清、资产的只标不改），改由读侧如实说出"出处章已不在书里"。
        """
        entry = self._entry_or_raise(chapter_no)
        entry.path.unlink()
        self.manifest.remove(chapter_no)

        from app.services.chapter.chapter_proposal import ChapterProposalStore

        try:
            if ChapterProposalStore(self.project_path).purge_chapter(chapter_no):
                logger.info(f"🧹 已清掉 {entry.chapter_id} 的提案记录（章已删除）")
        except Exception as e:
            # 正文已经删了，回滚删除动作反而是更大的破坏；但这条假账会留下，必须看得见
            logger.warning(f"⚠️ 提案目录清理失败（会残留幽灵计数）: {entry.chapter_id}, {e}")

        self._purge_derived(entry, chapter_no)

        logger.info(f"✅ 章节已删除: {entry.path.name} (chapter_no={chapter_no}，编号不复用)")
        return True

    def _purge_derived(self, entry: ChapterEntry, chapter_no: int) -> None:
        """删掉正文之后，清掉以这一章为键的派生工件：L1 → 追踪文件 → 位置账本 → 分层摘要树。

        **只有 L1 是真删**，其余都是"让看得见的账跟上"：
        · 图谱 / 账本 / 圣经候选是 L1 的只读投影，每次请求现算（`services/graph/projection.py`），
          删了 L1 就等于删了图 —— 以前这里还要去 Kuzu 里 `DELETE` 一遍，既可能失败留下孤儿节点，
          也不是图谱数据的真源；
        · `tracking/*.md` 是**两类**东西，清法不同，别再当成一类：
          `character_state.md` / `foreshadowing.md` 是账本的渲染视图 ⇒ 把账本重新渲染一遍就跟上；
          `context.md` / `timeline.md` **不是投影**，是本模块自己写的"写到哪了"流水 ⇒ 渲染碰不到它们，
          必须显式对账（`TrackingStateService.reconcile_after_delete`）。
          ⚠️ 这一步以前**整个不存在**，盘上的读数就是漏格的形状（2026-11-02，作品 372bf698）：
          删章那一刻 `character_state.md`/`foreshadowing.md` 的 mtime 跟着动了，
          `context.md`/`timeline.md` 停在删除之前 —— 于是能力正文教模型去读的那两只文件里，
          已经删掉的 `chapter_00011` 还写着「当前章节」，模型照着它续写、把旧章名又用了一遍。
        · 分层摘要树要排一轮对账：成员集合变了，孤儿单元得靠对账清掉，
          受影响的弧与上层链在下轮重建（§6.5 T2/T3）。

        每一步各自 try、**互不阻断**：正文已经删了，退回删除动作是更大的破坏（对作者说
        "没删成"而盘上那一章已经没了，是假账反着记）；但每一步失败都必须留一行
        warning —— 残留是会被下一个读投影的人当成事实的那种债。

        ⚠️ 这里以前在 L1 删失败时 `return`，理由是"后面两步都会读到那份 L1，做了也白做"。
        那句推理在 P0-a 之后就失效了：账本与图谱现在**按在册面过滤**，那份孤儿 L1 根本
        读不进投影，所以重渲与对账恰恰是有效的补救 —— 提前返回只会让作者看得见的那几行
        追踪文件继续挂着已删章节的剧情。
        """
        from app.services.chapter.chapter_identity import format_id
        from app.services.summary.l1_index_store import L1IndexStore

        chapter_id = format_id(chapter_no)
        try:
            L1IndexStore(self.project_path).delete_l1(chapter_id)
        except Exception as e:
            logger.warning(f"⚠️ L1 索引清理失败（账本靠在册过滤兜底，盘上留着残留）: {chapter_id}, {e}")

        try:
            from app.novel_services.data.story_state import get_state
            from app.services.character_state_service import CharacterStateService

            CharacterStateService(self.project_path).render_from_state(
                get_state(self.project_path)
            )
        except Exception as e:
            logger.warning(f"⚠️ 追踪文件重渲染失败（会残留已删章节的剧情）: {chapter_id}, {e}")

        try:
            from app.langgraph_agent.tracking_state import get_tracker

            # 在册面必须**删完之后**现取：这一格里"哪些章还在"就是对账的全部输入，
            # 拿删除前的名单来对账，等于一步都没做。
            get_tracker(self.project_path).reconcile_after_delete(
                chapter_no, self.manifest.chapter_nos()
            )
        except Exception as e:
            logger.warning(
                f"⚠️ 位置账本对账失败（context.md / timeline.md 会指着一本里不存在的章）: "
                f"{chapter_id}, {e}"
            )

        try:
            from app.services.summary import understanding

            understanding.ensure_understanding(self.project_path, reason="chapter_delete")
        except Exception as e:
            logger.warning(f"⚠️ 分层摘要树对账调度失败（树会留着这一章的单元）: {chapter_id}, {e}")

    def move(self, chapter_no: int, target_order: int) -> ChapterEntry:
        """挪动显示位置。只改数组位置，不碰文件也不碰编号。"""
        self._entry_or_raise(chapter_no)
        self.manifest.move(chapter_no, target_order)
        return self._entry_or_raise(chapter_no)

    # ==================== 版本 ====================

    def _backup(
        self,
        chapter_id: str,
        old_text: str,
        force_version: bool,
        version_source: str = "",
        session_id: Optional[str] = None,
        turn_seq: Optional[int] = None,
    ) -> None:
        """所有写盘路径的唯一漏斗：把"要被覆盖掉的那一版"存进版本库。

        归属（session_id / turn_seq）在这里透传给 save_version。之所以是这一个
        漏斗而不是每条写路径各铺一遍：新加一个写盘入口时最容易忘的就是"这一版
        是谁要覆盖的"，而漏掉的后果不是报错、是那份快照永久无法归属到任务。

        🔴 这个漏斗同时握有**否决权**：那一版没存下来就抛 `VersionBackupFailed`，
        调用方（save_content / rename）因此不会覆盖正文。
        这里曾写着"备份失败不阻塞保存，正文比旧版本快照重要" —— 那句话把两件事比错了：
        被比掉的不是"一版可有可无的快照"，而是**作者已经写下来、除了这里再无第二份**的字。
        只留一条 logger.warning 就等于静默丢稿（实测：版本目录写不进时保存照旧成功，
        旧版一字不剩，界面显示"章节已保存"）。
        """
        from app.novel_services.data.chapter_version_manager import ChapterVersionManager

        try:
            mgr = ChapterVersionManager(self.project_path)
            source = version_source or ("manual_save" if force_version else "user_edit")
            # 显式给了来源就等于"这一版必须留"：调用方知道自己在干什么（AI 覆盖前、
            # 退回前），不该再被 user_edit 那个 60 秒去重窗口悄悄吞掉。
            if force_version or version_source or mgr.should_save_version(chapter_id, source):
                mgr.save_version(
                    chapter_id=chapter_id,
                    content=old_text,
                    source=source,
                    session_id=session_id,
                    turn_seq=turn_seq,
                )
        except Exception as e:
            raise VersionBackupFailed(chapter_id, e) from e

    def _record_creation(
        self,
        chapter_id: str,
        text: str,
        session_id: Optional[str],
        turn_seq: Optional[int],
    ) -> None:
        """给"这一章是哪一轮 AI 任务建出来的"留一条事实。

        为什么不走 `_backup`：那个漏斗存的是**要被覆盖掉的那一版**，而新建没有东西
        被覆盖 —— 存的是刚创建出来的这一版。两者语义相反（见 `create` 的 🔴 段），
        共用一个入口迟早会让人以为 `created` 也能当回退落点。
        代价是快照内容在这一处重复了一次；换来的是"存哪一版"这件事在代码里只有一个答案。

        失败只告警不抛 —— 这一点与 `_backup` **相反**（那边是"没保住旧版就不许覆盖"）。
        区别在时序：`_backup` 失败时破坏还没发生，拦住它就是零损失；而走到这里章已经
        落盘，抛出去既撤不回那一章，又会让作者以为"没建成"而再建一次。
        代价因此只是"这一章无法归属到那一轮任务"，撤回时会把它当无主历史如实报出来，
        不是丢稿。
        """
        from app.novel_services.data.chapter_version_manager import (
            SOURCE_CREATED,
            ChapterVersionManager,
        )

        try:
            ChapterVersionManager(self.project_path).save_version(
                chapter_id=chapter_id,
                content=text,
                source=SOURCE_CREATED,
                session_id=session_id,
                turn_seq=turn_seq,
            )
        except Exception as e:
            logger.warning(f"⚠️ 创建归属记录失败（不影响章节）: {chapter_id}, {e}")

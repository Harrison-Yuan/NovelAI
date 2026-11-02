"""
状态追踪服务 — 纯文本文件维护项目写作状态

设计原则：
1. 零 LLM 调用 — 状态更新是纯文本操作（追加、覆盖），不依赖 LLM
2. 文件即状态 — 每个追踪文件是可读的 Markdown，Agent 和用户都能直接查看
3. 写后更新 — Agent 通过 write_file 写入章节后，同步更新追踪文件
4. 压缩恢复 — L2 压缩/Handoff 时，追踪文件作为上下文恢复的数据源

文件结构:
  {project_path}/.novelai/tracking/
  ├── context.md          # 当前写作位置（"写到哪了"）
  ├── character_state.md  # 角色状态快照
  ├── foreshadowing.md    # 伏笔追踪
  └── timeline.md         # 时间线/章节进度映射
"""

import re
from pathlib import Path
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# ═══════════════════════════════════════════════════════════
# 追踪文件模板（首次创建时的内容）
# ═══════════════════════════════════════════════════════════

# 一条**不带偏移**的时刻行（`2026-10-23 09:51`）。2026-10-23 之前这两个文件按 UTC 落时刻
# 且不写偏移，那批旧行是这个形状；新行一律带 `+08:00`（见 `app/core/clock.file_stamp`）。
# ⚠️ 预查里那个 `\s*` 不能省：新行长成 `2026-10-23 18:32 +08:00`，`18:32` 后面**先是一个空格**
# 才是 `+`。写成 `(?![:+\d])` 会把它当成不带偏移的旧行 —— 实测就是这里第一次翻的车：
# 一份全是新行、一个旧行都没有的文件，顶着一句"下面有不带偏移的旧行"。那种说明比不写更坏。
_OFFSETLESS_TS = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}(?!\s*[+\-]\d{2}:\d{2})")

_LEGACY_NOTE = (
    "> ⚠️ 下面有**不带偏移**的时刻行（形如 `2026-10-23 09:51`）：那是 2026-10-23 之前"
    "按 UTC 落的旧行，不是作者机器上的钟；带 `±hh:mm` 偏移的才是本机时刻。"
    "旧行不改写 —— 它们是历史，作者认得自己当时看见过什么。"
)

#: 已删章节在追踪文件里的**唯一**标记写法。判「这一行指的是已经不存在的章」只许问这一个常量：
#: 实测（2026-11-02，作品 372bf698）同一只 `chapter_00011`，`append_timeline` 落新行时标的是
#: 这个串，而删章后没有任何一步回得去旧行 —— 于是作者看得见的那只文件里，已删章照样是活章。
DELETED_MARK = "（已删除）"

_DELETED_NOTE = (
    f"> ⚠️ 下面标了「{DELETED_MARK}」的行，那一章**已经不在书里了**：它不再有任何显示位置"
    "（第二列当初写的那个号属于当时的顺序，现在归别的章，或者谁都不归），"
    "标题也只是当时落下的名字。**别拿这些行当「写到哪了」，更不要拿它们的标题当新章的章名。**"
    "行本身保留不删 —— 那一章确实写过、作者确实删掉了，这段历史是账。"
)


def _has_offsetless_rows(text: str) -> bool:
    """这份已存在的文件里，是否还留着不标偏移的旧时刻行。

    只在真有旧行时才挂那句说明：新建的书里写一句"本文件里有旧行"就是谎。
    判据在这里而不是抽进 `clock` —— 这是**本文件的行格式**知识，不是时钟知识。
    """
    return bool(_OFFSETLESS_TS.search(text))


_CONTEXT_TEMPLATE = """# 写作上下文

> 最后更新：{timestamp}
> 当前章节：{chapter_ref}

## 当前位置
{summary}

## 最近操作
{recent_ops}
"""

_TIMELINE_TEMPLATE = """# 时间线

> 最后更新：{timestamp}

{legacy_note}{deleted_note}| 章节 | 位置 | 标题 | 字数 | 核心事件 | 写入时间 |
|------|------|------|------|---------|---------|
{entries}
"""

#: 时间线条目的形状：`| chapter_00003 | 第3章 | 坠舰 | 2988 | … | 2026-09-07 02:48 |`。
#: 第一列是不可变标识（身份），第二列是显示位置（投影）—— 只有第一列能拿来判"这章还在不在"。
_ROW_ID_RE = re.compile(r"^\|\s*chapter_(\d+)\s*\|")
#: 前两列（身份 + 位置）。位置那一列是**要改的那一列**，所以只认到它为止，
#: 后面的标题/事件列里出现 `|` 也不会把行切错（按 `split("|")` 数格子就会）。
_ROW_HEAD_RE = re.compile(r"^\|\s*(chapter_\d+)\s*\|\s*([^|]*)\|")
#: `context.md` 里那句"当前章节"。这份文件只有一个地方承载位置，就是这一行。
_CONTEXT_REF_RE = re.compile(r"^>\s*当前章节：\s*(chapter_\d+)", re.MULTILINE)


def _row_is_marked_deleted(row: str) -> bool:
    """这一行是不是已经标成"那一章不在书里了"。判这件事**只有这一处写法**。

    问的是**位置那一列**，不是"整行里有没有那个串"：标题里出现同一个串的书并不是不可能
    （作者真把一章叫做「（已删除）」时，按整行找就会给一份没有删过章的书挂上假警告）。
    第一列拿不到身份的旧行也回 False —— 判不了就不谎报。
    """
    m = _ROW_HEAD_RE.match(row)
    return m is not None and m.group(2).strip() == DELETED_MARK

# ═══════════════════════════════════════════════════════════
# 核心服务
# ═══════════════════════════════════════════════════════════

class TrackingStateService:
    """项目级写作状态追踪服务
    
    维护四个纯文本追踪文件，Agent 在写章节时同步更新。
    不依赖 LLM 调用，只做文件 IO。
    """
    
    def __init__(self, project_path: Path):
        # 作品根目录要留着：角色状态/伏笔改成直接读账本投影之后，
        # 摘要需要拿它去取投影、并把章号渲染成章节标签
        self.project_path = project_path
        self._base = project_path / ".novelai" / "tracking"
        self._base.mkdir(parents=True, exist_ok=True)
    
    # ─── 文件路径 ───
    
    @property
    def context_file(self) -> Path:
        return self._base / "context.md"
    
    @property
    def character_state_file(self) -> Path:
        return self._base / "character_state.md"
    
    @property
    def foreshadowing_file(self) -> Path:
        return self._base / "foreshadowing.md"
    
    @property
    def timeline_file(self) -> Path:
        return self._base / "timeline.md"
    
    # ─── 章节标识（这两个文件会被回注给模型当"写到哪了"的数据源） ───

    def _project_path(self) -> Path:
        """tracking/ → .novelai/ → 作品根目录"""
        return self._base.parent.parent

    def _chapter_ref(self, chapter_no: int) -> str:
        """编号 → 「chapter_00042（第3章「龙渊城」）」。

        以前这里落盘的是文件相对路径 + 从路径正则抠出来的"第N章"，两者都不是身份：
        改了章节标题，路径跟着变；插了一章，那个 N 指向别的章——而模型把这份文件
        当成"当前进度"读。现在只落不可变标识，展示位置现算。
        """
        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_identity import format_id

        chapter_id = format_id(chapter_no)
        entry = chapter_utils.get_chapter(self._project_path(), chapter_no)
        if entry is None:
            return chapter_id
        return f"{chapter_id}（第{entry.order}章「{entry.title}」）"

    # ─── 上下文（写到哪了）───

    def get_context(self) -> str:
        """读取当前写作上下文"""
        if self.context_file.exists():
            return self.context_file.read_text(encoding="utf-8")
        return ""
    
    def update_context(self, chapter_no: int, summary: str,
                       recent_ops: str = "") -> None:
        """更新写作上下文（覆盖写入）

        时刻走 `clock.file_stamp()`：本机时钟 + 明写偏移。这里原先落的是
        `strftime("%Y-%m-%d %H:%M:%S UTC")` —— 一个 UTC 值，而这份文件会被回注给模型
        当"写到哪了"的数据源（`chapter-dialogue` 正文第 29 行就让人读它），
        与 notices 那行不带标注的**本地**时间摆在一起，是两个差 8 小时的钟。
        """
        from app.core.clock import file_stamp

        ts = file_stamp()
        chapter_ref = self._chapter_ref(chapter_no)
        content = _CONTEXT_TEMPLATE.format(
            timestamp=ts,
            chapter_ref=chapter_ref,
            summary=summary,
            recent_ops=recent_ops or "写入章节",
        )
        self.context_file.write_text(content, encoding="utf-8")
        logger.info(f"📝 上下文已更新: {chapter_ref}")
    
    # ─── 角色状态 ───
    
    def get_character_state(self) -> str:
        """读取当前角色状态"""
        if self.character_state_file.exists():
            return self.character_state_file.read_text(encoding="utf-8")
        return ""
    
    # ─── 伏笔 ───
    
    def get_foreshadowing(self) -> str:
        """读取伏笔追踪"""
        if self.foreshadowing_file.exists():
            return self.foreshadowing_file.read_text(encoding="utf-8")
        return ""
    
    # ─── 时间线 ───
    
    def get_timeline(self) -> str:
        """读取时间线"""
        if self.timeline_file.exists():
            return self.timeline_file.read_text(encoding="utf-8")
        return ""
    
    def append_timeline(self, chapter_no: int, chapter_title: str,
                        word_count: int, core_event: str) -> None:
        """追加时间线条目。

        第一列是不可变标识，第二列才是"第几章"。旧版只有后者，且那个数字来自
        对文件名的正则——删过章的书里它既不是编号也不是显示位置，条目一排下来
        根本对不上任何一章。

        ⚠️ 每次追加都**重建页眉**，不再只往文件尾接一行。旧版只在文件不存在时
        渲染模板，于是「最后更新」永远停在第一条条目那一刻 —— 一份长着长着的文件
        顶着一句越活越假的话，而 `chapter-dialogue` 正文第 38 行明明白白让模型来读它。
        重建只动页眉与说明行，条目行**逐字搬过去**：那些是历史，作者认得自己看见过什么。
        """
        from app.core.clock import file_stamp
        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_identity import format_id

        ts = file_stamp()
        entry = chapter_utils.get_chapter(self._project_path(), chapter_no)
        position = f"第{entry.order}章" if entry else DELETED_MARK
        new_line = (
            f"| {format_id(chapter_no)} | {position} | {chapter_title} | "
            f"{word_count} | {core_event[:60]} | {ts} |"
        )

        rows: list[str] = []
        if self.timeline_file.exists():
            rows = self._entry_rows(self.timeline_file.read_text(encoding="utf-8"))
        rows.append(new_line)
        self._write_timeline(rows, ts)
        logger.info(f"⏱️ 时间线已更新: {format_id(chapter_no)} {chapter_title}")

    def _write_timeline(self, rows: list[str], ts: str) -> None:
        """时间线**唯一的落盘口**：页眉与两句说明都由行内容现判。

        之所以只留一个口：`append_timeline`（追加）与 `reconcile_after_delete`（对账回填）
        写的是同一份文件，两处各自拼页眉迟早拼出两种形状 —— 而这两句说明是**给读的人
        判"这一行还能不能信"用的**，漏挂一句就把已删章说成活章，多挂一句就在崭新的书上撒谎。
        """
        body = "\n".join(rows)
        legacy_note = _LEGACY_NOTE + "\n" if any(_has_offsetless_rows(r) for r in rows) else ""
        deleted_note = (
            _DELETED_NOTE + "\n" if any(_row_is_marked_deleted(r) for r in rows) else ""
        )
        self.timeline_file.write_text(
            _TIMELINE_TEMPLATE.format(
                timestamp=ts,
                legacy_note=legacy_note,
                deleted_note=deleted_note,
                entries=body,
            ),
            encoding="utf-8",
        )

    @staticmethod
    def _entry_rows(text: str) -> list[str]:
        """从既有文件里取出**条目行**（表格分隔线以下、非空的那些）。

        按分隔线切而不是按"`|` 开头"筛：表头行 `| 章节 | 位置 |…` 也以 `|` 开头，
        照后者切会把表头当成一条历史条目搬进新文件，一份两行表头的文件没人读得懂。
        """
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if line.strip().startswith("|---") or line.strip().startswith("|------"):
                return [ln for ln in lines[i + 1:] if ln.strip()]
        return []

    # ─── 删章之后：把这两份"agent 自己记的流水"对上在册面 ───

    @staticmethod
    def _mark_row_deleted(row: str) -> str:
        """把一条时间线行的**位置列换成**「已删除」，其余各列**逐字不动**。

        只改第二列：那一列写的是"第几章"，是显示顺序的投影，章一删它就没有所指了
        （那个号现在归另一章，或者谁都不归）—— 留着比标掉更坏，那是把一句谎留在账上。
        标题、字数、核心事件、写入时间都是**当时的事实**，不动。

        这里是**整格替换**而不是往后追加，所以它天然幂等：已经标过的行再标一次还是那一格
        （实测：去掉任何"是否已标注"的预判分支，两次对账的字节完全一致 —— 那条分支是空转，
        留着只会让人以为幂等靠它，而真正兜住幂等的是 `reconcile_after_delete` 里
        `marked != rows` 那一句"没什么要修就不落盘"）。

        第一列不是 `chapter_xxxxx` 的行（2026-10-23 之前的旧格式，第一列直接写"第1438章"）
        原样返回：那类行拿不到身份，判不了它指的是哪一章 —— 判不了就不标，
        标错比不标更坏（会把一章还在的进度说成没了）。
        """
        m = _ROW_HEAD_RE.match(row)
        if m is None:
            return row
        return row[:m.start(2)] + DELETED_MARK + " " + row[m.end(2):]

    def reconcile_after_delete(
        self, removed_no: int, live_nos: list[int]
    ) -> None:
        """删章之后对齐那两份**不在账本投影射程里**的追踪文件。

        为什么要单独一步（实测 2026-11-02，作品 372bf698）：`tracking/` 四只文件里只有
        `character_state.md` / `foreshadowing.md` 是账本的渲染视图，删章时会被
        `CharacterStateService.render_from_state` 重渲；`context.md` / `timeline.md` 是本模块
        自己写的流水，没有任何一步回头改它们。于是作者手删一章之后，`context.md` 仍然写着
        「当前章节：chapter_00011（第3章「坠舰」）」—— 而那一章已经从 `chapters.json` 里没了；
        `timeline.md` 里已删章的行仍然带着「第3章」这个不再属于它的显示位置。
        这两只文件**恰好是能力正文教模型去读的那两只**（`chapter-dialogue` 第 47/71/74 行），
        压缩时 `build_context_summary` 也真把 `context.md` 的位置段端回给模型 —— 陈旧指针不是
        难看，它会被当成事实续写。盘上的读数：那部书连着三次建新章，第二次复用「清场夜」
        （已删的 chapter_00002 的标题）、第三次复用「坠舰」（已删的 chapter_00003 的标题）。

        两份文件各自**先读后判**：指的是还在的章就一个字不动（幂等，也不谎报"我修过它"）。

        ⚠️ 两半**各自 try、互不阻断**：这只方法治的就是"射程漏了一只文件"，
        如果时间线那半写失败就把位置指针也一起跳过，那就是在本口里重新长出同一个病
        （`_purge_derived` 外面那一层 try 只能证"这一步没把删章搞崩"，证不了两只都被对过）。
        每半失败都必须留下一行 warning —— 残留的已删章进度会被下一个读它的人当成事实。

        Args:
            removed_no: 刚被删掉的章节编号（只用于说清楚是哪一次删除）
            live_nos: **删完之后**的在册编号，按显示顺序（来自 `ChapterManifest.chapter_nos()`）
        """
        from app.core.clock import file_stamp

        ts = file_stamp()
        live = list(live_nos)

        try:
            self._reconcile_timeline(removed_no, live, ts)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"⚠️ timeline.md 对账失败（已删章节的行还会被当成进度读）: {e}")

        try:
            self._reconcile_context(removed_no, live, ts)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"⚠️ context.md 位置指针未对账（它还会指着一条已经不存在的章）: {e}")

    def _reconcile_timeline(self, removed_no: int, live_nos: list[int], ts: str) -> None:
        """时间线：逐行标注，行不删、历史不改。"""
        from app.services.chapter.chapter_identity import format_id

        if not self.timeline_file.exists():
            return
        live = set(live_nos)
        rows = self._entry_rows(self.timeline_file.read_text(encoding="utf-8"))
        marked = []
        for row in rows:
            m = _ROW_ID_RE.match(row)
            if m is not None and int(m.group(1)) not in live:
                marked.append(self._mark_row_deleted(row))
            else:
                marked.append(row)
        if marked == rows:
            return
        self._write_timeline(marked, ts)
        logger.info(f"⏱️ 时间线已对账: {format_id(removed_no)} 之后的行标为{DELETED_MARK}")

    def _reconcile_context(self, removed_no: int, live_nos: list[int], ts: str) -> None:
        """位置指针：不许指着一本里不存在的章。"""
        from app.services.chapter.chapter_identity import format_id

        if not self.context_file.exists():
            return
        ctx = self.context_file.read_text(encoding="utf-8")
        found = _CONTEXT_REF_RE.search(ctx)
        if found is None:
            # 读不出位置（旧格式或被人手改过）就不动它：重写一份我读不懂的文件，
            # 等于用"我修好了"盖掉一段我并不知道内容的账。
            logger.warning("⚠️ context.md 里读不出「当前章节」，对账跳过（不重写读不懂的文件）")
            return
        if int(found.group(1)[len("chapter_"):]) in set(live_nos):
            return

        removed_id = format_id(removed_no)
        if live_nos:
            tail = live_nos[-1]
            chapter_ref = self._chapter_ref(tail)
            recent_ops = (
                f"[章节删除] {removed_id} → 指针挪到书里现存的最后一章 {format_id(tail)}"
            )
            summary = (
                f"这里给的是**书里现存的最后一章**，不是刚写完的那一章"
                f"（{removed_id} 已删除）。上一次写到哪儿，系统不替你猜。"
            )
        else:
            chapter_ref = "（这本书里已经没有任何章节了）"
            recent_ops = f"[章节删除] {removed_id} → 这本书现在一章都没有"
            summary = f"最后一章 {removed_id} 已删除，书是空的。"

        self.context_file.write_text(
            _CONTEXT_TEMPLATE.format(
                timestamp=ts,
                chapter_ref=chapter_ref,
                summary=summary,
                recent_ops=recent_ops,
            ),
            encoding="utf-8",
        )
        logger.info(f"📝 位置指针已对账: {removed_id} 已删除 → {chapter_ref}")
    
    # ─── 压缩恢复用 ───

    def build_context_summary(self) -> str:
        """构建压缩后的上下文摘要（供 L2 压缩/Handoff 时注入）

        位置账本读 `context.md`（它记的是"写到哪了"，由本模块自己维护，
        删章时由 `reconcile_after_delete` 把它挪出已删除的那一章）；
        角色状态与伏笔**直接读账本投影**，不读那两个渲染出去的 md。

        以前这里从 `character_state.md` 截 600 字、从 `foreshadowing.md` 里
        grep 带 🔴 的行来判"未回收" —— 那是把派生视图当状态读回来：账本 → 渲染成
        markdown → 再从 markdown 里解析回状态。中间那一步一旦渲染格式改动（比如换掉
        🔴 这个标记），"活跃伏笔"就静默变成 0 条，模型以为这本书没有坑要填。
        现在渲染只保留一个方向：账本 → md 给作者看。

        ⚠️ 同一格里的「## ⚠️ 项目缺口」（`detect_gaps`）已于 2026-10-22 整条删除，三条判据
        在作者真实作品上都不成立（当日读数，`/tmp/probe_detect_gaps.py`，只读成立）：
        ①"正文多设定少"用 `world_bible.rglob("*.json")` 数设定文件，把 `.history/` 里的
        **基线一起算进去**（那部书数出 20 个，真分区只有 5 个），而刀 1 之后每次覆盖都多落一份
        基线 ⇒ 分母只会更虚高，这条警告从此不会触发；
        ②"有正文但缺大纲"与 v5.7 确认的事实抢同一件事：那部书 `outline.json` 有 6 个 volumes，
        它判"有大纲"，而模型读不懂、面板显示空态 —— 判据量的是"文件里有这个键"，
        作者要的是"这份大纲我用得上"；
        ③"伏笔状态异常"在**零章**新书上也报（它 grep markdown 表格行，header 与空行都算异常），
        而且它正是上面那段话批评过的"从派生视图反解状态"。
        判"地基缺什么、该问作者补什么"归下一层（创作流程层的 `readiness` 判据），这里不留空壳。
        """
        from app.novel_services.data import story_state

        parts = []

        if self.context_file.exists():
            ctx = self.context_file.read_text(encoding="utf-8")
            # 只取 "## 当前位置" 下第一段
            pos_start = ctx.find("## 当前位置")
            if pos_start >= 0:
                pos_text = ctx[pos_start:]
                pos_end = pos_text.find("\n## ")
                if pos_end > 0:
                    parts.append(pos_text[:pos_end].strip())
                else:
                    parts.append(pos_text.strip())

        try:
            state = story_state.get_state(self.project_path)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"⚠️ 账本投影读取失败（摘要退回只带位置与缺口）: {e}")
            state = {}

        chars = state.get("characters") or []
        if chars:
            lines = [
                f"- {c.get('name','')}：{c.get('current_status','') or '（无状态记录）'}"
                f"（{story_state.chapter_label(self.project_path, c.get('last_seen_chapter'))}）"
                for c in chars[:20]
            ]
            more = f"\n...（另有 {len(chars) - 20} 个角色，见 read_story_state）" if len(chars) > 20 else ""
            parts.append("## 角色状态\n" + "\n".join(lines) + more)

        # 判"未回收"看的是 status 字段，不是渲染出去的某个 emoji
        open_fs = [
            f for f in (state.get("foreshadowing") or [])
            if f.get("status") != "resolved"
        ]
        if open_fs:
            lines = [
                f"- {f.get('description','')}"
                f"（埋于 {story_state.chapter_label(self.project_path, f.get('planted_chapter'))}）"
                for f in open_fs[:10]
            ]
            more = f"\n...（另有 {len(open_fs) - 10} 条）" if len(open_fs) > 10 else ""
            parts.append(f"## 活跃伏笔 ({len(open_fs)}条)\n" + "\n".join(lines) + more)

        # 「## ⚠️ 项目缺口」这一格已删（三条判据的读数与理由见本方法 docstring）。
        # 封条：`test_project_structure.py::test_the_foundation_gap_judgement_has_no_second_home`。

        return "\n\n".join(parts) if parts else "（无追踪数据）"


# ═══════════════════════════════════════════════════════════
# 便捷函数（供 agent_node 等模块调用）
# ═══════════════════════════════════════════════════════════

def get_tracker(project_path: Path) -> TrackingStateService:
    """获取项目追踪服务"""
    return TrackingStateService(project_path)

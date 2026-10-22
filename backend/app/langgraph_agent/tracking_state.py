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

from pathlib import Path
from datetime import datetime, timezone
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# ═══════════════════════════════════════════════════════════
# 追踪文件模板（首次创建时的内容）
# ═══════════════════════════════════════════════════════════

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

| 章节 | 位置 | 标题 | 字数 | 核心事件 | 写入时间 |
|------|------|------|------|---------|---------|
{entries}
"""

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
        """更新写作上下文（覆盖写入）"""
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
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
        """
        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_identity import format_id

        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        entry = chapter_utils.get_chapter(self._project_path(), chapter_no)
        position = f"第{entry.order}章" if entry else "（已删除）"
        new_line = (
            f"| {format_id(chapter_no)} | {position} | {chapter_title} | "
            f"{word_count} | {core_event[:60]} | {ts} |"
        )
        if self.timeline_file.exists():
            existing = self.timeline_file.read_text(encoding="utf-8")
            existing += f"\n{new_line}"
        else:
            existing = _TIMELINE_TEMPLATE.format(
                timestamp=ts, entries=new_line
            )
        self.timeline_file.write_text(existing, encoding="utf-8")
        logger.info(f"⏱️ 时间线已更新: {format_id(chapter_no)} {chapter_title}")
    
    # ─── 压缩恢复用 ───

    def build_context_summary(self) -> str:
        """构建压缩后的上下文摘要（供 L2 压缩/Handoff 时注入）

        位置账本读 `context.md`（它记的是"写到哪了"，由本模块自己维护）；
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

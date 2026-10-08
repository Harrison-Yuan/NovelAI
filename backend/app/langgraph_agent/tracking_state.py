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
from typing import Optional, Dict, Any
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
    
    def detect_gaps(self) -> str:
        """检测项目结构缺口（对标 oh-story detect-story-gaps.sh）
        
        检查项:
        1. 正文多但设定少 (>10章且 <3 设定文件)
        2. 大纲缺失 (有正文但无大纲)
        3. 伏笔异常 (过期或异常状态)
        
        Returns:
            空字符串表示无问题，否则返回警告文本
        """
        warnings = []
        project_path = self._base.parent.parent  # tracking/ → .novelai/ → project root
        
        # 1. 正文多但设定少（章数问索引：glob 目录会把认不出编号的文件也算成一章）
        from app.novel_services import chapter_utils

        world_bible_dir = project_path / ".novelai" / "world_bible"
        chapter_count = chapter_utils.total_chapters(project_path)
        setting_count = len(list(world_bible_dir.rglob("*.json"))) if world_bible_dir.exists() else 0
        if chapter_count > 10 and setting_count < 3:
            warnings.append(f"正文 {chapter_count} 章但设定文件仅 {setting_count} 个，建议补充角色/世界观设定")
        
        # 2. 大纲缺失 —— 真实位置是 world_bible/outline.json（§八.1 修掉的那条：
        #    以前查的是 .novelai/outline/ 目录，全仓零写入方，只要有正文就恒定误报；
        #    "建议先建大纲"的假警告每轮都在教模型怀疑一本其实有大纲的书）。
        #    文件在但 volumes 为空 = 确实没有大纲，警告依旧成立。
        outline_file = world_bible_dir / "outline.json"
        has_outline = False
        if outline_file.exists():
            try:
                import json as _json

                outline_data = _json.loads(outline_file.read_text(encoding="utf-8"))
                has_outline = bool(outline_data.get("volumes"))
            except Exception:  # noqa: BLE001 —— 读不出就按"没有大纲"处理，警告宁多勿漏
                has_outline = False
        if chapter_count > 0 and not has_outline:
            warnings.append("已有正文但缺少大纲，建议先建立卷纲和细纲")
        
        # 3. 伏笔异常
        if self.foreshadowing_file.exists():
            content = self.foreshadowing_file.read_text(encoding="utf-8")
            # 检测异常状态（非"未埋/已埋/已回收"的状态）
            abnormal = [l for l in content.split("\n") 
                       if "|" in l and not any(s in l for s in ["未埋", "已埋", "已回收", "状态", "---", "内容"])]
            if abnormal and len(abnormal) > 1:  # >1 因为 header 行也算
                warnings.append("伏笔追踪中存在异常状态条目，建议审查")
        
        return " | ".join(warnings) if warnings else ""
    
    def build_context_summary(self) -> str:
        """构建压缩后的上下文摘要（供 L2 压缩/Handoff 时注入）

        位置账本读 `context.md`（它记的是"写到哪了"，由本模块自己维护）；
        角色状态与伏笔**直接读账本投影**，不读那两个渲染出去的 md。

        以前这里从 `character_state.md` 截 600 字、从 `foreshadowing.md` 里
        grep 带 🔴 的行来判"未回收" —— 那是把派生视图当状态读回来：账本 → 渲染成
        markdown → 再从 markdown 里解析回状态。中间那一步一旦渲染格式改动（比如换掉
        🔴 这个标记），"活跃伏笔"就静默变成 0 条，模型以为这本书没有坑要填。
        现在渲染只保留一个方向：账本 → md 给作者看。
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

        # 🔥 项目缺口检测（对标 oh-story detect-story-gaps.sh）
        gaps = self.detect_gaps()
        if gaps:
            parts.append(f"## ⚠️ 项目缺口\n{gaps}")

        return "\n\n".join(parts) if parts else "（无追踪数据）"


# ═══════════════════════════════════════════════════════════
# 便捷函数（供 agent_node 等模块调用）
# ═══════════════════════════════════════════════════════════

def get_tracker(project_path: Path) -> TrackingStateService:
    """获取项目追踪服务"""
    return TrackingStateService(project_path)

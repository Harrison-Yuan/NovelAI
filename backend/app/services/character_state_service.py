"""
角色状态/伏笔渲染服务 — 账本（story_state.json）的人类可读视图

一次 L1 提取 → 账本合并（story_state.py）→ 本服务从账本渲染追踪文件，
无独立 LLM 调用（一处提取，多处消费）。

输出（全部为账本派生的渲染视图，非独立事实源）：
- {project_path}/.novelai/character_state.md            角色状态（prompt 注入用）
- {project_path}/.novelai/tracking/character_state.md   角色状态（Agent 参考）
- {project_path}/.novelai/tracking/foreshadowing.md     伏笔追踪（Agent 参考）
"""

from pathlib import Path
from typing import Dict
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class CharacterStateService:
    """角色状态/伏笔渲染服务（账本驱动，无 LLM）"""

    def __init__(self, project_path: Path):
        self.project_path = project_path
        self.state_file = project_path / ".novelai" / "character_state.md"
        self.tracking_dir = project_path / ".novelai" / "tracking"

    # ═══════════════════════════════════════════════
    # 读取
    # ═══════════════════════════════════════════════

    def get_state(self) -> str:
        """读取当前角色状态文本"""
        if self.state_file.exists():
            content = self.state_file.read_text(encoding="utf-8").strip()
            if content:
                return content
        return ""

    # ═══════════════════════════════════════════════
    # 渲染（账本 → markdown，全量重建，幂等）
    # ═══════════════════════════════════════════════

    def render_from_state(self, state: Dict) -> bool:
        """从账本渲染角色状态 + 伏笔追踪（无 LLM，一次提取多处消费）

        Args:
            state: story_state.json 账本（须已合并最新章节）
        """
        try:
            char_md = self._render_character_markdown(state)
            fs_md = self._render_foreshadowing_markdown(state)

            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(char_md, encoding="utf-8")

            self.tracking_dir.mkdir(parents=True, exist_ok=True)
            (self.tracking_dir / "character_state.md").write_text(char_md, encoding="utf-8")
            (self.tracking_dir / "foreshadowing.md").write_text(fs_md, encoding="utf-8")

            logger.info(
                f"✅ 追踪文件已渲染: {self.state_file} + tracking/ ({len(char_md) + len(fs_md)} 字符)"
            )
            return True

        except Exception as e:
            logger.warning(f"⚠️ 追踪文件渲染失败（不影响主流程）: {e}")
            return False

    # ═══════════════════════════════════════════════
    # 内部：markdown 构建
    # ═══════════════════════════════════════════════

    def _render_character_markdown(self, state: Dict) -> str:
        """角色状态 markdown"""
        from app.novel_services.data.story_state import chapter_label

        lines = [
            "# 故事角色状态（由账本自动渲染 · 单一事实源）",
            f"> 更新于 {state.get('updated_at', '')} · "
            f"截至 {chapter_label(self.project_path, state.get('last_chapter'))}",
            "",
            "## 角色",
        ]

        characters = state.get("characters", [])
        if not characters:
            lines.append("（暂无角色）")
        for c in characters:
            name = c.get("name", "")
            if not name:
                continue
            aliases = c.get("aliases", [])
            status = c.get("current_status", "")
            last = chapter_label(self.project_path, c.get("last_seen_chapter"))
            alias_txt = f"（别名: {'、'.join(aliases)}）" if aliases else ""
            status_txt = status if status else "状态未知"
            lines.append(f"- {name}{alias_txt}：{status_txt}（最近: {last}）")

        # 其他实体简表
        for key, label in [
            ("locations", "地点"),
            ("items", "物品"),
            ("organizations", "势力"),
        ]:
            entries = [e.get("name", "") for e in state.get(key, []) if e.get("name")]
            if entries:
                lines.append(f"\n## {label}")
                lines.append("、".join(entries))

        # 最近关键事件
        timeline = state.get("timeline", [])
        if timeline:
            lines.append("\n## 最近关键事件")
            for ev in timeline[-10:]:
                where = chapter_label(self.project_path, ev.get("chapter"))
                summary = ev.get("summary", "")
                ents = "，".join(ev.get("entities", [])[:4])
                suffix = f"（{ents}）" if ents else ""
                lines.append(f"- [{where}] {summary}{suffix}")

        return "\n".join(lines) + "\n"

    def _render_foreshadowing_markdown(self, state: Dict) -> str:
        """伏笔追踪 markdown（表格）"""
        from app.novel_services.data.story_state import chapter_label

        lines = ["# 伏笔追踪（由账本自动渲染 · 单一事实源）", ""]
        fs = state.get("foreshadowing", [])
        if not fs:
            lines.append("（暂无伏笔）")
        else:
            lines.append("| 伏笔 | 状态 | 埋设章节 | 回收章节 |")
            lines.append("|------|------|---------|---------|")
            for f in fs:
                status_map = {
                    "planted": "🔴 未回收",
                    "open": "🔴 未回收",
                    "resolved": "🟢 已回收",
                }
                status = status_map.get(str(f.get("status", "")), str(f.get("status", "")))
                planted = chapter_label(self.project_path, f.get("planted_chapter"))
                resolved_no = f.get("resolved_chapter")
                resolved = (
                    chapter_label(self.project_path, resolved_no)
                    if resolved_no is not None else "—"
                )
                lines.append(
                    f"| {f.get('description', '')} | {status} | {planted} | {resolved} |"
                )
        return "\n".join(lines) + "\n"
